"""Read calendar events from Home Assistant's REST API.

In the add-on this talks to http://supervisor/core with the SUPERVISOR_TOKEN;
in dev it talks to the HA URL with a long-lived token. Same REST shape.
"""
from __future__ import annotations

import datetime as dt
import json
import urllib.parse
import urllib.request

from render import Event


def _get(base: str, token: str, path: str):
    req = urllib.request.Request(
        base.rstrip("/") + path,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        return json.load(resp)


def _parse_start(obj: dict) -> tuple[dt.datetime, bool]:
    """HA calendar event start/end is {'dateTime': ...} or {'date': ...}."""
    if "date" in obj:                       # all-day
        return dt.datetime.fromisoformat(obj["date"]), True
    s = obj["dateTime"]
    d = dt.datetime.fromisoformat(s)
    return d.replace(tzinfo=None), False     # drop tz; HA already localized


def fetch_events(base: str, token: str, mapping: list[tuple[str, str | None]],
                 start: dt.datetime, end: dt.datetime) -> list[Event]:
    """mapping: list of (person_key, calendar_entity_id | None)."""
    s = urllib.parse.quote(start.strftime("%Y-%m-%dT%H:%M:%S"))
    e = urllib.parse.quote(end.strftime("%Y-%m-%dT%H:%M:%S"))
    out: list[Event] = []
    for key, entity in mapping:
        if not entity:
            continue
        try:
            data = _get(base, token, f"/api/calendars/{entity}?start={s}&end={e}")
        except Exception as exc:  # noqa: BLE001
            print(f"HA calendar {entity} failed: {exc}")
            continue
        for item in data:
            try:
                start_dt, all_day = _parse_start(item.get("start", {}))
            except Exception:  # noqa: BLE001
                continue
            end_dt = None
            if item.get("end"):
                try:
                    end_dt, _ = _parse_start(item["end"])
                except Exception:  # noqa: BLE001
                    end_dt = None
            out.append(Event(
                person=key,
                start=start_dt,
                title=(item.get("summary") or "(bez názvu)").strip(),
                all_day=all_day,
                end=end_dt,
            ))
    return out


def expand_all_day_spans(events: list[Event], day_dates: list[dt.date]) -> list[Event]:
    """A multi-day all-day event shows on each day it covers (within window)."""
    extra: list[Event] = []
    for e in events:
        if not e.all_day or not e.end:
            continue
        d0 = e.start.date()
        d1 = e.end.date()  # HA all-day end is exclusive
        day = d0 + dt.timedelta(days=1)
        while day < d1:
            if day in day_dates:
                extra.append(Event(person=e.person,
                                   start=dt.datetime.combine(day, dt.time()),
                                   title=e.title, all_day=True))
            day += dt.timedelta(days=1)
    return events + extra


def get_state_value(base: str, token: str, entity_id: str):
    """Return the raw state string of a HA entity, or None."""
    try:
        return _get(base, token, f"/api/states/{entity_id}").get("state")
    except Exception as exc:  # noqa: BLE001
        print(f"HA get_state {entity_id} failed: {exc}")
        return None


def set_state(base: str, token: str, entity_id: str, state,
              attributes: dict | None = None) -> None:
    """Create/update a HA entity state via the REST API (POST /api/states)."""
    data = json.dumps({"state": str(state), "attributes": attributes or {}}).encode()
    req = urllib.request.Request(
        base.rstrip("/") + f"/api/states/{entity_id}",
        data=data, method="POST",
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json"},
    )
    try:
        urllib.request.urlopen(req, timeout=8).read()
    except Exception as exc:  # noqa: BLE001
        print(f"HA set_state {entity_id} failed: {exc}")
