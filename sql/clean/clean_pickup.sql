-- Typed, validated pickup table.
-- Every raw row is kept; dq_ok marks rows that pass the core checks, and
-- dq_reason says why a row failed. KPI queries filter on dq_ok.
CREATE OR REPLACE TABLE clean_pickup AS
WITH parsed AS (
    SELECT
        package_id,
        city_code,
        city,
        region_id,
        aoi_id,
        aoi_type,
        courier_id,
        TRY_CAST(lng AS DOUBLE)            AS lng,
        TRY_CAST(lat AS DOUBLE)            AS lat,
        TRY_STRPTIME('{year}-' || accept_time,       '%Y-%m-%d %H:%M:%S') AS accept_ts,
        TRY_STRPTIME('{year}-' || time_window_start, '%Y-%m-%d %H:%M:%S') AS window_start_ts,
        TRY_STRPTIME('{year}-' || time_window_end,   '%Y-%m-%d %H:%M:%S') AS window_end_ts,
        TRY_STRPTIME('{year}-' || pickup_time,       '%Y-%m-%d %H:%M:%S') AS pickup_ts,
        TRY_STRPTIME('{year}-' || pickup_gps_time,   '%Y-%m-%d %H:%M:%S') AS pickup_gps_ts,
        -- a few scans carry (0, 0) instead of a real fix: treat as missing
        CASE WHEN abs(TRY_CAST(pickup_gps_lng AS DOUBLE)) < 1 THEN NULL ELSE TRY_CAST(pickup_gps_lng AS DOUBLE) END AS pickup_gps_lng,
        CASE WHEN abs(TRY_CAST(pickup_gps_lng AS DOUBLE)) < 1 THEN NULL ELSE TRY_CAST(pickup_gps_lat AS DOUBLE) END AS pickup_gps_lat,
        ds,
        COUNT(*) OVER (PARTITION BY city_code, package_id) AS dup_count
    FROM raw_pickup
),
flagged AS (
    SELECT
        *,
        CASE
            WHEN dup_count > 1                       THEN 'duplicate_package'
            WHEN accept_ts IS NULL OR pickup_ts IS NULL THEN 'unparseable_time'
            WHEN window_start_ts IS NULL OR window_end_ts IS NULL THEN 'missing_window'
            WHEN window_end_ts < window_start_ts     THEN 'window_end_before_start'
            WHEN pickup_ts < accept_ts               THEN 'pickup_before_accept'
            WHEN epoch(pickup_ts) - epoch(accept_ts) > 3 * 86400 THEN 'accept_to_pickup_over_3d'
            ELSE NULL
        END AS dq_reason
    FROM parsed
)
SELECT
    * EXCLUDE (dup_count),
    dq_reason IS NULL                                          AS dq_ok,
    CAST(pickup_ts AS DATE)                                    AS pickup_date,
    HOUR(pickup_ts)                                            AS pickup_hour,
    DAYNAME(pickup_ts)                                         AS pickup_weekday,
    (epoch(pickup_ts) - epoch(accept_ts)) / 60.0               AS accept_to_pickup_min,
    (epoch(window_end_ts) - epoch(window_start_ts)) / 60.0     AS window_length_min,
    -- notice the courier had: minutes from accepting the job to the window opening
    (epoch(window_start_ts) - epoch(accept_ts)) / 60.0         AS booking_lead_min,
    HOUR(window_start_ts)                                      AS window_start_hour,
    -- positive = picked up after the promised window closed
    (epoch(pickup_ts) - epoch(window_end_ts)) / 60.0           AS minutes_past_window,
    CASE
        WHEN pickup_ts IS NULL OR window_end_ts IS NULL THEN NULL
        WHEN pickup_ts < window_start_ts THEN 'early'
        WHEN pickup_ts <= window_end_ts  THEN 'on_time'
        ELSE 'late'
    END                                                        AS sla_status,
    geo_dist(lng, lat, pickup_gps_lng, pickup_gps_lat)         AS scan_distance
FROM flagged;
