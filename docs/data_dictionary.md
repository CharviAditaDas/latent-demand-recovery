# Data Dictionary: FreshRetailNet-50K v1.0

Source: dataset card at revision `01a4be637d72261d180f14a96c3c1aec8c0c1e1e`.
The **Verified** column is filled in by the Phase 1 audit (`artifacts/reports/data_quality_report.md`).

| Field | Type | Card description | Project use | Verified |
|---|---|---|---|---|
| city_id | int64 | Encoded city id | Stratification; feature | pending |
| store_id | int64 | Encoded store id | Series key; feature | pending |
| management_group_id | int64 | Encoded management group | Hierarchy; feature | pending |
| first_category_id | int64 | Encoded first-level category | Stratification ("category"); feature | pending |
| second_category_id | int64 | Second-level category | Feature | pending |
| third_category_id | int64 | Third-level category | Feature | pending |
| product_id | int64 | Encoded product id | Series key; feature | pending |
| dt | string | Date | Time index (parsed to date) | pending |
| sale_amount | float64 | Daily sales after global normalization | Raw daily signal; checked against Σ hours_sale | pending |
| hours_sale | Sequence(float64), expected length 24 | Hourly normalized sales | Primary hourly signal | pending |
| stock_hour6_22_cnt | int32 | Number of out-of-stock hours between 6:00 and 22:00 | Consistency check for hours_stock_status | pending |
| hours_stock_status | list<int64> in the file (card says Sequence(int32); A-019), length 24 | Hourly out-of-stock status | Censoring indicator (encoding: D-002 / A-017) | pending |
| discount | float64 | Discount rate (1.0 = none; 0.9 = 10% off) | Feature (future use: D-012) | pending |
| holiday_flag | int32 | Holiday indicator | Known-future calendar feature | pending |
| activity_flag | int32 | Activity/promotion indicator | Feature (future use: D-012) | pending |
| precpt | float64 | Total precipitation | Historical feature only in forecasting (A-013) | pending |
| avg_temperature | float64 | Average temperature | As above | pending |
| avg_humidity | float64 | Average humidity | As above | pending |
| avg_wind_level | float64 | Average wind force | As above | pending |

## Keys and hierarchy

- Series key: (`store_id`, `product_id`). Observation key: (`store_id`, `product_id`, `dt`).
- Geography: city_id > store_id.
- Product: management_group_id > first_category_id > second_category_id > third_category_id > product_id.

## Expected scale (from the card; to be verified)

- train: 4,500,000 rows, which is 50,000 series × 90 days
- eval: 350,000 rows, which is 50,000 series × 7 days
- Hourly observations ≈ 4.85M × 24 ≈ 116M

## Derived quantities (defined in methodology)

| Name | Definition |
|---|---|
| Stockout(i,t,h) | Derived from hours_stock_status using the verified encoding |
| ObservableDay(i,t) | 1 if all 24 hours are valid and none is a stockout |
| D_obs(i,t) | Σ_h hours_sale on observable days (evaluation only) |
| D_eval(i,t) | Observed if observable, else frozen recovered demand (Regime B) |
