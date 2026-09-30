# D-020: Series completeness (verified)

Generated 2026-09-30 from `artifacts/reports/profiling/` (profiling commit `eaa812c`).

| Check | Result |
|---|---|
| Series in train / eval / both | 50,000 / 50,000 / 50,000 |
| Expected dates per series | 90 train + 7 eval = 97 (contiguous 2024-03-28 → 2024-07-02) |
| Series with 97 distinct dates | 50,000 |
| Series with duplicate dates | 0 |
| Malformed hourly arrays (length ≠ 24 or null) | 0 |
| Days with invalid values | 0 |
| Hourly observations per date | 24 (sales and status) |
| Missingness systematic? | no missingness found |

**Definition applied:** a complete series has 97 dates, no duplicates, valid 24-element arrays and
56 valid TRAIN days. Eligible: 50,000. Excluded: 0 (see `artifacts/cohort/exclusion_log.csv`).
