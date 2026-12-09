"""Generate the weekly courier scorecard as an Excel workbook.

Everything a manager would tweak is a live formula: change the SLA target or
the far-scan limit on the Settings sheet and the flags, ranks and summary
update without re-running Python.

Usage:  python scripts/04_excel_scorecard.py [--week 2022-W35] [--city cq]
"""
import argparse
from pathlib import Path

import duckdb
import xlsxwriter

from config import CITIES, DB_PATH, REPORTS

COURIER_WEEK_SQL = """
WITH cd AS (
    SELECT * FROM kpi_courier_day
    WHERE city_code = $city AND strftime(work_date, '%G-W%V') = $week
),
scans AS (
    -- this week's scans only; a far scan is more than 1 km from the address
    SELECT courier_id, AVG((scan_distance > 1000)::INT) AS far_scan_rate
    FROM (SELECT courier_id, scan_distance, pickup_date AS d FROM clean_pickup
          WHERE city_code = $city AND dq_ok AND scan_distance IS NOT NULL
          UNION ALL
          SELECT courier_id, scan_distance, delivery_date FROM clean_delivery
          WHERE city_code = $city AND dq_ok AND scan_distance IS NOT NULL)
    WHERE strftime(d, '%G-W%V') = $week
    GROUP BY courier_id
)
SELECT cd.courier_id,
       dc.home_region,
       COUNT(*)                      AS days_worked,
       SUM(cd.pickups)               AS pickups,
       SUM(cd.pickups_sla_met)       AS pickups_sla_met,
       SUM(cd.deliveries)            AS deliveries,
       SUM(cd.deliveries_same_day)   AS deliveries_same_day,
       ROUND(SUM(cd.active_hours), 1) AS active_hours,
       COALESCE(s.far_scan_rate, 0)  AS far_scan_rate
FROM cd
LEFT JOIN scans s USING (courier_id)
LEFT JOIN (SELECT courier_id, MODE(region_id) AS home_region
           FROM (SELECT courier_id, region_id FROM clean_pickup WHERE city_code = $city AND dq_ok
                 UNION ALL
                 SELECT courier_id, region_id FROM clean_delivery WHERE city_code = $city AND dq_ok)
           GROUP BY ALL) dc USING (courier_id)
GROUP BY cd.courier_id, dc.home_region, s.far_scan_rate
-- regular couriers only: 3+ working days and 30+ tasks in the week
HAVING COUNT(*) >= 3 AND SUM(cd.total_tasks) >= 30
ORDER BY SUM(cd.pickups) + SUM(cd.deliveries) DESC
"""

DAILY_SQL = """
SELECT work_date, courier_id, pickups, pickups_sla_met, deliveries, deliveries_same_day,
       total_tasks, ROUND(active_hours, 2) AS active_hours
FROM kpi_courier_day
WHERE city_code = $city AND strftime(work_date, '%G-W%V') = $week
ORDER BY work_date, courier_id
"""


def latest_full_week(con, city: str) -> str:
    return con.execute("""
        SELECT strftime(work_date, '%G-W%V') wk FROM kpi_courier_day
        WHERE city_code = $city GROUP BY wk HAVING COUNT(DISTINCT work_date) = 7
        ORDER BY wk DESC LIMIT 1""", {"city": city}).fetchone()[0]


def build(con, city: str, week: str, out: Path) -> None:
    couriers = con.execute(COURIER_WEEK_SQL, {"city": city, "week": week}).df()
    daily = con.execute(DAILY_SQL, {"city": city, "week": week}).df()
    n = len(couriers)

    wb = xlsxwriter.Workbook(str(out), {"use_future_functions": True})  # needed for RANK.EQ
    bg, panel, ink, mute = "#0B1020", "#141B34", "#E6ECFF", "#8B95C9"
    f = {
        "title": wb.add_format({"bold": True, "font_size": 20, "font_color": "#00E5FF", "bg_color": bg}),
        "sub": wb.add_format({"font_size": 10, "font_color": mute, "bg_color": bg}),
        "bg": wb.add_format({"bg_color": bg}),
        "card_label": wb.add_format({"font_size": 9, "font_color": mute, "bg_color": panel, "align": "center"}),
        "card_int": wb.add_format({"bold": True, "font_size": 20, "font_color": "#00E5FF", "bg_color": panel,
                                   "align": "center", "num_format": "#,##0"}),
        "card_pct": wb.add_format({"bold": True, "font_size": 20, "font_color": "#B388FF", "bg_color": panel,
                                   "align": "center", "num_format": "0.0%"}),
        "card_warn": wb.add_format({"bold": True, "font_size": 20, "font_color": "#FF4081", "bg_color": panel,
                                    "align": "center", "num_format": "#,##0"}),
        "head": wb.add_format({"bold": True, "font_color": "#0B1020", "bg_color": "#00E5FF", "border": 1,
                               "text_wrap": True, "valign": "vcenter", "align": "center"}),
        "int": wb.add_format({"num_format": "#,##0", "border": 1, "border_color": "#2A3366"}),
        "dec": wb.add_format({"num_format": "0.0", "border": 1, "border_color": "#2A3366"}),
        "pct": wb.add_format({"num_format": "0.0%", "border": 1, "border_color": "#2A3366"}),
        "txt": wb.add_format({"border": 1, "border_color": "#2A3366"}),
        "date": wb.add_format({"num_format": "yyyy-mm-dd"}),
        "input": wb.add_format({"bold": True, "bg_color": "#FFF3B0", "border": 2, "num_format": "0.0%"}),
        "label": wb.add_format({"bold": True}),
        "note": wb.add_format({"italic": True, "font_color": "#666666", "text_wrap": True}),
        "dtxt": wb.add_format({"bg_color": panel, "font_color": ink, "border": 1, "border_color": "#2A3366"}),
        "dint": wb.add_format({"bg_color": panel, "font_color": ink, "border": 1, "border_color": "#2A3366",
                               "num_format": "#,##0"}),
        "dpct": wb.add_format({"bg_color": panel, "font_color": ink, "border": 1, "border_color": "#2A3366",
                               "num_format": "0.0%"}),
        "red": wb.add_format({"bg_color": "#FFD6E0", "font_color": "#B00020", "bold": True}),
        "green": wb.add_format({"bg_color": "#D7F8E8", "font_color": "#006D3B"}),
    }

    # Create tabs in display order; formulas can point at tabs filled later.
    sm = wb.add_worksheet("Summary")
    sc = wb.add_worksheet("Courier Scorecard")
    dd = wb.add_worksheet("Daily Data")
    st = wb.add_worksheet("Settings")
    sm.activate()

    # --- Settings -----------------------------------------------------------
    st.set_column("A:A", 34)
    st.set_column("B:B", 14)
    st.set_column("C:C", 70)
    st.write("A1", "Scorecard settings", f["label"])
    st.write("A3", "Pickup SLA target")
    st.write("B3", 0.95, f["input"])
    st.write("C3", "Couriers below this pickup SLA are flagged for review.", f["note"])
    st.write("A4", "Max far-scan rate")
    st.write("B4", 0.20, f["input"])
    st.write("C4", "Share of the courier's scans this week made more than 1 km from the parcel's address.", f["note"])
    st.write("A6", "City")
    st.write("B6", CITIES.get(city, city))
    st.write("A7", "ISO week")
    st.write("B7", week)
    wb.define_name("SLA_Target", "=Settings!$B$3")
    wb.define_name("FarScan_Max", "=Settings!$B$4")

    # --- Courier scorecard --------------------------------------------------
    headers = ["Courier", "Home region", "Days worked", "Pickups", "Pickups on time", "Pickup SLA %",
               "Deliveries", "Same-day", "Same-day %", "Parcels / day", "Parcels / active hr",
               "Far-scan rate", "SLA rank", "Status"]
    widths = [10, 11, 10, 10, 11, 11, 11, 10, 11, 11, 12, 11, 9, 12]
    for c, (h, w) in enumerate(zip(headers, widths)):
        sc.write(0, c, h, f["head"])
        sc.set_column(c, c, w)
    sc.set_row(0, 32)
    first, last = 2, n + 1  # Excel row numbers of the data block
    for i, r in enumerate(couriers.itertuples(), start=1):
        x = i + 1  # Excel row number
        sc.write_number(i, 0, int(r.courier_id), f["txt"])
        sc.write(i, 1, "" if r.home_region is None else str(r.home_region), f["txt"])
        sc.write_number(i, 2, r.days_worked, f["int"])
        sc.write_number(i, 3, r.pickups, f["int"])
        sc.write_number(i, 4, r.pickups_sla_met, f["int"])
        sc.write_formula(i, 5, f'=IF(D{x}=0,"",E{x}/D{x})', f["pct"])
        sc.write_number(i, 6, r.deliveries, f["int"])
        sc.write_number(i, 7, r.deliveries_same_day, f["int"])
        sc.write_formula(i, 8, f'=IF(G{x}=0,"",H{x}/G{x})', f["pct"])
        sc.write_formula(i, 9, f"=(D{x}+G{x})/C{x}", f["dec"])
        sc.write_formula(i, 10, f'=IFERROR((D{x}+G{x})/{r.active_hours},"")', f["dec"])
        sc.write_number(i, 11, float(r.far_scan_rate), f["pct"])
        sc.write_formula(i, 12, f'=IF(F{x}="","",RANK.EQ(F{x},$F${first}:$F${last},0))', f["int"])
        sc.write_formula(
            i, 13,
            f'=IF(AND(F{x}<>"",F{x}<SLA_Target),"Review SLA",IF(L{x}>FarScan_Max,"Review scans","OK"))',
            f["txt"])
    sc.freeze_panes(1, 2)
    sc.autofilter(0, 0, n, len(headers) - 1)
    rng = lambda col: f"{col}{first}:{col}{last}"
    sc.conditional_format(rng("F"), {"type": "3_color_scale", "min_color": "#FF4081",
                                     "mid_color": "#FFD54F", "max_color": "#00E676"})
    sc.conditional_format(rng("I"), {"type": "data_bar", "bar_color": "#7C4DFF", "bar_solid": True})
    sc.conditional_format(rng("J"), {"type": "data_bar", "bar_color": "#00B8D4", "bar_solid": True})
    sc.conditional_format(rng("L"), {"type": "cell", "criteria": ">", "value": "FarScan_Max", "format": f["red"]})
    sc.conditional_format(rng("N"), {"type": "text", "criteria": "begins with", "value": "Review", "format": f["red"]})
    sc.conditional_format(rng("N"), {"type": "cell", "criteria": "==", "value": '"OK"', "format": f["green"]})

    # --- Daily data (for pivots) -------------------------------------------
    for c, col in enumerate(daily.columns):
        dd.write(0, c, col, f["head"])
        dd.set_column(c, c, 14)
    for i, row in enumerate(daily.itertuples(index=False), start=1):
        dd.write_datetime(i, 0, row.work_date.to_pydatetime(), f["date"])
        for c, v in enumerate(row[1:], start=1):
            dd.write_number(i, c, float(v))
    dd.add_table(0, 0, len(daily), len(daily.columns) - 1,
                 {"name": "DailyData", "style": "Table Style Medium 2",
                  "columns": [{"header": c} for c in daily.columns]})
    dd.freeze_panes(1, 0)

    # --- Summary (first tab) -----------------------------------------------
    for col in range(0, 12):
        sm.set_column(col, col, 15, f["bg"])
    for row in range(0, 40):
        sm.set_row(row, None, f["bg"])
    sm.set_landscape()
    sm.fit_to_pages(1, 0)
    sm.hide_gridlines(2)
    sm.write("B2", "Last-mile courier scorecard", f["title"])
    sm.write("B3", f"{CITIES.get(city, city)} · ISO week {week} · {n} regular couriers (3+ days, 30+ tasks) · "
                   "change targets on the Settings tab", f["sub"])
    S = "'Courier Scorecard'!"
    cards = [
        ("Parcels handled", f"=SUM({S}D{first}:D{last})+SUM({S}G{first}:G{last})", "card_int"),
        ("Pickup SLA", f"=SUM({S}E{first}:E{last})/SUM({S}D{first}:D{last})", "card_pct"),
        ("Same-day delivery", f"=SUM({S}H{first}:H{last})/MAX(1,SUM({S}G{first}:G{last}))", "card_pct"),
        ("Couriers to review", f'=COUNTIF({S}N{first}:N{last},"Review*")', "card_warn"),
    ]
    for k, (label, formula, fmt) in enumerate(cards):
        c = 1 + k * 2
        sm.merge_range(4, c, 4, c + 1, label, f["card_label"])
        sm.merge_range(5, c, 6, c + 1, "", f[fmt])
        sm.write_formula(5, c, formula, f[fmt])

    # Region roll-up with SUMIFS / COUNTIFS
    regions = sorted({str(r) for r in couriers.home_region.dropna()}, key=lambda v: int(v) if v.isdigit() else v)
    sm.write_row(9, 1, ["Home region", "Couriers", "Pickups", "Pickup SLA", "Deliveries", "Same-day %", "To review"],
                 f["head"])
    for j, reg in enumerate(regions):
        r = 10 + j
        x = r + 1
        sm.write_string(r, 1, reg, f["dtxt"])
        sm.write_formula(r, 2, f'=COUNTIFS({S}$B${first}:$B${last},B{x})', f["dint"])
        sm.write_formula(r, 3, f'=SUMIFS({S}$D${first}:$D${last},{S}$B${first}:$B${last},B{x})', f["dint"])
        sm.write_formula(r, 4, f'=IFERROR(SUMIFS({S}$E${first}:$E${last},{S}$B${first}:$B${last},B{x})/D{x},"")',
                         f["dpct"])
        sm.write_formula(r, 5, f'=SUMIFS({S}$G${first}:$G${last},{S}$B${first}:$B${last},B{x})', f["dint"])
        sm.write_formula(r, 6, f'=IFERROR(SUMIFS({S}$H${first}:$H${last},{S}$B${first}:$B${last},B{x})/F{x},"")',
                         f["dpct"])
        sm.write_formula(r, 7, f'=COUNTIFS({S}$B${first}:$B${last},B{x},{S}$N${first}:$N${last},"Review*")',
                         f["dint"])
    if regions:
        end = 10 + len(regions)
        sm.conditional_format(f"E11:E{end}", {"type": "3_color_scale", "min_color": "#FF4081",
                                              "mid_color": "#FFD54F", "max_color": "#00E676"})
        sm.conditional_format(f"D11:D{end}", {"type": "data_bar", "bar_color": "#00B8D4", "bar_solid": True})

        chart = wb.add_chart({"type": "column"})
        chart.add_series({"name": "Pickup SLA", "categories": ["Summary", 10, 1, end - 1, 1],
                          "values": ["Summary", 10, 4, end - 1, 4], "fill": {"color": "#7C4DFF"}})
        chart.set_title({"name": "Pickup SLA by home region", "name_font": {"color": "#E6ECFF", "size": 12}})
        chart.set_y_axis({"num_format": "0%", "num_font": {"color": "#8B95C9"},
                          "major_gridlines": {"visible": True, "line": {"color": "#2A3366"}}})
        chart.set_x_axis({"num_font": {"color": "#8B95C9"}, "name": "Region", "name_font": {"color": "#8B95C9"}})
        chart.set_legend({"none": True})
        chart.set_chartarea({"fill": {"color": "#141B34"}, "border": {"none": True}})
        chart.set_plotarea({"fill": {"color": "#141B34"}})
        sm.insert_chart(9, 9, chart, {"x_scale": 1.3, "y_scale": 1.2})

    wb.close()
    print(f"wrote {out} ({n} couriers, week {week})")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=DB_PATH)
    ap.add_argument("--city", default="cq")
    ap.add_argument("--week", help="ISO week like 2022-W35; default is the latest complete week")
    args = ap.parse_args()

    con = duckdb.connect(str(args.db), read_only=True)
    week = args.week or latest_full_week(con, args.city)
    REPORTS.mkdir(exist_ok=True)
    build(con, args.city, week, REPORTS / f"courier_scorecard_{args.city}_{week}.xlsx")
    con.close()


if __name__ == "__main__":
    main()
