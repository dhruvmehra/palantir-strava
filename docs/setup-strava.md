# Strava setup walkthrough

You only do this once. After it, syncs are automatic.

## 1. Create the Strava API app

1. Open <https://www.strava.com/settings/api>
2. Click **Create & Manage Your App** (or **My API Application** if you already have one)
3. Fill in:
   - Application Name: `Strava Palantir` (or anything)
   - Category: `Data Importer`
   - Website: `http://localhost`
   - **Authorization Callback Domain**: `localhost`  ← must be exactly this
4. Save. Copy the **Client ID** and **Client Secret**.

## 2. Drop creds into `.env`

```
cp .env.example .env
# edit .env, set STRAVA_CLIENT_ID and STRAVA_CLIENT_SECRET
```

## 3. Authorize once

```
uv run strava auth
```

A browser window opens to Strava asking you to authorize the app. After you
click **Authorize**, the browser redirects to a `http://localhost/?...&code=XXX...`
URL that fails to load — that's expected. Copy the **`code=...`** value from the
URL bar and paste it back to the CLI prompt.

Tokens are saved to `~/.config/strava-palantir/tokens.json` (chmod 600).
The CLI auto-refreshes them when they expire.

## 4. First sync

```
uv run strava sync           # incremental, with per-activity detail (splits)
uv run strava sync --full    # ignore cursor, re-pull everything
uv run strava sync --streams # also pull per-second HR/pace/altitude streams (heavy)
```

Strava rate-limits at **100 requests / 15 min** and **1000 / day**. The sync
respects 429s and writes a `sync_log` row so you can resume.

## 5. (Optional) Install the Strava MCP

If you also want Claude to talk to Strava conversationally inside Claude Code:

```
claude mcp add --transport stdio strava -- npx @r-huijts/strava-mcp-server
```

The MCP needs the same `STRAVA_CLIENT_ID` / `STRAVA_CLIENT_SECRET` exported in
your shell environment (or set in Claude's MCP config). It maintains its own
token cache at `~/.config/strava-mcp/config.json`, separate from this CLI.

Verify:
```
claude mcp list
```
