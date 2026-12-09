"""HTTP server that speaks the zivyobraz-fw protocol so a repointed
SVERIO PaperBoard fetches our own rendered image instead of zivyobraz.eu.

Firmware contract (from MultiTricker/zivyobraz-fw):
  POST /index.php?timestampCheck=1  -> metadata check: read headers
       Timestamp (int; if unchanged the device does NOT redownload)
       PreciseSleep (seconds to deep-sleep)
  POST /index.php?timestampCheck=0  -> download: body is a PNG at the exact
       panel resolution (1200x825); the device converts it to 8 grays.
  Status line must be "HTTP/1.1 200 OK". X-API-Key header is ignored here.

GET /         -> the current PNG (browser preview; ?refresh forces re-render)
GET /status   -> JSON with the last device request (for diagnostics)

Config: Home Assistant via Supervisor token in the add-on, or HA_URL/HA_TOKEN
in dev. Options come from /data/options.json (add-on) or the environment.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO

from render import Panel, render_dashboard, quantize_8g
from weather import fetch_forecast_safe
from ha import fetch_events, expand_all_day_spans, set_state, get_state_value
from ics import fetch_ics_events
from namedays import nameday

# ---------------------------------------------------------------- config -----
_OPTS: dict = {}
if os.path.exists("/data/options.json"):
    try:
        _OPTS = json.load(open("/data/options.json", encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print("options.json read failed:", exc, flush=True)


def opt(key, env, default):
    if _OPTS.get(key) not in (None, ""):
        return _OPTS[key]
    v = os.environ.get(env)
    return v if v not in (None, "") else default


_SUP = os.environ.get("SUPERVISOR_TOKEN")
if _SUP:
    HA_BASE, HA_TOKEN = "http://supervisor/core", _SUP
else:
    HA_BASE = opt("ha_url", "HA_URL", "http://192.168.1.50")
    HA_TOKEN = opt("ha_token", "HA_TOKEN", "")

LAT = float(opt("lat", "LAT", 49.627))
LON = float(opt("lon", "LON", 13.159))
DAYS = int(opt("days", "DAYS", 3))
PORT = int(opt("port", "PORT", 8099))
REFRESH_MIN = int(opt("refresh_minutes", "REFRESH_MINUTES", 60))
NIGHT_FROM = int(opt("night_from", "NIGHT_FROM", 23))
NIGHT_TO = int(opt("night_to", "NIGHT_TO", 6))
VENKU_ENTITY = opt("venku_entity", "VENKU_ENTITY", "sensor.outdoor_temp_avg")
FLOOR_ENTITY = opt("floor_entity", "FLOOR_ENTITY", "sensor.floor_temp")
# a HA forecast for the header and each day (a weather entity, or a sensor with daily/current); empty = Open-Meteo
FORECAST_ENTITY = opt("forecast_entity", "FORECAST_ENTITY", "")
STATE_TTL = 300
RENDER_VERSION = "11"  # bump to force a redraw after a visual-only change


def _fmt_temp(v) -> str:
    try:
        return f"{round(float(v))}°"
    except (TypeError, ValueError):
        return ""


def _calendars() -> list[dict]:
    cals = _OPTS.get("calendars")
    if cals:
        return cals
    return [
        {"key": "me", "entity": "calendar.me"},
        {"key": "ema", "entity": "calendar.ema"},
        {"key": "tobias", "entity": "calendar.tobias"},
        {"key": "klara", "entity": None},
    ]


CALS = _calendars()
# HA calendar entities per person (entity may be None)
HA_MAPPING = [(c["key"], c.get("entity") or None) for c in CALS]
# extra remote iCalendar (.ics) URLs per person (merged with the HA entity)
ICS_SOURCES = [(c["key"], c["ics"]) for c in CALS if c.get("ics")]

# ---------------------------------------------------------------- state ------
_lock = threading.Lock()
_cache = {"sig": None, "ts": 0, "png": None, "built": 0.0}
_last_request: dict = {}      # diagnostics: last POST from a device
_req_count = 0


def build_state(now: dt.datetime):
    start = dt.datetime.combine(now.date(), dt.time())
    end = start + dt.timedelta(days=DAYS)
    day_dates = [start.date() + dt.timedelta(days=i) for i in range(DAYS)]

    events = fetch_events(HA_BASE, HA_TOKEN, HA_MAPPING, start, end)
    for ics_key, ics_url in ICS_SOURCES:
        events += fetch_ics_events(ics_url, ics_key, start, end)
    events = expand_all_day_spans(events, day_dates)
    w = fetch_forecast_safe(HA_BASE, HA_TOKEN, FORECAST_ENTITY, LAT, LON)
    nd = nameday(now.date())
    nd2 = nameday(now.date() + dt.timedelta(days=1))
    venku = _fmt_temp(get_state_value(HA_BASE, HA_TOKEN, VENKU_ENTITY))
    mob = _fmt_temp(get_state_value(HA_BASE, HA_TOKEN, FLOOR_ENTITY))

    sig_parts = [RENDER_VERSION, now.date().isoformat(), str(DAYS), nd, nd2, venku, mob,
                 json.dumps(w, sort_keys=True, ensure_ascii=False)]
    for e in sorted(events, key=lambda e: (e.person, e.start, e.title)):
        sig_parts.append(f"{e.person}|{e.start.isoformat()}|{int(e.all_day)}|{e.title}")
    sig = "\n".join(sig_parts)
    ts = zlib.crc32(sig.encode("utf-8")) & 0x7FFFFFFF

    panel = Panel(condition=w["condition"], temp_out=w["temp_out"],
                  t_min=w["t_min"], t_max=w["t_max"], nameday=nd,
                  nameday_tomorrow=nd2, venku_now=venku, floor=mob,
                  day_forecast={dt.date.fromisoformat(k): v for k, v in w.get("days", {}).items()})
    img = quantize_8g(render_dashboard(events, panel, now, days=DAYS))
    buf = BytesIO()
    img.save(buf, "PNG")
    return sig, ts, buf.getvalue()


def get_state(force: bool = False):
    now = dt.datetime.now().replace(microsecond=0)
    with _lock:
        if (not force and _cache["png"]
                and time.time() - _cache["built"] < STATE_TTL):
            return _cache["ts"], _cache["png"]
        sig, ts, png = build_state(now)
        _cache.update(sig=sig, ts=ts, png=png, built=time.time())
        print(f"rendered ts={ts} bytes={len(png)} at {now:%H:%M:%S}", flush=True)
        return ts, png


def compute_sleep() -> int:
    now = dt.datetime.now()
    in_night = (now.hour >= NIGHT_FROM) or (now.hour < NIGHT_TO)
    if in_night:
        target = now.replace(hour=NIGHT_TO, minute=0, second=0, microsecond=0)
        if now.hour >= NIGHT_FROM:
            target += dt.timedelta(days=1)
        return max(300, int((target - now).total_seconds()))
    return REFRESH_MIN * 60


def _batt_pct(v) -> int | None:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return max(0, min(100, round((v - 3.30) / (4.20 - 3.30) * 100)))


def push_telemetry(j: dict):
    """Forward what the device reports (battery, signal, temp, update time)
    into Home Assistant as sensors, via the Supervisor/long-lived token."""
    if not (_SUP or HA_TOKEN):
        return
    sysd = j.get("system") or {}
    net = j.get("network") or {}
    now_iso = dt.datetime.now().astimezone().isoformat(timespec="seconds")

    def s(entity, state, attrs):
        set_state(HA_BASE, HA_TOKEN, entity, state, attrs)

    try:
        s("sensor.epaper_last_update", now_iso,
          {"friendly_name": "E-paper poslední aktualizace",
           "device_class": "timestamp", "icon": "mdi:update"})
        vcc = sysd.get("vccVoltage")
        if vcc is not None:
            s("sensor.epaper_battery_voltage", round(float(vcc), 3),
              {"friendly_name": "E-paper napětí baterie",
               "unit_of_measurement": "V", "device_class": "voltage",
               "state_class": "measurement", "icon": "mdi:sine-wave"})
            p = _batt_pct(vcc)
            if p is not None:
                s("sensor.epaper_battery", p,
                  {"friendly_name": "E-paper baterie", "unit_of_measurement": "%",
                   "device_class": "battery", "state_class": "measurement"})
        rssi = net.get("rssi")
        if rssi is not None:
            s("sensor.epaper_signal", rssi,
              {"friendly_name": "E-paper signál", "unit_of_measurement": "dBm",
               "device_class": "signal_strength", "state_class": "measurement",
               "icon": "mdi:wifi"})
        temp = sysd.get("cpuTemp")
        if temp is not None:
            s("sensor.epaper_temperature", temp,
              {"friendly_name": "E-paper teplota čipu", "unit_of_measurement": "°C",
               "device_class": "temperature", "state_class": "measurement"})
    except Exception as exc:  # noqa: BLE001
        print("telemetry push failed:", exc, flush=True)


# ---------------------------------------------------------------- http -------
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _query(self) -> str:
        return self.path.split("?", 1)[1].lower() if "?" in self.path else ""

    def do_POST(self):
        global _last_request, _req_count
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        try:
            j = json.loads(body or b"{}")
        except Exception:  # noqa: BLE001
            j = {}
        mac = (j.get("network") or {}).get("mac", "")
        board = j.get("board", "")
        vcc = (j.get("system") or {}).get("vccVoltage")
        rssi = (j.get("network") or {}).get("rssi")
        check_only = "timestampcheck=1" in self._query()
        _req_count += 1
        _last_request = {
            "time": dt.datetime.now().isoformat(timespec="seconds"),
            "ip": self.client_address[0],
            "mac": mac, "board": board,
            "battery_v": round(float(vcc), 3) if vcc is not None else None,
            "battery_pct": _batt_pct(vcc) if vcc is not None else None,
            "rssi": rssi,
            "check": 1 if check_only else 0,
            "path": self.path,
            "count": _req_count,
        }
        print(f"DEVICE {self.client_address[0]} mac={mac} board={board} "
              f"{self.path}", flush=True)

        ts, png = get_state()
        sleep = compute_sleep()
        # SVERIO epdiy firmware calls checkForUpdate(keepConnectionOpen=true):
        # it reads Timestamp from the headers and, when it changed, streams the
        # image from the SAME connection right after. So we always return the
        # headers AND the PNG body (for timestampCheck=1 and =0 alike). When the
        # timestamp is unchanged the device reads only the headers and closes.
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(png)))
        self.send_header("Timestamp", str(ts))
        self.send_header("PreciseSleep", str(sleep))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(png)
        try:
            self.wfile.flush()   # push all image bytes before doing anything else
        except Exception:  # noqa: BLE001
            pass

        # forward telemetry in the background so it never delays closing the
        # connection (a blocking HA call here could stall the image stream)
        if mac or board:
            threading.Thread(target=push_telemetry, args=(j,), daemon=True).start()

    def do_GET(self):
        if self.path.startswith("/status"):
            payload = {
                "now": dt.datetime.now().isoformat(timespec="seconds"),
                "server_ts": _cache.get("ts"),
                "requests_total": _req_count,
                "last_request": _last_request or None,
                "config": {"ha_base": HA_BASE, "days": DAYS,
                           "mapping": [list(m) for m in HA_MAPPING],
                "ics_sources": [k for k, _ in ICS_SOURCES]},
            }
            body = json.dumps(payload, ensure_ascii=False, indent=2).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            return
        ts, png = get_state(force="refresh" in self.path.lower())
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(png)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(png)

    def log_message(self, fmt, *args):
        print(f"{self.address_string()} {self.command} {self.path}", flush=True)


def main():
    mode = "supervisor" if _SUP else ("long-lived" if HA_TOKEN else "MISSING")
    print(f"epaper-render up: HA={HA_BASE} token={mode} days={DAYS} "
          f"refresh={REFRESH_MIN}m night={NIGHT_FROM}-{NIGHT_TO} "
          f"lat={LAT} lon={LON} port={PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
