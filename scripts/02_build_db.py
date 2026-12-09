"""Load raw LaDe CSVs into DuckDB, build typed clean tables, and write a
data-quality report.

Usage:  python scripts/02_build_db.py --city cq [--year 2022]
        python scripts/02_build_db.py --city test --raw-dir tests/fixtures --db data/test.duckdb
"""
import argparse
from datetime import datetime
from pathlib import Path

import duckdb

from config import CITIES, DATA_RAW, DB_PATH, DEFAULT_YEAR, REPORTS, SQL_DIR

# Distance between the parcel's stop location and where the courier scanned it.
# Uses metres (haversine) when both points look like lng/lat degrees, otherwise
# the straight-line distance in the dataset's own projected units.
GEO_MACRO = """
CREATE OR REPLACE MACRO geo_dist(lng1, lat1, lng2, lat2) AS
    CASE
        WHEN lng1 IS NULL OR lat1 IS NULL OR lng2 IS NULL OR lat2 IS NULL THEN NULL
        WHEN abs(lng1) <= 180 AND abs(lat1) <= 90 AND abs(lng2) <= 180 AND abs(lat2) <= 90 THEN
            2 * 6371000 * asin(sqrt(
                pow(sin(radians(lat2 - lat1) / 2), 2)
                + cos(radians(lat1)) * cos(radians(lat2)) * pow(sin(radians(lng2 - lng1) / 2), 2)))
        ELSE sqrt(pow(lng2 - lng1, 2) + pow(lat2 - lat1, 2))
    END;
"""


def load_raw(con, kind: str, csv_path: Path, city: str) -> int:
    table = f"raw_{kind}"
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {table} AS
        SELECT *, ''::VARCHAR AS city_code
        FROM read_csv(?, all_varchar = true, header = true) LIMIT 0
    """, [str(csv_path)])
    con.execute(f"DELETE FROM {table} WHERE city_code = ?", [city])
    # Delivery files call the id order_id while the dataset card says package_id.
    cols = [r[0] for r in con.execute(
        "SELECT column_name FROM (DESCRIBE SELECT * FROM read_csv(?, all_varchar = true, header = true))",
        [str(csv_path)]).fetchall()]
    select = ", ".join(f'"{c}" AS package_id' if c == "order_id" else f'"{c}"' for c in cols)
    existing = [r[0] for r in con.execute(f"DESCRIBE {table}").fetchall()]
    if "order_id" in existing:
        con.execute(f'ALTER TABLE {table} RENAME COLUMN order_id TO package_id')
    con.execute(f"""
        INSERT INTO {table} BY NAME
        SELECT {select}, ? AS city_code
        FROM read_csv(?, all_varchar = true, header = true)
    """, [city, str(csv_path)])
    return con.execute(f"SELECT COUNT(*) FROM {table} WHERE city_code = ?", [city]).fetchone()[0]


def run_sql_file(con, path: Path, **params) -> None:
    con.execute(path.read_text(encoding="utf-8").format(**params))


def dq_report(con, out: Path, year: int) -> None:
    lines = [
        "# Data-quality report",
        "",
        f"Generated {datetime.now():%Y-%m-%d %H:%M} by `scripts/02_build_db.py`. "
        f"Timestamps have no year in the source; parsed with year {year}.",
        "",
    ]
    for table in ("clean_pickup", "clean_delivery"):
        total, ok = con.execute(f"SELECT COUNT(*), COUNT(*) FILTER (dq_ok) FROM {table}").fetchone()
        lines += [f"## {table}", "",
                  f"- Rows: {total:,}",
                  f"- Rows passing checks: {ok:,} ({ok / total:.2%})" if total else "- Rows: 0", ""]
        reasons = con.execute(f"""
            SELECT dq_reason, COUNT(*) n FROM {table}
            WHERE dq_reason IS NOT NULL GROUP BY 1 ORDER BY n DESC""").fetchall()
        if reasons:
            lines += ["| Excluded because | Rows | Share |", "|---|---:|---:|"]
            lines += [f"| {r} | {n:,} | {n / total:.2%} |" for r, n in reasons]
            lines.append("")
        nulls = con.execute(f"""
            SELECT * FROM (SUMMARIZE {table})
            WHERE null_percentage > 0 ORDER BY null_percentage DESC""").df()
        if len(nulls):
            lines += ["Columns with missing values:", "", "| Column | Missing % |", "|---|---:|"]
            lines += [f"| {r.column_name} | {float(r.null_percentage):.2f}% |" for r in nulls.itertuples()]
            lines.append("")
        ts_col = "pickup_ts" if table == "clean_pickup" else "delivery_ts"
        lo, hi, days = con.execute(f"""
            SELECT MIN({ts_col}), MAX({ts_col}), COUNT(DISTINCT CAST({ts_col} AS DATE))
            FROM {table} WHERE dq_ok""").fetchone()
        lines += [f"Date range: {lo} to {hi} ({days} distinct days).", ""]
        gps = "pickup_gps" if table == "clean_pickup" else "delivery_gps"
        rng = con.execute(f"""
            SELECT MIN(lng), MAX(lng), MIN(lat), MAX(lat),
                   MIN({gps}_lng), MAX({gps}_lng), MIN({gps}_lat), MAX({gps}_lat)
            FROM {table}""").fetchone()
        lines += ["Coordinate ranges (to check units):", "",
                  f"- stop lng {rng[0]} to {rng[1]}, lat {rng[2]} to {rng[3]}",
                  f"- scan GPS lng {rng[4]} to {rng[5]}, lat {rng[6]} to {rng[7]}", ""]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", nargs="+", default=["cq"])
    ap.add_argument("--year", type=int, default=DEFAULT_YEAR)
    ap.add_argument("--raw-dir", type=Path, default=DATA_RAW)
    ap.add_argument("--db", type=Path, default=DB_PATH)
    args = ap.parse_args()

    con = duckdb.connect(str(args.db))
    con.execute(GEO_MACRO)
    for city in args.city:
        for kind in ("pickup", "delivery"):
            path = args.raw_dir / city / f"{kind}.csv"
            n = load_raw(con, kind, path, city)
            print(f"loaded {n:,} {kind} rows for {CITIES.get(city, city)}")

    for name in ("clean_pickup.sql", "clean_delivery.sql"):
        run_sql_file(con, SQL_DIR / "clean" / name, year=args.year)
        print(f"built {name[:-4]}")

    report = REPORTS / ("data_quality_report.md" if args.db == DB_PATH else "data_quality_report_test.md")
    dq_report(con, report, args.year)
    print(f"wrote {report.relative_to(report.parents[1])}")
    con.close()


if __name__ == "__main__":
    main()
