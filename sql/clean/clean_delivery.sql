-- Typed, validated delivery table. Same dq_ok / dq_reason pattern as pickups.
-- Delivery has no promised time window, so speed is measured as
-- accept -> delivered time and same-day completion.
CREATE OR REPLACE TABLE clean_delivery AS
WITH parsed AS (
    SELECT
        package_id,
        city_code,
        city,
        region_id,
        aoi_id,
        aoi_type,
        courier_id,
        TRY_CAST(lng AS DOUBLE)              AS lng,
        TRY_CAST(lat AS DOUBLE)              AS lat,
        TRY_STRPTIME('{year}-' || accept_time,       '%Y-%m-%d %H:%M:%S') AS accept_ts,
        TRY_STRPTIME('{year}-' || delivery_time,     '%Y-%m-%d %H:%M:%S') AS delivery_ts,
        TRY_STRPTIME('{year}-' || delivery_gps_time, '%Y-%m-%d %H:%M:%S') AS delivery_gps_ts,
        -- a few scans carry (0, 0) instead of a real fix: treat as missing
        CASE WHEN abs(TRY_CAST(delivery_gps_lng AS DOUBLE)) < 1 THEN NULL ELSE TRY_CAST(delivery_gps_lng AS DOUBLE) END AS delivery_gps_lng,
        CASE WHEN abs(TRY_CAST(delivery_gps_lng AS DOUBLE)) < 1 THEN NULL ELSE TRY_CAST(delivery_gps_lat AS DOUBLE) END AS delivery_gps_lat,
        ds,
        COUNT(*) OVER (PARTITION BY city_code, package_id) AS dup_count
    FROM raw_delivery
),
flagged AS (
    SELECT
        *,
        CASE
            WHEN dup_count > 1                           THEN 'duplicate_package'
            WHEN accept_ts IS NULL OR delivery_ts IS NULL THEN 'unparseable_time'
            WHEN delivery_ts < accept_ts                 THEN 'delivery_before_accept'
            WHEN epoch(delivery_ts) - epoch(accept_ts) > 3 * 86400 THEN 'accept_to_delivery_over_3d'
            ELSE NULL
        END AS dq_reason
    FROM parsed
)
SELECT
    * EXCLUDE (dup_count),
    dq_reason IS NULL                                AS dq_ok,
    CAST(delivery_ts AS DATE)                        AS delivery_date,
    HOUR(delivery_ts)                                AS delivery_hour,
    DAYNAME(delivery_ts)                             AS delivery_weekday,
    (epoch(delivery_ts) - epoch(accept_ts)) / 60.0   AS accept_to_delivery_min,
    CAST(delivery_ts AS DATE) = CAST(accept_ts AS DATE) AS same_day,
    geo_dist(lng, lat, delivery_gps_lng, delivery_gps_lat) AS scan_distance
FROM flagged;
