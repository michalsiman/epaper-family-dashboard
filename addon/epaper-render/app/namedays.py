"""Czech name-days (jmeniny) from a baked-in table.

Data: OzzyCzech/namedays-cs (MIT), sourced from Czech Wikipedia.
Keys are "MM-DD"; value is a name or a list of names. Missing dates
(e.g. public holidays like 1.1.) return "".
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

_DATA: dict | None = None


def _load() -> dict:
    global _DATA
    if _DATA is None:
        with open(Path(__file__).with_name("namedays_cz.json"), encoding="utf-8") as f:
            _DATA = json.load(f)
    return _DATA


def nameday(d: dt.date) -> str:
    v = _load().get(f"{d.month:02d}-{d.day:02d}")
    if not v:
        return ""
    if isinstance(v, list):
        return " a ".join(v)
    return v
