-- One row per courier per working day: workload and service quality.
-- Pickup SLA is "met" when the parcel was picked up before the promised
-- window closed (early pickups count as met).
CREATE OR REPLACE TABLE kpi_courier_day AS
WITH p AS (
    SELECT
        city_code, courier_id, pickup_date AS work_date,
        COUNT(*)                                     AS pickups,
        COUNT(*) FILTER (sla_status <> 'late')       AS pickups_sla_met,
        COUNT(*) FILTER (sla_status = 'late')        AS pickups_late,
        COUNT(DISTINCT aoi_id)                       AS pickup_aois,
        MIN(pickup_ts)                               AS first_pickup,
        MAX(pickup_ts)                               AS last_pickup
    FROM clean_pickup
    WHERE dq_ok
    GROUP BY ALL
),
d AS (
    SELECT
        city_code, courier_id, delivery_date AS work_date,
        COUNT(*)                                     AS deliveries,
        COUNT(*) FILTER (same_day)                   AS deliveries_same_day,
        MEDIAN(accept_to_delivery_min)               AS median_delivery_min,
        COUNT(DISTINCT aoi_id)                       AS delivery_aois,
        MIN(delivery_ts)                             AS first_delivery,
        MAX(delivery_ts)                             AS last_delivery
    FROM clean_delivery
    WHERE dq_ok
    GROUP BY ALL
)
SELECT
    COALESCE(p.city_code, d.city_code)              AS city_code,
    COALESCE(p.courier_id, d.courier_id)            AS courier_id,
    COALESCE(p.work_date, d.work_date)              AS work_date,
    COALESCE(p.pickups, 0)                          AS pickups,
    COALESCE(p.pickups_sla_met, 0)                  AS pickups_sla_met,
    COALESCE(p.pickups_late, 0)                     AS pickups_late,
    COALESCE(d.deliveries, 0)                       AS deliveries,
    COALESCE(d.deliveries_same_day, 0)              AS deliveries_same_day,
    d.median_delivery_min,
    COALESCE(p.pickups, 0) + COALESCE(d.deliveries, 0) AS total_tasks,
    COALESCE(p.pickup_aois, 0) + COALESCE(d.delivery_aois, 0) AS aois_visited,
    -- span between the courier's first and last scan of the day
    (epoch(GREATEST(COALESCE(p.last_pickup, d.last_delivery), COALESCE(d.last_delivery, p.last_pickup)))
     - epoch(LEAST(COALESCE(p.first_pickup, d.first_delivery), COALESCE(d.first_delivery, p.first_pickup))))
        / 3600.0                                    AS active_hours,
    p.pickups_sla_met / NULLIF(p.pickups, 0)        AS pickup_sla_rate
FROM p
FULL OUTER JOIN d
    ON p.city_code = d.city_code AND p.courier_id = d.courier_id AND p.work_date = d.work_date;
