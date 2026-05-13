"""Render the Wrap as a tall PNG card — Instagram-story aspect, 10 slides stacked."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont

from .wrap import (
    Wrap, _fmt_pace, _fmt_int, _fmt_km, _fmt_hours,
)

# Each slide is 1080x1920 (Instagram story). 10 slides stacked → 1080x19200.
SLIDE_W, SLIDE_H = 1080, 1920

# Spotify-Wrapped-ish palette. (bg, fg)
PALETTE = [
    ("#1ED760", "#0E1F0E"),  # green / dark
    ("#FF2A68", "#FFFFFF"),  # hot pink / white
    ("#FFD500", "#101010"),  # yellow / black
    ("#2D46B9", "#FFFFFF"),  # electric blue / white
    ("#FF6F3C", "#1A1108"),  # orange / dark
    ("#C724B1", "#FFFFFF"),  # magenta / white
    ("#00C896", "#02261C"),  # mint / dark
    ("#8E44AD", "#FFFFFF"),  # purple / white
    ("#0A0A0A", "#FFD500"),  # black / yellow
    ("#FF4757", "#FFFFFF"),  # red / white
]

FONT_CANDIDATES = [
    "/System/Library/Fonts/HelveticaNeue.ttc",
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/Supplemental/Futura.ttc",
    "/System/Library/Fonts/Supplemental/Avenir Next.ttc",
    "/Library/Fonts/Arial.ttf",
]


def _font(size: int) -> ImageFont.FreeTypeFont:
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    return ImageFont.load_default()


_DUMMY_IMG = Image.new("RGB", (1, 1))
_DUMMY_DRAW = ImageDraw.Draw(_DUMMY_IMG)


def _text_size(draw, text: str, font) -> tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def _fit_font(text: str, target_size: int, max_width: int, min_size: int = 36):
    """Pick the largest font ≤ target_size that fits `text` in `max_width`."""
    size = target_size
    while size > min_size:
        f = _font(size)
        w, _ = _text_size(_DUMMY_DRAW, text, f)
        if w <= max_width:
            return f
        size = max(min_size, int(size * 0.92))
    return _font(min_size)


def _draw_centered(draw, y: int, text: str, font, fill: str) -> int:
    w, h = _text_size(draw, text, font)
    draw.text(((SLIDE_W - w) / 2, y), text, font=font, fill=fill)
    return y + h


def _draw_big_fit(draw, y: int, text: str, target_size: int, fill: str,
                  pad: int = 80) -> int:
    """Centered, auto-shrunk to fit canvas width."""
    f = _fit_font(text, target_size, SLIDE_W - 2 * pad)
    return _draw_centered(draw, y, text, f, fill)


def _draw_multiline_centered(draw, y: int, lines: list[str], font, fill: str, leading: int = 14) -> int:
    for ln in lines:
        y = _draw_centered(draw, y, ln, font, fill) + leading
    return y


def _slide(idx: int, bg: str, fg: str, build) -> Image.Image:
    img = Image.new("RGB", (SLIDE_W, SLIDE_H), bg)
    draw = ImageDraw.Draw(img)

    # progress dots at top
    dot_y = 60
    dot_r = 6
    gap = 24
    total = 10
    row_w = total * (dot_r * 2) + (total - 1) * (gap - dot_r * 2)
    x0 = (SLIDE_W - row_w) / 2
    for i in range(total):
        cx = x0 + i * gap
        if i < idx:
            draw.ellipse((cx - dot_r, dot_y - dot_r, cx + dot_r, dot_y + dot_r),
                         fill=fg)
        else:
            draw.ellipse((cx - dot_r, dot_y - dot_r, cx + dot_r, dot_y + dot_r),
                         outline=fg, width=2)

    # brand chip
    chip = _font(28)
    _draw_centered(draw, 110, "STRAVA  ·  WRAPPED", chip, fg)

    build(draw, fg)

    # footer slide number
    foot = _font(28)
    s = f"{idx:02d} / {total:02d}"
    w, _ = _text_size(draw, s, foot)
    draw.text((SLIDE_W - w - 80, SLIDE_H - 80), s, font=foot, fill=fg)

    return img


# ---- slide builders -------------------------------------------------------

def build_slides(w: Wrap) -> list[Image.Image]:
    span = (w.end - w.start).days

    def slide1(draw, fg):
        eyebrow = _font(48)
        title = _font(150)
        sub = _font(40)
        _draw_centered(draw, 360, "your year in motion", eyebrow, fg)
        _draw_big_fit(draw, 460, str(w.total_activities), 420, fg)
        _draw_centered(draw, 900, "activities", title, fg)
        _draw_multiline_centered(draw, 1240, [
            f"{w.start.strftime('%b %d %Y')}  to  {w.end.strftime('%b %d %Y')}",
            f"{w.total_runs} runs  ·  {w.total_walks} walks  ·  {w.total_other} other",
        ], sub, fg, leading=18)

    def slide2(draw, fg):
        eyebrow = _font(48); sub = _font(46)
        _draw_centered(draw, 380, "total distance", eyebrow, fg)
        _draw_big_fit(draw, 540, _fmt_km(w.distance_km), 280, fg)
        marathons = w.distance_km / 42.195
        earth_pct = 100 * w.distance_km / 40075
        everests = w.elev_m / 8848
        _draw_multiline_centered(draw, 1080, [
            f"{marathons:.1f} marathons end-to-end",
            f"{_fmt_int(w.elev_m)} m climbed  =  {everests:.2f}x Everest",
            f"{earth_pct:.3f}% around Earth",
        ], sub, fg, leading=22)

    def slide3(draw, fg):
        eyebrow = _font(48); sub = _font(46)
        _draw_centered(draw, 380, "time in motion", eyebrow, fg)
        _draw_big_fit(draw, 540, _fmt_hours(w.moving_hours), 280, fg)
        active_weeks = max(1, w.days_active / 7)
        per_week = w.moving_hours / max(1, span / 7)
        _draw_multiline_centered(draw, 1080, [
            f"{per_week:.1f} h / week  (avg over 52 weeks)",
            f"{w.moving_hours / 24:.2f} full days in motion",
            f"{w.heartbeats:,} heartbeats",
        ], sub, fg, leading=22)

    def slide4(draw, fg):
        eyebrow = _font(48); sub = _font(46)
        _draw_centered(draw, 380, "frequency", eyebrow, fg)
        _draw_big_fit(draw, 540, f"{w.days_active}", 280, fg)
        _draw_centered(draw, 880, "days active", _font(72), fg)
        _draw_multiline_centered(draw, 1100, [
            f"{100 * w.days_active / max(1, span):.0f}% of all days",
            f"Longest streak  ·  {w.longest_streak} days",
            f"Longest gap   ·  {w.longest_gap_days} days",
        ], sub, fg, leading=22)

    def slide5(draw, fg):
        eyebrow = _font(48); label = _font(54); date = _font(36)
        _draw_centered(draw, 380, "your top runs", eyebrow, fg)
        y = 580
        for lbl, v, d in [
            ("longest run", _fmt_km(w.longest_run_km), str(w.longest_run_date)),
            ("fastest 1 km", _fmt_pace(w.fastest_1km_pace), str(w.fastest_1km_date or "-")),
            ("fastest 5 km", _fmt_pace(w.fastest_5km_pace), str(w.fastest_5km_date or "-")),
        ]:
            _draw_centered(draw, y, lbl.upper(), label, fg); y += 70
            _draw_big_fit(draw, y, v, 120, fg);              y += 140
            _draw_centered(draw, y, d, date, fg);            y += 90

    def slide6(draw, fg):
        eyebrow = _font(48); big = _font(180); sub = _font(46)
        _draw_centered(draw, 380, "time of day", eyebrow, fg)
        label = "MORNING\nPERSON" if w.morning_pct >= w.evening_pct else "EVENING\nRUNNER"
        y = 560
        for ln in label.split("\n"):
            _draw_centered(draw, y, ln, big, fg); y += 200
        _draw_multiline_centered(draw, 1180, [
            f"Morning (4-12)   {w.morning_pct:.1f}%",
            f"Evening (16-22)  {w.evening_pct:.1f}%",
            f"Golden hour      {w.top_hour:02d}:00",
        ], sub, fg, leading=22)

    def slide7(draw, fg):
        eyebrow = _font(48); sub = _font(46)
        _draw_centered(draw, 380, "favorite day", eyebrow, fg)
        _draw_big_fit(draw, 600, w.top_dow.upper(), 220, fg)
        _draw_multiline_centered(draw, 1100, [
            f"Weekend share  ·  {w.weekend_pct:.0f}%",
            "Weekend warrior" if w.weekend_pct >= 40 else "You run weekdays too",
        ], sub, fg, leading=22)

    def slide8(draw, fg):
        eyebrow = _font(48); lbl = _font(60); pct = _font(96)
        _draw_centered(draw, 380, "intensity profile", eyebrow, fg)
        rows = [
            ("EASY  <145 bpm", w.easy_pct),
            ("MOD  145-165",   w.mod_pct),
            ("HARD  >165 bpm", w.hard_pct),
        ]
        y = 560
        bar_w = 880
        for label, p in rows:
            _draw_centered(draw, y, label, lbl, fg); y += 90
            bx = (SLIDE_W - bar_w) / 2
            draw.rectangle((bx, y, bx + bar_w, y + 30), outline=fg, width=3)
            draw.rectangle((bx, y, bx + bar_w * p / 100, y + 30), fill=fg)
            y += 60
            _draw_centered(draw, y, f"{p:.1f}%", pct, fg); y += 170

    def slide9(draw, fg):
        eyebrow = _font(48); sub = _font(50)
        _draw_centered(draw, 360, "your signature run", eyebrow, fg)
        _draw_centered(draw, 500, "the median you", _font(60), fg)
        _draw_big_fit(draw, 700,  _fmt_km(w.signature_distance), 120, fg)
        _draw_big_fit(draw, 860,  _fmt_pace(w.signature_pace), 120, fg)
        _draw_big_fit(draw, 1020, f"{_fmt_int(w.signature_hr)} bpm", 120, fg)
        _draw_multiline_centered(draw, 1240, [
            (w.signature_name or "-")[:42],
            str(w.signature_date or "-"),
        ], sub, fg, leading=22)

    def slide10(draw, fg):
        eyebrow = _font(48); sub = _font(46)
        _draw_centered(draw, 380, "runner personality", eyebrow, fg)
        name = w.personality.upper()
        _draw_big_fit(draw, 700, name, 110, fg)
        # split tagline into 2 lines roughly
        tag = w.personality_tagline
        mid = len(tag) // 2
        split = tag.rfind(" ", 0, mid + 20)
        line1, line2 = (tag[:split], tag[split + 1:]) if split > 0 else (tag, "")
        _draw_multiline_centered(draw, 1100, [line1, line2], sub, fg, leading=22)

    builders = [slide1, slide2, slide3, slide4, slide5,
                slide6, slide7, slide8, slide9, slide10]
    out = []
    for i, build in enumerate(builders, start=1):
        bg, fg = PALETTE[i - 1]
        out.append(_slide(i, bg, fg, build))
    return out


def render_png(w: Wrap, out_path: Path, *, also_separate: bool = True) -> list[Path]:
    """Render one stacked PNG (and individual slides). Returns list of written paths."""
    slides = build_slides(w)
    written: list[Path] = []

    if also_separate:
        out_dir = out_path.with_suffix("")
        out_dir.mkdir(parents=True, exist_ok=True)
        for i, im in enumerate(slides, start=1):
            p = out_dir / f"slide-{i:02d}.png"
            im.save(p, optimize=True)
            written.append(p)

    # stacked
    total_h = SLIDE_H * len(slides)
    stacked = Image.new("RGB", (SLIDE_W, total_h), "#000000")
    for i, im in enumerate(slides):
        stacked.paste(im, (0, i * SLIDE_H))
    stacked.save(out_path, optimize=True)
    written.append(out_path)
    return written
