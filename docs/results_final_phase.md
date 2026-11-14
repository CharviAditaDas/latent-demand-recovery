# DemandLens — Final-Phase Results: Ordering Decisions, Perishable Simulation and Business Value

Generated 2026-11-14 by `scripts/write_final_phase_report.py` from committed artifacts.
Cohort **COH-5000-7f0b57bf** (5,000 store-SKU series), recovery method **seasonal_profile**.
Quantile extension **forecast-1.1** (run `EXP-5-20261114T122501-df3e48ad`, commit `36766d2`);
simulation **sim-1.1** (run `EXP-7-20261114T122613-10116ddf`, commit `ff262a1`).

Every economic figure is **normalized, relative, counterfactual and scenario-based**. None is an AED/USD
saving, and no value is converted into money. The methodology is `docs/methodology.md` §19.

## 0. Status: what was already complete and what is new

| Part | Status | Source |
|---|---|---|
| Data validation, profiling, frozen 5,000-series cohort, temporal split | **Completed earlier, unchanged** | `artifacts/cohort`, `artifacts/reports/profiling` |
| Demand recovery (three methods, controlled masking, frozen selection) | **Completed earlier, unchanged, not retrained** | `artifacts/recovery` |
| LightGBM quantile forecasts Q10/Q25/Q50/Q75/Q90, T+1…T+7, raw and recovered (forecast-1.0) | **Completed earlier, unchanged** | `artifacts/forecast/forecast_report.json` |
| Decision quantiles Q20, Q33.3, Q66.7, Q80 for both pipelines and all seven horizons | **New** | `artifacts/forecast/quantile_extension_*` |
| Rolling daily Newsvendor ordering, perishable simulation, business value, bootstrap | **New** (supersedes the earlier sim-1.0 run, §9) | `artifacts/simulation` |

The frozen Phase 1–3 artifacts are protected by a hash manifest (`artifacts/manifests/frozen_phase1_3.json`) that
the test suite checks. Before the new models were trained, forecast-1.0 was rebuilt as a working cache and
verified: 700,000 committed forecast values are bit-identical, and the
committed validation accuracy is reproduced exactly.

## 1. Ordering decision

### 1.1 New decision-quantile models

- **56 new models:** Q20, Q33.3, Q66.7 and Q80 × horizons T+1…T+7 × raw and recovered. Q50 is the frozen median and was not refitted.
- **Same framework as Phase 3:** direct LightGBM quantile regression, 400 trees, learning rate 0.05,
  31 leaves, the same 28 features, no tuning, no early stopping, the same training origins. The only difference
  between the pipelines is the demand target.
- **No interpolation and no nearest-quantile substitution.** Each level is its own model at the exact critical ratio.
- **Leakage audit:** the last training target day is 69 for the final fit (TRAIN ∪ VALIDATION) and
  55 for the dev fit (TRAIN). No model saw an internal-test or external target.
- **Crossing:** at most 6.4% of forecasts needed any adjustment to stay ordered around the frozen median, by 0.0006 units on average
  (`tables/t4_quantile_crossing.csv`).

### 1.2 Newsvendor mapping

| Cu/Co | critical ratio | forecast quantile | model |
|---|---|---|---|
| 0.25 | 0.200000 | Q20 | new direct LightGBM quantile model (forecast-1.1) |
| 0.5 | 0.333333 | Q33.3 | new direct LightGBM quantile model (forecast-1.1) |
| 1 | 0.500000 | Q50 | frozen forecast-1.0 median (reused) |
| 2 | 0.666667 | Q66.7 | new direct LightGBM quantile model (forecast-1.1) |
| 4 | 0.800000 | Q80 | new direct LightGBM quantile model (forecast-1.1) |

### 1.3 Rolling daily decisions

At the end of every day t the policy reads the T+1 forecast made that day at the quantile of the cost ratio, computes
order = max(0, quantile − inventory position), and the order arrives the next morning. A new decision is taken every
day; nothing from a later day is used. Tests change the future and confirm that no decision up to day t moves.

## 2. Validation of the new quantile forecasts

Two scoring targets are reported (methodology §19.1). No model was selected or tuned with these numbers, and no inventory
result was used to choose a forecasting model.

**Primary target: recorded sales on stockout-free target days, internal test** (281,933 scored target-days per pipeline, all horizons pooled)

| quantile | nominal | pinball_loss_raw | pinball_loss_recovered | coverage_raw | coverage_recovered |
|---|---|---|---|---|---|
| Q20 | 20.0% | 0.1185 | 0.1178 | 21.7% | 31.0% |
| Q33.3 | 33.3% | 0.1575 | 0.1588 | 34.8% | 45.9% |
| Q50 | 50.0% | 0.1793 | 0.1817 | 50.4% | 61.7% |
| Q66.7 | 66.7% | 0.1719 | 0.1739 | 65.2% | 75.0% |
| Q80 | 80.0% | 0.1425 | 0.1415 | 77.0% | 84.2% |

**Primary target, external holdout**

| quantile | nominal | pinball_loss_raw | pinball_loss_recovered | coverage_raw | coverage_recovered |
|---|---|---|---|---|---|
| Q20 | 20.0% | 0.1279 | 0.1293 | 21.0% | 29.9% |
| Q33.3 | 33.3% | 0.1713 | 0.1728 | 33.5% | 43.6% |
| Q50 | 50.0% | 0.1966 | 0.1970 | 47.8% | 58.4% |
| Q66.7 | 66.7% | 0.1895 | 0.1888 | 62.4% | 72.0% |
| Q80 | 80.0% | 0.1584 | 0.1546 | 74.5% | 82.3% |

**Diagnostic target: the simulation's evaluation demand on every target day, internal test**

| quantile | nominal | pinball_loss_raw | pinball_loss_recovered | coverage_raw | coverage_recovered |
|---|---|---|---|---|---|
| Q20 | 20.0% | 0.1361 | 0.1237 | 13.6% | 20.4% |
| Q33.3 | 33.3% | 0.1829 | 0.1664 | 22.5% | 31.7% |
| Q50 | 50.0% | 0.2117 | 0.1905 | 34.3% | 45.6% |
| Q66.7 | 66.7% | 0.2073 | 0.1826 | 47.4% | 59.9% |
| Q80 | 80.0% | 0.1762 | 0.1496 | 60.0% | 72.3% |

Reading:
- **Against recorded sales on stockout-free days**, the raw-sales quantiles are close to nominal (mean absolute gap
  1.6 pp internal, 2.6 pp external) and the recovered-demand quantiles sit above nominal
  (9.6 pp internal, 7.2 pp external). The recovered pipeline has the lower pinball loss for
  2 of 5 decision quantiles on the internal test and 2 of 5 on the external holdout.
- **Against the simulation's evaluation demand on all days**, the picture reverses: the raw quantiles cover too little
  (14.4 pp internal, 14.4 pp external) and the recovered quantiles are closer
  (4.2 pp internal, 4.8 pp external); recovered has the lower pinball loss for 5 of 5 quantiles.
- **Neither target is neutral.** Stockout-free days leave out stockout days. Within a series, estimated demand on stockout days is
  higher than recorded sales on stockout-free days in 94.9% of series (median ratio 1.42; an estimate, since
  demand on stockout days is recovered), so a signal centred on full demand looks high against the stockout-free sample. The
  evaluation demand is reconstructed and, on stockout days, is the recovered signal itself, so a raw-sales signal looks low
  against it by construction.
- **This is a centring difference, not an accuracy gain.** Phase 3 already showed it for the median: on the external holdout
  the recovered pipeline's WAPE is essentially unchanged (33.1% → 33.2%) while its bias moves from
  -9.7% to +0.8%. The new quantiles do not change that conclusion.

Figures: `figures/fig1_quantile_calibration.png`, `figures/fig2_pinball_by_horizon.png`. By-horizon values: `tables/t3_quantile_eval_by_horizon.csv`.

![Calibration](../artifacts/reports/final_phase/figures/fig1_quantile_calibration.png)

## 3. Simulation design as run

| Item | Value |
|---|---|
| Store-SKU series | 5,000 (Regime B); 120 fully observable series (Regime A) |
| Cost ratios → quantiles | 0.25 → Q20, 0.5 → Q33.3, 1 → Q50, 2 → Q66.7, 4 → Q80 |
| Shelf lives | 1, 3, 5, 7 days, run separately |
| Review, lead time, issuing | daily end-of-day review; 1-day lead time; FEFO |
| Burn-in | 7 days, simulated but not scored |
| Forecast horizon used by the policy | T+1, re-forecast every day |
| Regime B windows | internal test: days 70–89 (13 scored days per series); external holdout: days 83–96 (7 scored days) |
| Regime A window | internal test, 13 scored days per series, demand known on every simulated day |
| Grid per demand regime | 2 pipelines × 5 cost ratios × 4 shelf lives = 40 pipeline/scenario cells (20 paired comparisons) |
| Bootstrap | paired over store-SKU series, 1,000 replicates, seed 7000, percentile 95% interval |
| Simulation status | complete; every per-cell validity check passed (identical demand for both policies, non-negative orders, lead time, flow balance) |

The simulation has no random component: both policies face exactly the same realized demand, window, burn-in, lead time and
shelf life, and differ only in the forecast signal.

## 4. Business value: Normalized Total Cost

NTC = (Cu·ΣLostSales + Co·ΣSpoilage) / ΣDemand. ΔNTC% = (NTC_raw − NTC_recovered) / NTC_raw × 100; positive means the
recovered-demand policy has the lower cost. Each cell shows ΔNTC% [95% bootstrap interval] and the verdict
(▲ interval above 0 · ● interval contains 0 · ▼ interval below 0).

### 4.1 Regime B · external holdout (main experiment, 5,000 series)

| shelf life (days) | Cu/Co 0.25 (Q20) | Cu/Co 0.5 (Q33.3) | Cu/Co 1 (Q50) | Cu/Co 2 (Q66.7) | Cu/Co 4 (Q80) |
|---|---|---|---|---|---|
| 1 | +8.6% [+7.7, +9.4] ▲ | +9.1% [+8.4, +9.9] ▲ | +9.8% [+8.9, +10.7] ▲ | +11.5% [+10.4, +12.6] ▲ | +14.0% [+12.7, +15.2] ▲ |
| 3 | +22.5% [+21.8, +23.3] ▲ | +23.9% [+22.9, +24.8] ▲ | +25.9% [+24.6, +27.1] ▲ | +29.5% [+27.6, +31.2] ▲ | +33.2% [+30.8, +35.3] ▲ |
| 5 | +22.7% [+21.9, +23.4] ▲ | +24.1% [+23.1, +25.0] ▲ | +26.1% [+24.8, +27.4] ▲ | +29.9% [+28.0, +31.6] ▲ | +33.7% [+31.2, +35.8] ▲ |
| 7 | +22.7% [+21.9, +23.4] ▲ | +24.1% [+23.1, +25.1] ▲ | +26.2% [+24.9, +27.4] ▲ | +30.0% [+28.1, +31.8] ▲ | +33.8% [+31.4, +36.0] ▲ |

### 4.2 Regime B · internal test (5,000 series)

| shelf life (days) | Cu/Co 0.25 (Q20) | Cu/Co 0.5 (Q33.3) | Cu/Co 1 (Q50) | Cu/Co 2 (Q66.7) | Cu/Co 4 (Q80) |
|---|---|---|---|---|---|
| 1 | +11.0% [+10.2, +11.8] ▲ | +11.3% [+10.6, +12.1] ▲ | +12.6% [+11.8, +13.4] ▲ | +14.2% [+13.3, +15.2] ▲ | +17.0% [+16.0, +18.0] ▲ |
| 3 | +23.8% [+23.1, +24.5] ▲ | +25.9% [+25.1, +26.8] ▲ | +29.2% [+28.2, +30.2] ▲ | +33.3% [+31.8, +34.6] ▲ | +37.5% [+35.8, +39.0] ▲ |
| 5 | +24.0% [+23.3, +24.7] ▲ | +26.2% [+25.4, +27.0] ▲ | +29.5% [+28.5, +30.5] ▲ | +33.8% [+32.3, +35.1] ▲ | +38.1% [+36.4, +39.6] ▲ |
| 7 | +24.0% [+23.3, +24.7] ▲ | +26.2% [+25.4, +27.0] ▲ | +29.6% [+28.5, +30.6] ▲ | +33.9% [+32.4, +35.2] ▲ | +38.2% [+36.4, +39.7] ▲ |

### 4.3 Regime A · known demand (reference, 120 series, no added censoring)

| shelf life (days) | Cu/Co 0.25 (Q20) | Cu/Co 0.5 (Q33.3) | Cu/Co 1 (Q50) | Cu/Co 2 (Q66.7) | Cu/Co 4 (Q80) |
|---|---|---|---|---|---|
| 1 | -1.3% [-5.4, +2.3] ● | -1.1% [-4.0, +1.3] ● | +0.7% [-0.8, +2.1] ● | +1.3% [-0.2, +2.7] ● | +0.5% [-1.4, +2.2] ● |
| 3 | +18.7% [+15.4, +22.5] ▲ | +17.2% [+14.3, +20.6] ▲ | +12.1% [+9.6, +14.6] ▲ | +7.6% [+5.1, +10.1] ▲ | -1.1% [-6.4, +4.0] ● |
| 5 | +19.2% [+16.1, +22.7] ▲ | +17.7% [+14.9, +20.8] ▲ | +12.6% [+10.1, +15.1] ▲ | +8.0% [+5.4, +10.6] ▲ | -1.0% [-6.7, +4.6] ● |
| 7 | +19.6% [+16.5, +23.0] ▲ | +17.9% [+15.3, +21.0] ▲ | +12.8% [+10.2, +15.4] ▲ | +8.1% [+5.5, +10.8] ▲ | -1.0% [-6.7, +4.7] ● |

### 4.4 Verdict counts on the primary grid

| regime | window | censoring of forecast history | cells | lower | higher | unclear | n_series |
|---|---|---|---|---|---|---|---|
| B | internal | NONE | 20 | 20 | 0 | 0 | 5000 |
| B | external | NONE | 20 | 20 | 0 | 0 | 5000 |
| A | internal | NONE | 20 | 12 | 0 | 8 | 120 |
| A | internal | LOW | 20 | 20 | 0 | 0 | 120 |
| A | internal | MEDIUM | 20 | 20 | 0 | 0 | 120 |
| A | internal | HIGH | 20 | 20 | 0 | 0 | 120 |

The LOW/MEDIUM/HIGH rows are the pre-existing Regime A variants in which artificial stockouts, calibrated to the cohort's
observed stockout incidence (p25/p50/p75), are imposed on the forecasting history of the same known-demand series.

![ΔNTC% heatmaps](../artifacts/reports/final_phase/figures/fig3_delta_ntc_heatmaps.png)

![ΔNTC% by cost ratio](../artifacts/reports/final_phase/figures/fig4_delta_ntc_by_cost_ratio.png)

## 5. Secondary metrics: the mechanism (shelf life 3 days)

### 5.1 Regime B · external holdout

| Cu/Co | quantile | lost-sales rate raw | lost-sales rate rec. | fill rate raw | fill rate rec. | spoilage÷demand raw | spoilage÷demand rec. | spoilage÷received raw | spoilage÷received rec. | exposure raw | exposure rec. | mean order raw | mean order rec. | orders materially different | order volume change | NTC raw | NTC rec. | ΔNTC% |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.25 | Q20 | 44.9% | 34.7% | 55.1% | 65.3% | 0.03% | 0.05% | 0.05% | 0.08% | 0.023 | 0.042 | 0.639 | 0.757 | 56.9% | +18.6% | 0.1126 | 0.0873 | +22.5% |
| 0.5 | Q33.3 | 34.5% | 26.2% | 65.5% | 73.8% | 0.05% | 0.09% | 0.08% | 0.12% | 0.049 | 0.079 | 0.759 | 0.856 | 51.9% | +12.8% | 0.1731 | 0.1317 | +23.9% |
| 1 | Q50 | 25.2% | 18.6% | 74.8% | 81.4% | 0.09% | 0.16% | 0.13% | 0.19% | 0.094 | 0.140 | 0.868 | 0.947 | 47.7% | +9.0% | 0.2525 | 0.1871 | +25.9% |
| 2 | Q66.7 | 17.4% | 12.2% | 82.6% | 87.8% | 0.19% | 0.30% | 0.23% | 0.34% | 0.163 | 0.230 | 0.959 | 1.022 | 44.6% | +6.6% | 0.3507 | 0.2471 | +29.5% |
| 4 | Q80 | 11.6% | 7.7% | 88.4% | 92.3% | 0.33% | 0.51% | 0.37% | 0.54% | 0.257 | 0.342 | 1.028 | 1.077 | 40.2% | +4.7% | 0.4679 | 0.3127 | +33.2% |

### 5.2 Regime B · internal test

| Cu/Co | quantile | lost-sales rate raw | lost-sales rate rec. | fill rate raw | fill rate rec. | spoilage÷demand raw | spoilage÷demand rec. | spoilage÷received raw | spoilage÷received rec. | exposure raw | exposure rec. | mean order raw | mean order rec. | orders materially different | order volume change | NTC raw | NTC rec. | ΔNTC% |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.25 | Q20 | 45.9% | 34.8% | 54.1% | 65.2% | 0.04% | 0.07% | 0.08% | 0.11% | 0.021 | 0.038 | 0.657 | 0.793 | 63.0% | +20.6% | 0.1152 | 0.0878 | +23.8% |
| 0.5 | Q33.3 | 35.4% | 26.1% | 64.6% | 73.9% | 0.08% | 0.12% | 0.12% | 0.16% | 0.044 | 0.073 | 0.785 | 0.899 | 58.0% | +14.5% | 0.1778 | 0.1317 | +25.9% |
| 1 | Q50 | 26.0% | 18.3% | 74.0% | 81.7% | 0.14% | 0.20% | 0.18% | 0.24% | 0.085 | 0.131 | 0.900 | 0.994 | 54.1% | +10.5% | 0.2609 | 0.1847 | +29.2% |
| 2 | Q66.7 | 17.9% | 11.9% | 82.1% | 88.1% | 0.25% | 0.37% | 0.30% | 0.42% | 0.148 | 0.218 | 0.998 | 1.074 | 50.9% | +7.6% | 0.3614 | 0.2410 | +33.3% |
| 4 | Q80 | 11.9% | 7.4% | 88.1% | 92.6% | 0.43% | 0.59% | 0.49% | 0.64% | 0.237 | 0.326 | 1.072 | 1.131 | 45.4% | +5.4% | 0.4807 | 0.3005 | +37.5% |

### 5.3 Regime A · known demand

| Cu/Co | quantile | lost-sales rate raw | lost-sales rate rec. | fill rate raw | fill rate rec. | spoilage÷demand raw | spoilage÷demand rec. | spoilage÷received raw | spoilage÷received rec. | exposure raw | exposure rec. | mean order raw | mean order rec. | orders materially different | order volume change | NTC raw | NTC rec. | ΔNTC% |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.25 | Q20 | 44.7% | 35.7% | 55.3% | 64.3% | 0.21% | 0.32% | 0.38% | 0.50% | 0.037 | 0.060 | 0.518 | 0.602 | 63.5% | +16.2% | 0.1138 | 0.0925 | +18.7% |
| 0.5 | Q33.3 | 32.0% | 26.2% | 68.0% | 73.8% | 0.36% | 0.45% | 0.53% | 0.60% | 0.081 | 0.112 | 0.637 | 0.692 | 50.2% | +8.6% | 0.1635 | 0.1353 | +17.2% |
| 1 | Q50 | 20.4% | 17.8% | 79.6% | 82.2% | 0.52% | 0.61% | 0.65% | 0.73% | 0.166 | 0.188 | 0.746 | 0.773 | 38.6% | +3.6% | 0.2096 | 0.1842 | +12.1% |
| 2 | Q66.7 | 12.6% | 11.6% | 87.4% | 88.4% | 0.91% | 0.97% | 1.02% | 1.08% | 0.278 | 0.291 | 0.823 | 0.833 | 36.1% | +1.2% | 0.2611 | 0.2414 | +7.6% |
| 4 | Q80 | 7.1% | 7.2% | 92.9% | 92.8% | 1.72% | 1.76% | 1.81% | 1.85% | 0.444 | 0.436 | 0.879 | 0.880 | 36.0% | +0.1% | 0.3013 | 0.3046 | -1.1% |

Exposure = mean end-of-day on-hand per store-SKU. "Orders materially different" = share of daily decisions whose two
orders differ by ≥ 10% or ≥ 1 unit. The same tables for every shelf life are in `tables/t5_business_value_grid.csv`.

![Mechanisms](../artifacts/reports/final_phase/figures/fig5_mechanisms.png)

![Order divergence](../artifacts/reports/final_phase/figures/fig6_order_divergence.png)

![Daily totals](../artifacts/reports/final_phase/figures/fig7_daily_portfolio.png)

## 6. Sensitivity summaries

### 6.1 By cost ratio (averaged over the four shelf lives)

| regime | cost_ratio | quantile | cells | lower cost | no clear difference | higher cost | ΔNTC% min | ΔNTC% mean | ΔNTC% max | Δ fill rate (pp) | Δ spoilage ÷ demand (pp) | Δ order volume (%) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Regime B · external holdout | 0.25 | Q20 | 4 | 4 | 0 | 0 | +8.6 | +19.1 | +22.7 | +10.2 | +0.37 | +19.0 |
| Regime B · external holdout | 0.5 | Q33.3 | 4 | 4 | 0 | 0 | +9.1 | +20.3 | +24.1 | +8.3 | +0.58 | +13.4 |
| Regime B · external holdout | 1 | Q50 | 4 | 4 | 0 | 0 | +9.8 | +22.0 | +26.2 | +6.6 | +0.88 | +9.8 |
| Regime B · external holdout | 2 | Q66.7 | 4 | 4 | 0 | 0 | +11.5 | +25.3 | +30.0 | +5.2 | +1.29 | +7.6 |
| Regime B · external holdout | 4 | Q80 | 4 | 4 | 0 | 0 | +14.0 | +28.7 | +33.8 | +3.9 | +1.67 | +5.8 |
| Regime B · internal test | 0.25 | Q20 | 4 | 4 | 0 | 0 | +11.0 | +20.7 | +24.0 | +11.1 | +0.35 | +21.0 |
| Regime B · internal test | 0.5 | Q33.3 | 4 | 4 | 0 | 0 | +11.3 | +22.4 | +26.2 | +9.3 | +0.58 | +15.1 |
| Regime B · internal test | 1 | Q50 | 4 | 4 | 0 | 0 | +12.6 | +25.2 | +29.6 | +7.7 | +0.91 | +11.4 |
| Regime B · internal test | 2 | Q66.7 | 4 | 4 | 0 | 0 | +14.2 | +28.8 | +33.9 | +6.1 | +1.39 | +8.8 |
| Regime B · internal test | 4 | Q80 | 4 | 4 | 0 | 0 | +17.0 | +32.7 | +38.2 | +4.5 | +1.78 | +6.7 |
| Regime A · known demand | 0.25 | Q20 | 4 | 3 | 1 | 0 | -1.3 | +14.1 | +19.6 | +9.0 | +0.67 | +16.9 |
| Regime A · known demand | 0.5 | Q33.3 | 4 | 3 | 1 | 0 | -1.1 | +12.9 | +17.9 | +5.8 | +0.83 | +9.4 |
| Regime A · known demand | 1 | Q50 | 4 | 3 | 1 | 0 | +0.7 | +9.6 | +12.8 | +2.6 | +0.62 | +3.9 |
| Regime A · known demand | 2 | Q66.7 | 4 | 3 | 1 | 0 | +1.3 | +6.2 | +8.1 | +1.0 | +0.35 | +1.3 |
| Regime A · known demand | 4 | Q80 | 4 | 0 | 4 | 0 | -1.1 | -0.7 | +0.5 | -0.1 | -0.17 | -0.1 |

### 6.2 By shelf life (averaged over the five cost ratios)

| regime | shelf_life | cells | lower cost | no clear difference | higher cost | ΔNTC% min | ΔNTC% mean | ΔNTC% max | Δ fill rate (pp) | Δ spoilage ÷ demand (pp) | Δ order volume (%) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Regime B · external holdout | 1 | 5 | 5 | 0 | 0 | +8.6 | +10.6 | +14.0 | +6.9 | +3.72 | +13.7 |
| Regime B · external holdout | 3 | 5 | 5 | 0 | 0 | +22.5 | +27.0 | +33.2 | +6.9 | +0.08 | +10.3 |
| Regime B · external holdout | 5 | 5 | 5 | 0 | 0 | +22.7 | +27.3 | +33.7 | +6.9 | +0.02 | +10.3 |
| Regime B · external holdout | 7 | 5 | 5 | 0 | 0 | +22.7 | +27.4 | +33.8 | +6.9 | +0.01 | +10.3 |
| Regime B · internal test | 1 | 5 | 5 | 0 | 0 | +11.0 | +13.2 | +17.0 | +7.7 | +3.90 | +15.3 |
| Regime B · internal test | 3 | 5 | 5 | 0 | 0 | +23.8 | +29.9 | +37.5 | +7.7 | +0.08 | +11.7 |
| Regime B · internal test | 5 | 5 | 5 | 0 | 0 | +24.0 | +30.3 | +38.1 | +7.7 | +0.01 | +11.7 |
| Regime B · internal test | 7 | 5 | 5 | 0 | 0 | +24.0 | +30.4 | +38.2 | +7.7 | +0.01 | +11.7 |
| Regime A · known demand | 1 | 5 | 0 | 5 | 0 | -1.3 | +0.0 | +1.3 | +3.7 | +1.73 | +7.4 |
| Regime A · known demand | 3 | 5 | 4 | 1 | 0 | -1.1 | +10.9 | +18.7 | +3.7 | +0.08 | +5.9 |
| Regime A · known demand | 5 | 5 | 4 | 1 | 0 | -1.0 | +11.3 | +19.2 | +3.7 | +0.03 | +5.9 |
| Regime A · known demand | 7 | 5 | 4 | 1 | 0 | -1.0 | +11.5 | +19.6 | +3.7 | +0.01 | +5.8 |

## 7. Statistical reading

- The comparison unit is the store-SKU series; raw and recovered outcomes of a series stay paired in every replicate, and
  days are never resampled on their own.
- An interval entirely above 0 is evidence of lower cost with recovered demand; an interval containing 0 establishes no clear
  difference; an interval entirely below 0 is evidence of higher cost.
- The grid is a predefined sensitivity analysis. No multiple-testing correction is applied and no single cell is taken as the
  result; the conclusion rests on consistency, effect size and intervals across cost ratios and shelf lives.
- Regime A intervals are wider because they rest on 120 series.

## 8. Discussion

**Verdict.** Recovered demand lowers Normalized Total Cost in every cell of the reconstructed-demand experiment, and in part of the known-demand reference. The value depends on the cost ratio and on perishability.

**Did recovery change orders?** Yes. Between 40.1% and 56.9% of daily orders differ materially in the main experiment, and
total order volume is higher with recovered demand in 20 of 20 cells (reference cell: +9.0%).
In the known-demand reference the two policies order more alike as the cost ratio rises: the order-volume difference is
+16.2% at Cu/Co = 0.25 and
+0.1% at Cu/Co = 4.

**Did lost sales change?** Lost sales are lower with recovered demand in 20 of 20 cells (Regime B · external holdout),
20 of 20 (Regime B · internal test) and 16 of 20 (Regime A · known demand). In the reference cell the lost-sales rate
goes from 25.2% to 18.6%.

**Did fill rate change?** Fill rate is higher in 20 of 20, 20 of 20 and 16 of 20 cells
respectively (reference cell: 74.8% → 81.4%).

**Did spoilage change?** Spoilage is higher with recovered demand in 20 of 20, 20 of 20 and
16 of 20 cells. In the reference cell spoilage per unit of demand goes from 0.09% to
0.16%, and average inventory exposure is higher in 15 of 20 cells
(with a 1-day shelf life nothing is carried overnight under either policy, so exposure is zero for both).

**Did NTC change?** In the main experiment the interval is entirely above zero in 20 of 20 cells on the external holdout
(ΔNTC% from +8.6% to +33.8%) and in 20 of 20 on the internal test
(+11.0% to +38.2%). In the known-demand reference it is above zero in 12 of 20 cells,
contains zero in 8 and is below zero in 0 (ΔNTC% from -1.3% to +19.6%).
Across all primary cells, 0 show a significantly higher cost with recovered demand.

**Does the benefit depend on the cost ratio?** Yes, and the direction differs between the regimes. At a 3-day shelf life, ΔNTC%
rises with Cu/Co in Regime B · external holdout and falls with Cu/Co in Regime A · known demand.
In the reference, cells without a clear difference are: every cost ratio at a 1-day shelf life; Cu/Co = 4 at shelf life 3, 5, 7 d.

**Does the benefit depend on shelf life?** Yes. Mean ΔNTC% over the cost ratios is +10.6% at 1 day, +27.0% at 3 days and
+27.4% at 7 days in Regime B · external holdout; in Regime A · known demand it is +0.0%, +10.9% and +11.5%.
With a 1-day shelf life every unsold unit spoils the same day, so the extra units ordered from the recovered signal are paid for
immediately in spoilage.

**Where recovery helps.** In the reconstructed-demand experiment: every cell, most at Cu/Co = 4 with a
7-day shelf life (+33.8%). In the known-demand reference: Cu/Co = 0.25 at shelf life 3, 5, 7 d; Cu/Co = 0.5 at shelf life 3, 5, 7 d; Cu/Co = 1 at shelf life 3, 5, 7 d; Cu/Co = 2 at shelf life 3, 5, 7 d.
When artificial stockouts calibrated to the cohort's observed incidence are imposed on the forecasting history of the known-demand
series, the interval is above zero in 60 of 60 cells across the three intensities (§4.4).

**Where it does not.** In the known-demand reference without added censoring, no clear difference is established for
every cost ratio at a 1-day shelf life; Cu/Co = 4 at shelf life 3, 5, 7 d. Two different things happen there. With a 1-day shelf life the policies do order differently
(order volume +19.2% at Cu/Co = 0.25), but the lower lost sales
(44.8% → 35.8%) are offset by same-day spoilage
(3.7% → 6.1% of demand). At Cu/Co = 4 the two policies order
almost the same volume (+0.1% at a 3-day shelf life), so their outcomes are close.

**How the two regimes should be read together.** Regime B covers the whole cohort and the days on which stockouts actually
happened, but its demand on those days is the recovered estimate, which favours the recovered policy. Regime A uses known demand,
but only on the 120 series with no stockout on any internal-test day; before the test window they had a stockout on
33.5% of days, against 44.8% for the whole cohort. The main experiment is therefore an upper-leaning estimate, and the
reference describes a less-censored subset that is not representative of the cohort.

**RQ4. Do recovered-demand forecasts lead to different and better replenishment decisions?** Different: yes, in every cell.
Better, measured by NTC: yes throughout the reconstructed-demand experiment; in the known-demand reference, yes in 12 of
20 cells and not established in 8.

**RQ5 / business value. Does recovery create measurable value once both lost sales and spoilage are counted?** Recovered demand lowers Normalized Total Cost in every cell of the reconstructed-demand experiment, and in part of the known-demand reference. The value depends on the cost ratio and on perishability.
The mechanism in the main experiment is the one the secondary metrics show: higher orders, fewer lost sales and a higher fill
rate, bought with more spoilage and inventory. This is a re-centred demand signal producing differently centred orders. It is not evidence of a more accurate
forecast: Phase 3 forecast error did not fall (external WAPE 33.1% → 33.2%;
internal test 33.9% → 34.4%).

## 9. Relation to the superseded sim-1.0 results

The repository already contained an earlier decision-layer run (sim-1.0, 2026-09-30), which ordered at
the rounded levels 0.3333/0.6667 and reported the un-normalized cost. It is superseded by this run and
remains in git at `42d73a7`. On the primary grid (120 cells, lead time 1),
ΔNTC% moved by at most **0.54 pp** (mean 0.10 pp) and
**0** interval verdicts changed. Including the lead-time-2 sensitivity,
1 verdict(s) changed. Table: `tables/t12_sim_1_1_vs_sim_1_0.csv`.

## 10. Limitations

- **Scope.** One retailer, one quarter, this frozen 5,000-series cohort, this recovery method, this forecasting framework, five cost
  ratios, four shelf lives and this simulation design. Nothing here establishes general retail applicability.
- **No prices.** All values are normalized and relative. They are not monetary savings and cannot be converted into money.
- **Simulation, not a field trial.** The results are counterfactual; they do not establish real-world causal savings.
- **Regime B demand is reconstructed.** Demand during natural stockouts is unobservable. The evaluation demand on those days is the
  frozen recovered estimate, not ground truth, and it is the signal the recovered policy was trained on.
- **Regime A is small and selected.** 120 series with no stockout in the test window (33.5% stockout days in their
  history against 44.8% for the cohort); its artificial-censoring variants are controlled scenarios, not observed history.
- **Open loop.** Forecasts use the dataset history, not the simulator's own sales, so the feedback from a policy's stockouts to its
  future forecasts is not modelled.
- **Shelf life and lead time are scenarios**, not observed facts; the lead time is 1 day throughout the primary grid.
- **Calibration targets are imperfect** (§2): neither scoring target is a neutral sample of true demand.
- **Decision quantiles are made non-crossing** by a minimum-change projection around the frozen median (D-033); the adjustment
  is small (§1.1) but it is a post-processing step.
- **No multiple-testing correction** over the predefined grid.

## 11. Reproduce

```bash
python scripts/run_quantile_extension.py     # forecast-1.1 models, evaluation, decision quantiles
python scripts/run_simulation.py             # sim-1.1 grid, bootstrap, daily artifacts
python scripts/package_results.py            # serving tables for the app and Neon
python scripts/write_final_phase_report.py   # this document, tables and figures
python scripts/export_daily_trajectories.py --out trajectories.parquet   # every daily order of every cell
```

Tables: `artifacts/reports/final_phase/tables/`. Figures: `artifacts/reports/final_phase/figures/`.
Machine-readable summary: `artifacts/reports/final_phase/final_phase_summary.json`.
