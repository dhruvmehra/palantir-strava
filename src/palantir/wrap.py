"""Spotify-Wrapped-style year-in-review for Strava data."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

import duckdb
from rich.align import Align
from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text


# --- helpers ---------------------------------------------------------------

def _fmt_pace(p: float | None) -> str:
    if p is None:
        return "—"
    m = int(p)
    s = int(round((p - m) * 60))
    if s == 60:
        m, s = m + 1, 0
    return f"{m}:{s:02d}/km"


def _fmt_int(n: float | None) -> str:
    if n is None:
        return "—"
    return f"{int(round(n)):,}"


def _fmt_km(km: float | None) -> str:
    if km is None:
        return "—"
    return f"{km:,.1f} km"


def _fmt_hours(h: float | None) -> str:
    if h is None:
        return "—"
    return f"{h:,.1f} h"


# --- data shape ------------------------------------------------------------

@dataclass
class Wrap:
    start: date
    end: date
    total_activities: int
    total_runs: int
    total_walks: int
    total_other: int
    distance_km: float
    moving_hours: float
    elev_m: float
    heartbeats: int
    days_active: int
    longest_streak: int
    longest_gap_days: int
    morning_pct: float
    evening_pct: float
    top_hour: int
    top_dow: str
    weekend_pct: float
    easy_pct: float
    mod_pct: float
    hard_pct: float
    longest_run_km: float
    longest_run_name: str
    longest_run_date: date | None
    fastest_1km_pace: float | None
    fastest_1km_date: date | None
    fastest_5km_pace: float | None
    fastest_5km_date: date | None
    signature_distance: float
    signature_pace: float | None
    signature_hr: float | None
    signature_name: str
    signature_date: date | None
    personality: str
    personality_tagline: str


# --- queries ---------------------------------------------------------------

def _q1(con, start, end):
    """Volume, counts, basic aggregates."""
    return con.execute(
        """
        WITH s AS (
            SELECT * FROM v_activities
            WHERE date BETWEEN ? AND ?
        )
        SELECT
            COUNT(*) total,
            SUM(CASE WHEN sport_type IN ('Run','TrailRun','VirtualRun') THEN 1 ELSE 0 END) runs,
            SUM(CASE WHEN sport_type IN ('Walk','Hike') THEN 1 ELSE 0 END) walks,
            SUM(CASE WHEN sport_type NOT IN ('Run','TrailRun','VirtualRun','Walk','Hike')
                     THEN 1 ELSE 0 END) other,
            COALESCE(SUM(distance_km),0)         dist,
            COALESCE(SUM(moving_min)/60.0,0)     hrs,
            COALESCE(SUM(elev_gain_m),0)         elev,
            COALESCE(SUM(moving_min * avg_hr),0) heartbeats
        FROM s
        """,
        [start, end],
    ).fetchone()


def _q_streak(con, start, end):
    dates = [r[0] for r in con.execute(
        "SELECT DISTINCT date FROM v_activities WHERE date BETWEEN ? AND ? ORDER BY date",
        [start, end],
    ).fetchall()]
    if not dates:
        return 0, 0, 0
    days_active = len(dates)
    longest_streak = 1
    cur = 1
    longest_gap = 0
    for prev, curr in zip(dates, dates[1:]):
        diff = (curr - prev).days
        if diff == 1:
            cur += 1
            longest_streak = max(longest_streak, cur)
        else:
            cur = 1
            longest_gap = max(longest_gap, diff)
    return days_active, longest_streak, longest_gap


def _q_time_profile(con, start, end):
    rows = con.execute(
        """
        SELECT extract('hour' FROM start_date_local)::INT h, COUNT(*) n
        FROM activities
        WHERE start_date_local::DATE BETWEEN ? AND ?
        GROUP BY 1 ORDER BY 2 DESC
        """,
        [start, end],
    ).fetchall()
    if not rows:
        return 0, 0, 0
    total = sum(n for _, n in rows)
    morning = sum(n for h, n in rows if 4 <= h < 12)
    evening = sum(n for h, n in rows if 16 <= h < 22)
    return rows[0][0], 100 * morning / total, 100 * evening / total


def _q_dow(con, start, end):
    rows = con.execute(
        """
        SELECT dayname(start_date_local) d, COUNT(*) n
        FROM activities
        WHERE start_date_local::DATE BETWEEN ? AND ?
        GROUP BY 1 ORDER BY 2 DESC
        """,
        [start, end],
    ).fetchall()
    if not rows:
        return "—", 0.0
    total = sum(n for _, n in rows)
    wknd = sum(n for d, n in rows if d in ("Saturday", "Sunday"))
    return rows[0][0], 100 * wknd / total


def _q_polarization(con, start, end):
    """HR-based polarization. Buckets by avg_hr, weighted by moving_min."""
    rows = con.execute(
        """
        SELECT
            SUM(CASE WHEN avg_hr < 145 THEN moving_min ELSE 0 END)                 AS easy,
            SUM(CASE WHEN avg_hr BETWEEN 145 AND 165 THEN moving_min ELSE 0 END)   AS mod,
            SUM(CASE WHEN avg_hr > 165 THEN moving_min ELSE 0 END)                 AS hard,
            SUM(CASE WHEN avg_hr IS NOT NULL THEN moving_min ELSE 0 END)           AS tot
        FROM v_activities
        WHERE date BETWEEN ? AND ?
          AND sport_type IN ('Run','TrailRun')
        """,
        [start, end],
    ).fetchone()
    easy, mod, hard, tot = rows
    if not tot:
        return 0.0, 0.0, 0.0
    return 100 * easy / tot, 100 * mod / tot, 100 * hard / tot


def _q_top(con, start, end):
    longest = con.execute(
        """
        SELECT distance_km, name, date FROM v_activities
        WHERE date BETWEEN ? AND ? AND sport_type IN ('Run','TrailRun')
        ORDER BY distance_km DESC LIMIT 1
        """,
        [start, end],
    ).fetchone()
    fast1 = con.execute(
        """
        SELECT pace_min_per_km, date FROM v_run_splits
        WHERE date BETWEEN ? AND ? AND pace_min_per_km IS NOT NULL
        ORDER BY pace_min_per_km LIMIT 1
        """,
        [start, end],
    ).fetchone()
    fast5 = con.execute(
        """
        WITH s AS (
            SELECT activity_id, date, split_index,
                   SUM(moving_time_s) OVER (PARTITION BY activity_id ORDER BY split_index
                       ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) t5,
                   SUM(distance_m) OVER (PARTITION BY activity_id ORDER BY split_index
                       ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) d5,
                   COUNT(*) OVER (PARTITION BY activity_id ORDER BY split_index
                       ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) n5
            FROM v_run_splits
            WHERE date BETWEEN ? AND ?
        )
        SELECT (t5/60.0)/(d5/1000.0) pace, date FROM s WHERE n5 = 5
        ORDER BY pace LIMIT 1
        """,
        [start, end],
    ).fetchone()
    return longest, fast1, fast5


def _q_signature(con, start, end):
    """The run statistically closest to the year's median (distance, pace, hr)."""
    return con.execute(
        """
        WITH base AS (
            SELECT * FROM v_activities
            WHERE date BETWEEN ? AND ? AND sport_type IN ('Run','TrailRun')
                  AND pace_min_per_km IS NOT NULL AND avg_hr IS NOT NULL
        ),
        med AS (
            SELECT
                median(distance_km)      AS md,
                median(pace_min_per_km)  AS mp,
                median(avg_hr)           AS mh,
                stddev(distance_km)      AS sd,
                stddev(pace_min_per_km)  AS sp,
                stddev(avg_hr)           AS sh
            FROM base
        )
        SELECT b.distance_km, b.pace_min_per_km, b.avg_hr, b.name, b.date
        FROM base b CROSS JOIN med m
        ORDER BY
            POWER((b.distance_km - m.md)/NULLIF(m.sd,0), 2)
          + POWER((b.pace_min_per_km - m.mp)/NULLIF(m.sp,0), 2)
          + POWER((b.avg_hr - m.mh)/NULLIF(m.sh,0), 2)
        LIMIT 1
        """,
        [start, end],
    ).fetchone()


# --- personality verdict ---------------------------------------------------

def _verdict(w: dict) -> tuple[str, str]:
    runs = w["runs"]
    hard = w["hard_pct"]
    easy = w["easy_pct"]
    longest = w["longest_run_km"]
    days = w["days_active"]
    runs_per_week = runs * 7 / max(1, (w["end"] - w["start"]).days)

    if hard >= 35:
        return ("The Tempo Hunter",
                f"{hard:.0f}% of your run time is above 165bpm. You don't do 'easy.'")
    if easy >= 75 and runs_per_week >= 3:
        return ("The Aerobic Monk",
                f"{easy:.0f}% sub-145bpm — you're a Seiler disciple. Your slow is sacred.")
    if longest >= 18 and runs_per_week >= 3:
        return ("The Long-Hauler",
                f"{longest:.0f}km longest run, {runs_per_week:.1f} runs/week. Distance is your love language.")
    if runs_per_week >= 5:
        return ("The Daily Devotee",
                f"{runs_per_week:.1f} runs/week. Rest is for the weak.")
    if 60 <= easy <= 80 and 15 <= hard <= 25:
        return ("The 80/20 Sage",
                f"Easy {easy:.0f}% / Hard {hard:.0f}%. Textbook polarized training.")
    return ("The Methodical Builder",
            "Consistent, balanced, no extremes. Quietly stacking weeks.")


# --- main entry ------------------------------------------------------------

def compute_wrap(con: duckdb.DuckDBPyConnection, start: date, end: date) -> Wrap:
    total, runs, walks, other, dist, hrs, elev, heartbeats = _q1(con, start, end)
    days_active, longest_streak, longest_gap = _q_streak(con, start, end)
    top_hour, morning_pct, evening_pct = _q_time_profile(con, start, end)
    top_dow, weekend_pct = _q_dow(con, start, end)
    easy_pct, mod_pct, hard_pct = _q_polarization(con, start, end)
    longest, fast1, fast5 = _q_top(con, start, end)
    sig = _q_signature(con, start, end)

    fields = {
        "start": start, "end": end,
        "total_activities": total or 0,
        "total_runs": runs or 0,
        "total_walks": walks or 0,
        "total_other": other or 0,
        "distance_km": dist or 0,
        "moving_hours": hrs or 0,
        "elev_m": elev or 0,
        "heartbeats": int(heartbeats or 0),
        "days_active": days_active,
        "longest_streak": longest_streak,
        "longest_gap_days": longest_gap,
        "morning_pct": morning_pct,
        "evening_pct": evening_pct,
        "top_hour": top_hour,
        "top_dow": top_dow,
        "weekend_pct": weekend_pct,
        "easy_pct": easy_pct,
        "mod_pct": mod_pct,
        "hard_pct": hard_pct,
        "longest_run_km": (longest or [0])[0] if longest else 0,
        "longest_run_name": (longest or [None, "—"])[1] if longest else "—",
        "longest_run_date": longest[2] if longest else None,
        "fastest_1km_pace": fast1[0] if fast1 else None,
        "fastest_1km_date": fast1[1] if fast1 else None,
        "fastest_5km_pace": fast5[0] if fast5 else None,
        "fastest_5km_date": fast5[1] if fast5 else None,
        "signature_distance": sig[0] if sig else 0,
        "signature_pace": sig[1] if sig else None,
        "signature_hr": sig[2] if sig else None,
        "signature_name": sig[3] if sig else "—",
        "signature_date": sig[4] if sig else None,
        "runs": runs or 0,
    }
    name, tagline = _verdict(fields)
    fields["personality"] = name
    fields["personality_tagline"] = tagline
    fields.pop("runs")
    return Wrap(**fields)


# --- rendering -------------------------------------------------------------

COLORS = [
    "bright_magenta", "bright_cyan", "bright_yellow", "bright_green",
    "bright_red", "magenta", "cyan", "yellow", "green", "blue",
]


def _slide(title: str, big: str, body, color: str, n: int) -> Panel:
    head = Text(f"  #{n:02d}  {title}  ", style=f"bold reverse {color}")
    big_t = Text(big, style=f"bold {color}", justify="center")
    big_t.stylize("bold", 0, len(big))
    grp = Group(head, Text(""), Align.center(big_t), Text(""), body)
    return Panel(grp, border_style=color, padding=(1, 3), expand=True)


def render(w: Wrap, console: Console) -> None:
    slides: list[Panel] = []

    # 1 Cover
    span = (w.end - w.start).days
    cover_body = Text(
        f"  {w.start.strftime('%b %d %Y')}  →  {w.end.strftime('%b %d %Y')}  ({span} days)\n"
        f"  {w.total_activities} activities  •  {w.total_runs} runs  •  "
        f"{w.total_walks} walks  •  {w.total_other} other",
        justify="center",
    )
    slides.append(_slide("Your year in motion", "STRAVA WRAPPED", cover_body, COLORS[0], 1))

    # 2 Volume
    everests = w.elev_m / 8848
    marathons = w.distance_km / 42.195
    earth_pct = 100 * w.distance_km / 40075
    vol_body = Text(
        f"  ≡  {marathons:.1f} marathons stacked end-to-end\n"
        f"  ▲  {_fmt_int(w.elev_m)} m climbed  =  {everests:.2f} × Mt. Everest\n"
        f"  ◐  {earth_pct:.3f}% of the way around Earth",
        justify="left",
    )
    slides.append(_slide("Total distance", _fmt_km(w.distance_km), vol_body, COLORS[1], 2))

    # 3 Time + heartbeats
    days_running = w.moving_hours / 24
    time_body = Text(
        f"  ⏱  {w.moving_hours/52:.1f} hours per week on average\n"
        f"  📅  {days_running:.2f} full days spent in motion\n"
        f"  ♥  {w.heartbeats:,} heartbeats spent running",
        justify="left",
    )
    slides.append(_slide("Time in motion", _fmt_hours(w.moving_hours), time_body, COLORS[2], 3))

    # 4 Frequency
    pct_days = 100 * w.days_active / max(1, span)
    freq_body = Text(
        f"  {pct_days:.0f}% of days had an activity\n"
        f"  Longest streak: {w.longest_streak} consecutive days\n"
        f"  Longest gap:    {w.longest_gap_days} days",
        justify="left",
    )
    slides.append(_slide("Frequency", f"{w.days_active} days active", freq_body, COLORS[3], 4))

    # 5 Top runs
    tr = Table.grid(padding=(0, 2))
    tr.add_column(justify="right", style="dim")
    tr.add_column(style="bold")
    tr.add_column(style="dim")
    tr.add_row("Longest run", _fmt_km(w.longest_run_km),
               f"{w.longest_run_name[:30]} · {w.longest_run_date}")
    tr.add_row("Fastest 1km", _fmt_pace(w.fastest_1km_pace),
               f"{w.fastest_1km_date or '—'}")
    tr.add_row("Fastest 5km", _fmt_pace(w.fastest_5km_pace),
               f"{w.fastest_5km_date or '—'}")
    slides.append(_slide("Top runs", "personal highs", tr, COLORS[4], 5))

    # 6 Time of day
    tod_body = Text(
        f"  Morning (4-12):  {w.morning_pct:>5.1f}%\n"
        f"  Evening (16-22): {w.evening_pct:>5.1f}%\n"
        f"  Golden hour:     {w.top_hour:02d}:00",
        justify="left",
    )
    label = "MORNING PERSON" if w.morning_pct > w.evening_pct else "EVENING RUNNER"
    slides.append(_slide("Time of day", label, tod_body, COLORS[5], 6))

    # 7 Day of week
    dow_body = Text(
        f"  Top day:        {w.top_dow}\n"
        f"  Weekend share:  {w.weekend_pct:.0f}% of all activities\n"
        f"  Weekend warrior threshold (≥40%): "
        f"{'YES' if w.weekend_pct >= 40 else 'NO — you run weekdays too'}",
        justify="left",
    )
    slides.append(_slide("Day of week", w.top_dow.upper(), dow_body, COLORS[6], 7))

    # 8 Polarization
    bar = (
        f"  Easy   (<145bpm)  {w.easy_pct:>5.1f}%  " + "█" * int(w.easy_pct / 3) + "\n"
        f"  Mod  (145-165)    {w.mod_pct:>5.1f}%  " + "█" * int(w.mod_pct / 3) + "\n"
        f"  Hard  (>165bpm)   {w.hard_pct:>5.1f}%  " + "█" * int(w.hard_pct / 3)
    )
    pol_label = (
        "POLARIZED (80/20)" if w.easy_pct >= 70 and w.hard_pct >= 15
        else "PYRAMIDAL" if w.easy_pct > w.mod_pct > w.hard_pct
        else "TEMPO-HEAVY" if w.hard_pct >= 30
        else "MODERATE-HEAVY"
    )
    slides.append(_slide("Intensity polarization", pol_label, Text(bar), COLORS[7], 8))

    # 9 Signature run
    sig_body = Text(
        f"  Distance:  {_fmt_km(w.signature_distance)}\n"
        f"  Pace:      {_fmt_pace(w.signature_pace)}\n"
        f"  Avg HR:    {_fmt_int(w.signature_hr)} bpm\n"
        f"  Run:       {w.signature_name[:50]}\n"
        f"  Date:      {w.signature_date}",
        justify="left",
    )
    slides.append(_slide("Your signature run", "the median you", sig_body, COLORS[8], 9))

    # 10 Personality
    p_body = Text(f"  {w.personality_tagline}", justify="center", style="italic")
    slides.append(_slide("Runner personality", w.personality.upper(), p_body, COLORS[9], 10))

    for s in slides:
        console.print(s)
        console.print()
