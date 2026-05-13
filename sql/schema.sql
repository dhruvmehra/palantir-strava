CREATE SEQUENCE IF NOT EXISTS sync_log_seq;

CREATE TABLE IF NOT EXISTS athlete (
    id              BIGINT PRIMARY KEY,
    firstname       TEXT,
    lastname        TEXT,
    sex             TEXT,
    weight          DOUBLE,
    ftp             DOUBLE,
    measurement_preference TEXT,
    raw             JSON,
    fetched_at      TIMESTAMP DEFAULT current_timestamp
);

CREATE TABLE IF NOT EXISTS athlete_zones (
    athlete_id  BIGINT,
    kind        TEXT,           -- 'heart_rate' or 'power'
    zone_index  INTEGER,
    z_min       INTEGER,
    z_max       INTEGER,
    PRIMARY KEY (athlete_id, kind, zone_index)
);

CREATE TABLE IF NOT EXISTS activities (
    id                       BIGINT PRIMARY KEY,
    athlete_id               BIGINT,
    name                     TEXT,
    type                     TEXT,
    sport_type               TEXT,
    start_date               TIMESTAMP,
    start_date_local         TIMESTAMP,
    timezone                 TEXT,
    utc_offset               DOUBLE,
    distance_m               DOUBLE,
    moving_time_s            INTEGER,
    elapsed_time_s           INTEGER,
    total_elevation_gain_m   DOUBLE,
    average_speed_ms         DOUBLE,
    max_speed_ms             DOUBLE,
    average_cadence          DOUBLE,
    average_heartrate        DOUBLE,
    max_heartrate            DOUBLE,
    average_watts            DOUBLE,
    weighted_average_watts   DOUBLE,
    kilojoules               DOUBLE,
    suffer_score             DOUBLE,
    calories                 DOUBLE,
    has_heartrate            BOOLEAN,
    device_watts             BOOLEAN,
    trainer                  BOOLEAN,
    commute                  BOOLEAN,
    manual                   BOOLEAN,
    is_private               BOOLEAN,
    gear_id                  TEXT,
    map_polyline             TEXT,
    raw                      JSON,
    listed_at                TIMESTAMP DEFAULT current_timestamp,
    detail_fetched_at        TIMESTAMP
);

CREATE INDEX IF NOT EXISTS activities_start ON activities(start_date_local);
CREATE INDEX IF NOT EXISTS activities_sport ON activities(sport_type);

CREATE TABLE IF NOT EXISTS splits (
    activity_id                BIGINT,
    split_index                INTEGER,
    distance_m                 DOUBLE,
    elapsed_time_s             INTEGER,
    moving_time_s              INTEGER,
    elevation_difference_m     DOUBLE,
    average_speed_ms           DOUBLE,
    average_heartrate          DOUBLE,
    average_grade_adjusted_speed_ms DOUBLE,
    pace_zone                  INTEGER,
    PRIMARY KEY (activity_id, split_index)
);

CREATE TABLE IF NOT EXISTS laps (
    activity_id    BIGINT,
    lap_index      INTEGER,
    name           TEXT,
    distance_m     DOUBLE,
    moving_time_s  INTEGER,
    elapsed_time_s INTEGER,
    average_speed_ms DOUBLE,
    max_speed_ms   DOUBLE,
    average_heartrate DOUBLE,
    max_heartrate     DOUBLE,
    average_cadence   DOUBLE,
    average_watts     DOUBLE,
    start_index    INTEGER,
    end_index      INTEGER,
    PRIMARY KEY (activity_id, lap_index)
);

CREATE TABLE IF NOT EXISTS streams (
    activity_id BIGINT,
    t_index     INTEGER,
    t_s         INTEGER,        -- seconds from start
    distance_m  DOUBLE,
    velocity_ms DOUBLE,
    altitude_m  DOUBLE,
    heartrate   INTEGER,
    cadence     INTEGER,
    watts       INTEGER,
    grade_pct   DOUBLE,
    lat         DOUBLE,
    lon         DOUBLE,
    PRIMARY KEY (activity_id, t_index)
);

CREATE TABLE IF NOT EXISTS sync_log (
    sync_id              BIGINT PRIMARY KEY DEFAULT nextval('sync_log_seq'),
    started_at           TIMESTAMP,
    finished_at          TIMESTAMP,
    activities_listed    INTEGER,
    activities_detailed  INTEGER,
    streams_fetched      INTEGER,
    api_calls            INTEGER,
    status               TEXT,
    note                 TEXT
);
