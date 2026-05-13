"""`strava` CLI — sync + analytics."""

from __future__ import annotations

import sys
import webbrowser
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from . import __version__
from .client import StravaClient
from .config import DEFAULT_DB, require_client_creds, load_tokens
from .db import connect, init_schema
from .sync import run_sync

console = Console()


def _open_con(db: str | None):
    con = connect(db)
    init_schema(con)
    return con


def _print_rows(rows, columns, title=None):
    t = Table(title=title, show_lines=False)
    for c in columns:
        t.add_column(c)
    for r in rows:
        t.add_row(*[("" if v is None else str(v)) for v in r])
    console.print(t)


@click.group(help="Palantir for Strava runs — sync, analyze, query.")
@click.version_option(__version__)
def cli() -> None:
    pass


# ---- auth -------------------------------------------------------------------

@cli.command(help="Run the OAuth flow and persist tokens locally.")
def auth() -> None:
    cid, _ = require_client_creds()
    url = StravaClient.authorize_url(cid)
    console.print("[bold]Opening Strava authorize page…[/bold]")
    console.print(f"If your browser doesn't open, visit:\n  {url}")
    webbrowser.open(url)
    console.print(
        "\nAfter you 'Authorize', Strava redirects to http://localhost/?state=&code=XXX&scope=…"
        "\nThe page will fail to load — that's expected. Copy the [bold]code[/bold] param."
    )
    code = click.prompt("Paste the code", type=str).strip()
    toks = StravaClient.exchange_code(code)
    console.print(f"[green]✓ Tokens saved. Expires at unix {toks.expires_at}.[/green]")


# ---- sync -------------------------------------------------------------------

@cli.command(help="Pull activities from Strava into the local DuckDB.")
@click.option("--db", default=None, help=f"DuckDB path (default {DEFAULT_DB}).")
@click.option("--full", is_flag=True, help="Ignore last-synced cursor; re-pull everything.")
@click.option("--no-detail", is_flag=True, help="Skip per-activity detail (faster, no splits).")
@click.option("--streams", is_flag=True, help="Also pull per-second streams (heavy: 1 extra API call per activity).")
@click.option("--max", "max_activities", type=int, default=None, help="Cap activity count (smoke test).")
def sync(db, full, no_detail, streams, max_activities):
    if not load_tokens():
        console.print("[red]No tokens — run `strava auth` first.[/red]")
        sys.exit(1)
    client = StravaClient()
    con = _open_con(db)

    def progress(stage, a):
        if stage == "listed":
            console.print(
                f"  [{stage}] {a['start_date_local'][:10]}  {a.get('sport_type','?'):<8}  "
                f"{(a.get('distance') or 0)/1000:6.2f}km  {a.get('name','')[:60]}"
            )

    stats = run_sync(
        con, client,
        fetch_details=not no_detail,
        fetch_streams=streams,
        full=full,
        max_activities=max_activities,
        on_progress=progress,
    )
    used15, usedDay = client.last_usage
    console.print(
        f"\n[bold]Sync {stats.status}[/bold]: "
        f"listed={stats.listed} detailed={stats.detailed} streams={stats.streams} "
        f"api_calls={stats.api_calls} usage={used15}/100 (15m) {usedDay}/1000 (day)"
    )
    if stats.note:
        console.print(f"note: {stats.note}")


# ---- analytics --------------------------------------------------------------

@cli.group(help="Performance trend reports.")
def trends() -> None:
    pass


@trends.command("pace", help="Rolling pace per run (min/km).")
@click.option("--db", default=None)
@click.option("--weeks", default=12, help="Look-back window in weeks.")
@click.option("--sport", default="Run")
def trends_pace(db, weeks, sport):
    con = _open_con(db)
    rows = con.execute(
        """
        SELECT date, distance_km, ROUND(pace_min_per_km, 2), avg_hr, name
        FROM v_activities
        WHERE sport_type = ?
          AND date >= current_date - INTERVAL ($1 || ' weeks')::INTERVAL
          AND distance_km >= 1
        ORDER BY date DESC
        """.replace("$1", str(weeks)),
        [sport],
    ).fetchall()
    _print_rows(rows, ["date", "km", "pace", "hr", "name"], title=f"{sport} pace — last {weeks}w")


@trends.command("week", help="Weekly volume per sport.")
@click.option("--db", default=None)
@click.option("--weeks", default=12)
def trends_week(db, weeks):
    con = _open_con(db)
    rows = con.execute(
        f"""
        SELECT week_start, sport_type, sessions, distance_km, hours, elev_gain_m, total_re
        FROM v_weekly
        WHERE week_start >= current_date - INTERVAL '{int(weeks)} weeks'
        ORDER BY week_start DESC, sport_type
        """
    ).fetchall()
    _print_rows(rows, ["week", "sport", "n", "km", "hrs", "elev", "RE"],
                title=f"Weekly volume — last {weeks}w")


@trends.command("load", help="Daily training load — CTL (fitness) / ATL (fatigue) / TSB (form).")
@click.option("--db", default=None)
@click.option("--days", default=90)
def trends_load(db, days):
    con = _open_con(db)
    rows = con.execute(
        f"""
        SELECT day, load, ctl_fitness, atl_fatigue, tsb_form
        FROM v_training_load
        WHERE day >= current_date - INTERVAL '{int(days)} days'
        ORDER BY day DESC
        """
    ).fetchall()
    _print_rows(rows, ["day", "load", "CTL", "ATL", "TSB"],
                title=f"Training load — last {days}d")


@trends.command("hr", help="HR vs pace scatter (best fit each week).")
@click.option("--db", default=None)
@click.option("--weeks", default=12)
@click.option("--sport", default="Run")
def trends_hr(db, weeks, sport):
    con = _open_con(db)
    rows = con.execute(
        f"""
        SELECT date_trunc('week', start_date_local)::DATE AS week,
               ROUND(AVG(pace_min_per_km), 2) AS avg_pace,
               ROUND(AVG(avg_hr), 0) AS avg_hr,
               COUNT(*) AS sessions
        FROM v_activities
        WHERE sport_type = ?
          AND avg_hr IS NOT NULL
          AND date >= current_date - INTERVAL '{int(weeks)} weeks'
        GROUP BY 1 ORDER BY 1 DESC
        """,
        [sport],
    ).fetchall()
    _print_rows(rows, ["week", "pace", "hr", "n"], title=f"{sport} pace vs HR — last {weeks}w")


# ---- PRs --------------------------------------------------------------------

@cli.command(help="Best 1km/5km/10km efforts (from automatic splits).")
@click.option("--db", default=None)
@click.option("--limit", default=10)
def prs(db, limit):
    con = _open_con(db)

    rows = con.execute(
        """
        SELECT date, ROUND(pace_min_per_km, 2) AS pace, ROUND(avg_hr) AS hr, activity_id
        FROM v_run_splits
        WHERE pace_min_per_km IS NOT NULL
        ORDER BY pace_min_per_km ASC
        LIMIT ?
        """,
        [limit],
    ).fetchall()
    _print_rows(rows, ["date", "pace (1km)", "hr", "act_id"], title="Top 1km splits")

    # rolling 5km using window over splits
    rows5 = con.execute(
        """
        WITH s AS (
            SELECT activity_id, date, split_index,
                   moving_time_s, distance_m,
                   SUM(moving_time_s) OVER (
                       PARTITION BY activity_id ORDER BY split_index
                       ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
                   ) AS t5,
                   SUM(distance_m) OVER (
                       PARTITION BY activity_id ORDER BY split_index
                       ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
                   ) AS d5,
                   COUNT(*) OVER (
                       PARTITION BY activity_id ORDER BY split_index
                       ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
                   ) AS n5
            FROM v_run_splits
        )
        SELECT date, ROUND((t5/60.0)/(d5/1000.0), 2) AS pace, activity_id
        FROM s
        WHERE n5 = 5
        ORDER BY pace ASC
        LIMIT ?
        """,
        [limit],
    ).fetchall()
    _print_rows(rows5, ["date", "pace (5km)", "act_id"], title="Top rolling 5km")


# ---- raw SQL ----------------------------------------------------------------

@cli.command(help="Run arbitrary SQL against the DuckDB warehouse.")
@click.option("--db", default=None)
@click.argument("query")
def sql(db, query):
    con = _open_con(db)
    try:
        result = con.execute(query)
    except Exception as e:
        console.print(f"[red]SQL error:[/red] {e}")
        sys.exit(2)
    cols = [d[0] for d in result.description] if result.description else []
    rows = result.fetchall() if cols else []
    if cols:
        _print_rows(rows, cols)
    else:
        console.print("[dim]ok[/dim]")


@cli.command(help="Spotify-Wrapped-style year-in-review.")
@click.option("--db", default=None)
@click.option("--last-days", default=365, help="Rolling window ending today. Default 365.")
@click.option("--year", type=int, default=None, help="Calendar year override (e.g. 2025).")
@click.option("--png", "png_path", default=None,
              help="Write a tall PNG (and individual slides) to this path.")
def wrap(db, last_days, year, png_path):
    from datetime import date, timedelta
    from pathlib import Path
    from .wrap import compute_wrap, render

    con = _open_con(db)
    if year:
        start, end = date(year, 1, 1), date(year, 12, 31)
    else:
        end = date.today()
        start = end - timedelta(days=last_days)

    w = compute_wrap(con, start, end)
    if w.total_activities == 0:
        console.print(f"[red]No activities between {start} and {end}.[/red]")
        sys.exit(1)
    render(w, console)

    if png_path:
        from .wrap_image import render_png
        out = Path(png_path).resolve()
        paths = render_png(w, out, also_separate=True)
        console.print(f"\n[green]✓ Wrote {len(paths)} files:[/green]")
        for p in paths:
            console.print(f"  • {p}")


@cli.command(help="Print where the DB lives and quick row counts.")
@click.option("--db", default=None)
def status(db):
    con = _open_con(db)
    path = db or DEFAULT_DB
    console.print(f"[bold]DB[/bold]: {path}")
    counts = con.execute(
        """
        SELECT 'activities' k, COUNT(*) FROM activities
        UNION ALL SELECT 'splits', COUNT(*) FROM splits
        UNION ALL SELECT 'laps', COUNT(*) FROM laps
        UNION ALL SELECT 'streams', COUNT(*) FROM streams
        UNION ALL SELECT 'athlete_zones', COUNT(*) FROM athlete_zones
        """
    ).fetchall()
    _print_rows(counts, ["table", "rows"])
    last = con.execute(
        "SELECT MAX(start_date_local) FROM activities"
    ).fetchone()[0]
    console.print(f"latest activity: {last}")


if __name__ == "__main__":
    cli()
