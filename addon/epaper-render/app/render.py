"""
Modern full-bleed grayscale dashboard for a 9.7" e-paper (SVERIO PaperBoard,
ED097TC2, 1200x825, 8 gray levels). Family calendar (4 days x 4 people) +
weather + current temps + name-day. Pillow + bundled Open Sans + Noto Emoji.
"""
from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1200, 825
PADX = 28
DAYS = 4
RAIL = 170
HEADER_H = 140
DAYHDR_H = 58

INK = 20
SOFT = 95
FAINT = 150
HAIR = 222
RAIL_BG = 247
TODAY_BG = 242
AV_BG = 40
WHITE = 255

_FD = Path(__file__).resolve().parent / "fonts"


def _f(weight: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(_FD / f"OpenSans-{weight}.ttf"), size)


F_DAYNUM = _f("Bold", 56)
F_MONTH = _f("Light", 56)
F_EYEBROW = _f("Semibold", 16)
F_SUB = _f("Regular", 21)
F_TEMP = _f("Bold", 38)
F_WX = _f("Regular", 19)
F_NDLBL = _f("Semibold", 14)
F_ND = _f("Bold", 32)
F_DAY = _f("Bold", 28)
F_DAYSUB = _f("Regular", 18)
F_DAYMAX = _f("Bold", 26)
F_NAME = _f("Semibold", 28)
F_TIME = _f("Semibold", 23)
F_EVT = _f("Regular", 23)
F_FOOT = _f("Regular", 15)
F_EMOJI = ImageFont.truetype(str(_FD / "NotoEmoji.ttf"), 34)

# event density tiers: (line_height, time_font, title_font) from roomy to dense.
# The densest tier that fits all events in a cell is used.
EVT_TIERS = [
    (33, _f("Semibold", 23), _f("Regular", 23)),
    (28, _f("Semibold", 20), _f("Regular", 20)),
    (24, _f("Semibold", 18), _f("Regular", 18)),
    (21, _f("Semibold", 16), _f("Regular", 16)),
    (18, _f("Semibold", 14), _f("Regular", 14)),
    (16, _f("Semibold", 13), _f("Regular", 13)),
]

CZ_DOW = ["Po", "Út", "St", "Čt", "Pá", "So", "Ne"]
CZ_DOW_LONG = ["Pondělí", "Úterý", "Středa", "Čtvrtek", "Pátek", "Sobota", "Neděle"]
CZ_MONTH = ["", "ledna", "února", "března", "dubna", "května", "června",
            "července", "srpna", "září", "října", "listopadu", "prosince"]


@dataclass
class Event:
    person: str
    start: dt.datetime
    title: str
    all_day: bool = False
    end: dt.datetime | None = None


@dataclass
class Panel:
    condition: str = ""
    temp_out: str = ""
    t_min: str = ""
    t_max: str = ""
    nameday: str = ""
    nameday_tomorrow: str = ""
    venku_now: str = ""       # outdoor temperature now (e.g. an average of nearby stations)
    floor: str = ""       # extra temperature sensor (e.g. under the floor)
    day_forecast: dict = field(default_factory=dict)  # date -> (condition text, max "5°", min "2°")


# person: key, display name, emoji
PEOPLE = [
    ("ema", "Ema", "\U0001F431"),       # cat
    ("tobias", "Tobiáš", "\U0001F916"),  # robot
    ("klara", "Klára", "☀"),           # sun
    ("me", "Já", "\U0001F4FB"),     # radio
]


def _trunc(d, text, font, max_w):
    if d.textlength(text, font=font) <= max_w:
        return text
    e = "…"
    while text and d.textlength(text + e, font=font) > max_w:
        text = text[:-1]
    return text + e


def _tracked(d, xy, text, font, fill, track=2.0):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + track
    return x


def _tracked_w(d, text, font, track=2.0):
    return sum(d.textlength(ch, font=font) + track for ch in text) - track


def _rtext(d, right_x, y, text, font, fill):
    d.text((right_x - d.textlength(text, font=font), y), text, font=font, fill=fill)


def _emoji(d, cx, cy, ch, fill):
    bb = d.textbbox((0, 0), ch, font=F_EMOJI)
    ew, eh = bb[2] - bb[0], bb[3] - bb[1]
    d.text((cx - ew / 2 - bb[0], cy - eh / 2 - bb[1]), ch, font=F_EMOJI, fill=fill)


def _wx_kind(cond: str) -> str:
    c = (cond or "").lower()
    if any(k in c for k in ("sníh", "sněž", "sněh", "krup")):
        return "snow"
    if any(k in c for k in ("déšť", "dešt", "přeháň", "mrhol")):
        return "rain"
    if "bouř" in c:
        return "storm"
    if any(k in c for k in ("mlh", "námraz")):
        return "fog"
    if "polojasno" in c or "skoro jasno" in c:
        return "partly"
    if "jasno" in c:
        return "sun"
    return "cloud"


def _cloud(d, x, y, w, fill, outline):
    h = int(w * 0.6)
    r = h // 2
    d.ellipse([x, y + h - 2 * r, x + 2 * r, y + h], fill=fill, outline=outline, width=3)
    d.ellipse([x + w - 2 * r, y + h - 2 * r, x + w, y + h], fill=fill, outline=outline, width=3)
    d.ellipse([x + w * 0.22, y, x + w * 0.22 + h, y + h], fill=fill, outline=outline, width=3)
    d.ellipse([x + w * 0.44, y + h * 0.08, x + w * 0.44 + h, y + h * 0.08 + h],
              fill=fill, outline=outline, width=3)
    d.rectangle([x + r, y + h - r, x + w - r, y + h], fill=fill)
    d.line([(x + r, y + h), (x + w - r, y + h)], fill=outline, width=3)


def draw_weather_icon(d, cx, cy, size, cond):
    kind = _wx_kind(cond)
    s = size
    if kind == "sun":
        r = s * 0.28
        for a in range(0, 360, 45):
            dx, dy = math.cos(math.radians(a)), math.sin(math.radians(a))
            d.line([(cx + dx * r * 1.45, cy + dy * r * 1.45),
                    (cx + dx * r * 1.95, cy + dy * r * 1.95)], fill=INK, width=3)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=INK, width=4)
        return
    cw = s * 0.92
    cx0 = cx - cw / 2
    cy0 = cy - s * 0.36
    if kind == "partly":
        r = s * 0.2
        d.ellipse([cx0 + cw * 0.5, cy0 - r, cx0 + cw * 0.5 + 2 * r, cy0 + r],
                  outline=INK, width=3)
    _cloud(d, cx0, cy0, cw, WHITE, INK)
    by = cy0 + s * 0.6
    if kind == "rain":
        for i in range(3):
            lx = cx0 + cw * (0.28 + 0.22 * i)
            d.line([(lx, by), (lx - s * 0.08, by + s * 0.2)], fill=INK, width=3)
    elif kind == "snow":
        for i in range(3):
            lx = cx0 + cw * (0.3 + 0.22 * i)
            d.ellipse([lx - 3, by + 4, lx + 3, by + 10], fill=INK)
    elif kind == "storm":
        d.polygon([(cx, by - 2), (cx - s * 0.12, by + s * 0.16),
                   (cx, by + s * 0.12), (cx - s * 0.06, by + s * 0.3),
                   (cx + s * 0.14, by + s * 0.05), (cx + s * 0.02, by + s * 0.05)], fill=INK)
    elif kind == "fog":
        for i in range(3):
            d.line([(cx0 + cw * 0.1, by + i * 8), (cx0 + cw * 0.9, by + i * 8)],
                   fill=FAINT, width=3)


def render_dashboard(events: list[Event], panel: Panel, now: dt.datetime,
                     days: int = DAYS) -> Image.Image:
    img = Image.new("L", (W, H), WHITE)
    d = ImageDraw.Draw(img)
    today = now.date()
    day_dates = [today + dt.timedelta(days=i) for i in range(days)]

    gx0 = RAIL
    col_w = (W - gx0) / days
    body_top = HEADER_H + DAYHDR_H
    row_h = (H - body_top) / len(PEOPLE)

    # ===== washes =====
    d.rectangle([0, HEADER_H, gx0, H], fill=RAIL_BG)
    for i, dd in enumerate(day_dates):
        if dd == today:
            d.rectangle([gx0 + i * col_w, HEADER_H, gx0 + (i + 1) * col_w, H], fill=TODAY_BG)

    # ===== header: date (left) =====
    _tracked(d, (PADX, 16), CZ_DOW_LONG[now.weekday()].upper(), F_EYEBROW, SOFT, 3)
    dn = f"{now.day}."
    d.text((PADX - 2, 32), dn, font=F_DAYNUM, fill=INK)
    d.text((PADX - 2 + d.textlength(dn, font=F_DAYNUM) + 14, 32),
           CZ_MONTH[now.month], font=F_MONTH, fill=INK)
    d.text((PADX, 97), f"{now.isocalendar().week}. týden · {now.year}", font=F_SUB, fill=SOFT)

    # ===== header: right zones (right-aligned, divided) =====
    ey, big_y, sm_y = 24, 44, 90

    def divider(x):
        d.line([(x, 26), (x, HEADER_H - 26)], fill=HAIR, width=2)

    rx = W - PADX
    # svátek
    nd = panel.nameday or ""
    if nd:
        _tracked(d, (rx - _tracked_w(d, "SVÁTEK MÁ", F_NDLBL, 3), ey), "SVÁTEK MÁ",
                 F_NDLBL, SOFT, 3)
        _rtext(d, rx, big_y, nd, F_ND, INK)
        if panel.nameday_tomorrow:
            _rtext(d, rx, sm_y, f"zítra {panel.nameday_tomorrow}", F_WX, SOFT)
        zw = max(_tracked_w(d, "SVÁTEK MÁ", F_NDLBL, 3), d.textlength(nd, font=F_ND),
                 d.textlength(f"zítra {panel.nameday_tomorrow}", font=F_WX))
        rx = rx - zw - 26
        divider(rx)
        rx -= 24

    # weather forecast
    temp = panel.temp_out or ""
    sub = panel.condition or ""
    if panel.t_min and panel.t_max:
        sub = (sub + "  ·  " if sub else "") + f"{panel.t_min} / {panel.t_max}"
    _tracked(d, (rx - _tracked_w(d, "PŘEDPOVĚĎ", F_NDLBL, 3), ey), "PŘEDPOVĚĎ",
             F_NDLBL, SOFT, 3)
    if temp:
        _rtext(d, rx, big_y, temp, F_TEMP, INK)
        draw_weather_icon(d, rx - d.textlength(temp, font=F_TEMP) - 40, big_y + 20, 52,
                          panel.condition)
    if sub:
        _rtext(d, rx, sm_y, sub, F_WX, SOFT)
    zw = max(d.textlength(sub, font=F_WX), 150)
    rx = rx - zw - 26
    divider(rx)
    rx -= 24

    # current temps (Venku nyní)
    if panel.venku_now or panel.floor:
        _tracked(d, (rx - _tracked_w(d, "VENKU NYNÍ", F_NDLBL, 3), ey), "VENKU NYNÍ",
                 F_NDLBL, SOFT, 3)
        if panel.venku_now:
            _rtext(d, rx, big_y, panel.venku_now, F_TEMP, INK)
        if panel.floor:
            _rtext(d, rx, sm_y, f"pod podlahou {panel.floor}", F_WX, SOFT)

    d.line([(0, HEADER_H), (W, HEADER_H)], fill=INK, width=3)

    # ===== day headers =====
    special = {0: "Dnes", 1: "Zítra", 2: "Pozítří"}
    for i, dd in enumerate(day_dates):
        cx = gx0 + i * col_w
        is_today = dd == today
        sp = special.get(i)
        if sp:
            label = sp
            sub = f"{CZ_DOW_LONG[dd.weekday()]} {dd.day}. {dd.month}."
        else:
            label = CZ_DOW_LONG[dd.weekday()]
            sub = f"{dd.day}. {dd.month}."
        d.text((cx + 20, HEADER_H + 7), label, font=F_DAY, fill=INK if is_today else SOFT)
        d.text((cx + 20, HEADER_H + 34), sub, font=F_DAYSUB, fill=FAINT)
        fc = panel.day_forecast.get(dd)
        if fc:  # the day's forecast at the right: an icon, the day's high over the night's low
            cond, t_max, t_min = fc
            rx_ = cx + col_w - 16
            _rtext(d, rx_, HEADER_H + 5, t_max, F_DAYMAX, INK if is_today else SOFT)
            _rtext(d, rx_, HEADER_H + 34, t_min, F_DAYSUB, FAINT)
            tw = max(d.textlength(t_max, font=F_DAYMAX), d.textlength(t_min, font=F_DAYSUB))
            draw_weather_icon(d, rx_ - tw - 26, HEADER_H + 31, 34, cond)
        if is_today:
            d.rectangle([cx, HEADER_H + 1, cx + col_w, HEADER_H + 5], fill=INK)

    # ===== separators =====
    d.line([(0, body_top), (W, body_top)], fill=HAIR, width=1)
    for i in range(days + 1):
        x = gx0 + i * col_w
        d.line([(x, HEADER_H), (x, H)], fill=HAIR, width=1)
    for r in range(1, len(PEOPLE)):
        y = body_top + r * row_h
        d.line([(0, y), (W, y)], fill=HAIR, width=1)

    # ===== rows =====
    by_cell: dict[tuple[str, dt.date], list[Event]] = {}
    for e in events:
        by_cell.setdefault((e.person, e.start.date()), []).append(e)

    for r, (key, name, emoji) in enumerate(PEOPLE):
        ry = body_top + r * row_h
        mid = RAIL / 2
        av = 56
        ay = ry + row_h / 2 - 20
        d.ellipse([mid - av / 2, ay - av / 2, mid + av / 2, ay + av / 2],
                  fill=WHITE, outline=INK, width=3)
        _emoji(d, mid, ay, emoji, INK)
        nw = d.textlength(name, font=F_NAME)
        d.text((mid - nw / 2, ay + av / 2 + 6), name, font=F_NAME, fill=INK)

        for i, dd in enumerate(day_dates):
            cell = sorted(by_cell.get((key, dd), []), key=lambda e: e.start)
            cx = gx0 + i * col_w
            if not cell:
                continue
            # pick the densest tier that fits all events in the cell
            avail = row_h - 24
            lh, ftime, fevt = EVT_TIERS[-1]
            for tlh, tft, tfe in EVT_TIERS:
                if len(cell) * tlh <= avail:
                    lh, ftime, fevt = tlh, tft, tfe
                    break
            ty = ry + 14
            bottom = ry + row_h - 6
            for idx, e in enumerate(cell):
                if ty + lh > bottom:
                    d.text((cx + 20, ty), f"+{len(cell) - idx} dalších",
                           font=fevt, fill=FAINT)
                    break
                if e.all_day:
                    d.rounded_rectangle([cx + 18, ty, cx + col_w - 18, ty + lh - 5],
                                        radius=6, fill=WHITE, outline=INK, width=1)
                    d.text((cx + 24, ty + 1), _trunc(d, e.title, ftime, col_w - 50),
                           font=ftime, fill=INK)
                    ty += lh
                else:
                    tstr = e.start.strftime("%-H:%M")
                    d.text((cx + 20, ty), tstr, font=ftime, fill=INK)
                    tx = cx + 20 + d.textlength(tstr + " ", font=ftime)
                    d.text((tx, ty), _trunc(d, e.title, fevt, cx + col_w - 18 - tx),
                           font=fevt, fill=SOFT)
                    ty += lh

    # ===== footer =====
    stamp = "aktualizováno " + now.strftime("%-d. %-m. %-H:%M")
    _rtext(d, W - PADX, H - 26, stamp, F_FOOT, FAINT)
    return img


def quantize_8g(img: Image.Image) -> Image.Image:
    levels = [0, 36, 73, 109, 146, 182, 219, 255]
    lut = [min(levels, key=lambda L: abs(L - v)) for v in range(256)]
    return img.point(lut)


def save_png(img: Image.Image, path) -> None:
    img.save(path, "PNG")
