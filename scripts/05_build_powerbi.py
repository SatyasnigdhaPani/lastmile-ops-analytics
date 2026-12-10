"""Generate the Power BI dashboard as a Power BI Project (PBIP): a TMDL
semantic model plus a PBIR report, written as plain text files.

Open dashboard/LastMileControlTower.pbip in Power BI Desktop, then click
Refresh once to load the CSVs from data/processed.

Usage:  python scripts/05_build_powerbi.py [--data-folder D:/path/to/data/processed]
"""
import argparse
import json
import shutil
import uuid
from pathlib import Path

from config import DATA_PROCESSED, ROOT

NAME = "LastMileControlTower"
MT = "_Measures"  # "Measures" is a reserved table name in Power BI
OUT = ROOT / "dashboard"
SM = OUT / f"{NAME}.SemanticModel"
RP = OUT / f"{NAME}.Report"

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric"
V_VISUAL, V_PAGE, V_REPORT = "2.13.0", "2.1.0", "3.3.0"

# ---- palette (validated for colour-blind separation on the dark panel) ----
BG, PANEL, OUTSPACE, GRID = "#0B1020", "#141B34", "#070A14", "#2A3366"
TEXT, MUTED = "#E6ECFF", "#8B95C9"
CYAN, MAGENTA, AMBER, VIOLET, GREEN, ORANGE = "#1FA8E0", "#E8508F", "#CC9008", "#9D86F0", "#14A37F", "#EE6A2C"
NEON = {"cyan": "#00E5FF", "magenta": "#FF4FA3", "violet": "#B388FF", "lime": "#3DFFA2",
        "amber": "#FFC23D", "orange": "#FF8A3D"}


_tag_counter = 0


def lineage() -> str:
    """Deterministic ids, so re-running the script gives a clean git diff."""
    global _tag_counter
    _tag_counter += 1
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{NAME}/{_tag_counter}"))


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Power BI expects UTF-8 without BOM, CRLF line endings
    path.write_bytes(text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))


def write_json(path: Path, obj) -> None:
    write(path, json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


# =========================================================================
# Semantic model (TMDL)
# =========================================================================
# (csv name, columns: [(name, tmdl dataType, M type, extra props)])
T_STR, T_INT, T_DBL, T_DATE, T_BOOL = "string", "int64", "double", "dateTime", "boolean"
M_TYPES = {T_STR: "type text", T_INT: "Int64.Type", T_DBL: "type number", T_DATE: "type date", T_BOOL: "type logical"}

TABLES = {
    "dim_date": [("date", T_DATE, {"formatString": "dd mmm yyyy", "isKey": True}),
                 ("month", T_STR, {}), ("month_name", T_STR, {"sortByColumn": "month"}),
                 ("week", T_INT, {"summarizeBy": "none"}),
                 ("week_start", T_DATE, {"formatString": "dd mmm"}),
                 ("weekday", T_STR, {"sortByColumn": "weekday_num"}),
                 ("weekday_num", T_INT, {"summarizeBy": "none", "isHidden": True}),
                 ("is_weekend", T_BOOL, {})],
    "dim_region": [("region_key", T_STR, {"isKey": True, "isHidden": True}), ("city_code", T_STR, {"isHidden": True}),
                   ("city", T_STR, {}), ("region_id", T_INT, {"summarizeBy": "none"}),
                   ("region_name", T_STR, {"sortByColumn": "region_id"}),
                   ("lat", T_DBL, {"summarizeBy": "none", "dataCategory": "Latitude"}),
                   ("lng", T_DBL, {"summarizeBy": "none", "dataCategory": "Longitude"})],
    "dim_courier": [("courier_key", T_STR, {"isKey": True}), ("city_code", T_STR, {"isHidden": True}),
                    ("courier_id", T_INT, {"summarizeBy": "none"}), ("home_region_key", T_STR, {"isHidden": True}),
                    ("parcels_handled", T_INT, {})],
    "dim_hour": [("hour", T_INT, {"isKey": True, "summarizeBy": "none"}),
                 ("hour_label", T_STR, {"sortByColumn": "hour"})],
    "fact_pickup": [("package_id", T_STR, {"isHidden": True}), ("region_key", T_STR, {"isHidden": True}),
                    ("courier_key", T_STR, {"isHidden": True}), ("aoi_type", T_STR, {}),
                    ("date", T_DATE, {"isHidden": True}), ("hour", T_INT, {"isHidden": True, "summarizeBy": "none"}),
                    ("window_start_hour", T_INT, {"summarizeBy": "none"}), ("sla_status", T_STR, {}),
                    ("sla_met", T_INT, {"isHidden": True}), ("accept_to_pickup_min", T_DBL, {}),
                    ("minutes_past_window", T_DBL, {}), ("window_length_min", T_DBL, {"isHidden": True}),
                    ("scan_distance", T_DBL, {})],
    "fact_delivery": [("package_id", T_STR, {"isHidden": True}), ("region_key", T_STR, {"isHidden": True}),
                      ("courier_key", T_STR, {"isHidden": True}), ("aoi_type", T_STR, {}),
                      ("date", T_DATE, {"isHidden": True}), ("hour", T_INT, {"isHidden": True, "summarizeBy": "none"}),
                      ("same_day", T_INT, {"isHidden": True}), ("accept_to_delivery_min", T_DBL, {}),
                      ("scan_distance", T_DBL, {})],
    "fact_courier_day": [("courier_key", T_STR, {"isHidden": True}), ("date", T_DATE, {"isHidden": True}),
                         ("pickups", T_INT, {}), ("pickups_sla_met", T_INT, {}), ("pickups_late", T_INT, {}),
                         ("deliveries", T_INT, {}), ("deliveries_same_day", T_INT, {}), ("total_tasks", T_INT, {}),
                         ("aois_visited", T_INT, {}), ("active_hours", T_DBL, {}), ("median_delivery_min", T_DBL, {}),
                         ("load_bin", T_INT, {"summarizeBy": "none", "isHidden": True}),
                         ("load_band", T_STR, {"sortByColumn": "load_bin"})],
    "fact_region_day": [("region_key", T_STR, {"isHidden": True}), ("date", T_DATE, {"isHidden": True}),
                        ("pickups", T_INT, {}), ("pickups_sla_met", T_INT, {}), ("deliveries", T_INT, {}),
                        ("deliveries_same_day", T_INT, {}), ("p50_delivery_min", T_DBL, {}), ("p90_delivery_min", T_DBL, {}),
                        ("active_couriers", T_INT, {}), ("total_parcels", T_INT, {}), ("pickup_sla_rate", T_DBL, {}),
                        ("same_day_rate", T_DBL, {}), ("parcels_per_courier", T_DBL, {}),
                        ("total_parcels_last_week", T_INT, {}), ("wow_change", T_DBL, {})],
    "fact_anomalies": [("region_key", T_STR, {"isHidden": True}), ("date", T_DATE, {"isHidden": True}),
                       ("metric", T_STR, {}), ("value", T_DBL, {"formatString": "#,0.00"}),
                       ("baseline", T_DBL, {"formatString": "#,0.00"}), ("z_score", T_DBL, {"formatString": "0.0"}),
                       ("direction", T_STR, {})],
    "agg_scan_distance_bands": [("city_code", T_STR, {"isHidden": True}), ("scan_type", T_STR, {}),
                                ("distance_band", T_STR, {}), ("scans", T_INT, {})],
    "agg_scan_compliance_courier": [("courier_key", T_STR, {}), ("region_key", T_STR, {"isHidden": True}),
                                    ("scan_type", T_STR, {}), ("scans", T_INT, {}),
                                    ("median_scan_distance", T_DBL, {"formatString": "#,0"}),
                                    ("p90_scan_distance", T_DBL, {"formatString": "#,0"}),
                                    ("far_scan_rate", T_DBL, {"formatString": "0.0%"})],
    "agg_breach_drivers": [("city_code", T_STR, {"isHidden": True}), ("driver", T_STR, {}), ("level", T_STR, {}),
                           ("pickups", T_INT, {}), ("late_pickups", T_INT, {}),
                           ("late_rate", T_DBL, {"formatString": "0.0%"})],
}

RELATIONSHIPS = [  # (from table, from column, to table, to column)  many -> one
    ("fact_pickup", "date", "dim_date", "date"), ("fact_pickup", "region_key", "dim_region", "region_key"),
    ("fact_pickup", "courier_key", "dim_courier", "courier_key"), ("fact_pickup", "hour", "dim_hour", "hour"),
    ("fact_delivery", "date", "dim_date", "date"), ("fact_delivery", "region_key", "dim_region", "region_key"),
    ("fact_delivery", "courier_key", "dim_courier", "courier_key"), ("fact_delivery", "hour", "dim_hour", "hour"),
    ("fact_courier_day", "date", "dim_date", "date"), ("fact_courier_day", "courier_key", "dim_courier", "courier_key"),
    ("fact_region_day", "date", "dim_date", "date"), ("fact_region_day", "region_key", "dim_region", "region_key"),
    ("fact_anomalies", "date", "dim_date", "date"), ("fact_anomalies", "region_key", "dim_region", "region_key"),
    ("agg_scan_compliance_courier", "courier_key", "dim_courier", "courier_key"),
]

FAR_M = 1000  # far-scan threshold in metres
MEASURES = [  # (name, DAX, format, folder, description)
    ("Pickups", "COUNTROWS ( fact_pickup )", "#,0", "1 Volume", "Pickups that passed data-quality checks."),
    ("Deliveries", "COUNTROWS ( fact_delivery )", "#,0", "1 Volume", "Deliveries that passed data-quality checks."),
    ("Total Parcels", "[Pickups] + [Deliveries]", "#,0", "1 Volume", "Pickups plus deliveries."),
    ("Active Couriers", "DISTINCTCOUNT ( fact_courier_day[courier_key] )", "#,0", "1 Volume",
     "Couriers with at least one task in the selection."),
    ("Courier-days", "COUNTROWS ( fact_courier_day )", "#,0", "1 Volume", "Courier x working-day combinations."),
    ("Tasks per Courier-day", "DIVIDE ( SUM ( fact_courier_day[total_tasks] ), [Courier-days] )", "0.0", "1 Volume",
     "Average pickups + deliveries a courier handles per working day."),
    ("Late Pickups", 'CALCULATE ( [Pickups], fact_pickup[sla_status] = "late" )', "#,0", "2 Service",
     "Pickups made after the promised 2-hour window closed."),
    ("Pickup SLA %", "DIVIDE ( [Pickups] - [Late Pickups], [Pickups] )", "0.0%", "2 Service",
     "Share of pickups made before the promised window closed (early counts as met)."),
    ("Late Rate %", "DIVIDE ( [Late Pickups], [Pickups] )", "0.00%", "2 Service", "Share of pickups that were late."),
    ("Same-day Delivery %", "DIVIDE ( SUM ( fact_delivery[same_day] ), [Deliveries] )", "0.0%", "2 Service",
     "Share of deliveries completed on the day they were accepted."),
    ("Median Delivery (min)", "MEDIAN ( fact_delivery[accept_to_delivery_min] )", "#,0", "2 Service",
     "Median minutes from accept to delivered."),
    ("P90 Delivery (min)", "PERCENTILEX.INC ( fact_delivery, fact_delivery[accept_to_delivery_min], 0.9 )", "#,0",
     "2 Service", "90th percentile minutes from accept to delivered: the slow tail."),
    ("Late Rate by Load %", "DIVIDE ( SUM ( fact_courier_day[pickups_late] ), SUM ( fact_courier_day[pickups] ) )",
     "0.00%", "3 Workload", "Late-pickup rate computed from courier-day totals (use with load band)."),
    ("Overloaded Share of Late %",
     "VAR cap = [Selected Cap]\nRETURN\n    DIVIDE (\n"
     "        CALCULATE ( SUM ( fact_courier_day[pickups_late] ), fact_courier_day[total_tasks] > cap ),\n"
     "        SUM ( fact_courier_day[pickups_late] )\n    )", "0.0%", "3 Workload",
     "Share of all late pickups that happened on courier-days above the selected cap."),
    ("Selected Cap", "SELECTEDVALUE ( 'Daily Cap'[Daily Cap], 40 )", "0", "3 Workload",
     "Daily task cap chosen on the slicer (default 40)."),
    ("Overflow Tasks",
     "VAR cap = [Selected Cap]\nRETURN\n    SUMX (\n        FILTER ( fact_courier_day, fact_courier_day[total_tasks] > cap ),\n"
     "        fact_courier_day[total_tasks] - cap\n    )", "#,0", "3 Workload",
     "Tasks above the cap that would move to extra couriers."),
    ("Extra Couriers per Day",
     "DIVIDE ( DIVIDE ( [Overflow Tasks], 27 ), DISTINCTCOUNT ( fact_courier_day[date] ) )", "0.0", "3 Workload",
     "Average extra couriers needed per day if overflow goes to couriers loaded at a normal 27 tasks."),
    ("Peak Extra Couriers",
     "MAXX ( VALUES ( dim_date[date] ), DIVIDE ( [Overflow Tasks], 27 ) )", "0", "3 Workload",
     "Extra couriers needed on the busiest day in the selection."),
    ("Late Pickups Avoided",
     "VAR cap = [Selected Cap]\nVAR normalRate =\n    CALCULATE (\n        DIVIDE ( SUM ( fact_courier_day[pickups_late] ), SUM ( fact_courier_day[pickups] ) ),\n"
     "        fact_courier_day[total_tasks] >= 20,\n        fact_courier_day[total_tasks] <= 34\n    )\n"
     "VAR overloaded = FILTER ( fact_courier_day, fact_courier_day[total_tasks] > cap )\n"
     "RETURN\n    SUMX ( overloaded, fact_courier_day[pickups_late] )\n        - SUMX ( overloaded, fact_courier_day[pickups] ) * normalRate",
     "#,0", "3 Workload", "Late pickups that would not happen if overloaded courier-days ran at the normal-load late rate."),
    ("SLA with Cap %",
     "VAR p = SUM ( fact_courier_day[pickups] )\nVAR late = SUM ( fact_courier_day[pickups_late] )\n"
     "RETURN DIVIDE ( p - ( late - [Late Pickups Avoided] ), p )", "0.00%", "3 Workload",
     "Pickup SLA if the daily cap were enforced."),
    ("SLA Today %",
     "DIVIDE ( SUM ( fact_courier_day[pickups_sla_met] ), SUM ( fact_courier_day[pickups] ) )", "0.00%", "3 Workload",
     "Pickup SLA from courier-day totals (comparable with SLA with Cap %)."),
    ("Far Scans", f"CALCULATE ( COUNTROWS ( fact_delivery ), fact_delivery[scan_distance] > {FAR_M} )\n"
     f"    + CALCULATE ( COUNTROWS ( fact_pickup ), fact_pickup[scan_distance] > {FAR_M} )", "#,0", "4 Scans",
     "Scans made more than 1 km from the parcel's address."),
    ("Far Scan %", "DIVIDE (\n    [Far Scans],\n    COUNT ( fact_delivery[scan_distance] ) + COUNT ( fact_pickup[scan_distance] )\n)",
     "0.0%", "4 Scans", "Share of GPS-tagged scans made more than 1 km from the address."),
    ("Delivery Far Scan %",
     f"DIVIDE (\n    CALCULATE ( COUNTROWS ( fact_delivery ), fact_delivery[scan_distance] > {FAR_M} ),\n"
     "    COUNT ( fact_delivery[scan_distance] )\n)", "0.0%", "4 Scans", "Far-scan share for delivery scans."),
    ("Pickup Far Scan %",
     f"DIVIDE (\n    CALCULATE ( COUNTROWS ( fact_pickup ), fact_pickup[scan_distance] > {FAR_M} ),\n"
     "    COUNT ( fact_pickup[scan_distance] )\n)", "0.0%", "4 Scans", "Far-scan share for pickup scans."),
    ("Scans", "SUM ( agg_scan_distance_bands[scans] )", "#,0", "4 Scans", "Scans in each distance band."),
    ("Anomalies", "COUNTROWS ( fact_anomalies )", "#,0", "5 Anomalies", "Region-days flagged by the rolling z-score."),
    ("SLA Drop Alerts",
     'CALCULATE ( [Anomalies], fact_anomalies[metric] = "pickup_sla_rate", fact_anomalies[direction] = "drop" )',
     "#,0", "5 Anomalies", "Region-days where pickup SLA fell 3+ standard deviations below its 14-day norm."),
    ("Volume Spikes",
     'CALCULATE ( [Anomalies], fact_anomalies[metric] = "total_parcels", fact_anomalies[direction] = "spike" )',
     "#,0", "5 Anomalies", "Region-days with unusually high parcel volume."),
    ("Driver Late Rate %", "DIVIDE ( SUM ( agg_breach_drivers[late_pickups] ), SUM ( agg_breach_drivers[pickups] ) )",
     "0.00%", "2 Service", "Late rate for one level of a breach driver."),
]


def tmdl_props(indent: str, props: dict) -> str:
    out = []
    for k, v in props.items():
        if k in ("isKey", "isHidden"):
            if v:
                out.append(f"{indent}{k}")
        else:
            out.append(f"{indent}{k}: {v}")
    return "\n".join(out)


def tmdl_name(name: str) -> str:
    return name if name.replace("_", "").isalnum() else f"'{name}'"


def tmdl_expr(expr: str, indent: str) -> str:
    """Multi-line expression body, indented one level deeper than the object."""
    lines = expr.split("\n")
    if len(lines) == 1:
        return f" {lines[0]}"
    return "\n" + "\n".join(f"{indent}{line}" for line in lines)


def csv_table(name: str, cols) -> str:
    out = [f"table {name}", f"\tlineageTag: {lineage()}", ""]
    for col, dtype, extra in cols:
        props = {"dataType": dtype}
        props.update({k: v for k, v in extra.items() if k not in ("isKey", "isHidden", "sortByColumn")})
        if extra.get("isHidden"):
            props["isHidden"] = True
        if extra.get("isKey"):
            props["isKey"] = True
        if dtype in (T_INT, T_DBL) and "summarizeBy" not in props:
            props["summarizeBy"] = "sum"
        props.setdefault("summarizeBy", "none")
        if dtype == T_DATE:
            props.setdefault("formatString", "dd mmm yyyy")
        if dtype == T_DBL:
            props.setdefault("formatString", "#,0.0")
        if dtype == T_INT:
            props.setdefault("formatString", "0")
        props["lineageTag"] = lineage()
        props["sourceColumn"] = col
        if "sortByColumn" in extra:
            props["sortByColumn"] = extra["sortByColumn"]
        out.append(f"\tcolumn {col}")
        out.append(tmdl_props("\t\t", props))
        out.append("")
        out.append("\t\tannotation SummarizationSetBy = Automatic")
        out.append("")
    types = ", ".join(f'{{"{c}", {M_TYPES[t]}}}' for c, t, _ in cols)
    m = (f'let\n    Source = Csv.Document(File.Contents(DataFolder & "{name}.csv"), '
         f'[Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),\n'
         f'    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),\n'
         f'    Typed = Table.TransformColumnTypes(Promoted, {{{types}}}, "en-US")\nin\n    Typed')
    out.append(f"\tpartition {name} = m")
    out.append("\t\tmode: import")
    out.append("\t\tsource =" + tmdl_expr(m, "\t\t\t\t"))
    out.append("")
    out.append("\tannotation PBI_ResultType = Table")
    out.append("")
    return "\n".join(out)


def measures_table() -> str:
    out = [f"table {MT}", f"\tlineageTag: {lineage()}", ""]
    for name, dax, fmt, folder, desc in MEASURES:
        out.append(f"\t/// {desc}")
        out.append(f"\tmeasure {tmdl_name(name)} =" + tmdl_expr(dax, "\t\t\t"))
        out.append(f"\t\tformatString: {fmt}")
        out.append(f"\t\tdisplayFolder: {folder}")
        out.append(f"\t\tlineageTag: {lineage()}")
        out.append("")
    out += ["\tcolumn Value", "\t\tdataType: double", "\t\tisHidden", f"\t\tlineageTag: {lineage()}",
            "\t\tsummarizeBy: none", "\t\tsourceColumn: Value", "", "\t\tannotation SummarizationSetBy = Automatic", "",
            f"\tpartition {MT} = m", "\t\tmode: import",
            "\t\tsource = #table(type table [Value = number], {})", "",
            "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(out)


def cap_table() -> str:
    m = "let\n    Source = Table.FromColumns({List.Numbers(25, 8, 5)}, type table [Daily Cap = Int64.Type])\nin\n    Source"
    return "\n".join([
        "table 'Daily Cap'", f"\tlineageTag: {lineage()}", "",
        "\tcolumn 'Daily Cap'", "\t\tdataType: int64", "\t\tformatString: 0", f"\t\tlineageTag: {lineage()}",
        "\t\tsummarizeBy: none", "\t\tsourceColumn: Daily Cap", "", "\t\tannotation SummarizationSetBy = User", "",
        "\tpartition 'Daily Cap' = m", "\t\tmode: import", "\t\tsource =" + tmdl_expr(m, "\t\t\t\t"), "",
        "\tannotation PBI_ResultType = Table", ""])


def build_model(data_folder: str) -> None:
    if SM.exists():
        shutil.rmtree(SM)
    d = SM / "definition"
    write_json(SM / "definition.pbism", {
        "$schema": f"{SCHEMA}/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2", "settings": {}})
    write(d / "database.tmdl", "database\n\tcompatibilityLevel: 1601\n\n")
    names = list(TABLES) + [MT, "Daily Cap"]
    order = json.dumps(["DataFolder"] + names)
    refs = "\n".join(f"ref table {tmdl_name(n)}" for n in names)
    write(d / "model.tmdl", (
        "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
        "\tsourceQueryCulture: en-US\n\tdataAccessOptions\n"
        "\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\n"
        f"annotation PBI_QueryOrder = {order}\n\nannotation __PBI_TimeIntelligenceEnabled = 0\n\n"
        f"annotation PBIDesktopVersion = 2.160.1233.0\n\n{refs}\n\n"))
    folder = data_folder.replace("/", "\\").rstrip("\\") + "\\"
    write(d / "expressions.tmdl", (
        f'/// Folder holding the CSVs produced by scripts/03_build_kpis.py\n'
        f'expression DataFolder = "{folder}" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]\n'
        f"\tlineageTag: {lineage()}\n\n\tannotation PBI_ResultType = Text\n\n\tannotation PBI_NavigationStepName = Navigation\n\n"))
    for name, cols in TABLES.items():
        write(d / "tables" / f"{name}.tmdl", csv_table(name, cols))
    write(d / "tables" / f"{MT}.tmdl", measures_table())
    write(d / "tables" / "Daily Cap.tmdl", cap_table())
    rel = []
    for ft, fc, tt, tc in RELATIONSHIPS:
        rel += [f"relationship {lineage()}", f"\tfromColumn: {ft}.{fc}", f"\ttoColumn: {tt}.{tc}", ""]
    write(d / "relationships.tmdl", "\n".join(rel))


# =========================================================================
# Report (PBIR)
# =========================================================================
def lit(v):
    if isinstance(v, bool):
        s = "true" if v else "false"
    elif isinstance(v, (int, float)):
        s = f"{v}D" if isinstance(v, float) else f"{v}L"
    else:
        s = "'" + str(v).replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": s}}}


def color(hex_):
    return {"solid": {"color": lit(hex_)}}


def measure(name, table=None):
    table = table or MT
    return {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def column(table, name):
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def agg_sum(table, name):
    return {"Aggregation": {"Expression": column(table, name), "Function": 0}}


def proj(field, display=None):
    kind = next(iter(field))
    if kind == "Aggregation":
        inner = field["Aggregation"]["Expression"]["Column"]
        ref = f"Sum({inner['Expression']['SourceRef']['Entity']}.{inner['Property']})"
        native = f"Sum of {inner['Property']}"
    else:
        ref = f"{field[kind]['Expression']['SourceRef']['Entity']}.{field[kind]['Property']}"
        native = field[kind]["Property"]
    p = {"field": field, "queryRef": ref, "nativeQueryRef": native}
    if display:
        p["displayName"] = display
    return p


def container(title=None, accent=None, subtitle=None, shadow=True):
    o = {}
    if title:
        o["title"] = [{"properties": {"show": lit(True), "text": lit(title), "fontColor": color(TEXT),
                                      "fontSize": lit(11.0), "fontFamily": lit("Segoe UI Semibold")}}]
    else:
        o["title"] = [{"properties": {"show": lit(False)}}]
    if subtitle:
        o["subTitle"] = [{"properties": {"show": lit(True), "text": lit(subtitle), "fontColor": color(MUTED),
                                         "fontSize": lit(9.0)}}]
    if accent:
        o["border"] = [{"properties": {"show": lit(True), "color": color(accent), "radius": lit(14.0),
                                       "width": lit(1.0)}}]
        if shadow:
            o["dropShadow"] = [{"properties": {"show": lit(True), "color": color(accent), "position": lit("Outer"),
                                               "preset": lit("Custom"), "shadowBlur": lit(16.0),
                                               "shadowDistance": lit(0.0), "shadowSpread": lit(1.0),
                                               "transparency": lit(55.0)}}]
    return o


class Page:
    def __init__(self, name, display):
        self.name, self.display, self.visuals = name, display, []

    def add(self, vname, vtype, x, y, w, h, query=None, objects=None, cobjects=None, sort=None, extra=None):
        visual = {"visualType": vtype}
        if query:
            visual["query"] = {"queryState": {role: {"projections": projs} for role, projs in query.items()}}
            if sort:
                visual["query"]["sortDefinition"] = {"sort": sort, "isDefaultSort": False}
        if objects:
            visual["objects"] = objects
        if cobjects is not None:
            visual["visualContainerObjects"] = cobjects
        visual["drillFilterOtherVisuals"] = True
        if extra:
            visual.update(extra)
        self.visuals.append({
            "$schema": f"{SCHEMA}/item/report/definition/visualContainer/{V_VISUAL}/schema.json",
            "name": vname,
            "position": {"x": x, "y": y, "z": len(self.visuals) * 1000, "height": h, "width": w,
                         "tabOrder": len(self.visuals) * 1000},
            "visual": visual})


# ---- reusable visual builders ---------------------------------------------
def header(p: Page, title, subtitle):
    paragraphs = [
        {"textRuns": [{"value": title, "textStyle": {"fontFamily": "Segoe UI Black", "fontSize": "20pt",
                                                     "color": NEON["cyan"]}}]},
        {"textRuns": [{"value": subtitle, "textStyle": {"fontFamily": "Segoe UI", "fontSize": "10pt",
                                                        "color": MUTED}}]},
    ]
    p.add(f"{p.name}_header", "textbox", 16, 8, 760, 66,
          objects={"general": [{"properties": {"paragraphs": paragraphs}}]},
          cobjects={"background": [{"properties": {"show": lit(False)}}],
                    "border": [{"properties": {"show": lit(False)}}],
                    "dropShadow": [{"properties": {"show": lit(False)}}]})
    p.add(f"{p.name}_nav", "pageNavigator", 790, 18, 474, 44,
          cobjects={"background": [{"properties": {"show": lit(False)}}],
                    "border": [{"properties": {"show": lit(False)}}],
                    "dropShadow": [{"properties": {"show": lit(False)}}]})


def card(p: Page, vname, mname, label, x, y, w=196, h=96, accent=NEON["cyan"]):
    p.add(vname, "card", x, y, w, h,
          query={"Values": [proj(measure(mname), label)]},
          objects={"labels": [{"properties": {"color": color(accent), "fontSize": lit(24.0),
                                              "fontFamily": lit("Segoe UI Semibold")}}],
                   "categoryLabels": [{"properties": {"show": lit(True), "color": color(MUTED),
                                                      "fontSize": lit(9.0)}}]},
          cobjects=container(accent=accent))


def slicer(p: Page, vname, field, title, x, y, w, h, mode="Dropdown", sync=None):
    objects = {"data": [{"properties": {"mode": lit(mode)}}],
               "header": [{"properties": {"show": lit(True), "text": lit(title), "fontColor": color(MUTED),
                                          "fontSize": lit(9.0)}}],
               "items": [{"properties": {"fontColor": color(TEXT), "background": color(PANEL)}}]}
    p.add(vname, "slicer", x, y, w, h, query={"Values": [proj(field)]}, objects=objects,
          cobjects=container(accent=GRID, shadow=False),
          extra={"syncGroup": {"groupName": sync, "fieldChanges": True, "filterChanges": True}} if sync else None)


def page_filters(p: Page, y=84):
    slicer(p, f"{p.name}_date", column("dim_date", "date"), "Date range", 16, y, 300, 64, mode="Between", sync="date")
    slicer(p, f"{p.name}_region", column("dim_region", "region_name"), "Region", 328, y, 170, 64, sync="region")


def line(p, vname, cat, ys, title, x, y, w, h, colors, subtitle=None):
    objects = {"dataPoint": [{"properties": {"fill": color(c)}, "selector": {"metadata": proj_ref(f)}}
                             for f, c in zip(ys, colors)],
               "lineStyles": [{"properties": {"strokeWidth": lit(2.0)}}],
               "valueAxis": [{"properties": {"gridlineColor": color(GRID), "labelColor": color(MUTED)}}],
               "categoryAxis": [{"properties": {"labelColor": color(MUTED)}}],
               "legend": [{"properties": {"show": lit(len(ys) > 1), "position": lit("TopLeft"),
                                          "labelColor": color(TEXT)}}]}
    p.add(vname, "lineChart", x, y, w, h, query={"Category": [proj(cat)], "Y": [proj(f) for f in ys]},
          objects=objects, cobjects=container(title, accent=GRID, subtitle=subtitle, shadow=False))


def bars(p, vname, vtype, cat, y_field, title, x, y, w, h, fill, subtitle=None, sort_desc=True, labels=True):
    objects = {"dataPoint": [{"properties": {"fill": color(fill)}}],
               "labels": [{"properties": {"show": lit(labels), "color": color(TEXT), "fontSize": lit(8.0)}}],
               "valueAxis": [{"properties": {"gridlineColor": color(GRID), "labelColor": color(MUTED)}}],
               "categoryAxis": [{"properties": {"labelColor": color(MUTED)}}]}
    sort = [{"field": y_field, "direction": "Descending"}] if sort_desc else None
    p.add(vname, vtype, x, y, w, h, query={"Category": [proj(cat)], "Y": [proj(y_field)]},
          objects=objects, cobjects=container(title, accent=GRID, subtitle=subtitle, shadow=False), sort=sort)


def proj_ref(field):
    return proj(field)["queryRef"]


# ---- pages -----------------------------------------------------------------
def build_pages():
    pages = []

    # 1. Control tower -------------------------------------------------------
    p = Page("control_tower", "Control Tower")
    header(p, "LAST-MILE CONTROL TOWER", "Chongqing · 2.1M parcels · May–Oct 2022 · real courier data (Cainiao LaDe)")
    page_filters(p)
    slicer(p, "ct_aoi", column("fact_pickup", "aoi_type"), "Area type", 510, 84, 150, 64)
    kpis = [("ct_k1", "Total Parcels", "Parcels", NEON["cyan"]),
            ("ct_k2", "Pickup SLA %", "Pickup SLA", NEON["lime"]),
            ("ct_k3", "Late Pickups", "Late pickups", NEON["magenta"]),
            ("ct_k4", "Same-day Delivery %", "Same-day delivery", NEON["violet"]),
            ("ct_k5", "Tasks per Courier-day", "Tasks / courier-day", NEON["amber"]),
            ("ct_k6", "Far Scan %", "Far scans (>1 km)", NEON["orange"])]
    for i, (vn, m, lab, acc) in enumerate(kpis):
        card(p, vn, m, lab, 16 + i * 210, 160, 198, 92, acc)
    line(p, "ct_trend", column("dim_date", "date"), [measure("Pickups"), measure("Deliveries")],
         "Parcels per day", 16, 266, 760, 230, [CYAN, MAGENTA],
         subtitle="Deliveries double from 13 Oct: peak season")
    bars(p, "ct_region", "clusteredBarChart", column("dim_region", "region_name"), measure("Late Rate %"),
         "Late-pickup rate by region", 788, 266, 476, 440, MAGENTA,
         subtitle="Click a bar to filter the whole page")
    bars(p, "ct_slot", "clusteredColumnChart", column("fact_pickup", "window_start_hour"), measure("Late Rate %"),
         "Late rate by the hour the pickup window opens", 16, 508, 760, 198, VIOLET, sort_desc=False,
         subtitle="The 09:00 window breaks most often")
    pages.append(p)

    # 2. Workload & capacity ------------------------------------------------
    p = Page("workload", "Workload & Capacity")
    header(p, "WORKLOAD & CAPACITY", "When does a courier's daily load start breaking pickup promises?")
    page_filters(p)
    slicer(p, "wl_cap", column("Daily Cap", "Daily Cap"), "What-if: daily task cap per courier", 510, 84, 300, 64,
           mode="Dropdown")
    wk = [("wl_k1", "SLA Today %", "Pickup SLA today", NEON["cyan"]),
          ("wl_k2", "SLA with Cap %", "Pickup SLA with cap", NEON["lime"]),
          ("wl_k3", "Late Pickups Avoided", "Late pickups avoided", NEON["magenta"]),
          ("wl_k4", "Overloaded Share of Late %", "Late pickups from over-cap days", NEON["orange"]),
          ("wl_k5", "Extra Couriers per Day", "Extra couriers / day", NEON["violet"]),
          ("wl_k6", "Peak Extra Couriers", "Extra couriers, busiest day", NEON["amber"])]
    for i, (vn, m, lab, acc) in enumerate(wk):
        card(p, vn, m, lab, 16 + i * 210, 160, 198, 92, acc)
    lc = {"Category": [proj(column("fact_courier_day", "load_band"))], "Y": [proj(measure("Late Rate by Load %"))]}
    p.add("wl_curve", "lineChart", 16, 266, 760, 300, query=lc,
          sort=[{"field": column("fact_courier_day", "load_band"), "direction": "Ascending"}],
          objects={"dataPoint": [{"properties": {"fill": color(MAGENTA)}}],
                   "lineStyles": [{"properties": {"strokeWidth": lit(3.0), "showMarker": lit(True)}}],
                   "labels": [{"properties": {"show": lit(True), "color": color(TEXT), "fontSize": lit(8.0)}}],
                   "valueAxis": [{"properties": {"gridlineColor": color(GRID), "labelColor": color(MUTED)}}],
                   "categoryAxis": [{"properties": {"labelColor": color(MUTED)}}]},
          cobjects=container("Late-pickup rate by courier workload (tasks per day)", accent=NEON["magenta"],
                             subtitle="Flat to ~35 tasks, then lateness climbs to 10% at 60+"))
    p.add("wl_days", "clusteredColumnChart", 16, 578, 760, 128,
          query={"Category": [proj(column("fact_courier_day", "load_band"))], "Y": [proj(measure("Courier-days"))]},
          sort=[{"field": column("fact_courier_day", "load_band"), "direction": "Ascending"}],
          objects={"dataPoint": [{"properties": {"fill": color(CYAN)}}],
                   "valueAxis": [{"properties": {"gridlineColor": color(GRID), "labelColor": color(MUTED)}}],
                   "categoryAxis": [{"properties": {"labelColor": color(MUTED)}}]},
          cobjects=container("How often couriers work at each load", accent=GRID, shadow=False))
    p.add("wl_scatter", "scatterChart", 788, 266, 476, 440,
          query={"Category": [proj(column("dim_region", "region_name"))],
                 "X": [proj(measure("Tasks per Courier-day"))],
                 "Y": [proj(measure("Late Rate by Load %"))],
                 "Size": [proj(measure("Courier-days"))]},
          objects={"dataPoint": [{"properties": {"fill": color(VIOLET)}}],
                   "categoryLabels": [{"properties": {"show": lit(True), "color": color(TEXT)}}],
                   "valueAxis": [{"properties": {"gridlineColor": color(GRID), "labelColor": color(MUTED)}}],
                   "categoryAxis": [{"properties": {"labelColor": color(MUTED), "gridlineColor": color(GRID)}}]},
          cobjects=container("Regions: average load vs lateness", accent=GRID, shadow=False,
                             subtitle="Bubble size = courier-days. Top-right = overloaded and late"))
    pages.append(p)

    # 3. Breach drivers -------------------------------------------------------
    p = Page("breach_drivers", "SLA Breach Drivers")
    header(p, "SLA BREACH DRIVERS", "Where and when do pickup promises break?")
    page_filters(p)
    slicer(p, "bd_driver", column("agg_breach_drivers", "driver"), "Driver (right chart)", 510, 84, 200, 64)
    fill_rule = {"FillRule": {"Input": measure("Late Rate %"), "FillRule": {"linearGradient2": {
        "min": {"color": {"Literal": {"Value": "'#1B2547'"}}},
        "max": {"color": {"Literal": {"Value": "'#E8508F'"}}},
        "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'asZero'"}}}}}}}
    p.add("bd_heat", "pivotTable", 16, 160, 760, 300,
          query={"Rows": [proj(column("dim_date", "weekday"))],
                 "Columns": [proj(column("fact_pickup", "window_start_hour"))],
                 "Values": [proj(measure("Late Rate %"))]},
          objects={"values": [{"properties": {"backColor": {"solid": {"color": {"expr": fill_rule}}},
                                              "fontColor": color(TEXT)},
                               "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}],
                                            "metadata": f"{MT}.Late Rate %"}}],
                   "columnHeaders": [{"properties": {"fontColor": color(MUTED), "backColor": color(PANEL)}}],
                   "rowHeaders": [{"properties": {"fontColor": color(MUTED), "backColor": color(PANEL)}}],
                   "subTotals": [{"properties": {"rowSubtotals": lit(False), "columnSubtotals": lit(False)}}]},
          cobjects=container("Late-pickup heatmap: weekday × hour the window opens", accent=NEON["magenta"],
                             subtitle="Brighter = more late pickups"))
    bars(p, "bd_drivers", "clusteredBarChart", column("agg_breach_drivers", "level"), measure("Driver Late Rate %"),
         "Late rate by level of the selected driver", 788, 160, 476, 300, AMBER,
         subtitle="Pick a driver on the slicer above")
    line(p, "bd_week", column("dim_date", "week_start"), [measure("Late Rate %")],
         "Weekly late-pickup rate (pick a region to compare)", 16, 472, 760, 234, [MAGENTA],
         subtitle="Region 55 drifts from 5% to 25% late over the summer")
    bars(p, "bd_aoi", "clusteredBarChart", column("fact_pickup", "aoi_type"), measure("Late Rate %"),
         "Late rate by area type", 788, 472, 476, 234, VIOLET)
    pages.append(p)

    # 4. Scan compliance ------------------------------------------------------
    p = Page("scan_compliance", "Scan Compliance")
    header(p, "SCAN COMPLIANCE", "Was the parcel scanned where it actually was? Far scans (>1 km) flag remote updates")
    page_filters(p)
    for i, (vn, m, lab, acc) in enumerate([("sc_k1", "Far Scan %", "All far scans", NEON["orange"]),
                                           ("sc_k2", "Pickup Far Scan %", "Pickup far scans", NEON["cyan"]),
                                           ("sc_k3", "Delivery Far Scan %", "Delivery far scans", NEON["magenta"]),
                                           ("sc_k4", "Far Scans", "Far scans (count)", NEON["violet"])]):
        card(p, vn, m, lab, 16 + i * 316, 160, 302, 92, acc)
    p.add("sc_bands", "clusteredColumnChart", 16, 266, 620, 440,
          query={"Category": [proj(column("agg_scan_distance_bands", "distance_band"))],
                 "Series": [proj(column("agg_scan_distance_bands", "scan_type"))],
                 "Y": [proj(measure("Scans"))]},
          sort=[{"field": column("agg_scan_distance_bands", "distance_band"), "direction": "Ascending"}],
          objects={"valueAxis": [{"properties": {"gridlineColor": color(GRID), "labelColor": color(MUTED)}}],
                   "categoryAxis": [{"properties": {"labelColor": color(MUTED)}}],
                   "legend": [{"properties": {"show": lit(True), "position": lit("TopRight"),
                                              "labelColor": color(TEXT)}}]},
          cobjects=container("Distance between scan and address", accent=GRID, shadow=False,
                             subtitle="Distance bands in metres (not affected by the date / region slicers)"))
    p.add("sc_watch", "tableEx", 648, 266, 616, 440,
          query={"Values": [proj(column("agg_scan_compliance_courier", "courier_key"), "Courier"),
                            proj(column("agg_scan_compliance_courier", "scan_type"), "Scan type"),
                            proj(agg_sum("agg_scan_compliance_courier", "scans"), "Scans"),
                            proj(agg_sum("agg_scan_compliance_courier", "far_scan_rate"), "Far-scan rate"),
                            proj(agg_sum("agg_scan_compliance_courier", "median_scan_distance"), "Median distance (m)")]},
          sort=[{"field": agg_sum("agg_scan_compliance_courier", "far_scan_rate"), "direction": "Descending"}],
          objects={"columnHeaders": [{"properties": {"fontColor": color(NEON["cyan"]), "backColor": color(PANEL)}}],
                   "values": [{"properties": {"fontColorPrimary": color(TEXT), "backColorPrimary": color(PANEL),
                                              "fontColorSecondary": color(TEXT), "backColorSecondary": color(BG)}}]},
          cobjects=container("Courier watchlist (200+ scans), highest far-scan rate first", accent=NEON["orange"]))
    pages.append(p)

    # 5. Anomaly radar --------------------------------------------------------
    p = Page("anomalies", "Anomaly Radar")
    header(p, "ANOMALY RADAR", "Region-days that broke from their own 14-day normal (rolling z-score, |z| ≥ 3)")
    page_filters(p)
    for i, (vn, m, lab, acc) in enumerate([("an_k1", "Anomalies", "Flagged region-days", NEON["cyan"]),
                                           ("an_k2", "SLA Drop Alerts", "SLA drop alerts", NEON["magenta"]),
                                           ("an_k3", "Volume Spikes", "Volume spikes", NEON["amber"]),
                                           ("an_k4", "P90 Delivery (min)", "P90 delivery (min)", NEON["violet"])]):
        card(p, vn, m, lab, 16 + i * 316, 160, 302, 92, acc)
    line(p, "an_trend", column("dim_date", "date"), [measure("Total Parcels")], "Daily parcels", 16, 266, 760, 220,
         [CYAN], subtitle="Holiday dips (Jun 3, Sep 10, Oct 1) and the 13 Oct surge")
    bars(p, "an_by_day", "clusteredColumnChart", column("dim_date", "date"), measure("Anomalies"),
         "Flagged region-days per day", 16, 498, 760, 208, MAGENTA, sort_desc=False, labels=False)
    p.add("an_table", "tableEx", 788, 266, 476, 440,
          query={"Values": [proj(column("dim_date", "date"), "Date"),
                            proj(column("dim_region", "region_name"), "Region"),
                            proj(column("fact_anomalies", "metric"), "Metric"),
                            proj(column("fact_anomalies", "direction"), "Type"),
                            proj(agg_sum("fact_anomalies", "value"), "Value"),
                            proj(agg_sum("fact_anomalies", "baseline"), "Usual"),
                            proj(agg_sum("fact_anomalies", "z_score"), "z")]},
          sort=[{"field": agg_sum("fact_anomalies", "z_score"), "direction": "Ascending"}],
          objects={"columnHeaders": [{"properties": {"fontColor": color(NEON["cyan"]), "backColor": color(PANEL)}}],
                   "values": [{"properties": {"fontColorPrimary": color(TEXT), "backColorPrimary": color(PANEL),
                                              "fontColorSecondary": color(TEXT), "backColorSecondary": color(BG)}}]},
          cobjects=container("Alert log (most extreme drops first)", accent=NEON["magenta"]))
    pages.append(p)
    return pages


def theme() -> dict:
    return {
        "name": "Neon Control Tower",
        "dataColors": [CYAN, MAGENTA, AMBER, VIOLET, GREEN, ORANGE, "#5C7CFA", "#E64980"],
        "background": PANEL, "foreground": TEXT, "tableAccent": NEON["cyan"],
        "good": "#2BD67B", "neutral": "#FFB020", "bad": "#FF4D6D",
        "maximum": MAGENTA, "center": "#5B2B5E", "minimum": "#1B2547",
        "textClasses": {
            "callout": {"fontSize": 24, "fontFace": "Segoe UI Semibold", "color": NEON["cyan"]},
            "title": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": TEXT},
            "header": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": TEXT},
            "label": {"fontSize": 9, "fontFace": "Segoe UI", "color": MUTED},
        },
        "visualStyles": {
            "*": {"*": {
                "background": [{"show": True, "color": {"solid": {"color": PANEL}}, "transparency": 0}],
                "border": [{"show": True, "color": {"solid": {"color": GRID}}, "radius": 14}],
                "visualHeader": [{"background": {"solid": {"color": PANEL}},
                                  "foreground": {"solid": {"color": MUTED}}}],
                "title": [{"fontColor": {"solid": {"color": TEXT}}}],
                "valueAxis": [{"labelColor": {"solid": {"color": MUTED}}, "gridlineColor": {"solid": {"color": GRID}}}],
                "categoryAxis": [{"labelColor": {"solid": {"color": MUTED}}}],
                "legend": [{"labelColor": {"solid": {"color": TEXT}}}],
            }},
            "page": {"*": {
                "background": [{"color": {"solid": {"color": BG}}, "transparency": 0}],
                "outspace": [{"color": {"solid": {"color": OUTSPACE}}, "transparency": 0}],
            }},
            "pageNavigator": {"*": {
                "fill": [{"$id": "default", "fillColor": {"solid": {"color": PANEL}}, "transparency": 0},
                         {"$id": "selected", "fillColor": {"solid": {"color": NEON["cyan"]}}, "transparency": 0},
                         {"$id": "hover", "fillColor": {"solid": {"color": GRID}}, "transparency": 0}],
                "text": [{"$id": "default", "fontColor": {"solid": {"color": TEXT}}, "fontSize": 9},
                         {"$id": "selected", "fontColor": {"solid": {"color": BG}}, "bold": True}],
                "outline": [{"$id": "default", "lineColor": {"solid": {"color": GRID}}, "show": True},
                            {"$id": "selected", "lineColor": {"solid": {"color": NEON["cyan"]}}, "show": True}],
                "shape": [{"roundEdge": 10}],
            }},
            "slicer": {"*": {
                "items": [{"fontColor": {"solid": {"color": TEXT}}, "background": {"solid": {"color": PANEL}}}],
                "date": [{"fontColor": {"solid": {"color": TEXT}}, "background": {"solid": {"color": BG}}}],
                "numericInputStyle": [{"fontColor": {"solid": {"color": TEXT}}, "background": {"solid": {"color": BG}}}],
            }},
        },
    }


def build_report() -> None:
    if RP.exists():
        shutil.rmtree(RP)
    d = RP / "definition"
    write_json(RP / "definition.pbir", {
        "$schema": f"{SCHEMA}/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    write_json(d / "version.json", {
        "$schema": f"{SCHEMA}/item/report/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    theme_file = "NeonControlTower.json"
    write_json(RP / "StaticResources" / "RegisteredResources" / theme_file, theme())
    versions = {"visual": V_VISUAL, "report": V_REPORT, "page": V_PAGE}
    write_json(d / "report.json", {
        "$schema": f"{SCHEMA}/item/report/definition/report/{V_REPORT}/schema.json",
        "themeCollection": {
            "baseTheme": {"name": "CY24SU10", "reportVersionAtImport": versions, "type": "SharedResources"},
            "customTheme": {"name": theme_file, "reportVersionAtImport": versions, "type": "RegisteredResources"}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": theme_file, "path": theme_file, "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True,
                     "allowChangeFilterTypes": True, "useEnhancedTooltips": True},
        "annotations": [{"name": "generatedBy", "value": "scripts/05_build_powerbi.py"}]})
    pages = build_pages()
    write_json(d / "pages" / "pages.json", {
        "$schema": f"{SCHEMA}/item/report/definition/pagesMetadata/1.1.0/schema.json",
        "pageOrder": [p.name for p in pages], "activePageName": pages[0].name})
    for p in pages:
        write_json(d / "pages" / p.name / "page.json", {
            "$schema": f"{SCHEMA}/item/report/definition/page/{V_PAGE}/schema.json",
            "name": p.name, "displayName": p.display, "displayOption": "FitToPage",
            "height": 720, "width": 1280})
        for v in p.visuals:
            write_json(d / "pages" / p.name / "visuals" / v["name"] / "visual.json", v)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-folder", default=str(DATA_PROCESSED))
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    build_model(args.data_folder)
    build_report()
    write_json(OUT / f"{NAME}.pbip", {
        "$schema": f"{SCHEMA}/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
        "settings": {"enableAutoRecovery": True}})
    write(OUT / ".gitignore", "**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
    n_vis = sum(1 for _ in RP.rglob("visual.json"))
    print(f"wrote {OUT / (NAME + '.pbip')}: {len(TABLES) + 2} tables, {len(MEASURES)} measures, "
          f"{len(RELATIONSHIPS)} relationships, {n_vis} visuals")


if __name__ == "__main__":
    main()
