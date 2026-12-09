"""Weather for the panel: the home's combined forecast in Home Assistant (nine models), Open-Meteo as a fallback."""
from __future__ import annotations

import datetime as dt
import json
import urllib.request

# WMO weather codes -> short Czech text
WMO = {
    0: "Jasno", 1: "Skoro jasno", 2: "Polojasno", 3: "Zataženo",
    45: "Mlha", 48: "Námraza",
    51: "Mrholení", 53: "Mrholení", 55: "Mrholení",
    56: "Mrznoucí mrholení", 57: "Mrznoucí mrholení",
    61: "Déšť", 63: "Déšť", 65: "Silný déšť",
    66: "Mrznoucí déšť", 67: "Mrznoucí déšť",
    71: "Sněžení", 73: "Sněžení", 75: "Silné sněžení", 77: "Sněhové krupky",
    80: "Přeháňky", 81: "Přeháňky", 82: "Silné přeháňky",
    85: "Sněhové přeháňky", 86: "Sněhové přeháňky",
    95: "Bouřka", 96: "Bouřka s kroupami", 99: "Bouřka s kroupami",
}


def _r(x) -> str:
    return f"{round(x)}°"


def fetch_weather(lat: float, lon: float, tz: str = "Europe/Prague") -> dict:
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,weather_code"
        "&daily=temperature_2m_max,temperature_2m_min,weather_code"
        f"&timezone={tz}&forecast_days=1"
    )
    with urllib.request.urlopen(url, timeout=10) as resp:
        data = json.load(resp)
    cur = data["current"]
    day = data["daily"]
    return {
        "temp_out": _r(cur["temperature_2m"]),
        "condition": WMO.get(day["weather_code"][0], "—"),
        "t_min": _r(day["temperature_2m_min"][0]),
        "t_max": _r(day["temperature_2m_max"][0]),
    }


def fetch_weather_safe(lat: float, lon: float, tz: str = "Europe/Prague") -> dict:
    """Never raise: on failure return blanks so the display still renders."""
    try:
        return fetch_weather(lat, lon, tz)
    except Exception as exc:  # noqa: BLE001
        print("weather fetch failed:", exc)
        return {"temp_out": "", "condition": "", "t_min": "", "t_max": ""}


# Home Assistant weather conditions -> short Czech text (the icon is picked from the text)
HA_COND = {
    "clear-night": "Jasno", "sunny": "Jasno", "partlycloudy": "Polojasno", "cloudy": "Zataženo",
    "fog": "Mlha", "rainy": "Déšť", "pouring": "Silný déšť", "snowy": "Sněžení",
    "snowy-rainy": "Déšť se sněhem", "hail": "Kroupy", "lightning": "Bouřka",
    "lightning-rainy": "Bouřka s deštěm", "windy": "Větrno", "windy-variant": "Větrno, oblačno",
    "exceptional": "Výjimečné počasí",
}


def _ha_get(base: str, token: str, path: str, body: dict | None = None):
    req = urllib.request.Request(base.rstrip("/") + path, headers={"Authorization": f"Bearer {token}",
                                                                   "Content-Type": "application/json"},
                                 data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req, timeout=12) as resp:
        return json.load(resp)


def _ha_daily(base: str, token: str, entity: str) -> tuple[list, dict]:
    """The daily forecast and the current values: a weather.* entity is asked through weather.get_forecasts;
    any other entity (a combined forecast's data sensor) carries them as the attributes `daily` and `current`."""
    attrs = _ha_get(base, token, f"/api/states/{entity}")["attributes"]
    if entity.startswith("weather."):
        resp = _ha_get(base, token, "/api/services/weather/get_forecasts?return_response",
                       {"entity_id": entity, "type": "daily"})
        daily = (resp.get("service_response") or {}).get(entity, {}).get("forecast") or []
        return daily, {"temperature": attrs.get("temperature")}
    return attrs.get("daily") or [], attrs.get("current") or {}


def fetch_ha_forecast(base: str, token: str, entity: str) -> dict:
    """The day's high (temperature) and the night's low (templow) for each day, with the condition. Returns the
    header's values and `days`: {date: (text, max, min)}."""
    daily, cur = _ha_daily(base, token, entity)
    days = {}
    for d in daily:
        try:
            date = dt.datetime.fromisoformat(d["datetime"]).date().isoformat()
            days[date] = (HA_COND.get(d.get("condition"), ""), _r(d["temperature"]), _r(d["templow"]))
        except (KeyError, TypeError, ValueError):
            continue
    today = days.get(dt.date.today().isoformat())
    if not today:
        raise ValueError(f"{entity}: no forecast for today")
    return {
        "temp_out": _r(cur["temperature"]) if cur.get("temperature") is not None else today[1],
        "condition": today[0],
        "t_min": today[2],
        "t_max": today[1],
        "days": days,
    }


def fetch_forecast_safe(base: str, token: str, entity: str, lat: float, lon: float) -> dict:
    """Never raise: the home's forecast, else Open-Meteo for today only, else blanks."""
    if entity and token:
        try:
            return fetch_ha_forecast(base, token, entity)
        except Exception as exc:  # noqa: BLE001
            print(f"HA forecast {entity} failed, using Open-Meteo:", exc)
    w = fetch_weather_safe(lat, lon)
    w["days"] = {}
    return w
