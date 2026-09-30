# D-004: Volume and stockout-intensity tiers (population-aware, not equal thirds)

Generated 2026-09-30 from `artifacts/reports/profiling/` (profiling commit `eaa812c`). Population: 50,000 eligible series. All statistics use TRAIN days (0–55) only.

## Volume: TRAIN mean daily sales (normalized units)
| Statistic | Value |
|---|---|
| mean / median / sd | 0.947 / 0.636 / 0.995 |
| quantiles [0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99] | 0.277, 0.356, 0.398, 0.477, 0.636, 1.012, 1.731, 2.572, 4.966 |
| skewness | 5.38 |
| zero-volume series | 1 |
| share of zero-sale days (median series) | 1.8% |
| volume share of top 10% / 20% / 50% of series | 33.5% / 48.4% / 74.9% |
| Gini coefficient | 0.391 |

The distribution is strongly right-skewed, and volume is concentrated in a minority of series.
Equal-count thirds would mix most of the volume into the top tier. **ABC classification**
(cumulative volume share 80% / 15% / 5%) is the standard inventory-management grouping, and its
cut points come from the data:

| volume_tier | series | volume | median_daily_sales | series_share | volume_share |
|---|---|---|---|---|---|
| A | 28973 | 2.122e+06 | 0.9193 | 0.5795 | 0.8 |
| B | 14422 | 3.979e+05 | 0.4911 | 0.2884 | 0.15 |
| C | 6605 | 1.326e+05 | 0.3729 | 0.1321 | 0.04999 |

Thresholds (TRAIN total sales): A ≥ 32.190; B ≥ 23.400; C below.

## Stockout intensity: TRAIN share of 06:00–21:59 hours out of stock
| Statistic | Value |
|---|---|
| mean / median | 0.213 / 0.191 |
| quantiles [0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99] | 0.064, 0.099, 0.119, 0.151, 0.191, 0.244, 0.327, 0.413, 0.626 |
| series with zero stockout hours | 4 |
| series above 50% | 1352 |

Tiers use **natural breaks** (k = 3, 1-D k-means with the Jenks objective): breaks at
0.2064, 0.3835.

| stockout_tier | series | min_share | max_share | median_episode_hours | series_share |
|---|---|---|---|---|---|
| Low | 29188 | 0 | 0.2054 | 6.391 | 0.5838 |
| Medium | 17686 | 0.2065 | 0.3828 | 7.147 | 0.3537 |
| High | 3126 | 0.3839 | 1 | 10.79 | 0.06252 |

Equal-thirds cut points for comparison, not used: 0.1641, 0.2221.

Episode duration (06:00–21:59, TRAIN+VALIDATION, all series), share of episodes by length in hours:
| hours | share |
|---|---|
| 1 | 0.1061 |
| 2 | 0.0693 |
| 3 | 0.0773 |
| 4 | 0.1031 |
| 5 | 0.1204 |
| 6 | 0.0968 |
| 7 | 0.065 |
| 8 | 0.0501 |
| 9 | 0.0452 |
| 10 | 0.0474 |
| 11 | 0.049 |
| 12 | 0.038 |
| 13 | 0.0248 |
| 14 | 0.012 |
| 15 | 0.0052 |
| 16 | 0.0902 |

**Status:** IMPL (flagged). The methods are data-derived and documented here; the owner can review them.
