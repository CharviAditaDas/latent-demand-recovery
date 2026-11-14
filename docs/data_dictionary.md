# DemandLens — Data Dictionary: FreshRetailNet-50K v1.0 (revision 01a4be63…)

Verified by `scripts/verify_dataset.py` and `scripts/profile_dataset.py`; see
`artifacts/reports/data_quality/data_quality_report.md`. "Future use" means the field's value on a
forecast target day (after origin T).

| Field | Type (file) | Granularity | Definition / encoding | Role | Recovery (day t) | Forecast (origin T) | Future use | Leakage note | Verified |
|---|---|---|---|---|---|---|---|---|---|
| city_id | int64 | store | Encoded city; each store belongs to exactly 1 city | Stratum, feature | yes | yes (categorical) | static | none | yes (18 cities) |
| store_id | int64 | store | Encoded store | Series key, feature | — | yes (categorical) | static | none | yes (898) |
| management_group_id | int64 | product | Organisational group; top of the product hierarchy | Hierarchy | no | no | static | none | yes (7), strictly nested |
| first_category_id | int64 | product | First product-category level (**stratification category**, D-024) | Stratum, feature | yes | yes | static | none | yes (32) |
| second_category_id | int64 | product | Second level | Descriptive | no | no | static | none | yes (84) |
| third_category_id | int64 | product | Third level | Descriptive | no | no | static | none | yes (233) |
| product_id | int64 | product | Encoded SKU | Series key, feature | — | yes (categorical) | static | none | yes (865) |
| dt | string (YYYY-MM-DD) | day | Calendar date; contiguous 2024-03-28 → 2024-07-02 | Time index | — | — | — | split boundaries D-001 | yes (0 parse failures) |
| sale_amount | float64 | store-SKU-day | Daily **observed** sales (normalized) = Σ hours_sale (max abs diff 7e-15) | Raw demand signal / Regime B demand on observable days | yes (as observed) | lags ≤ T only | **never** | target leakage if used after T | yes |
| hours_sale | list<float64>[24] | store-SKU-hour | Hourly observed sales, index h = clock hour h | Recovery input and target | in-stock hours only; same day allowed (A-021) | via daily sums ≤ T | never | a masked hour's truth is never a model input | yes (0 invalid) |
| hours_stock_status | list<int64>[24] | store-SKU-hour | **1 = out of stock, 0 = in stock** (D-002). Some status-1 hours still show sales (partial-hour stockout, a lower bound). | Censoring indicator | yes (same day) | stockout share ≤ T | never | future stockouts are outcomes | yes |
| stock_hour6_22_cnt | int32 | store-SKU-day | Count of status-1 hours at indices **6–21** (06:00–21:59); matches on 4.85M/4.85M rows | SR for ρ_DS; observability | yes | via history | never | as above | yes |
| discount | float64 | store-SKU-day | Price ratio (1.0 = none; 0.9 = 10% off). **Anomaly:** values outside (0, 1] on 16,073 train rows (16,039 equal 0; 34 slightly > 1) and 1,300 eval rows; retained unchanged and flagged | Feature | same day | history ≤ T only (D-012) | **excluded** (not known to be pre-planned) | would leak if future values were used | yes |
| activity_flag | int32 {0,1} | store-SKU-day | Promotion / activity indicator | Feature | same day | history ≤ T only | **excluded** | as above | yes |
| holiday_flag | int32 {0,1} | day (calendar) | Holiday indicator | Feature | same day | **target-day value allowed** (known calendar) | allowed | none (known in advance) | yes |
| precpt | float64 | store-day | Realized total precipitation | Recovery feature | same day (retrospective) | **excluded** | excluded (no forecasts in the data; A-013) | future actual weather is leakage | yes (store-level) |
| avg_temperature | float64 | store-day | Realized average temperature | as above | same day | excluded | excluded | as above | yes |
| avg_humidity | float64 | store-day | Realized average humidity (0–100) | as above | same day | excluded | excluded | as above | yes |
| avg_wind_level | float64 | store-day | Realized average wind force | as above | same day | excluded | excluded | as above | yes |

## Derived quantities

| Name | Definition |
|---|---|
| Operating window | hours 06:00–21:59 (array indices 6–21), source-defined |
| Stockout(i,t,h) | `hours_stock_status[h] == 1` |
| Observable day | valid arrays and no stockout hour in the window (D-003) |
| Censored day | a valid day with at least 1 window stockout hour; sales there are a lower bound |
| Recovered daily demand | observed day total − observed sales in window stockout hours + recovered demand in those hours |
| D_eval (Regime B) | observed on observable days, recovered otherwise; not ground truth |
| DVS | 100 × in-stock window hours / valid window hours, days 0–89 |

## Final-phase quantities (methodology §19)

| Name | Definition |
|---|---|
| Decision quantile | Direct LightGBM forecast at the exact critical ratio: Q20 (0.20), Q33.3 (1/3), Q50 (0.50, frozen forecast-1.0 median), Q66.7 (2/3), Q80 (0.80); horizons T+1…T+7; columns `raw_q20 … recovered_q80` |
| Order-up-to level (`order_up_to`, `up_to_<pipeline>_R<ratio>`) | The T+1 decision quantile forecast made at the end of the decision day |
| Inventory position (`inventory_position`) | Usable on-hand after tonight's expiry plus stock on order (zero under next-day delivery) |
| Order (`order`, `orders`) | max(0, order-up-to − inventory position), placed at the end of the day, received the next morning |
| Mismatch cost (`ntc` in the serving tables) | Cu·ΣLostSales + Co·ΣSpoilage over scored days, Co = 1 (the NTC numerator) |
| NTC (`ntc_normalized`, `ntc_raw`/`ntc_recovered` in `business_value_grid.csv`) | Mismatch cost ÷ ΣDemand |
| ΔNTC% (`delta_ntc_pct`) | (NTC_raw − NTC_recovered) ÷ NTC_raw × 100; equals 100 × `rev` |
| `ci95_low`, `ci95_high`, `verdict` | Paired series-bootstrap 95% interval of ΔNTC% and its reading (recovered lower cost / no clear difference / recovered higher cost) |
| `spoilage_rate` / `spoilage_per_demand` | ΣSpoilage ÷ ΣReceived / ΣSpoilage ÷ ΣDemand |
| Order divergence | `share_material_order_change` (≥ 10% or ≥ 1 unit), `mean_abs_order_diff`, `rel_total_order_diff` |
| Pinball loss, coverage | Quantile forecast error; share of observations at or below the forecast (`quantile_extension_eval.csv`) |
