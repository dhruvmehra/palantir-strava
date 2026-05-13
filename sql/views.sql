-- Performance trend views over `activities`.
-- Units: distance in meters, time in seconds. Views convert to friendly units.

CREATE OR REPLACE VIEW v_activities AS
SELECT
    id,
    athlete_id,
    name,
    sport_type,
    type,
    start_date_local::DATE                   AS date,
    start_date_local,
    distance_m / 1000.0                       AS distance_km,
    moving_time_s / 60.0                      AS moving_min,
    elapsed_time_s / 60.0                     AS elapsed_min,
    total_elevation_gain_m                    AS elev_gain_m,
    -- pace in min/km from moving_time and distance (run-friendly)
    CASE WHEN distance_m > 0
         THEN (moving_time_s / 60.0) / (distance_m / 1000.0)
    END                                       AS pace_min_per_km,
    -- speed in km/h (bike-friendly)
    CASE WHEN moving_time_s > 0
         THEN (distance_m / 1000.0) / (moving_time_s / 3600.0)
    END                                       AS speed_kmh,
    average_heartrate                         AS avg_hr,
    max_heartrate                             AS max_hr,
    average_watts                             AS avg_watts,
    weighted_average_watts                    AS norm_watts,
    suffer_score                              AS relative_effort,
    has_heartrate,
    trainer,
    commute
FROM activities;

CREATE OR REPLACE VIEW v_runs AS
SELECT * FROM v_activities WHERE sport_type IN ('Run', 'TrailRun', 'VirtualRun');

CREATE OR REPLACE VIEW v_rides AS
SELECT * FROM v_activities WHERE sport_type IN ('Ride', 'VirtualRide', 'GravelRide', 'MountainBikeRide', 'EBikeRide');

-- Weekly volume (ISO week starting Monday)
CREATE OR REPLACE VIEW v_weekly AS
SELECT
    date_trunc('week', start_date_local)::DATE AS week_start,
    sport_type,
    COUNT(*)                                   AS sessions,
    ROUND(SUM(distance_km), 1)                 AS distance_km,
    ROUND(SUM(moving_min) / 60.0, 1)           AS hours,
    ROUND(SUM(elev_gain_m))                    AS elev_gain_m,
    ROUND(AVG(avg_hr), 0)                      AS avg_hr,
    ROUND(SUM(relative_effort))                AS total_re
FROM v_activities
GROUP BY 1, 2
ORDER BY 1 DESC, 2;

-- Personal-record curves for runs: best pace at common distances per activity.
-- Uses splits when available (1km splits Strava generates automatically).
CREATE OR REPLACE VIEW v_run_splits AS
SELECT
    s.activity_id,
    a.start_date_local::DATE AS date,
    s.split_index,
    s.distance_m,
    s.moving_time_s,
    CASE WHEN s.distance_m > 0
         THEN (s.moving_time_s / 60.0) / (s.distance_m / 1000.0)
    END AS pace_min_per_km,
    s.average_heartrate AS avg_hr
FROM splits s
JOIN activities a ON a.id = s.activity_id
WHERE a.sport_type IN ('Run', 'TrailRun');

-- Daily training-load proxy. Uses suffer_score (Strava's Relative Effort)
-- as a TSS-equivalent. CTL (fitness) = 42d EWMA, ATL (fatigue) = 7d EWMA,
-- TSB (form) = CTL - ATL. Standard CTL/ATL formulation: today = yesterday + (load - yesterday)/N
CREATE OR REPLACE VIEW v_daily_load AS
WITH days AS (
    SELECT DISTINCT start_date_local::DATE AS day FROM activities
),
range AS (
    SELECT range::DATE AS day
    FROM range((SELECT MIN(day) FROM days), (SELECT MAX(day) FROM days) + INTERVAL 1 DAY, INTERVAL 1 DAY)
),
load AS (
    SELECT
        r.day,
        -- prefer Strava Relative Effort if present, else HR-weighted minutes
        -- (moving_min × avg_hr/100). Pure-walk default HR=110 if missing.
        COALESCE(SUM(
            COALESCE(
                a.suffer_score,
                a.moving_time_s / 60.0
                  * COALESCE(a.average_heartrate, 110) / 100.0
            )
        ), 0) AS daily_load
    FROM range r
    LEFT JOIN activities a
      ON a.start_date_local::DATE = r.day
    GROUP BY r.day
)
SELECT day, daily_load FROM load ORDER BY day;

-- CTL/ATL/TSB needs an iterative calc; expose as a UDF-style recursive CTE
-- (DuckDB supports recursive CTEs). This is used by the CLI `trends load` cmd.
CREATE OR REPLACE VIEW v_training_load AS
WITH RECURSIVE loaded AS (
    SELECT
        day,
        daily_load,
        ROW_NUMBER() OVER (ORDER BY day) AS rn
    FROM v_daily_load
),
walk AS (
    SELECT
        rn, day, daily_load,
        daily_load * 1.0 / 42.0 AS ctl,
        daily_load * 1.0 / 7.0  AS atl
    FROM loaded WHERE rn = 1
    UNION ALL
    SELECT
        l.rn, l.day, l.daily_load,
        w.ctl + (l.daily_load - w.ctl) / 42.0,
        w.atl + (l.daily_load - w.atl) / 7.0
    FROM loaded l
    JOIN walk w ON l.rn = w.rn + 1
)
SELECT
    day,
    ROUND(daily_load, 1) AS load,
    ROUND(ctl, 1) AS ctl_fitness,
    ROUND(atl, 1) AS atl_fatigue,
    ROUND(ctl - atl, 1) AS tsb_form
FROM walk
ORDER BY day;
