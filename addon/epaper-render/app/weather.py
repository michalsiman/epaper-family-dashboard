"""Weather for the panel, from Open-Meteo (free, no API key)."""
from __future__ import annotations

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
