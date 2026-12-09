-- How does service quality change as a courier's daily workload grows?
-- Courier-days are binned by total tasks (pickups + deliveries).
-- Rates are pooled (sum of met / sum of pickups), not averages of averages.
CREATE OR REPLACE TABLE kpi_workload_curve AS
WITH binned AS (
    SELECT
        *,
        LEAST(FLOOR(total_tasks / {bin_width}) * {bin_width}, {bin_cap}) AS load_bin
    FROM kpi_courier_day
    WHERE total_tasks > 0
)
SELECT
    city_code,
    load_bin,
    CASE WHEN load_bin >= {bin_cap} THEN load_bin::INT || '+'
         ELSE load_bin::INT || '-' || (load_bin + {bin_width} - 1)::INT END AS load_band,
    COUNT(*)                                          AS courier_days,
    SUM(pickups)                                      AS pickups,
    SUM(pickups_sla_met) / NULLIF(SUM(pickups), 0)    AS pickup_sla_rate,
    SUM(deliveries_same_day) / NULLIF(SUM(deliveries), 0) AS same_day_rate,
    MEDIAN(median_delivery_min)                       AS median_delivery_min,
    MEDIAN(active_hours)                              AS median_active_hours,
    SUM(total_tasks) / NULLIF(SUM(active_hours), 0)   AS tasks_per_active_hour
FROM binned
GROUP BY ALL
ORDER BY city_code, load_bin;
