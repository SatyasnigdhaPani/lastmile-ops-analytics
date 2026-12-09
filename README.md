# Last-Mile Operations Analytics: when does courier workload start breaking delivery promises?

An end-to-end analytics project on **2.1 million real parcel scans** (pickups and deliveries) from Cainiao's
last-mile network in Chongqing, May–Oct 2022. It answers the questions an express-logistics operations team
asks every day:

1. **How many tasks can a courier take before pickup promises start breaking?** And what would a daily cap cost?
2. **Where and when do SLA breaches concentrate?** By region, time slot, weekday, area type and booking lead time.
3. **Are couriers scanning parcels where they actually are?** GPS distance between the scan and the address.
4. **Which region-days broke from their normal pattern?** A rolling z-score alert log, plus the peak-season surge.

**Stack:** Python · DuckDB SQL · pandas · statsmodels / scipy · matplotlib · Excel (live formulas) ·
Power BI (PBIP: TMDL model + PBIR report, generated as code)

![Late-pickup rate by courier workload](reports/figures/02_workload_curve.png)

---

## Headline findings

| # | Finding | Evidence |
|---|---|---|
| 1 | **Lateness stays flat up to ~35 tasks per courier-day, then climbs fast:** 1.0–1.8% late below 35 tasks, 2.7% at 40–44, 4.8% at 50–54, **10.0% at 60+**. Same-day delivery falls from 97% to 88%. | [NB02](notebooks/02_workload_vs_sla.ipynb) |
| 2 | **It is the load, not the courier or the region.** A logistic model controlling for region, time slot, month, weekday and area type gives odds ratios of **1.44 at 35–44 tasks** and **2.50 at 45+** (vs 20–34). The same 166 couriers are late 1.05% of the time on normal days and 2.71% on heavy days; 74% of them get worse (Wilcoxon p = 1.5e-17). | [NB02](notebooks/02_workload_vs_sla.ipynb) |
| 3 | **A 40-task daily cap would remove ~25% of all late pickups.** Only 4.1% of courier-days exceed 40 tasks, but they hold 39% of late pickups. Capping avoids ~6,150 late pickups (SLA 97.88% → 98.40%) for **~9 extra couriers on an average day** (42 on the busiest day). | [NB02](notebooks/02_workload_vs_sla.ipynb), Power BI page 2 |
| 4 | **Breaches are concentrated:** the worst 5 regions produce 60.5% of late pickups from 31% of volume. **Region 55** is 12.7% late vs 1.8% elsewhere. Its couriers run 41 tasks a day (vs 29), and its lateness drifted from ~5% in May to 25%+ by late September: a capacity problem that was building for months. | [NB03](notebooks/03_sla_breach_drivers.ipynb) |
| 5 | **The 09:00–11:00 pickup window is the weakest slot on every weekday** (2.8–3.9% late). | [NB03](notebooks/03_sla_breach_drivers.ipynb) |
| 6 | **5.3% of pickup scans and 6.3% of delivery scans happen more than 1 km from the address.** 34 couriers (top 5%) make 12% of far scans from 3% of scans. Far-scanned pickups are also more often late (3.2% vs 1.8%), which points to backlog catch-up rather than SLA gaming. | [NB04](notebooks/04_scan_compliance.ipynb) |
| 7 | **The 13 Oct surge was real demand, not a data glitch:** deliveries per day doubled, couriers rose 32% and per-courier load rose 58%. Same-day delivery held at ~96% while p90 delivery time stretched from 470 to 549 minutes. 456 region-days flagged, including 43 sudden SLA drops (e.g. one region fell from 99.8% to 78.3% in a day). | [NB05](notebooks/05_peak_season_anomalies.ipynb) |

**Recommendation:** treat ~35–40 tasks per courier-day as a planning ceiling. Re-balance Region 55 first and
add morning (09:00 slot) capacity. Use the scan-distance watchlist for coaching, not penalties: far scans
follow backlog.

<p align="center">
  <img src="reports/figures/03_region_pareto.png" width="49%">
  <img src="reports/figures/03_worst_region_trend.png" width="49%">
</p>

---

## Deliverables

| Deliverable | What it is | Where |
|---|---|---|
| SQL pipeline | Raw CSV → cleaned tables with data-quality flags → KPI tables, all in DuckDB | `sql/`, `scripts/02–03` |
| Analysis notebooks | 5 executed notebooks with charts, statistics and written conclusions | `notebooks/` |
| Power BI dashboard | 5-page dark "control tower" with a what-if cap slider, 30 DAX measures, 14-table star schema | `dashboard/LastMileControlTower.pbip` |
| Excel courier scorecard | Weekly scorecard for a hub manager: live formulas, ranks, editable targets, review flags | `reports/courier_scorecard_cq_2022-W43.xlsx` |
| Data-quality report | Row counts, exclusion reasons, missing values, coordinate checks | `reports/data_quality_report.md` |

### Power BI dashboard pages

1. **Control Tower:** six KPI cards, daily volume, late rate by region (click to cross-filter), late rate by pickup slot.
2. **Workload & Capacity:** the workload curve and a **what-if "daily cap" slicer** that recomputes SLA with the cap,
   late pickups avoided and extra couriers needed per day and on the busiest day.
3. **SLA Breach Drivers:** weekday × slot heatmap, breach driver explorer, weekly trend by region, area type.
4. **Scan Compliance:** scan-distance distribution and a courier watchlist.
5. **Anomaly Radar:** daily volume, alerts per day and an alert log sorted by severity.

Date and region slicers are synced across pages. The whole report (model, measures, layout and theme) is
generated by `scripts/05_build_powerbi.py`, so it is version-controlled as text and rebuilt in one command.

---

## Data

**LaDe: Last-mile Delivery dataset** from Cainiao (Alibaba's logistics arm), released on Hugging Face under
Apache-2.0 for research use. This project uses the Chongqing subset:

| Table | Rows | Clean rows | Key fields |
|---|---:|---:|---|
| Pickup | 1,172,703 | 1,171,258 (99.88%) | promised 2-hour window, accept time, pickup time, courier, region, area of interest (AOI), GPS |
| Delivery | 931,351 | 924,305 (99.24%) | accept time, delivery time, courier, region, AOI, GPS |

About 2,980 pickup couriers and 1,490 delivery couriers across 30 pickup regions.

> Wu, L. et al. *LaDe: The First Comprehensive Last-mile Delivery Dataset from Industry.* KDD 2024.
> [arXiv:2306.10675](https://arxiv.org/abs/2306.10675) · [Hugging Face: Cainiao-AI/LaDe](https://huggingface.co/datasets/Cainiao-AI/LaDe)

**Why Chinese data for an Indian logistics problem?** Indian express carriers don't publish
parcel-level operational data. LaDe is one of the few public datasets with real promised pickup windows, courier
IDs and GPS scans at this scale, and the operating questions are the same ones an Indian last-mile network faces
(see below).

### Data-quality decisions

- Timestamps come as `MM-DD HH:MM:SS` with no year. They are parsed as 2022, which is confirmed by the volume dips
  that line up with the 2022 Dragon Boat (3–5 Jun), Mid-Autumn (10–12 Sep) and National Day (1–7 Oct) holidays.
- Rows are flagged, not deleted. Each excluded row gets a `dq_reason`: duplicate, unparseable time, pickup before
  accept, or accept-to-pickup longer than 3 days.
- GPS points with longitude below 1 (placeholders) are treated as missing (27.5% of pickups have no scan GPS).
- Region-day KPIs stop at 31 Oct, the last pickup date, so the November delivery tail doesn't look like a collapse.
- **SLA definition:** a pickup is late if it happens after its promised window closes; early pickups count as met.

---

## Method

```
data/raw/*.csv ──► 02_build_db.py ──► clean_pickup / clean_delivery (DuckDB, dq flags)
                                          │
                       03_build_kpis.py ◄─┘  courier-day, region-day, workload curve,
                                          │  breach drivers, scan compliance, anomalies
              ┌───────────────┬───────────┴────────────┬──────────────────────┐
         notebooks/      04_excel_scorecard.py   05_build_powerbi.py   data/processed/*.csv
       (stats, charts)      (weekly .xlsx)         (PBIP project)      (star schema exports)
```

- **Workload effect:** binned late rate by daily tasks; a binomial GLM on aggregated counts with region, slot,
  month, weekday and AOI-type controls; a within-courier comparison (Wilcoxon signed-rank) that removes
  courier skill from the picture.
- **Cap simulation:** courier-days above a cap are re-priced at the late rate of normal-load days (20–34 tasks);
  overflow tasks ÷ 27 (typical daily load) gives extra couriers needed.
- **Breach drivers:** late rate by level for each driver, Pareto by region, chi-square with Cramér's V, and a
  weekday × slot heatmap with small cells masked.
- **Scan compliance:** haversine distance between scan GPS and address; far scan = more than 1 km.
- **Anomalies:** each region's metric against its own previous 14 days (rolling mean and std, shifted so the day
  isn't in its own baseline), flagged at |z| ≥ 3. Std floors and a minimum of 30 pickups stop tiny regions
  from triggering alerts.

---

## How this maps to an Indian express network

| In this project | In an Indian last-mile / express operation |
|---|---|
| Promised 2-hour pickup window | First-mile pickup SLA for sellers and reverse pickups |
| Tasks per courier-day and the cap simulation | Rider capacity planning and hiring for sale-season peaks |
| Region 55 drift | Early warning for a hub or pin-code cluster that is slowly falling behind |
| Far-scan watchlist | Fake delivery attempts / NDR scans marked away from the customer's address |
| Anomaly radar | Daily control-tower alerts per hub |
| 13 Oct surge analysis | Festive-season (Diwali / Big Billion Days) readiness review |

---

## Run it

Requires Python 3.11+ and ~1.5 GB of disk space.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python scripts\01_download.py --city cq     # ~335 MB from Hugging Face
.\.venv\Scripts\python scripts\02_build_db.py --city cq      # cleaning + data-quality report
.\.venv\Scripts\python scripts\03_build_kpis.py              # KPI tables + CSV exports
.\.venv\Scripts\python scripts\04_excel_scorecard.py         # Excel scorecard
.\.venv\Scripts\python scripts\05_build_powerbi.py           # Power BI project
.\.venv\Scripts\python scripts\06_validate_powerbi.py        # offline checks of the Power BI files
.\.venv\Scripts\jupyter nbconvert --to notebook --execute --inplace notebooks\*.ipynb
```

**Opening the dashboard:** open `dashboard/LastMileControlTower.pbip` in Power BI Desktop, then click
**Refresh**. If the project lives somewhere other than `D:\Portfolio\lastmile-ops-analytics`, either rerun
`05_build_powerbi.py` (it writes the current path) or change the `DataFolder` parameter under
*Transform data → Edit parameters*.

### Repository layout

```
sql/clean/          cleaning rules with data-quality reasons
sql/kpi/            KPI definitions (courier-day, region-day, workload curve, drivers, scans)
scripts/            pipeline steps 01–06, shared config and chart style
notebooks/          01 data quality · 02 workload vs SLA · 03 breach drivers · 04 scans · 05 peak & anomalies
reports/            figures, Excel scorecard, data-quality report
dashboard/          Power BI project (TMDL semantic model + PBIR report + custom theme)
data/processed/     star-schema CSVs for the dashboard (the two largest are rebuilt, not committed)
```

## Limitations

- One city and six months. The thresholds (35–40 tasks) are specific to this network's task mix.
- The data shows when a parcel was scanned, not why it was late (no traffic, weather or customer-availability fields).
- The cap simulation assumes moved tasks run at the normal-load late rate and that extra couriers are available.
  It is a sizing estimate, not a forecast.
- "Far scan" uses the AOI/address coordinates in the data. Some far scans will be legitimate (e.g. a customer who met
  the courier elsewhere).
- The year is inferred (2022), see above.
