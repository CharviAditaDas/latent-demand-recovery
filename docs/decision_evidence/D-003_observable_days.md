# D-003: Fully observable days (source-defined 06:00–21:59 rule, owner-approved 2026-10-01)

Generated 2026-09-30 from `artifacts/reports/profiling/` (profiling commit `eaa812c`).

**Definition:** a day is observable when all 24 hourly values are valid and no hour in 06:00–21:59
is out of stock. The 24-hour rule is shown only as a diagnostic.

| Scope | Store-SKU-days | Observable (window rule) | Observable (24 h rule) |
|---|---|---|---|
| train file (90 days) | 4,500,000 | 2,507,994 (55.7%) | 1,799,213 (40.0%) |
| eval (7 days) | 350,000 | 206,562 (59.0%) | 151,944 (43.4%) |

By segment:

| segment | valid_days | observable_days | observable24_days | observable_share | observable24_share |
|---|---|---|---|---|---|
| EXTERNAL | 350000 | 206562 | 151944 | 0.5902 | 0.4341 |
| INTERNAL_TEST | 1000000 | 577647 | 419872 | 0.5776 | 0.4199 |
| TRAIN | 2800000 | 1504181 | 1060074 | 0.5372 | 0.3786 |
| VALIDATION | 700000 | 426166 | 319267 | 0.6088 | 0.4561 |

Series level (TRAIN days, eligible population of 50,000):
- Series with ≥ 1 observable TRAIN day: 49,756
- Median observable-day share: 55.4%
- Series with all 20 INTERNAL TEST days observable (Regime A candidates): 1,237 population / 120 cohort

By volume tier:
| volume_tier | series | mean_observable_day_share_TRAIN | series_with_0_observable_TRAIN_days |
|---|---|---|---|
| A | 28973 | 0.5269 | 203 |
| B | 14422 | 0.5627 | 31 |
| C | 6605 | 0.5267 | 10 |

By stockout tier:
| stockout_tier | series | mean_observable_day_share_TRAIN | series_with_0_observable_TRAIN_days |
|---|---|---|---|
| High | 3126 | 0.2478 | 135 |
| Low | 29188 | 0.6262 | 0 |
| Medium | 17686 | 0.4415 | 109 |

By city:
| city_id | series | mean_observable_day_share_TRAIN | series_with_0_observable_TRAIN_days |
|---|---|---|---|
| 0 | 25811 | 0.5376 | 72 |
| 1 | 451 | 0.4973 | 2 |
| 2 | 407 | 0.462 | 0 |
| 3 | 2648 | 0.579 | 2 |
| 4 | 1141 | 0.5826 | 19 |
| 5 | 677 | 0.5715 | 3 |
| 6 | 2384 | 0.5187 | 70 |
| 7 | 444 | 0.5086 | 3 |
| 8 | 65 | 0.5986 | 0 |
| 9 | 197 | 0.4804 | 0 |
| 10 | 365 | 0.5924 | 2 |
| 11 | 1870 | 0.5495 | 23 |
| 12 | 5117 | 0.5376 | 9 |
| 13 | 2336 | 0.4886 | 6 |
| 14 | 493 | 0.504 | 12 |
| 15 | 803 | 0.5091 | 5 |
| 16 | 4528 | 0.54 | 11 |
| 17 | 263 | 0.5823 | 5 |

By category (`first_category_id`):
| first_category_id | series | mean_observable_day_share_TRAIN | series_with_0_observable_TRAIN_days |
|---|---|---|---|
| 0 | 365 | 0.4739 | 0 |
| 1 | 6 | 0.7827 | 0 |
| 2 | 4 | 0.9509 | 0 |
| 3 | 82 | 0.725 | 0 |
| 4 | 10888 | 0.5569 | 0 |
| 5 | 1650 | 0.6761 | 0 |
| 6 | 60 | 0.4833 | 0 |
| 7 | 1018 | 0.6361 | 1 |
| 8 | 2885 | 0.6199 | 0 |
| 9 | 2 | 0.5625 | 0 |
| 10 | 2838 | 0.5993 | 0 |
| 11 | 511 | 0.6473 | 0 |
| 12 | 36 | 0.4266 | 0 |
| 13 | 23 | 0.6483 | 0 |
| 14 | 203 | 0.622 | 0 |
| 15 | 692 | 0.5285 | 0 |
| 16 | 7177 | 0.4822 | 136 |
| 17 | 72 | 0.6096 | 0 |
| 18 | 2349 | 0.5986 | 0 |
| 19 | 3 | 0.5357 | 0 |
| 20 | 5533 | 0.524 | 1 |
| 21 | 2843 | 0.5048 | 67 |
| 22 | 327 | 0.6519 | 1 |
| 23 | 301 | 0.4677 | 0 |
| 24 | 1383 | 0.5817 | 0 |
| 25 | 412 | 0.6242 | 0 |
| 26 | 31 | 0.7644 | 0 |
| 27 | 230 | 0.497 | 1 |
| 28 | 1998 | 0.4894 | 33 |
| 29 | 3496 | 0.3142 | 3 |
| 30 | 670 | 0.5566 | 0 |
| 31 | 1912 | 0.6123 | 1 |

**Implication:** the sample is large enough for masking eligibility and forecast scoring. Regime A
is limited to the listed subset, which is biased toward low stockout (limitation L-6).
