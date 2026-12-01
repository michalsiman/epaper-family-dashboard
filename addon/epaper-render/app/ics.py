"""Fetch events from a remote iCalendar (.ics) URL and expand recurrences.

Used to add extra calendar sources (e.g. an Outlook/Office365 shared ICS) to a
person's row, alongside their Home Assistant calendar entity.
"""
from __future__ import annotations

import datetime as dt
import urllib.request
from zoneinfo import ZoneInfo

from render import Event

_TZ = ZoneInfo("Europe/Prague")


def _to_local_naive(value):
    """iCal DTSTART/DTEND -> (naive local datetime, is_all_day)."""
    if isinstance(value, dt.datetime):
        if value.tzinfo is not None:
            return value.astimezone(_TZ).replace(tzinfo=None), False
        return value, False
    # a date (no time) -> all-day event
    return dt.datetime.combine(value, dt.time()), True


def fetch_ics_events(url: str, key: str, start: dt.datetime,
                     end: dt.datetime) -> list[Event]:
    try:
        import icalendar
        import recurring_ical_events
        req = urllib.request.Request(url, headers={"User-Agent": "epaper-render/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = resp.read()
        cal = icalendar.Calendar.from_ical(data)
        occurrences = recurring_ical_events.of(cal).between(start, end)
    except Exception as exc:  # noqa: BLE001
        print(f"ICS fetch/parse failed for {key}: {exc}")
        return []

    out: list[Event] = []
    for e in occurrences:
        try:
            start_dt, all_day = _to_local_naive(e.get("DTSTART").dt)
            end_dt = None
            if e.get("DTEND") is not None:
                end_dt, _ = _to_local_naive(e.get("DTEND").dt)
            title = str(e.get("SUMMARY") or "(bez názvu)").strip()
            out.append(Event(person=key, start=start_dt, title=title,
                             all_day=all_day, end=end_dt))
        except Exception:  # noqa: BLE001
            continue
    return out
