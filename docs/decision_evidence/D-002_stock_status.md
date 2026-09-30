# D-002: Stock-status encoding (VERIFIED, data-derived)

Generated 2026-09-30 from `artifacts/reports/profiling/` (profiling commit `eaa812c`).

| Check | Result |
|---|---|
| Distinct values of `hours_stock_status` | ['0', '1'] (0: 87,610,531, 1: 28,789,469) |
| Binary? | yes |
| Anomalous values | none |
| `stock_hour6_22_cnt` = Σ status[6..21] | 4,850,000 / 4,850,000 rows (100.0%) |
| `stock_hour6_22_cnt` = Σ status[6..22] | 2,829,485 rows (58.3%) |
| `stock_hour6_22_cnt` = Σ status[0..23] | 2,019,876 rows (41.6%) |
| Train-file vs eval encoding | same value domain; hour profiles consistent (below) |
| Status 1 hours with positive sales | 772,426 of 26,876,404 (2.9%) in the train file |

**Conclusion:** `1` = out of stock, `0` = in stock. The count column covers exactly array
indices 6–21 (06:00–21:59), which verifies A-016 (index h = clock hour h). A small share of
stockout hours still show positive sales. This is consistent with a stockout that began
part-way through the hour, so observed sales in a stockout hour are treated as a lower bound
on demand, never as demand.

Stockout rate by hour (train file, all days):

| hour | stockout_rate |
|---|---|
| 0 | 0.411 |
| 1 | 0.4 |
| 2 | 0.375 |
| 3 | 0.329 |
| 4 | 0.267 |
| 5 | 0.174 |
| 6 | 0.062 |
| 7 | 0.05 |
| 8 | 0.057 |
| 9 | 0.071 |
| 10 | 0.094 |
| 11 | 0.123 |
| 12 | 0.148 |
| 13 | 0.166 |
| 14 | 0.18 |
| 15 | 0.199 |
| 16 | 0.24 |
| 17 | 0.293 |
| 18 | 0.336 |
| 19 | 0.364 |
| 20 | 0.387 |
| 21 | 0.41 |
| 22 | 0.419 |
| 23 | 0.418 |

Overnight hours (22:00–05:59) are flagged out of stock about 40% of the time. This supports
using the source-defined 06:00–21:59 window for observability and recovery (D-003, D-023).
