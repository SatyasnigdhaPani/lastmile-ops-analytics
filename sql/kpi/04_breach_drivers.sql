-- Late-pickup rate cut by each candidate driver, stacked into one long table
-- so the dashboard and notebook can compare drivers side by side.
-- Time-of-day uses the hour the promised window OPENS, not the pickup hour:
-- late pickups happen later by definition, so pickup hour would be circular.
CREATE OR REPLACE TABLE kpi_breach_drivers AS
WITH base AS (
    SELECT
        p.city_code,
        p.sla_status = 'late' AS is_late,
        'Type ' || COALESCE(p.aoi_type, '?') AS aoi_type,
        'Region ' || p.region_id              AS region,
        p.window_start_hour,
        p.pickup_weekday,
        CASE
            WHEN p.booking_lead_min <= 5   THEN '1) Immediate (<=5 min)'
            WHEN p.booking_lead_min <= 120 THEN '2) Same slot (5 min-2 h)'
            ELSE '3) Scheduled (>2 h)'
        END AS lead_band,
        CASE
            WHEN cd.total_tasks < {load_q1} THEN '1) Light (<{load_q1})'
            WHEN cd.total_tasks < {load_q2} THEN '2) Normal ({load_q1}-{load_q2_m1})'
            WHEN cd.total_tasks < {load_q3} THEN '3) Busy ({load_q2}-{load_q3_m1})'
            ELSE '4) Overloaded ({load_q3}+)'
        END AS load_band
    FROM clean_pickup p
    JOIN kpi_courier_day cd
      ON cd.city_code = p.city_code AND cd.courier_id = p.courier_id AND cd.work_date = p.pickup_date
    WHERE p.dq_ok
),
long AS (
    SELECT city_code, 'AOI type'        AS driver, aoi_type                                  AS level, is_late FROM base UNION ALL
    SELECT city_code, 'Region',         region,                                                        is_late FROM base UNION ALL
    SELECT city_code, 'Window opens',   LPAD(window_start_hour::VARCHAR, 2, '0') || ':00',             is_late FROM base UNION ALL
    SELECT city_code, 'Weekday',        pickup_weekday,                                                is_late FROM base UNION ALL
    SELECT city_code, 'Booking lead',   lead_band,                                                     is_late FROM base UNION ALL
    SELECT city_code, 'Courier load',   load_band,                                                     is_late FROM base
)
SELECT
    city_code, driver, level,
    COUNT(*)                         AS pickups,
    COUNT(*) FILTER (is_late)        AS late_pickups,
    AVG(is_late::INT)                AS late_rate
FROM long
GROUP BY ALL
ORDER BY city_code, driver, level;
