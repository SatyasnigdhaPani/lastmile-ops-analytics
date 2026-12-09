-- Daily KPIs per region, plus week-over-week change using window functions.
CREATE OR REPLACE TABLE kpi_region_day AS
WITH p AS (
    SELECT city_code, region_id, pickup_date AS day,
           COUNT(*)                               AS pickups,
           COUNT(*) FILTER (sla_status <> 'late') AS pickups_sla_met,
           COUNT(DISTINCT courier_id)             AS pickup_couriers
    FROM clean_pickup WHERE dq_ok GROUP BY ALL
),
d AS (
    SELECT city_code, region_id, delivery_date AS day,
           COUNT(*)                                        AS deliveries,
           COUNT(*) FILTER (same_day)                      AS deliveries_same_day,
           QUANTILE_CONT(accept_to_delivery_min, 0.5)      AS p50_delivery_min,
           QUANTILE_CONT(accept_to_delivery_min, 0.9)      AS p90_delivery_min,
           COUNT(DISTINCT courier_id)                      AS delivery_couriers
    FROM clean_delivery WHERE dq_ok GROUP BY ALL
),
joined AS (
    SELECT
        COALESCE(p.city_code, d.city_code) AS city_code,
        COALESCE(p.region_id, d.region_id) AS region_id,
        COALESCE(p.day, d.day)             AS day,
        COALESCE(p.pickups, 0)             AS pickups,
        COALESCE(p.pickups_sla_met, 0)     AS pickups_sla_met,
        COALESCE(d.deliveries, 0)          AS deliveries,
        COALESCE(d.deliveries_same_day, 0) AS deliveries_same_day,
        d.p50_delivery_min,
        d.p90_delivery_min,
        GREATEST(COALESCE(p.pickup_couriers, 0), COALESCE(d.delivery_couriers, 0)) AS active_couriers
    FROM p FULL OUTER JOIN d
      ON p.city_code = d.city_code AND p.region_id = d.region_id AND p.day = d.day
    -- the extract ends on the last pickup day (31 Oct); later delivery days
    -- only hold a few stragglers and would look like a fake collapse in volume
    WHERE COALESCE(p.day, d.day) <= (SELECT MAX(pickup_date) FROM clean_pickup WHERE dq_ok)
)
SELECT
    *,
    pickups + deliveries                                    AS total_parcels,
    pickups_sla_met / NULLIF(pickups, 0)                    AS pickup_sla_rate,
    deliveries_same_day / NULLIF(deliveries, 0)             AS same_day_rate,
    (pickups + deliveries) / NULLIF(active_couriers, 0)     AS parcels_per_courier,
    LAG(pickups + deliveries, 7) OVER w                     AS total_parcels_last_week,
    (pickups + deliveries) / NULLIF(LAG(pickups + deliveries, 7) OVER w, 0) - 1 AS wow_change
FROM joined
WINDOW w AS (PARTITION BY city_code, region_id ORDER BY day);
