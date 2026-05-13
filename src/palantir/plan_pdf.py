"""Render the 4-week half-marathon training plan as a multi-page PDF."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, KeepTogether,
)

# Strava-orange accent. Black on cream-ish white.
ACCENT = colors.HexColor("#FF5722")
INK = colors.HexColor("#0A0A0A")
SOFT = colors.HexColor("#555555")
DIM = colors.HexColor("#888888")
PAPER = colors.HexColor("#FAF7F1")
LINE = colors.HexColor("#DDD8CB")
ZONE_BG = colors.HexColor("#F0EBDE")


def _styles():
    base = getSampleStyleSheet()
    s = {}
    s["h0"] = ParagraphStyle("h0", parent=base["Title"],
                             fontName="Helvetica-Bold", fontSize=42, leading=46,
                             textColor=INK, alignment=TA_LEFT, spaceAfter=4)
    s["h0_sub"] = ParagraphStyle("h0sub", parent=base["Normal"],
                                  fontName="Helvetica", fontSize=14, leading=18,
                                  textColor=SOFT, alignment=TA_LEFT, spaceAfter=12)
    s["h1"] = ParagraphStyle("h1", parent=base["Heading1"],
                             fontName="Helvetica-Bold", fontSize=22, leading=26,
                             textColor=INK, spaceBefore=6, spaceAfter=8)
    s["h2"] = ParagraphStyle("h2", parent=base["Heading2"],
                             fontName="Helvetica-Bold", fontSize=14, leading=18,
                             textColor=ACCENT, spaceBefore=10, spaceAfter=4)
    s["body"] = ParagraphStyle("body", parent=base["BodyText"],
                                fontName="Helvetica", fontSize=10.5, leading=15,
                                textColor=INK, spaceAfter=4)
    s["body_dim"] = ParagraphStyle("bodyd", parent=s["body"], textColor=SOFT)
    s["small"] = ParagraphStyle("small", parent=base["Normal"],
                                fontName="Helvetica", fontSize=9, leading=12,
                                textColor=SOFT)
    s["chip"] = ParagraphStyle("chip", parent=base["Normal"],
                               fontName="Helvetica-Bold", fontSize=9, leading=12,
                               textColor=ACCENT, spaceAfter=4)
    s["lead"] = ParagraphStyle("lead", parent=base["BodyText"],
                               fontName="Helvetica", fontSize=12, leading=18,
                               textColor=INK, spaceAfter=8)
    s["pull"] = ParagraphStyle("pull", parent=base["BodyText"],
                                fontName="Helvetica-Bold", fontSize=14, leading=20,
                                textColor=ACCENT, alignment=TA_LEFT,
                                spaceBefore=8, spaceAfter=8)
    s["centerlg"] = ParagraphStyle("centerlg", parent=base["BodyText"],
                                   fontName="Helvetica-Bold", fontSize=30, leading=36,
                                   textColor=INK, alignment=TA_CENTER, spaceAfter=8)
    return s


def _hr(width):
    t = Table([[""]], colWidths=[width], rowHeights=[0.4])
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.7, LINE)]))
    return t


def _week_table(week_rows):
    """Table for one week of workouts. Rows: [day, workout]."""
    data = [["DAY", "WORKOUT"]] + week_rows
    t = Table(data, colWidths=[35 * mm, 130 * mm], hAlign="LEFT")
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9),
        ("TEXTCOLOR", (0, 0), (-1, 0), DIM),
        ("BACKGROUND", (0, 0), (-1, 0), ZONE_BG),
        ("FONT", (0, 1), (0, -1), "Helvetica-Bold", 10),
        ("TEXTCOLOR", (0, 1), (0, -1), ACCENT),
        ("FONT", (1, 1), (-1, -1), "Helvetica", 10),
        ("TEXTCOLOR", (1, 1), (-1, -1), INK),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, INK),
        ("LINEBELOW", (0, 1), (-1, -2), 0.25, LINE),
    ]))
    return t


def _pace_table():
    data = [
        ["ZONE", "PACE", "HR", "WHEN"],
        ["Easy", "7:00 – 7:30 / km", "<145", "Most runs"],
        ["Race pace (HMP)", "6:24 / km", "155 – 162", "Race-pace blocks"],
        ["Tempo", "5:30 – 5:45 / km", "170 – 175", "Once a week"],
        ["Strides", "<4:30 / km", "—", "6×20 s, walk back"],
    ]
    t = Table(data, colWidths=[42 * mm, 45 * mm, 25 * mm, 53 * mm], hAlign="LEFT")
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9),
        ("TEXTCOLOR", (0, 0), (-1, 0), DIM),
        ("BACKGROUND", (0, 0), (-1, 0), ZONE_BG),
        ("FONT", (0, 1), (0, -1), "Helvetica-Bold", 10),
        ("FONT", (1, 1), (-1, -1), "Helvetica", 10),
        ("TEXTCOLOR", (1, 2), (1, 2), ACCENT),
        ("FONT", (1, 2), (1, 2), "Helvetica-Bold", 10),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, INK),
        ("LINEBELOW", (0, 1), (-1, -2), 0.25, LINE),
    ]))
    return t


def _pacing_table():
    data = [
        ["PHASE", "KM", "PACE PLAN", "WHY"],
        ["Opener",   "1 – 3",   "6:35 – 6:40 / km",
         "Bank patience. Resist the crowd."],
        ["Settle",   "4 – 12",  "6:24 / km",
         "The meat. HR settles 155 – 160."],
        ["Hurt locker", "13 – 18", "6:24 / km",
         "Brain wants to fade. Don't. Gel at km 14."],
        ["Push or hold", "19 – 21.1", "6:20 – 6:15 / km if HR < 170",
         "If you still have it, spend it."],
    ]
    t = Table(data, colWidths=[35 * mm, 22 * mm, 45 * mm, 63 * mm], hAlign="LEFT")
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9),
        ("TEXTCOLOR", (0, 0), (-1, 0), DIM),
        ("BACKGROUND", (0, 0), (-1, 0), ZONE_BG),
        ("FONT", (0, 1), (0, -1), "Helvetica-Bold", 10),
        ("TEXTCOLOR", (0, 1), (0, -1), ACCENT),
        ("FONT", (1, 1), (-1, -1), "Helvetica", 9.5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, INK),
        ("LINEBELOW", (0, 1), (-1, -2), 0.25, LINE),
    ]))
    return t


def _split_table():
    data = [
        ["DISTANCE", "SPLIT", "ELAPSED"],
        ["5 km",  "32:00", "32:00"],
        ["10 km", "32:00", "1:04:00"],
        ["15 km", "32:00", "1:36:00"],
        ["21.1 km", "39:00", "2:15:00"],
    ]
    t = Table(data, colWidths=[50 * mm, 40 * mm, 50 * mm], hAlign="LEFT")
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9),
        ("TEXTCOLOR", (0, 0), (-1, 0), DIM),
        ("BACKGROUND", (0, 0), (-1, 0), ZONE_BG),
        ("FONT", (0, 1), (0, -1), "Helvetica-Bold", 11),
        ("FONT", (1, 1), (-1, -1), "Helvetica", 11),
        ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 11),
        ("TEXTCOLOR", (0, -1), (-1, -1), ACCENT),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, INK),
        ("LINEBELOW", (0, 1), (-1, -2), 0.25, LINE),
    ]))
    return t


# --- page header / footer ---------------------------------------------------

def _on_page(canvas, doc):
    canvas.saveState()
    w, h = A4
    # background tint
    canvas.setFillColor(PAPER)
    canvas.rect(0, 0, w, h, stroke=0, fill=1)

    # top accent bar
    canvas.setFillColor(ACCENT)
    canvas.rect(0, h - 8, w, 8, stroke=0, fill=1)

    # header text
    canvas.setFillColor(SOFT)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(20 * mm, h - 20, "4-WEEK PLAN  ·  TARGET 2:15:00 HALF MARATHON")
    canvas.drawRightString(w - 20 * mm, h - 20, "RACE DAY  ·  SUN  JUN 8  2026")

    # footer
    canvas.setFillColor(DIM)
    canvas.drawString(20 * mm, 12 * mm, "palantir for strava  ·  built from your data")
    canvas.drawRightString(w - 20 * mm, 12 * mm,
                           f"page {doc.page}")
    canvas.restoreState()


# --- main render -----------------------------------------------------------

def render(out_path: Path) -> Path:
    s = _styles()

    margin = 18 * mm
    w, h = A4
    frame = Frame(margin, margin + 6 * mm, w - 2 * margin, h - 2 * margin - 6 * mm,
                   leftPadding=0, rightPadding=0, topPadding=10, bottomPadding=0)
    doc = BaseDocTemplate(str(out_path), pagesize=A4,
                          leftMargin=margin, rightMargin=margin,
                          topMargin=margin, bottomMargin=margin)
    doc.addPageTemplates([PageTemplate(id="default", frames=[frame], onPage=_on_page)])

    story = []

    # ===== PAGE 1 — Cover ==================================================
    story += [
        Paragraph("YOUR PLAN", s["chip"]),
        Paragraph("4 weeks to a", s["h0_sub"]),
        Paragraph("2:15 Half Marathon.", s["h0"]),
        Spacer(1, 4),
        Paragraph(
            "Built from your Strava data. Race pace anchored at "
            "<b>6:24/km</b>. Your TCS 10K performance projects roughly a 2:07 half "
            "via Riegel — 2:15 is a smart first-half target: finish strong, "
            "don't blow up. We can ratchet the target if Week 3's race-pace "
            "long run lands easy.",
            s["lead"]),

        Spacer(1, 14),
        Paragraph("PACE CHEAT SHEET", s["h2"]),
        _pace_table(),

        Spacer(1, 18),
        Paragraph("PLAN PHILOSOPHY", s["h2"]),
        Paragraph(
            "Four runs per week. One long run, one quality day, two easy. "
            "Volume builds for 2 weeks, sharpens in week 3, tapers in week 4. "
            "<b>The single most important workout is week 2's 20 km long run</b> "
            "— it's the only workout that pushes your endurance past your "
            "previous longest (18.0 km, May 3).",
            s["body"]),

        Spacer(1, 14),
        Paragraph("WHAT'S MISSING IN YOUR PREP (THE GAPS)", s["h2"]),
        Paragraph(
            "<b>1. You've never run 20+ km.</b> Need one dress rehearsal at "
            "race pace effort.<br/>"
            "<b>2. You don't run race pace.</b> Every run is easy (HR 143) or "
            "hard (HR 175). 6:24/km lives between them. <br/>"
            "<b>3. Pyramidal mix.</b> 42 / 37 / 20 easy/mod/hard. Half-prep "
            "wants 80/20 polarized.<br/>"
            "<b>4. Weekly volume light.</b> Currently ~25 km/wk; we'll peak "
            "near 44 km.",
            s["body"]),
        PageBreak(),
    ]

    # ===== PAGE 2 — Week 1 =================================================
    story += [
        Paragraph("WEEK 1  ·  MAY 13 – 19", s["chip"]),
        Paragraph("Build.", s["h1"]),
        Paragraph("Lift weekly volume. Introduce race-pace work.", s["body_dim"]),
        Spacer(1, 8),
        _week_table([
            ["Tue · May 13", "Easy 8 km @ 7:15/km — HR <145"],
            ["Wed · May 14", "Race-pace intro: 2 km easy + 3×2 km @ 6:24/km (90 s walk) + 1 km easy   ≈ 9 km"],
            ["Thu · May 15", "Rest or walk 3 – 5 km"],
            ["Fri · May 16", "Easy 6 km @ 7:30/km"],
            ["Sat · May 17", "Long Run 18 km @ 7:00 – 7:15/km — hold HR ≤150"],
            ["Sun · May 18", "Rest or recovery walk"],
        ]),
        Spacer(1, 8),
        Paragraph("Weekly volume target: <b>~41 km</b>", s["body"]),
        Spacer(1, 8),
        Paragraph(
            "Why this week: introduce the feel of 6:24/km in short doses "
            "before you ask the legs to hold it for 90+ minutes. The Sat "
            "long run is a familiar distance — make it boringly easy.",
            s["body_dim"]),
        PageBreak(),
    ]

    # ===== PAGE 3 — Week 2 =================================================
    story += [
        Paragraph("WEEK 2  ·  MAY 20 – 26", s["chip"]),
        Paragraph("Peak Long Run.", s["h1"]),
        Paragraph("The single most important week. New distance + fuel rehearsal.",
                  s["body_dim"]),
        Spacer(1, 8),
        _week_table([
            ["Tue · May 20", "Easy 8 km"],
            ["Wed · May 21", "HMP Block: 3 km easy + 6 km @ 6:24/km + 1 km easy   = 10 km"],
            ["Thu · May 22", "Rest"],
            ["Fri · May 23", "Easy 6 km"],
            ["Sat · May 24", "THE LONG RUN — 20 km @ 7:00/km easy. Fuel: 1 gel @ km 8, 1 @ km 15. Carry water."],
            ["Sun · May 25", "Optional 30 min walk"],
        ]),
        Spacer(1, 8),
        Paragraph("Weekly volume target: <b>~44 km</b>  ·  your highest of the cycle",
                  s["body"]),
        Spacer(1, 8),
        Paragraph(
            "After Saturday you'll know whether 2:15 is conservative or correct. "
            "If 20 km @ 7:00 felt sustainable end-to-end and HR averaged <155, "
            "we re-anchor to 2:10. If you needed walk breaks, we hold the "
            "2:15 target and add a final aid station mid-race.",
            s["body_dim"]),
        PageBreak(),
    ]

    # ===== PAGE 4 — Week 3 =================================================
    story += [
        Paragraph("WEEK 3  ·  MAY 27 – JUN 2", s["chip"]),
        Paragraph("Sharpen.", s["h1"]),
        Paragraph("Speed work + a race-pace simulation. Volume drops slightly.",
                  s["body_dim"]),
        Spacer(1, 8),
        _week_table([
            ["Tue · May 27", "Easy 6 km + 4×100 m strides at end"],
            ["Wed · May 28", "Tempo cutdown: 2 km easy + 5 km @ 5:45/km + 2 km easy   = 9 km"],
            ["Thu · May 29", "Rest"],
            ["Fri · May 30", "Easy 5 km @ 7:30/km"],
            ["Sat · May 31",
             "Race-Pace Long Run — 16 km. First 6 km easy + next 8 km @ 6:24/km + last 2 km easy."],
            ["Sun · Jun 1", "Rest"],
        ]),
        Spacer(1, 8),
        Paragraph("Weekly volume target: <b>~36 km</b>", s["body"]),
        Spacer(1, 8),
        Paragraph(
            "The confidence builder. Saturday's middle 8 km @ 6:24/km is "
            "your dress rehearsal — if that block averages HR <162 and "
            "doesn't feel like a fight, 2:15 is yours.",
            s["body_dim"]),
        PageBreak(),
    ]

    # ===== PAGE 5 — Week 4 + Race Day =====================================
    story += [
        Paragraph("WEEK 4  ·  JUN 3 – 7  ·  TAPER", s["chip"]),
        Paragraph("Get fresh. Race.", s["h1"]),
        Paragraph("Volume drops ~50 %. Resist the urge to test fitness.",
                  s["body_dim"]),
        Spacer(1, 8),
        _week_table([
            ["Tue · Jun 3", "Easy 5 km + 6×20 s strides"],
            ["Wed · Jun 4", "Race-pace primer: 2 km easy + 3 km @ 6:24/km + 1 km easy   = 6 km. Should feel easy."],
            ["Thu · Jun 5", "Rest"],
            ["Fri · Jun 6", "Easy 3 km shakeout. That's it. Legs fresh."],
            ["Sat · Jun 7", "Rest. Hydrate, eat carbs, lay out kit, set alarm."],
            ["Sun · Jun 8", "🏁  RACE DAY  ·  21.1 km  ·  target 2:15:00 (6:24/km)"],
        ]),
        Spacer(1, 12),
        Paragraph("RACE-DAY PACING", s["h2"]),
        _pacing_table(),
        Spacer(1, 10),
        Paragraph("EVEN-PACE SPLITS", s["h2"]),
        _split_table(),
        PageBreak(),
    ]

    # ===== PAGE 6 — Nutrition + Hard Rules ================================
    story += [
        Paragraph("NUTRITION  ·  HARD RULES", s["chip"]),
        Paragraph("Don't improvise on race day.", s["h1"]),

        Spacer(1, 6),
        Paragraph("NUTRITION", s["h2"]),
        Paragraph(
            "<b>30 min before</b>: 1 banana or toast + jam. Coffee if you usually drink it.<br/>"
            "<b>During</b>: 1 gel at km 8, another at km 14. Water at every aid station — small sips.<br/>"
            "<b>Sat night carb-load</b>: pasta / rice / dal-chawal. Nothing fancy. Nothing new.<br/>"
            "<b>Test in training</b>: the Sat May 24 long run is your fueling dress rehearsal. "
            "Use the same gel brand, same water plan you'll use on race day.",
            s["body"]),

        Spacer(1, 8),
        Paragraph("HARD RULES", s["h2"]),
        Paragraph(
            "<b>1.</b> Don't test fitness in week 4. The taper feels wrong. That's the point.<br/>"
            "<b>2.</b> If a workout calls for 6:24/km and you're hitting 6:00/km, slow down. "
            "You're not 'ahead' — you're spending the race-day account.<br/>"
            "<b>3.</b> HR cap on easy runs: <b>145</b>. Strict. If you can't talk in full sentences, "
            "you're not easy.<br/>"
            "<b>4.</b> One missed workout is fine. Two means recover, don't catch up.<br/>"
            "<b>5.</b> Sleep is the cheapest performance upgrade. 7 + hours every night of weeks 2–4.",
            s["body"]),

        Spacer(1, 12),
        Paragraph("WHAT THE DATA SAYS YOU'RE CAPABLE OF", s["h2"]),
        Paragraph(
            "Your TCS Jaipur 10K on April 26 (5:49 / km @ HR 175) is the "
            "anchor. Standard race-time models (Riegel, McMillan) project a "
            "half marathon between <b>2:07</b> and <b>2:10</b> from that "
            "performance — <i>if</i> the endurance holds. The 2:15 target "
            "is a 5–8 minute cushion that says: nail the first finish, "
            "then chase the ambitious time the next race.",
            s["body"]),

        Spacer(1, 10),
        Paragraph(
            "Run the plan. Trust the taper. See you at the finish line.",
            s["pull"]),
    ]

    doc.build(story)
    return out_path


if __name__ == "__main__":
    out = Path("/Users/dhruvmehra/Desktop/proj/strava/training-plan-4w.pdf")
    p = render(out)
    print(p)
