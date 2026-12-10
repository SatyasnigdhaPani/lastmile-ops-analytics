"""Build KPI tables in DuckDB, flag anomalies, and export a star schema for
Power BI.

Usage:  python scripts/03_build_kpis.py [--db data/lade.duckdb] [--far-threshold 500]
"""
import argparse
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from config import DATA_PROCESSED, DB_PATH, SQL_DIR

# Load bands (tasks per courier per day) were set from the workload curve:
# SLA is flat up to ~35 tasks, then falls. far_threshold is in metres.
PARAMS = {
    "bin_width": 5, "bin_cap": 60, "far_threshold": 1000,
    "load_q1": 20, "load_q2": 35, "load_q2_m1": 34, "load_q3": 45, "load_q3_m1": 44,
}


def build_kpis(con, params: dict) -> None:
    for path in sorted((SQL_DIR / "kpi").glob("*.sql")):
        con.execute(path.read_text(encoding="utf-8").format(**params))
        print(f"built {path.stem}")


def flag_anomalies(con, window: int = 14, z_cut: float = 3.0) -> pd.DataFrame:
    """Rolling z-score on daily parcels and pickup SLA per region.

    Each day is compared with the previous `window` days only (shifted), so a
    spike does not hide itself by inflating its own baseline.

    The baseline spread has a floor, otherwise a region that sat at exactly
    100% SLA for two weeks would turn a 99.7% day into a huge z-score:
      - parcel counts: at least sqrt(mean), the natural noise of a count
      - SLA rate: at least 2 percentage points, and only days with 30+ pickups
    """
    df = con.execute("SELECT * FROM kpi_region_day ORDER BY city_code, region_id, day").df()
    out = []
    for metric in ("total_parcels", "pickup_sla_rate"):
        g = df.groupby(["city_code", "region_id"])[metric]
        base_mean = g.transform(lambda s: s.shift(1).rolling(window, min_periods=7).mean())
        base_std = g.transform(lambda s: s.shift(1).rolling(window, min_periods=7).std())
        if metric == "total_parcels":
            floor = np.sqrt(base_mean.clip(lower=1))
            eligible = df["total_parcels"].notna()
        else:
            floor = pd.Series(0.02, index=df.index)
            eligible = df["pickups"] >= 30
        spread = np.maximum(base_std.fillna(0), floor)
        z = ((df[metric] - base_mean) / spread).where(eligible)
        flagged = df.loc[z.abs() >= z_cut, ["city_code", "region_id", "day", metric]].copy()
        flagged = flagged.rename(columns={metric: "value"})
        flagged["metric"] = metric
        flagged["baseline"] = base_mean[flagged.index]
        flagged["z_score"] = z[flagged.index].astype(float)
        flagged["direction"] = flagged["z_score"].map(lambda v: "spike" if v > 0 else "drop")
        out.append(flagged)
    anomalies = pd.concat(out, ignore_index=True).sort_values(["day", "region_id"])
    con.register("anomalies_df", anomalies)
    con.execute("CREATE OR REPLACE TABLE kpi_anomalies AS SELECT * FROM anomalies_df")
    print(f"flagged {len(anomalies):,} anomalous region-days")
    return anomalies


RK = "city_code || '-' || region_id AS region_key"
CK = "city_code || '-' || courier_id AS courier_key"

EXPORTS = {
    # facts (slimmed to what the dashboard needs)
    "fact_pickup": f"""
        SELECT package_id, {RK}, {CK}, 'Type ' || aoi_type AS aoi_type,
               pickup_date AS date, pickup_hour AS hour, window_start_hour, sla_status,
               (sla_status <> 'late')::INT AS sla_met,
               round(accept_to_pickup_min, 1)  AS accept_to_pickup_min,
               round(minutes_past_window, 1)   AS minutes_past_window,
               round(window_length_min, 1)     AS window_length_min,
               round(scan_distance, 1)         AS scan_distance
        FROM clean_pickup WHERE dq_ok""",
    "fact_delivery": f"""
        SELECT package_id, {RK}, {CK}, 'Type ' || aoi_type AS aoi_type,
               delivery_date AS date, delivery_hour AS hour,
               same_day::INT AS same_day,
               round(accept_to_delivery_min, 1) AS accept_to_delivery_min,
               round(scan_distance, 1)          AS scan_distance
        FROM clean_delivery WHERE dq_ok""",
    "fact_courier_day": f"""
        SELECT {CK}, work_date AS date, pickups, pickups_sla_met, pickups_late, deliveries,
               deliveries_same_day, total_tasks, aois_visited, round(active_hours, 2) AS active_hours,
               round(median_delivery_min, 1) AS median_delivery_min,
               LEAST(FLOOR(total_tasks / 5) * 5, 60)::INT AS load_bin,
               CASE WHEN total_tasks >= 60 THEN '60+'
                    ELSE (FLOOR(total_tasks / 5) * 5)::INT || '-' || (FLOOR(total_tasks / 5) * 5 + 4)::INT
               END AS load_band
        FROM kpi_courier_day WHERE total_tasks > 0""",
    "fact_region_day": f"SELECT {RK}, day AS date, * EXCLUDE (city_code, region_id, day) FROM kpi_region_day",
    "fact_anomalies": f"SELECT {RK}, day::DATE AS date, metric, value, baseline, z_score, direction FROM kpi_anomalies",
    # small summary tables
    "agg_workload_curve": "SELECT * FROM kpi_workload_curve",
    "agg_breach_drivers": "SELECT * FROM kpi_breach_drivers",
    "agg_scan_distance_bands": "SELECT * FROM kpi_scan_distance_bands",
    # couriers with enough scans for their rate to mean something
    "agg_scan_compliance_courier": f"""
        SELECT {CK}, city_code || '-' || main_region AS region_key, scan_type, scans,
               round(median_scan_distance, 1) AS median_scan_distance,
               round(p90_scan_distance, 1) AS p90_scan_distance, far_scan_rate
        FROM kpi_scan_compliance_courier WHERE scans >= 200""",
    "agg_aoi_map": f"""
        SELECT {RK}, aoi_id, 'Type ' || aoi_type AS aoi_type,
               round(AVG(lat), 5) AS lat, round(AVG(lng), 5) AS lng,
               COUNT(*) AS pickups, AVG((sla_status <> 'late')::INT) AS pickup_sla_rate
        FROM clean_pickup WHERE dq_ok GROUP BY ALL HAVING COUNT(*) >= 20""",
    # dimensions
    "dim_date": """
        WITH bounds AS (
            SELECT MIN(day) lo, MAX(day) hi FROM kpi_region_day)
        SELECT d::DATE AS date, strftime(d, '%Y-%m') AS month, strftime(d, '%b') AS month_name,
               WEEKOFYEAR(d) AS week, date_trunc('week', d)::DATE AS week_start,
               DAYNAME(d) AS weekday, ISODOW(d) AS weekday_num,
               ISODOW(d) >= 6 AS is_weekend
        FROM bounds, generate_series(lo, hi, INTERVAL 1 DAY) t(d)""",
    "dim_region": f"""
        SELECT {RK}, city_code, ANY_VALUE(city) AS city, region_id,
               'Region ' || region_id AS region_name,
               round(AVG(lat), 5) AS lat, round(AVG(lng), 5) AS lng
        FROM (SELECT city_code, city, region_id, lat, lng FROM clean_pickup WHERE dq_ok
              UNION ALL
              SELECT city_code, city, region_id, lat, lng FROM clean_delivery WHERE dq_ok)
        GROUP BY ALL""",
    "dim_courier": f"""
        SELECT {CK}, city_code, courier_id,
               city_code || '-' || MODE(region_id) AS home_region_key,
               COUNT(*) AS parcels_handled
        FROM (SELECT city_code, courier_id, region_id FROM clean_pickup WHERE dq_ok
              UNION ALL
              SELECT city_code, courier_id, region_id FROM clean_delivery WHERE dq_ok)
        GROUP BY city_code, courier_id""",
    "dim_hour": "SELECT h AS hour, LPAD(h::VARCHAR, 2, '0') || ':00' AS hour_label FROM range(24) t(h)",
}


def export(con, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, query in EXPORTS.items():
        path = out_dir / f"{name}.csv"
        con.execute(f"COPY ({query}) TO '{path.as_posix()}' (HEADER, DELIMITER ',')")
        n = con.execute(f"SELECT COUNT(*) FROM ({query})").fetchone()[0]
        print(f"exported {name}.csv ({n:,} rows)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=DB_PATH)
    ap.add_argument("--out", type=Path, default=DATA_PROCESSED)
    ap.add_argument("--far-threshold", type=float, default=PARAMS["far_threshold"])
    args = ap.parse_args()

    con = duckdb.connect(str(args.db))
    build_kpis(con, {**PARAMS, "far_threshold": args.far_threshold})
    print("courier load bands: <20, 20-34, 35-44, 45+ tasks/day; far scan > "
          f"{args.far_threshold:g} m")
    flag_anomalies(con)
    export(con, args.out)
    con.close()


if __name__ == "__main__":
    main()
