# Data-quality report

Generated 2026-12-10 01:34 by `scripts/02_build_db.py`. Timestamps have no year in the source; parsed with year 2022.

## clean_pickup

- Rows: 1,172,703
- Rows passing checks: 1,171,258 (99.88%)

| Excluded because | Rows | Share |
|---|---:|---:|
| accept_to_pickup_over_3d | 1,445 | 0.12% |

Columns with missing values:

| Column | Missing % |
|---|---:|
| dq_reason | 99.88% |
| pickup_gps_ts | 27.52% |
| pickup_gps_lng | 27.52% |
| pickup_gps_lat | 27.52% |
| scan_distance | 27.52% |

Date range: 2022-05-01 07:44:00 to 2022-10-31 23:01:00 (184 distinct days).

Coordinate ranges (to check units):

- stop lng 105.37269 to 109.63261, lat 28.90918 to 31.4058
- scan GPS lng 103.31246 to 121.19275, lat 19.99148 to 39.91908

## clean_delivery

- Rows: 931,351
- Rows passing checks: 924,305 (99.24%)

| Excluded because | Rows | Share |
|---|---:|---:|
| accept_to_delivery_over_3d | 7,043 | 0.76% |
| delivery_before_accept | 3 | 0.00% |

Columns with missing values:

| Column | Missing % |
|---|---:|
| dq_reason | 99.24% |

Date range: 2022-05-01 08:27:00 to 2022-11-14 00:01:00 (188 distinct days).

Coordinate ranges (to check units):

- stop lng 102.47209 to 116.40609, lat 28.47095 to 39.91198
- scan GPS lng 91.13689 to 120.82157, lat 22.35813 to 39.91199
