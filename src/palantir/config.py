from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

TOKEN_PATH = Path(os.path.expanduser("~/.config/strava-palantir/tokens.json"))
DEFAULT_DB = Path(os.environ.get("STRAVA_DB_PATH", "./strava.duckdb")).resolve()


@dataclass
class Tokens:
    access_token: str
    refresh_token: str
    expires_at: int  # unix seconds


def load_tokens() -> Tokens | None:
    if TOKEN_PATH.exists():
        data = json.loads(TOKEN_PATH.read_text())
        return Tokens(**data)
    env_access = os.environ.get("STRAVA_ACCESS_TOKEN")
    env_refresh = os.environ.get("STRAVA_REFRESH_TOKEN")
    if env_access and env_refresh:
        return Tokens(access_token=env_access, refresh_token=env_refresh, expires_at=0)
    return None


def save_tokens(tokens: Tokens) -> None:
    TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_PATH.write_text(json.dumps(asdict(tokens), indent=2))
    os.chmod(TOKEN_PATH, 0o600)


def require_client_creds() -> tuple[str, str]:
    cid = os.environ.get("STRAVA_CLIENT_ID")
    sec = os.environ.get("STRAVA_CLIENT_SECRET")
    if not cid or not sec:
        raise SystemExit(
            "STRAVA_CLIENT_ID / STRAVA_CLIENT_SECRET not set. "
            "Copy .env.example to .env and fill them in."
        )
    return cid, sec
