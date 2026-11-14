# DemandLens Results: From Censored Sales to Better Orders

> **Note (2026-11-14).** This is the summary as generated on 2026-09-30. RQ1–RQ3 below are the frozen Phase 1–3 results and are
> unchanged. The RQ4–RQ5 numbers come from the earlier sim-1.0 run, which the final phase superseded (exact decision quantiles,
> normalized NTC; ΔNTC% moved by at most 0.54 pp on the primary grid). The current results are in
> [`results_final_phase.md`](results_final_phase.md).

Generated 2026-09-30 from committed artifacts (cohort **COH-5000-7f0b57bf**,
recovery method **seasonal_profile**). Every economic figure is **normalized, relative, counterfactual and
scenario-based**; none is an AED/USD saving. Regime B demand is reconstructed, not ground truth.

## RQ1: How much demand information is distorted by stockouts?
- Across all 50,000 series, only **55.7%** of store-SKU-days are stockout-free in 06:00–21:59. Overnight hours are flagged out of stock about 40% of the time.
- In the cohort, **44.2%** of store-SKU-days (days 0–89) have at least one daytime stockout hour.
- Recovered demand exceeds recorded sales by **19.5%** in aggregate.
- Recorded sales are strongly coupled to stockouts: ρ_DS = **-0.559** (the reference paper reports −0.57).

## RQ2: Can latent demand be recovered under realistic censoring?
Controlled masking hides genuinely observed demand using empirical episodes: frequency, duration,
timing and day-to-day clustering. Validation uses 5 replications (seeds 2000–2004) and the final
test uses seed 3000. ρ_DS is computed on natural stockout days.

| method | val daily WAPE | val daily WPE | test daily WAPE | test daily WPE | test hourly MAE | rho_DS (0-89) | PI90 coverage |
|---|---|---|---|---|---|---|---|
| seasonal_profile | 0.1964 | 0.03057 | 0.2145 | 0.007746 | 0.06514 | -0.02615 | 0.8701 |
| tobit | 0.7251 | 0.5762 | 0.7492 | 0.5917 | 0.1375 | 0.4348 | 0.8917 |
| gbm | 0.5614 | 0.5113 | 0.5344 | 0.4615 | 0.1058 | 0.4354 | 0.8948 |

- **seasonal_profile** is selected on validation and frozen before test. It recovers hidden daily demand with a test WAPE of 21.4% and a bias of +0.8%, and decouples recovered demand from stockouts (ρ_DS ≈ 0).
- **Tobit and GBM over-predict** hidden demand under controlled masking. On validation in-stock hours the GBM is unbiased out of time, but it learns the natural MNAR coupling "fewer in-stock hours ⇒ higher remaining demand". Demand-independent masking does not reproduce that coupling. The finding shows how the choice of validation protocol shapes which recovery method looks best.
- 90% conformal intervals (calibrated on validation) cover 87.0% of test-masked days for seasonal_profile, slightly below nominal.

## RQ3: Does recovered demand improve 7-day forecasting?
LightGBM direct 7-horizon models; identical features, hyperparameters, seeds, origins and scoring
masks. Only stockout-free target days are scored.

| segment | WAPE raw | WAPE recovered | WPE raw | WPE recovered | MAE raw | MAE recovered | scored target-days |
|---|---|---|---|---|---|---|---|
| validation | 0.328 | 0.3413 | -0.01389 | 0.1101 | 0.3294 | 0.3427 | 172711 |
| internal_test | 0.3391 | 0.3438 | -0.07066 | 0.04608 | 0.3585 | 0.3634 | 281933 |
| external | 0.3311 | 0.3318 | -0.09709 | 0.007769 | 0.3931 | 0.394 | 20581 |

On the external holdout, recovery **does not improve** accuracy (WAPE 33.1% → 33.2%) and **reduces** systematic bias (WPE -9.7% → +0.8%).

## RQ4: Do the forecasts change decisions and operational outcomes?
Default scenario `B-external-NONE-R1.0-S3-L1` (Cu/Co = 1, S = 3, L = 1, external holdout):
- Material order change (≥ 10% or ≥ 1 unit) on **47.7%** of daily decisions.
- REV = **+25.9%** (95% CI +24.6% to +27.1%).

| pipeline | fill_rate | lost_sales_rate | spoilage_rate | inventory_exposure | ntc |
|---|---|---|---|---|---|
| raw | 0.7485 | 0.2515 | 0.00126 | 0.09446 | 1.176e+04 |
| recovered | 0.8144 | 0.1856 | 0.001896 | 0.1399 | 8715 |

**Interpretation caveat (Regime B).** On censored days, the Regime B evaluation demand is the
same frozen recovered demand the recovered pipeline is trained on. Regime B REV therefore partly
reflects agreement between the policy's demand signal and the evaluation trajectory, and it is an
upper-leaning, reconstructed-demand estimate. **Regime A (known demand) is the controlled test.**
With no artificial censoring there, the gain is smaller and vanishes when lost sales are expensive
(see RQ5).

## RQ5: When does recovery matter most?
REV by shelf life (rows) and Cu/Co (columns), Regime B external, L = 1:

| shelf_life | 0.25 | 0.5 | 1.0 | 2.0 | 4.0 |
|---|---|---|---|---|---|
| 1 | +8.7% | +9.1% | +9.8% | +11.3% | +13.7% |
| 3 | +22.5% | +23.7% | +25.9% | +29.1% | +33.0% |
| 5 | +22.7% | +23.9% | +26.1% | +29.5% | +33.6% |
| 7 | +22.7% | +23.9% | +26.2% | +29.6% | +33.7% |

Regime B internal test window, L = 1:

| shelf_life | 0.25 | 0.5 | 1.0 | 2.0 | 4.0 |
|---|---|---|---|---|---|
| 1 | +11.0% | +11.2% | +12.6% | +14.0% | +16.8% |
| 3 | +23.8% | +25.8% | +29.2% | +32.8% | +37.5% |
| 5 | +24.0% | +26.1% | +29.5% | +33.3% | +38.1% |
| 7 | +24.0% | +26.1% | +29.6% | +33.4% | +38.1% |

Lead time L = 2, external:

| shelf_life | 0.25 | 0.5 | 1.0 | 2.0 | 4.0 |
|---|---|---|---|---|---|
| 1 | +8.0% | +8.0% | +9.2% | +10.6% | +13.8% |
| 3 | +24.6% | +24.9% | +26.5% | +28.6% | +32.0% |
| 5 | +25.0% | +25.6% | +27.2% | +29.3% | +32.7% |
| 7 | +25.1% | +25.7% | +27.4% | +29.5% | +32.8% |

REV is positive in 20 of 20 cost-ratio × shelf-life cells on the external holdout (L = 1). The 95% CI lies entirely above zero in 20 cells and entirely below zero in 0.

Regime A: known demand on 120 fully observable series, with artificial censoring of the forecast history (S = 3, L = 1):

| intensity | cost_ratio | rev | rev_ci_low | rev_ci_high |
|---|---|---|---|---|
| HIGH | 0.25 | 0.45 | 0.414 | 0.4846 |
| HIGH | 0.5 | 0.4757 | 0.4384 | 0.5104 |
| HIGH | 1 | 0.4473 | 0.4088 | 0.484 |
| HIGH | 2 | 0.4137 | 0.3751 | 0.4535 |
| HIGH | 4 | 0.3558 | 0.3051 | 0.4023 |
| LOW | 0.25 | 0.3841 | 0.3496 | 0.4202 |
| LOW | 0.5 | 0.4029 | 0.367 | 0.4375 |
| LOW | 1 | 0.3657 | 0.3299 | 0.4017 |
| LOW | 2 | 0.3206 | 0.2818 | 0.3615 |
| LOW | 4 | 0.2617 | 0.2105 | 0.3092 |
| MEDIUM | 0.25 | 0.4203 | 0.3834 | 0.4569 |
| MEDIUM | 0.5 | 0.4432 | 0.4044 | 0.48 |
| MEDIUM | 1 | 0.4054 | 0.3669 | 0.443 |
| MEDIUM | 2 | 0.3662 | 0.3288 | 0.4046 |
| MEDIUM | 4 | 0.305 | 0.2523 | 0.3579 |
| NONE | 0.25 | 0.1867 | 0.1543 | 0.2247 |
| NONE | 0.5 | 0.1741 | 0.1449 | 0.2043 |
| NONE | 1 | 0.1211 | 0.09585 | 0.1456 |
| NONE | 2 | 0.07773 | 0.05244 | 0.1032 |
| NONE | 4 | -0.01051 | -0.06207 | 0.03911 |

Segments in the default scenario:

| segment_type | segment | n_series | rev | fill_rate_raw | fill_rate_recovered | spoilage_rate_raw | spoilage_rate_recovered |
|---|---|---|---|---|---|---|---|
| volume_tier | A | 2897 | 0.2652 | 0.7597 | 0.8242 | 0.00107 | 0.001678 |
| volume_tier | B | 1443 | 0.2533 | 0.7137 | 0.7874 | 0.002073 | 0.002853 |
| volume_tier | C | 660 | 0.2185 | 0.705 | 0.7703 | 0.001657 | 0.002265 |
| stockout_tier | High | 312 | 0.3304 | 0.7359 | 0.8238 | 0.0008212 | 0.001307 |
| stockout_tier | Low | 2919 | 0.2457 | 0.7428 | 0.8068 | 0.001449 | 0.001994 |
| stockout_tier | Medium | 1769 | 0.255 | 0.7595 | 0.8217 | 0.001139 | 0.001938 |
| category | 0 | 38 | 0.2673 | 0.7351 | 0.8063 | 0.001535 | 0.00146 |
| category | 10 | 296 | 0.4713 | 0.6474 | 0.8141 | 0.0008224 | 0.000943 |
| category | 11 | 48 | 0.3047 | 0.6628 | 0.7668 | 0.00287 | 0.003267 |
| category | 12 | 4 | 0.4748 | 0.6567 | 0.8366 | 0 | 0.02075 |
| category | 13 | 3 | 0.1699 | 0.5566 | 0.632 | 0 | 0 |
| category | 14 | 22 | 0.1633 | 0.7606 | 0.8007 | 0.001811 | 0.002729 |
| category | 15 | 71 | 0.2183 | 0.7496 | 0.8053 | 0.0009119 | 0.001796 |
| category | 16 | 713 | 0.2656 | 0.7465 | 0.8148 | 0.001435 | 0.002202 |
| category | 17 | 12 | 0.2674 | 0.793 | 0.8483 | 0 | 0 |
| category | 18 | 231 | 0.2133 | 0.7627 | 0.8134 | 0 | 7.44e-05 |
| category | 19 | 1 | -0.07731 | 0.7161 | 0.6942 | 0 | 0 |
| category | 20 | 557 | 0.2715 | 0.7799 | 0.8398 | 0.0002614 | 0.0002958 |
| category | 21 | 279 | 0.1347 | 0.7808 | 0.8104 | 3.289e-05 | 0.000113 |
| category | 22 | 33 | 0.2099 | 0.8031 | 0.846 | 0.00426 | 0.004982 |
| category | 23 | 30 | 0.2925 | 0.8305 | 0.8795 | 0.003719 | 0.001921 |
| category | 24 | 146 | 0.1334 | 0.7514 | 0.7847 | 0.0002944 | 0.0003835 |
| category | 25 | 37 | 0.349 | 0.7807 | 0.8573 | 0.0006497 | 0.0003972 |
| category | 26 | 4 | 0.1593 | 0.509 | 0.5872 | 0 | 0 |
| category | 27 | 19 | 0.3332 | 0.6996 | 0.7997 | 0 | 0 |
| category | 28 | 201 | 0.1637 | 0.8153 | 0.8466 | 0.001766 | 0.002666 |
| category | 29 | 347 | 0.2374 | 0.7448 | 0.8085 | 0.00187 | 0.005091 |
| category | 3 | 11 | 0.00716 | 0.6387 | 0.6418 | 0.008274 | 0.009084 |
| category | 30 | 63 | 0.261 | 0.7948 | 0.8489 | 0.002299 | 0.002231 |
| category | 31 | 194 | 0.2654 | 0.7416 | 0.8108 | 0.00123 | 0.001588 |
| category | 4 | 1087 | 0.2928 | 0.7408 | 0.817 | 0.0003915 | 0.0005299 |
| category | 5 | 162 | 0.1728 | 0.5914 | 0.671 | 0.02601 | 0.03222 |
| category | 6 | 6 | 0.08805 | 0.8116 | 0.8282 | 0 | 0 |
| category | 7 | 102 | 0.1832 | 0.7026 | 0.7578 | 0.004443 | 0.004352 |
| category | 8 | 283 | 0.2655 | 0.7343 | 0.805 | 0.0003287 | 0.0004066 |
| recovery_confidence | HIGH | 2641 | 0.2021 | 0.7795 | 0.8244 | 0.0005579 | 0.0008212 |
| recovery_confidence | LOW | 303 | 0.5418 | 0.5452 | 0.7962 | 0.005916 | 0.007534 |
| recovery_confidence | MEDIUM | 1936 | 0.3046 | 0.6968 | 0.7908 | 0.002323 | 0.003453 |
| recovery_confidence | NOT_NEEDED | 120 | 0.154 | 0.776 | 0.8132 | 0.006985 | 0.009042 |

## Portfolio
- Store-SKUs with at least one stockout-opportunity flag: 4,944 of 5,000.
- Decision risk: HIGH: 2,688, LOW: 1,439, MEDIUM: 873.

## Separation of statistical and operational evidence
Forecast accuracy (RQ3) and business value (RQ4–RQ5) are reported separately. A better forecast is
not treated as proof of better orders: REV depends on the cost ratio and shelf life, and it can be
negative when higher orders spoil.

## Limitations
- One retailer and one quarter.
- Normalized units with no prices.
- Open-loop simulation.
- Shelf life and lead time are scenarios; L = 0 is equivalent to L = 1 (D-022).
- Regime B demand is reconstructed.
- Regime A is limited to fully observable windows, which are biased toward low stockout.
- Recovery selection depends on the masking protocol (RQ2 finding).
