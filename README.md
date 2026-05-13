# 🏃 palantir-strava

A personal analytics warehouse for your Strava activities. Sync your data into a local DuckDB, then run analytics through a CLI — or generate a Spotify-Wrapped-style year-in-review, a motivator deck, a 4-week training plan PDF, and even GPS-art route files.

Everything runs locally. Your activities, your tokens, your DB — never leave your machine.

## What you get

| Command | What it does |
|---|---|
| `strava auth` | One-time OAuth with Strava |
| `strava sync` | Pull your activities into a local DuckDB |
| `strava status` | Quick row counts + latest activity |
| `strava trends week` | Weekly volume per sport |
| `strava trends pace` | Per-run pace + HR trend |
| `strava trends load` | Training load — CTL / ATL / TSB |
| `strava trends hr` | Pace vs HR by week |
| `strava prs` | Best 1km splits + rolling 5km |
| `strava sql "..."` | Run any DuckDB SQL against your data |
| `strava wrap` | Spotify-Wrapped-style year-in-review (CLI panels) |
| `strava wrap --png wrap.png` | Render the Wrap as 10 Instagram-Story PNGs |
| `python -m palantir.motivator` | "Coach's card" motivator slide deck (PNG) |
| `python -m palantir.plan_pdf` | Multi-page training plan PDF (edit copy first) |
| `python -m palantir.gps_art` | Generate GPS-art GPX + overlay-on-OSM-map PNG |

## 5-minute setup

### 1. Clone + install

You need [uv](https://docs.astral.sh/uv/) (recommended) or any Python 3.11+ + pip.

```bash
git clone https://github.com/<your-username>/palantir-strava.git
cd palantir-strava
uv sync
```

### 2. Create a Strava API app (the only manual step)

1. Sign into Strava on the **web** at <https://www.strava.com/login> (the iOS/Android app won't work for this).
2. Go to <https://www.strava.com/settings/api>.
3. Fill in:
   - **Application Name**: anything (e.g. `My Strava Analytics`)
   - **Category**: `Data Importer`
   - **Website**: `http://localhost`
   - **Authorization Callback Domain**: `localhost` ← exactly this, no `http://`
4. Copy the **Client ID** and **Client Secret**.

### 3. Drop your creds in `.env`

```bash
cp .env.example .env
# edit .env, paste your Client ID and Client Secret
```

### 4. Authorize + sync

```bash
uv run strava auth     # opens browser, paste back the ?code= from the redirect
uv run strava sync     # pulls all activities (incremental, respects Strava rate limits)
uv run strava status   # confirms row counts
```

Done. Now query:

```bash
uv run strava wrap --png wrap.png      # 🎁 your Strava Wrapped, ready to share
uv run strava trends week              # last 12 weeks of volume
uv run strava sql "SELECT * FROM v_runs ORDER BY date DESC LIMIT 5"
```

See [`docs/setup-strava.md`](docs/setup-strava.md) for a longer walkthrough with screenshots-worth-of-detail.

## What's in the warehouse

| Table | What |
|---|---|
| `activities` | One row per activity. Summary fields + raw JSON |
| `splits` | Auto-generated 1 km splits (pace, HR, grade) |
| `laps` | Manual or device laps |
| `streams` | Per-second HR / velocity / altitude / cadence / watts / lat-lon (when synced with `--streams`) |
| `athlete` | Profile snapshot |
| `athlete_zones` | HR / power zone definitions |
| `sync_log` | Audit trail of every sync run |

Views in [`sql/views.sql`](sql/views.sql):

- `v_activities` — normalized units (km, min/km, km/h)
- `v_runs`, `v_rides` — filtered by sport_type
- `v_weekly` — ISO-week volume per sport
- `v_run_splits` — splits joined to activity date
- `v_daily_load`, `v_training_load` — daily load + recursive CTL / ATL / TSB

## Project layout

```
.
├── pyproject.toml        # installable; provides the `strava` command
├── .env.example          # your credential template
├── sql/
│   ├── schema.sql        # activities / splits / laps / streams / zones
│   └── views.sql         # v_runs, v_weekly, v_training_load, …
├── docs/setup-strava.md  # one-time OAuth walkthrough
└── src/palantir/
    ├── client.py         # OAuth2 + rate-limit-aware Strava client
    ├── sync.py           # incremental pull → DuckDB
    ├── db.py, config.py
    ├── cli.py            # `strava` entry point
    ├── wrap.py           # year-in-review (terminal panels)
    ├── wrap_image.py     # Wrap as 1080×1920 PNG slides
    ├── motivator.py      # coach-card slide deck (PNG)
    ├── plan_pdf.py       # multi-page training plan PDF
    └── gps_art.py        # GPS-art route generator (GPX + OSM map overlay)
```

## Privacy

- All data lives in your local `strava.duckdb` file (gitignored).
- OAuth tokens are stored in `~/.config/strava-palantir/tokens.json` (chmod 600).
- The CLI never sends data anywhere except Strava's API.
- Nothing in this repo phones home.

## Rate limits

Strava throttles at **100 requests / 15 min** and **1000 / day** per API app. The sync respects 429s and writes a `sync_log` row so you can resume. For a fresh full sync of ~500 activities with details + streams, expect to spread across 2–3 fifteen-minute windows.

## Contributing

This is a hobby project. PRs welcome. Open an issue if you hit a bug or want a feature.

## License

MIT — see [LICENSE](LICENSE).

## Acknowledgments

- [Strava API](https://developers.strava.com/) for the data
- [DuckDB](https://duckdb.org/) for being delightful
- [r-huijts/strava-mcp](https://github.com/r-huijts/strava-mcp) — a great companion MCP server if you want Claude / Cursor to chat with your Strava data conversationally
