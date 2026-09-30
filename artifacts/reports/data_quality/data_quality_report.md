# Data Quality Report: FreshRetailNet-50K (revision 01a4be637d72)

Generated 2026-09-30 from `artifacts/reports/profiling/` (profiling commit `eaa812c`).

No observation was deleted, corrected or imputed. Every finding is logged in `data_quality_log.csv`.

| check | fields | affected | rule | action |
|---|---|---|---|---|
| duplicates | store_id,product_id,dt | 0 | none found | none |
| malformed_hourly_arrays | hours_sale,hours_stock_status | 0 | length != 24 or null | none found |
| invalid_sales | hours_sale | 0 | non-finite or negative | none found |
| status_domain | hours_stock_status | 0 | values outside {0,1} | none found |
| count_consistency | stock_hour6_22_cnt | 0 | count != sum(status[6:22]) | none found |
| daily_sum_consistency | sale_amount | 0 | |sale_amount - sum(hours_sale)| > 1e-6 | none found |
| discount_zero | discount | 17373 | discount <= 0 or > 1 (card: 1.0 = no discount) | RETAINED unchanged; flagged anomaly; Tobit uses a discount==0 indicator |
| nulls | all columns | 0 | null values | none found |
| date_parse | dt | 0 | unparseable dates | none found |
| series_exclusion | series | 0 | incomplete series (D-020) | excluded from cohort eligibility; listed in exclusion_log.csv |
| partial_hour_stockouts | hours_stock_status,hours_sale | 831726 | status 1 with sales > 0 | RETAINED; treated as censored lower bound |

- Rows: train file 4,500,000; eval 350,000.
- Series: 50,000 (identical in both files).
- Hierarchy: 18 cities, 898 stores and 865 products; strictly nested (D-024).
- Weather: present on all rows, store-day level; realized values only.
- Holiday / activity flags: binary.
- Cohort: COH-5000-7f0b57bf (5,000 series).
