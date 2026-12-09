-- Scan compliance: how far from the parcel's location was it scanned?
-- A scan far from the stop is a proxy (not proof) for a status update made
-- remotely, e.g. "delivered" marked before reaching the customer.
-- {far_threshold} is in the units geo_dist returns (see data-quality report).
CREATE OR REPLACE TABLE kpi_scan_compliance_courier AS
WITH scans AS (
    SELECT city_code, courier_id, region_id, 'pickup' AS scan_type, scan_distance FROM clean_pickup   WHERE dq_ok AND scan_distance IS NOT NULL
    UNION ALL
    SELECT city_code, courier_id, region_id, 'delivery',             scan_distance FROM clean_delivery WHERE dq_ok AND scan_distance IS NOT NULL
)
SELECT
    city_code, courier_id, scan_type,
    MODE(region_id)                                           AS main_region,
    COUNT(*)                                                  AS scans,
    MEDIAN(scan_distance)                                     AS median_scan_distance,
    QUANTILE_CONT(scan_distance, 0.9)                         AS p90_scan_distance,
    AVG((scan_distance > {far_threshold})::INT)               AS far_scan_rate
FROM scans
GROUP BY ALL;

CREATE OR REPLACE TABLE kpi_scan_distance_bands AS
WITH scans AS (
    SELECT city_code, 'pickup' AS scan_type, scan_distance FROM clean_pickup   WHERE dq_ok AND scan_distance IS NOT NULL
    UNION ALL
    SELECT city_code, 'delivery',            scan_distance FROM clean_delivery WHERE dq_ok AND scan_distance IS NOT NULL
)
SELECT
    city_code, scan_type,
    CASE
        WHEN scan_distance <= 50   THEN '1) 0-50'
        WHEN scan_distance <= 200  THEN '2) 50-200'
        WHEN scan_distance <= 500  THEN '3) 200-500'
        WHEN scan_distance <= 1000 THEN '4) 500-1000'
        WHEN scan_distance <= 5000 THEN '5) 1000-5000'
        ELSE '6) 5000+'
    END AS distance_band,
    COUNT(*) AS scans
FROM scans
GROUP BY ALL
ORDER BY city_code, scan_type, distance_band;
