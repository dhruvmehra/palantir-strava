"""Incremental sync from Strava → DuckDB."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone

import duckdb

from .client import StravaClient, RateLimitHit
from .db import last_synced_epoch


@dataclass
class SyncStats:
    listed: int = 0
    detailed: int = 0
    streams: int = 0
    api_calls: int = 0
    status: str = "ok"
    note: str = ""


def _parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def upsert_athlete(con: duckdb.DuckDBPyConnection, client: StravaClient) -> int:
    a = client.athlete()
    con.execute(
        """
        INSERT OR REPLACE INTO athlete VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, now()
        )
        """,
        [
            a["id"], a.get("firstname"), a.get("lastname"), a.get("sex"),
            a.get("weight"), a.get("ftp"), a.get("measurement_preference"),
            json.dumps(a),
        ],
    )
    try:
        z = client.zones()
    except Exception:
        z = {}
    con.execute("DELETE FROM athlete_zones WHERE athlete_id = ?", [a["id"]])
    for kind_key, label in (("heart_rate", "heart_rate"), ("power", "power")):
        bucket = z.get(kind_key) or {}
        zones = bucket.get("zones") or []
        for i, zn in enumerate(zones):
            con.execute(
                "INSERT INTO athlete_zones VALUES (?, ?, ?, ?, ?)",
                [a["id"], label, i, zn.get("min"), zn.get("max")],
            )
    return a["id"]


def upsert_activity_summary(con: duckdb.DuckDBPyConnection, a: dict) -> None:
    con.execute(
        """
        INSERT INTO activities (
            id, athlete_id, name, type, sport_type,
            start_date, start_date_local, timezone, utc_offset,
            distance_m, moving_time_s, elapsed_time_s, total_elevation_gain_m,
            average_speed_ms, max_speed_ms, average_cadence,
            average_heartrate, max_heartrate,
            average_watts, weighted_average_watts, kilojoules,
            suffer_score, calories,
            has_heartrate, device_watts, trainer, commute, manual, is_private,
            gear_id, map_polyline, raw, listed_at
        ) VALUES (
            ?, ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?,
            ?, ?,
            ?, ?, ?,
            ?, ?,
            ?, ?, ?, ?, ?, ?,
            ?, ?, ?, now()
        )
        ON CONFLICT (id) DO UPDATE SET
            name = excluded.name,
            distance_m = excluded.distance_m,
            moving_time_s = excluded.moving_time_s,
            elapsed_time_s = excluded.elapsed_time_s,
            total_elevation_gain_m = excluded.total_elevation_gain_m,
            average_speed_ms = excluded.average_speed_ms,
            average_heartrate = excluded.average_heartrate,
            max_heartrate = excluded.max_heartrate,
            average_watts = excluded.average_watts,
            suffer_score = excluded.suffer_score,
            raw = excluded.raw,
            listed_at = now()
        """,
        [
            a["id"], a.get("athlete", {}).get("id"), a.get("name"),
            a.get("type"), a.get("sport_type"),
            _parse_iso(a.get("start_date")), _parse_iso(a.get("start_date_local")),
            a.get("timezone"), a.get("utc_offset"),
            a.get("distance"), a.get("moving_time"), a.get("elapsed_time"),
            a.get("total_elevation_gain"),
            a.get("average_speed"), a.get("max_speed"), a.get("average_cadence"),
            a.get("average_heartrate"), a.get("max_heartrate"),
            a.get("average_watts"), a.get("weighted_average_watts"), a.get("kilojoules"),
            a.get("suffer_score"), a.get("calories"),
            a.get("has_heartrate"), a.get("device_watts"), a.get("trainer"),
            a.get("commute"), a.get("manual"), a.get("private"),
            a.get("gear_id"),
            (a.get("map") or {}).get("summary_polyline"),
            json.dumps(a),
        ],
    )


def upsert_detail(con: duckdb.DuckDBPyConnection, d: dict) -> None:
    # Splits (Strava already returns 1km splits in metric)
    con.execute("DELETE FROM splits WHERE activity_id = ?", [d["id"]])
    for s in d.get("splits_metric") or []:
        con.execute(
            "INSERT INTO splits VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                d["id"], s.get("split"),
                s.get("distance"), s.get("elapsed_time"), s.get("moving_time"),
                s.get("elevation_difference"), s.get("average_speed"),
                s.get("average_heartrate"),
                s.get("average_grade_adjusted_speed"),
                s.get("pace_zone"),
            ],
        )
    con.execute("DELETE FROM laps WHERE activity_id = ?", [d["id"]])
    for i, l in enumerate(d.get("laps") or []):
        con.execute(
            "INSERT INTO laps VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                d["id"], i, l.get("name"),
                l.get("distance"), l.get("moving_time"), l.get("elapsed_time"),
                l.get("average_speed"), l.get("max_speed"),
                l.get("average_heartrate"), l.get("max_heartrate"),
                l.get("average_cadence"), l.get("average_watts"),
                l.get("start_index"), l.get("end_index"),
            ],
        )
    con.execute(
        "UPDATE activities SET detail_fetched_at = now() WHERE id = ?",
        [d["id"]],
    )


def upsert_streams(con: duckdb.DuckDBPyConnection, activity_id: int, streams: dict) -> int:
    if not streams:
        return 0
    def vals(key: str) -> list:
        return (streams.get(key) or {}).get("data") or []

    time_s = vals("time")
    distance_m = vals("distance")
    velocity = vals("velocity_smooth")
    altitude = vals("altitude")
    heartrate = vals("heartrate")
    cadence = vals("cadence")
    watts = vals("watts")
    grade = vals("grade_smooth")
    latlng = vals("latlng")

    n = max(len(time_s), len(distance_m), len(velocity), len(altitude),
            len(heartrate), len(cadence), len(watts), len(grade), len(latlng))
    if n == 0:
        return 0

    con.execute("DELETE FROM streams WHERE activity_id = ?", [activity_id])
    def at(arr, i):
        return arr[i] if i < len(arr) else None
    rows = []
    for i in range(n):
        ll = at(latlng, i) or [None, None]
        rows.append((
            activity_id, i, at(time_s, i), at(distance_m, i), at(velocity, i),
            at(altitude, i),
            int(at(heartrate, i)) if at(heartrate, i) is not None else None,
            int(at(cadence, i)) if at(cadence, i) is not None else None,
            int(at(watts, i)) if at(watts, i) is not None else None,
            at(grade, i), ll[0], ll[1],
        ))
    con.executemany(
        "INSERT INTO streams VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    return n


def run_sync(
    con: duckdb.DuckDBPyConnection,
    client: StravaClient,
    *,
    fetch_details: bool = True,
    fetch_streams: bool = False,
    full: bool = False,
    max_activities: int | None = None,
    on_progress=None,
) -> SyncStats:
    stats = SyncStats()
    started = datetime.now(timezone.utc)

    upsert_athlete(con, client)

    after = None if full else last_synced_epoch(con)

    try:
        for a in client.list_activities(after_epoch=after):
            upsert_activity_summary(con, a)
            stats.listed += 1
            if on_progress:
                on_progress("listed", a)

            if fetch_details:
                try:
                    d = client.activity_detail(a["id"])
                    upsert_detail(con, d)
                    stats.detailed += 1
                except RateLimitHit as e:
                    stats.status = "partial-rate-limit"
                    stats.note = str(e)
                    raise
                if on_progress:
                    on_progress("detailed", a)

            if fetch_streams:
                try:
                    s = client.activity_streams(a["id"])
                    n = upsert_streams(con, a["id"], s)
                    if n:
                        stats.streams += 1
                except RateLimitHit as e:
                    stats.status = "partial-rate-limit"
                    stats.note = str(e)
                    raise

            if max_activities and stats.listed >= max_activities:
                break
    except RateLimitHit:
        pass
    finally:
        stats.api_calls = client.api_calls
        con.execute(
            "INSERT INTO sync_log (started_at, finished_at, activities_listed, "
            "activities_detailed, streams_fetched, api_calls, status, note) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [started, datetime.now(timezone.utc),
             stats.listed, stats.detailed, stats.streams, stats.api_calls,
             stats.status, stats.note],
        )
    return stats
