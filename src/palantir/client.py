"""Strava REST client with OAuth2 refresh + rate-limit awareness."""

from __future__ import annotations

import time
import webbrowser
from typing import Any
from urllib.parse import urlencode

import httpx

from .config import Tokens, load_tokens, save_tokens, require_client_creds

API_BASE = "https://www.strava.com/api/v3"
OAUTH_URL = "https://www.strava.com/oauth/authorize"
TOKEN_URL = "https://www.strava.com/oauth/token"
SCOPES = "read,activity:read_all,profile:read_all"


class StravaError(RuntimeError):
    pass


class RateLimitHit(StravaError):
    def __init__(self, retry_after: int = 900):
        super().__init__(f"rate-limited; retry in {retry_after}s")
        self.retry_after = retry_after


class StravaClient:
    """Authenticated httpx client. Refreshes access_token on demand."""

    def __init__(self, tokens: Tokens | None = None):
        self.tokens = tokens or load_tokens()
        if self.tokens is None:
            raise StravaError("No tokens — run `strava auth` first.")
        self._http = httpx.Client(timeout=30.0, base_url=API_BASE)
        self.api_calls = 0
        self.last_usage = (0, 0)  # (15min, daily)

    def close(self) -> None:
        self._http.close()

    # ---- auth ---------------------------------------------------------------

    @staticmethod
    def authorize_url(client_id: str, redirect_uri: str = "http://localhost") -> str:
        return f"{OAUTH_URL}?{urlencode({
            'client_id': client_id,
            'redirect_uri': redirect_uri,
            'response_type': 'code',
            'approval_prompt': 'auto',
            'scope': SCOPES,
        })}"

    @classmethod
    def exchange_code(cls, code: str) -> Tokens:
        cid, sec = require_client_creds()
        r = httpx.post(TOKEN_URL, data={
            "client_id": cid,
            "client_secret": sec,
            "code": code,
            "grant_type": "authorization_code",
        }, timeout=30.0)
        r.raise_for_status()
        d = r.json()
        toks = Tokens(d["access_token"], d["refresh_token"], d["expires_at"])
        save_tokens(toks)
        return toks

    def _refresh(self) -> None:
        cid, sec = require_client_creds()
        r = httpx.post(TOKEN_URL, data={
            "client_id": cid,
            "client_secret": sec,
            "refresh_token": self.tokens.refresh_token,
            "grant_type": "refresh_token",
        }, timeout=30.0)
        r.raise_for_status()
        d = r.json()
        self.tokens = Tokens(d["access_token"], d["refresh_token"], d["expires_at"])
        save_tokens(self.tokens)

    def _ensure_fresh(self) -> None:
        if self.tokens.expires_at and self.tokens.expires_at - 60 < int(time.time()):
            self._refresh()

    # ---- core request -------------------------------------------------------

    def _get(self, path: str, **params: Any) -> Any:
        self._ensure_fresh()
        headers = {"Authorization": f"Bearer {self.tokens.access_token}"}
        r = self._http.get(path, params=params, headers=headers)
        self.api_calls += 1
        usage = r.headers.get("X-RateLimit-Usage")
        if usage:
            try:
                a, b = usage.split(",")
                self.last_usage = (int(a), int(b))
            except ValueError:
                pass
        if r.status_code == 401:
            self._refresh()
            headers = {"Authorization": f"Bearer {self.tokens.access_token}"}
            r = self._http.get(path, params=params, headers=headers)
            self.api_calls += 1
        if r.status_code == 429:
            raise RateLimitHit()
        r.raise_for_status()
        return r.json()

    # ---- endpoints we care about -------------------------------------------

    def athlete(self) -> dict:
        return self._get("/athlete")

    def zones(self) -> dict:
        return self._get("/athlete/zones")

    def list_activities(self, after_epoch: int | None = None, per_page: int = 200):
        """Yield activity summaries, newest first per Strava behavior."""
        page = 1
        while True:
            params: dict[str, Any] = {"per_page": per_page, "page": page}
            if after_epoch is not None:
                params["after"] = after_epoch
            batch = self._get("/athlete/activities", **params)
            if not batch:
                return
            for a in batch:
                yield a
            if len(batch) < per_page:
                return
            page += 1

    def activity_detail(self, activity_id: int) -> dict:
        return self._get(f"/activities/{activity_id}", include_all_efforts="false")

    def activity_streams(self, activity_id: int) -> dict:
        keys = "time,distance,velocity_smooth,altitude,heartrate,cadence,watts,grade_smooth,latlng"
        return self._get(
            f"/activities/{activity_id}/streams",
            keys=keys,
            key_by_type="true",
        )
