"""Render a documentation screenshot with fictional data (no HA / network)."""
import datetime as dt
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "addon" / "epaper-render" / "app"
sys.path.insert(0, str(APP))
from render import Event, Panel, render_dashboard, quantize_8g, save_png  # noqa: E402
from namedays import nameday  # noqa: E402


def ev(person, iso, title):
    return Event(person=person, start=dt.datetime.fromisoformat(iso), title=title)


now = dt.datetime(2026, 12, 1, 9, 12)
EVENTS = [
    ev("ema", "2026-12-01T14:00", "Gymnastika"),
    ev("ema", "2026-12-02T14:00", "Angličtina"),
    ev("ema", "2026-12-04T15:00", "Atletika"),
    ev("tobias", "2026-12-02T13:45", "Kytara"),
    ev("tobias", "2026-12-02T15:00", "Pingpong"),
    ev("tobias", "2026-12-02T17:00", "Florbal"),
    ev("klara", "2026-12-04T09:00", "Volno"),
    ev("me", "2026-12-01T09:00", "Porada"),
    ev("me", "2026-12-01T12:00", "Oběd s klientem"),
    ev("me", "2026-12-02T10:00", "Standup"),
    ev("me", "2026-12-03T18:00", "Schůzka"),
]
panel = Panel(
    condition="Sněhové krupky", temp_out="-1°", t_min="-4°", t_max="0°",
    nameday=nameday(dt.date(2026, 12, 1)),
    nameday_tomorrow=nameday(dt.date(2026, 12, 2)),
    venku_now="-1°", floor="2°",
)
img = quantize_8g(render_dashboard(EVENTS, panel, now, days=4))
out = Path(__file__).resolve().parent / "screenshot.png"
save_png(img, out)
print("saved:", out, img.size)
