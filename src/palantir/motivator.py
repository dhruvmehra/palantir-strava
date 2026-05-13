"""Personal motivator slide deck — bold, editorial, coach-card aesthetic.

Hand-written content based on Dhruv's data analysis. Renders 10 PNG slides
at 1080x1920 (Instagram Story) plus one stacked PNG.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .wrap_image import _font, _fit_font, _text_size, FONT_CANDIDATES

SLIDE_W, SLIDE_H = 1080, 1920
EMOJI_FONT_PATH = "/System/Library/Fonts/Apple Color Emoji.ttc"
EMOJI_NATIVE = 160  # only working size in Pillow


# ---- emoji ----------------------------------------------------------------

def render_emoji(glyph: str, size: int) -> Image.Image | None:
    """Render a single emoji to an RGBA Image at target pixel size."""
    if not Path(EMOJI_FONT_PATH).exists():
        return None
    try:
        f = ImageFont.truetype(EMOJI_FONT_PATH, EMOJI_NATIVE)
    except OSError:
        return None
    canvas = Image.new("RGBA", (EMOJI_NATIVE * 2, EMOJI_NATIVE * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)
    d.text((20, 20), glyph, font=f, embedded_color=True)
    bbox = canvas.getbbox()
    if not bbox:
        return None
    cropped = canvas.crop(bbox)
    # preserve aspect on resize
    w, h = cropped.size
    scale = size / max(w, h)
    new = cropped.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
    return new


def paste_emoji(img: Image.Image, glyph: str, x: int, y: int, size: int,
                anchor: str = "mm") -> None:
    """Paste an emoji onto img. anchor: 'mm' (mid-mid), 'lt' (top-left), 'mt' (mid-top)."""
    e = render_emoji(glyph, size)
    if e is None:
        return
    ew, eh = e.size
    if anchor == "mm":
        x -= ew // 2; y -= eh // 2
    elif anchor == "mt":
        x -= ew // 2
    img.paste(e, (x, y), e)


# ---- text helpers ---------------------------------------------------------

def draw_center(draw, y, text, font, fill):
    w, h = _text_size(draw, text, font)
    draw.text(((SLIDE_W - w) / 2, y), text, font=font, fill=fill)
    return y + h


def draw_center_fit(draw, y, text, target_size, fill, pad=80):
    f = _fit_font(text, target_size, SLIDE_W - 2 * pad, min_size=40)
    return draw_center(draw, y, text, f, fill)


def draw_left(draw, x, y, text, font, fill):
    draw.text((x, y), text, font=font, fill=fill)
    _, h = _text_size(draw, text, font)
    return y + h


# ---- slide chrome ---------------------------------------------------------

def progress_dots(draw, idx, total, color, y=70):
    gap = 26
    r = 5
    row_w = (total - 1) * gap
    x0 = (SLIDE_W - row_w) / 2
    for i in range(total):
        cx = x0 + i * gap
        if i < idx:
            draw.ellipse((cx - r, y - r, cx + r, y + r), fill=color)
        else:
            draw.ellipse((cx - r, y - r, cx + r, y + r), outline=color, width=2)


def slide_footer(draw, idx, total, color):
    f = _font(26)
    s = f"{idx:02d} / {total:02d}"
    draw.text((SLIDE_W - 120, SLIDE_H - 70), s, font=f, fill=color)
    draw.text((70, SLIDE_H - 70), "COACH'S CARD", font=f, fill=color)


def chip(draw, y, text, fill):
    f = _font(26)
    w, _ = _text_size(draw, text, f)
    draw.text(((SLIDE_W - w) / 2, y), text, font=f, fill=fill)


# ---- slide content --------------------------------------------------------

TOTAL = 10


def s1_silence():
    bg, fg, dim = "#0A0A0A", "#FFFFFF", "#7A7A7A"
    img = Image.new("RGB", (SLIDE_W, SLIDE_H), bg)
    d = ImageDraw.Draw(img)
    progress_dots(d, 1, TOTAL, dim)
    chip(d, 110, "THE COMEBACK · 01", dim)

    paste_emoji(img, "🌑", SLIDE_W // 2, 360, 200, anchor="mm")
    draw_center_fit(d, 520, "1,198", 480, fg)
    draw_center(d, 1010, "DAYS", _font(120), fg)
    draw_center(d, 1180, "you went silent", _font(56), "#AAAAAA")
    draw_center(d, 1320, "OCT 3, 2022   ›   JAN 13, 2026", _font(36), dim)
    draw_center(d, 1500, "the longest gap in your record.", _font(40), "#FFD24A")
    slide_footer(d, 1, TOTAL, dim)
    return img


def s2_thirtytwo():
    bg, fg, accent = "#0F1A14", "#FFFFFF", "#00FF88"
    img = Image.new("RGB", (SLIDE_W, SLIDE_H), bg)
    d = ImageDraw.Draw(img)
    progress_dots(d, 2, TOTAL, "#444")
    chip(d, 110, "THE TRAJECTORY · 02", "#7A7A7A")

    paste_emoji(img, "📉", SLIDE_W // 2, 290, 140, anchor="mm")
    draw_center(d, 410, "your 5 km", _font(56), "#AAAAAA")
    draw_center_fit(d, 480, "−32%", 440, accent)
    draw_center(d, 960, "in 84 days", _font(56), fg)

    # comparison rows
    box_y = 1140
    box_w = 880; box_x = (SLIDE_W - box_w) / 2
    d.rectangle((box_x, box_y, box_x + box_w, box_y + 320), outline="#333", width=2)
    d.line((box_x, box_y + 160, box_x + box_w, box_y + 160), fill="#333", width=2)

    big = _font(80); lbl = _font(38)
    d.text((box_x + 40, box_y + 30), "JAN 14", font=lbl, fill="#888")
    d.text((box_x + 40, box_y + 70), "7:43 / km", font=big, fill=fg)
    d.text((box_x + box_w - 200, box_y + 70), "38:00", font=big, fill="#888")

    d.text((box_x + 40, box_y + 190), "APR 7", font=lbl, fill=accent)
    d.text((box_x + 40, box_y + 230), "5:15 / km", font=big, fill=accent)
    d.text((box_x + box_w - 200, box_y + 230), "26:15", font=big, fill=accent)

    slide_footer(d, 2, TOTAL, "#666")
    return img


def s3_named():
    bg, fg, accent = "#F4ECDC", "#0A0A0A", "#C2410C"
    img = Image.new("RGB", (SLIDE_W, SLIDE_H), bg)
    d = ImageDraw.Draw(img)
    progress_dots(d, 3, TOTAL, "#444")
    chip(d, 110, "THE GRIT · 03", "#666")

    paste_emoji(img, "🎯", SLIDE_W // 2, 290, 130, anchor="mm")
    draw_center(d, 420, "you named the attempt:", _font(44), "#666")

    quote = _font(60)
    draw_center_fit(d, 520, "“Sub 30 5k", 80, fg)
    draw_center_fit(d, 620, "strategy gone wrong”", 80, fg)
    draw_center(d, 760, "FEB 18 — 31:20", _font(40), "#666")

    # arrow
    draw_center(d, 900, "4 DAYS LATER", _font(56), accent)
    draw_center_fit(d, 1000, "you held sub-30", 100, fg)
    draw_center_fit(d, 1110, "for 10 km.", 100, fg)
    draw_center(d, 1260, "HERITAGE RUN 10K  ·  FEB 22  ·  6:11/km", _font(34), "#666")
    draw_center(d, 1450, "you crushed it past the original goal.", _font(36), accent)
    slide_footer(d, 3, TOTAL, "#666")
    return img


def s4_seven_years():
    bg, fg, accent = "#0A1430", "#FFFFFF", "#FFD24A"
    img = Image.new("RGB", (SLIDE_W, SLIDE_H), bg)
    d = ImageDraw.Draw(img)
    progress_dots(d, 4, TOTAL, "#666")
    chip(d, 110, "THE ENGINE · 04", "#888")

    draw_center(d, 280, "10 K · seven years apart", _font(50), "#AAAAAA")
    paste_emoji(img, "❤️", SLIDE_W // 2, 460, 160, anchor="mm")

    # two columns
    col_y = 660
    big = _font(74); lbl = _font(34); val = _font(58)
    # 2019
    d.text((140, col_y), "2019", font=big, fill="#888")
    d.text((140, col_y + 110), "AHM 10K", font=lbl, fill="#AAA")
    d.text((140, col_y + 170), "7:13 / km", font=val, fill=fg)
    d.text((140, col_y + 250), "HR 176", font=val, fill=fg)
    # 2026
    d.text((600, col_y), "2026", font=big, fill=accent)
    d.text((600, col_y + 110), "TCS JAIPUR 10K", font=lbl, fill="#AAA")
    d.text((600, col_y + 170), "5:49 / km", font=val, fill=accent)
    d.text((600, col_y + 250), "HR 175", font=val, fill=accent)

    draw_center(d, 1180, "same heart.", _font(70), fg)
    draw_center(d, 1280, "84 sec/km faster.", _font(70), accent)
    draw_center(d, 1450, "your engine never left.", _font(42), "#AAAAAA")
    slide_footer(d, 4, TOTAL, "#666")
    return img


def s5_cyclist():
    bg, fg = "#FF5722", "#0A0A0A"
    img = Image.new("RGB", (SLIDE_W, SLIDE_H), bg)
    d = ImageDraw.Draw(img)
    progress_dots(d, 5, TOTAL, fg)
    chip(d, 110, "THE BACKSTORY · 05", "#3A0E03")

    paste_emoji(img, "🚴", SLIDE_W // 2, 350, 220, anchor="mm")
    draw_center(d, 580, "in 2018 you rode", _font(56), fg)
    draw_center_fit(d, 680, "1,706 km", 320, fg)
    draw_center(d, 1080, "on a bike. in one year.", _font(56), fg)
    draw_center(d, 1280, "31 rides. 85 hours.", _font(40), "#3A0E03")
    draw_center(d, 1340, "First Ride with freeWheelers — 54.81 km.", _font(34), "#3A0E03")
    draw_center(d, 1500, "that aerobic base is why", _font(46), fg)
    draw_center(d, 1565, "you're flying now.", _font(46), fg)
    slide_footer(d, 5, TOTAL, "#3A0E03")
    return img


def s6_peak():
    bg, fg, accent = "#0A0A0A", "#FFFFFF", "#00FF88"
    img = Image.new("RGB", (SLIDE_W, SLIDE_H), bg)
    d = ImageDraw.Draw(img)
    progress_dots(d, 6, TOTAL, "#444")
    chip(d, 110, "THE PEAK · 06", "#7A7A7A")

    paste_emoji(img, "⚡", SLIDE_W // 2, 290, 140, anchor="mm")
    draw_center(d, 410, "APRIL 7, 2026", _font(50), "#AAAAAA")
    draw_center(d, 490, "tempo run — 5 km", _font(40), "#7A7A7A")

    draw_center_fit(d, 620, "1.085", 460, accent)
    draw_center(d, 1080, "METERS PER HEARTBEAT", _font(48), fg)

    draw_center(d, 1280, "your most efficient run.", _font(46), fg)
    draw_center(d, 1340, "across 8 years and two sports.", _font(38), "#AAAAAA")
    draw_center(d, 1500, "remember the feeling.", _font(46), accent)
    slide_footer(d, 6, TOTAL, "#666")
    return img


def s7_cities():
    bg, fg = "#F4ECDC", "#0A0A0A"
    img = Image.new("RGB", (SLIDE_W, SLIDE_H), bg)
    d = ImageDraw.Draw(img)
    progress_dots(d, 7, TOTAL, "#666")
    chip(d, 110, "THE MAP · 07", "#666")

    paste_emoji(img, "🌍", SLIDE_W // 2, 270, 140, anchor="mm")
    draw_center(d, 400, "YOU RUN CITIES", _font(74), fg)

    rows = [
        ("Chandigarh", "Sukhna Lake · Rose Garden"),
        ("Hyderabad", "KBR Park · Necklace Road"),
        ("Jaipur", "TCS 10K"),
        ("Ahmedabad", "Sabarmati Riverfront · Ashram › Nammo"),
        ("Gurgaon", "Manger · freeWheelers (2018)"),
    ]
    y = 620
    for city, places in rows:
        paste_emoji(img, "📍", 130, y + 30, 70, anchor="mm")
        d.text((200, y), city, font=_font(60), fill=fg)
        d.text((200, y + 78), places, font=_font(32), fill="#666")
        y += 160

    slide_footer(d, 7, TOTAL, "#666")
    return img


def s8_rhythm():
    bg, fg, accent = "#FFD24A", "#0A0A0A", "#C2410C"
    img = Image.new("RGB", (SLIDE_W, SLIDE_H), bg)
    d = ImageDraw.Draw(img)
    progress_dots(d, 8, TOTAL, fg)
    chip(d, 110, "THE RHYTHM · 08", "#4A3500")

    paste_emoji(img, "🔄", SLIDE_W // 2, 300, 130, anchor="mm")
    draw_center(d, 440, "your pattern in 2026:", _font(48), "#4A3500")

    # two stat blocks side by side
    box_w = 420; gap = 60
    total_w = box_w * 2 + gap
    x0 = (SLIDE_W - total_w) / 2
    box_y = 600

    def block(x, label, num, sub, color):
        d.rectangle((x, box_y, x + box_w, box_y + 460), outline=color, width=4)
        d.text((x + 30, box_y + 30), label, font=_font(34), fill="#4A3500")
        nf = _fit_font(num, 200, box_w - 60, min_size=80)
        nw, _ = _text_size(d, num, nf)
        d.text((x + (box_w - nw) / 2, box_y + 150), num, font=nf, fill=color)
        d.text((x + 30, box_y + 380), sub, font=_font(28), fill="#4A3500")

    block(x0, "LONGEST STREAK", "3", "days", fg)
    block(x0 + box_w + gap, "LONGEST GAP", "6", "days", accent)

    draw_center(d, 1180, "you don't grind yourself down.", _font(44), fg)
    draw_center(d, 1250, "you don't disappear.", _font(44), fg)
    draw_center(d, 1370, "after 3 years off — that's discipline rebuilt.", _font(34), "#4A3500")
    slide_footer(d, 8, TOTAL, "#4A3500")
    return img


def s9_easy():
    bg, fg, accent = "#0F2D1F", "#FFFFFF", "#00FF88"
    img = Image.new("RGB", (SLIDE_W, SLIDE_H), bg)
    d = ImageDraw.Draw(img)
    progress_dots(d, 9, TOTAL, "#555")
    chip(d, 110, "THE NEW NORMAL · 09", "#888")

    paste_emoji(img, "🏃", SLIDE_W // 2, 300, 140, anchor="mm")
    draw_center(d, 440, "MAY 8 · SUKHNA › ROSE GARDEN", _font(36), "#AAAAAA")

    draw_center_fit(d, 540, "16 km", 320, accent)
    draw_center(d, 900, "@ HR 151", _font(70), fg)

    draw_center(d, 1080, "you called this easy.", _font(60), fg)

    # contrast block
    d.line((140, 1240, SLIDE_W - 140, 1240), fill="#444", width=2)
    draw_center(d, 1280, "JAN 14", _font(36), "#888")
    draw_center(d, 1330, "5 km · HR 148 · the day you came back", _font(34), "#AAAAAA")

    draw_center(d, 1480, "same heart. tripled the territory.", _font(40), accent)
    slide_footer(d, 9, TOTAL, "#666")
    return img


def s10_next():
    bg, fg, dim = "#FF5722", "#0A0A0A", "#3A0E03"
    img = Image.new("RGB", (SLIDE_W, SLIDE_H), bg)
    d = ImageDraw.Draw(img)
    progress_dots(d, 10, TOTAL, fg)
    chip(d, 110, "WHAT'S NEXT · 10", dim)

    paste_emoji(img, "🔥", SLIDE_W // 2, 280, 150, anchor="mm")
    draw_center(d, 430, "the next 12 weeks", _font(52), fg)

    draw_center_fit(d, 620, "SUB-50", 220, fg)
    draw_center(d, 850, "10K", _font(120), fg)

    draw_center(d, 1060, "FIRST HALF", _font(80), fg)
    draw_center(d, 1160, "UNDER 2:00", _font(110), fg)

    draw_center(d, 1380, "the engine is ready.", _font(52), dim)
    draw_center(d, 1450, "the body is asking.", _font(52), dim)
    draw_center_fit(d, 1580, "LET'S GO.", 130, fg)
    slide_footer(d, 10, TOTAL, dim)
    return img


# ---- entry ----------------------------------------------------------------

BUILDERS = [s1_silence, s2_thirtytwo, s3_named, s4_seven_years, s5_cyclist,
            s6_peak, s7_cities, s8_rhythm, s9_easy, s10_next]


def render(out_dir: Path, stacked_path: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    slides: list[Image.Image] = []
    for i, b in enumerate(BUILDERS, start=1):
        im = b()
        p = out_dir / f"slide-{i:02d}.png"
        im.save(p, optimize=True)
        paths.append(p)
        slides.append(im)
    # stacked
    total_h = SLIDE_H * len(slides)
    stacked = Image.new("RGB", (SLIDE_W, total_h), "#000000")
    for i, im in enumerate(slides):
        stacked.paste(im, (0, i * SLIDE_H))
    stacked.save(stacked_path, optimize=True)
    paths.append(stacked_path)
    return paths


if __name__ == "__main__":
    base = Path("/Users/dhruvmehra/Desktop/proj/strava")
    paths = render(base / "motivator", base / "motivator.png")
    for p in paths:
        print(p)
