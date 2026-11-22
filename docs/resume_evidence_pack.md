# DemandLens — Resume Evidence Pack

**DemandLens — Demand Recovery & Inventory Decision Intelligence**
*Latent Demand Recovery & Perishable Inventory Decision Analytics*
Research title: *From Censored Sales to Better Orders: Quantifying the Business Value of Latent Demand
Recovery in Perishable Retail Inventory Decisions* (Charvi Adita Das, BITS Pilani Dubai, Design Project)

Prepared 2026-10-15 from the completed project. **No research stage was re-run.** Every number below
was read from committed artifacts on `main`, or aggregated from them by a lightweight read-only query.
Key values were cross-checked against the live Neon database; they match. Where a value is an
aggregation that no report states, it is marked **[derived]** with the artifact it comes from.

> **Status update (2026-11-15).** The final phase (forecast-1.1 decision quantiles, sim-1.1 rolling Newsvendor) superseded sim-1.0 on
> 2026-11-14. The detailed simulation and value tables below are the 2026-10-15 sim-1.0 snapshot. Under sim-1.1, ΔNTC% moved by at most
> 0.54 pp on the primary grid and no verdict changed. The headline figures quoted here are unchanged: reference cell ΔNTC% +25.9%
> (+24.6, +27.1), NTC 0.2525 → 0.1871, fill rate 74.8% → 81.4%, Regime A reference +12.1%. The Regime B external range is now +8.6% to +33.8%.
> Regime A (no added censoring): 12/20 cells above zero, 8 contain zero, none below. Exact sim-1.1 values are in `docs/results_final_phase.md`.
> Decision-risk counts in this pack are the final sim-1.1 values (HIGH 2,689 · MEDIUM 872 · LOW 1,439; corrected 2026-11-22). The sim-1.0
> snapshot had HIGH 2,688 · MEDIUM 873, as recorded in `docs/results.md`.
> Productization facts in this pack are current as of 2026-11-15: Neon holds 1,100,469 rows in 24 serving tables (sim-1.1); the app has 11 pages
> and is deployed on Streamlit Community Cloud with a verified live Neon connection (all 11 pages passed the final acceptance test, `c542daa`).
> Final UAT closed on 2026-11-22 on build `7781d97` (v0.2.0): 317/317 cases, 40/40 scenario cells, 11/11 live sections; temporary UAT
> records removed, so `manager_decisions` and `decision_history` are empty (`docs/uat_closure_2026-11-22.md`).

**Scope labels used throughout**

| Label | Meaning |
|---|---|
| POP | Population: all 50,000 store-SKU series of FreshRetailNet-50K |
| COH | Frozen cohort COH-5000-7f0b57bf (5,000 series); all model, decision and value results |
| VAL | Validation (days 56–69) · ITEST internal test (days 70–89) · EXT external holdout (days 90–96, separate file) |
| MASK | Controlled masking of genuinely observed days (recovery accuracy) |
| RA | Regime A: controlled known-demand experiment (120 fully observable series) |
| RB | Regime B: reconstructed-demand counterfactual (all 5,000 series) |

**Economics label.** All costs are *normalized, relative, counterfactual and scenario-based*. The
dataset has normalized units and no prices. **No AED/USD figure may be claimed.**

---

## 1. Project chain (what was actually built)

```
FreshRetailNet-50K (pinned, SHA-256 verified)
 → population profiling (50,000 series, 116.4M hourly observations)
 → automated stratified frozen cohort (5,000 series, seed 1000)
 → demand recovery: seasonal profile vs Tobit vs LightGBM, controlled masking, ρDS, conformal intervals
 → parallel raw vs recovered LightGBM 7-day quantile forecasts (86 models)
 → Newsvendor replenishment decisions (critical-ratio quantiles)
 → FEFO perishable-inventory simulation, Regimes A and B (240 scenarios)
 → normalized business value (NTC, REV, paired bootstrap CIs)
 → Neon PostgreSQL serving layer (1,100,469 rows in 24 serving tables, sim-1.1; loaded and validated)
 → 11-page Streamlit decision-support app with manager override and decision history
```

---

## 2. Project scale (Part 4)

| Metric | Exact value | Scope | Source |
|---|---|---|---|
| Store-SKU series | 50,000 (all complete, 0 excluded) | POP | `artifacts/reports/profiling/profile.json` (`id_consistency`); `artifacts/cohort/cohort_manifest.json` |
| Stores · cities · products | 898 · 18 · 865 | POP | `profile.json` `id_consistency` |
| Category hierarchy | 7 → 32 → 84 → 233 (strictly nested) | POP | `profile.json` `id_consistency` |
| Period | 97 days, 2024-03-28 → 2024-07-02 | POP | `profile.json` `split` |
| Daily store-SKU records | 4,850,000 (4,500,000 train file + 350,000 eval file) | POP | `profile.json` `hourly.rows` |
| Hourly observations | 116,400,000 (87,610,531 in-stock + 28,789,469 out-of-stock flags) | POP | `profile.json` `hourly.hours_stock_status_value_counts` |
| Stockout episodes, trading window (06:00–21:59), days 0–69 | 1,669,210 | POP | `profile.json` `hourly.episodes_window_train_val.total` |
| Stockout episodes, 24-hour view | 2,166,263 | POP | `profile.json` `hourly.episodes_24h.total` |
| Split, store-SKU-days | TRAIN 2,800,000 · VAL 700,000 · ITEST 1,000,000 · EXT 350,000 **[derived: 50,000 × 56/14/20/7 days]** | POP | `profile.json` `split.segments` |
| Cohort series | 5,000 | COH | `cohort_manifest.json` |
| Cohort coverage | 867 stores · 18 cities · 542 products · 29 of 32 first-level categories | COH | `artifacts/app/stores.parquet`, `skus.parquet`; `docs/results_to_model_testing.md` §5 |
| Cohort store-SKU-days | 485,000 (TRAIN 280,000 · VAL 70,000 · ITEST 100,000 · EXT 35,000) | COH | `artifacts/app/recovery_results.parquet` (`segment`) |
| Cohort censored store-SKU-days (days 0–89) | 199,028 of 450,000 (44.2%) | COH | `recovery_results.parquet` [derived count]; share in `artifacts/reports/final_results.json` `rq1` |
| Real stockout episodes in masking library | 167,204 (572 strata) | COH, days 0–69 | `artifacts/recovery/recovery_report.json` `masking_library` |
| Masked store-SKU-days, validation | 92,695 (656,078 masked hours), 5 replications | COH VAL MASK | `recovery_report.json` `validation.*.pooled` |
| Masked store-SKU-days, final test | 25,275 (181,564 masked hours), seed 3000 | COH ITEST MASK | `recovery_report.json` `internal_test` |
| Recovery training rows | Tobit 1,000,000 hourly rows · GBM 1,500,000 hourly rows | COH TRAIN | `recovery_report.json` `fit_info` |
| Forecast models | 86 LightGBM models (43 per pipeline: 7 horizons × 5 quantiles + 4 critical-ratio quantiles × 2 horizons) | COH | `artifacts/app/model_versions.parquet` (89 versions = 86 forecast + 3 recovery) |
| Forecast origins | 23 (VAL 8: days 55–62 · ITEST 14: days 69–82 · EXT 1: day 89) | COH | `docs/methodology.md` §11 |
| Scored forecast target-days | 172,711 (VAL) · 281,933 (ITEST) · 20,581 (EXT) | COH | `final_results.json` `rq3` |
| Simulation scenarios | 240 (RA 160 = 4 censoring intensities × 5 cost ratios × 4 shelf lives × 2 lead times; RB 80 = 2 windows × 5 × 4 × 2) | COH | `artifacts/app/scenarios.parquet` |
| Pipeline-level simulation runs | 480 (240 scenarios × raw/recovered) | COH | `artifacts/app/simulation_runs.parquet` |
| Store-SKU × scenario simulations | 419,200 per pipeline, 838,400 in total **[derived: 80 × 5,000 + 160 × 120, × 2]** | COH | `scenarios.parquet`, `simulation_report.json` |
| Cost-ratio · shelf-life · lead-time scenarios | Cu/Co ∈ {0.25, 0.5, 1, 2, 4} · S ∈ {1, 3, 5, 7} days · L ∈ {1, 2} days (L = 0 equivalent to L = 1, D-022) | COH | `scenarios.parquet`; `simulation_report.json` |
| Censoring-intensity scenarios | 4 (NONE, LOW, MEDIUM, HIGH) | COH RA | `simulation_report.json` `regime_a` |
| Replenishment recommendations stored | 100,000 (5,000 store-SKUs × 5 cost ratios × 4 shelf lives, decision day 89) | COH | `artifacts/simulation/decisions.parquet` |
| Bootstrap | 1,000 paired series-level resamples, seed 7000 | COH | `docs/methodology.md` §16 |
| Neon rows | 1,100,469 rows in 24 serving tables (28 tables in total; migrations 001–003) | Neon | live row counts, 2026-11-15 |
| Streamlit pages | 11 (Story 5 · Decision 3 · Evidence 3) | App | `app/streamlit/Home.py` |
| Automated tests | 179 (160 offline + 16 live-Neon + 3 scratch-database upgrade tests) | Repo | `pytest --co` on `c542daa` |
| Python code | 8,219 lines across `src/`, `scripts/`, `app/`, `tests/` **[derived: `wc -l`]** | Repo | repository |

---

## 3. Business problem findings (Part 5)

| Finding | Exact value | Scope | Source |
|---|---|---|---|
| Store-SKU-days with ≥ 1 out-of-stock hour in trading hours | **44.3%** train file (days 0–89); 41.0% eval file | POP | `profile.json` (`observable_days_window` 2,507,994 / 4,500,000) |
| Fully observable (stockout-free) days | 55.7% (days 0–89) | POP | `final_results.json` `rq1.observable_day_share_population` |
| Trading-window hours out of stock | **19.9%** | POP train file | `profile.json` (mean `stock_hour6_22_cnt` 3.18 / 16) |
| Days out of stock for the whole trading window | 4.0% (181,791 days) | POP train file | `profile.json` `domains.stock_hour6_22_cnt.16` |
| Evening concentration | Hourly out-of-stock rate **5.0% at 07:00 → 41.0% at 21:00** | POP train file | `profile.json` `stockout_rate_by_hour` |
| Episode structure | 93.8% of stockout days have one episode; 9.0% of episodes last the full 16 h; 25.3% last ≤ 3 h | POP days 0–69 | `profile.json` `episodes_window_train_val` |
| Episode start timing | 13.6% start at opening (06:00); 30.7% start 16:00–18:00 | POP days 0–69 | same |
| Sales during out-of-stock hours | 2.9% of out-of-stock hours still record a sale (treated as a lower bound) | POP | `profile.json` `sales_during_stockout_hours` |
| Sales–stockout coupling | ρDS (raw sales) **−0.559** (paper reports −0.57) | COH days 0–89 | `recovery_report.json` `rho_ds` |
| Volume concentration | Top 20% of series carry 48.4% of volume; Gini 0.391; skewness 5.38 | POP TRAIN | `docs/decision_evidence/D-004_tier_analysis.md` |
| Long tail | ABC tiers: A 57.9% of series carry 80% of volume; C 13.2% of series are the tail | POP TRAIN | D-004; `representativeness.json` |
| Chronic stockouts | 1,352 series out of stock > 50% of trading hours; 244 series have no observable TRAIN day | POP TRAIN | D-004; `docs/results_to_model_testing.md` §4 |
| Observability falls with stockout intensity | Fully observable TRAIN days: Low 62.6% · Medium 44.2% · High 24.8% | POP TRAIN | `docs/results_to_model_testing.md` §4 (D-003/D-004) |
| Demand Visibility Score (DVS, 0–100) | Cohort mean 80.2, median 82.4; median High-stockout tier 58.2 vs Low 84.7 | COH days 0–89 | `artifacts/app/store_skus.parquet` (`dvs`) [derived] |

**Strongest 3–5 for a resume:** 44.3% of 4.85M store-SKU-days censored; 19.9% of trading hours out of
stock; out-of-stock rate rising from 5.0% (07:00) to 41.0% (21:00); ρDS −0.559; 1,352 series out of
stock more than half the time.

---

## 4. Cohort and experimental design (Part 6)

| Item | Value | Source |
|---|---|---|
| Population → cohort | 50,000 eligible (0 excluded) → **5,000** (COH-5000-7f0b57bf, hash `7f0b57bf…`) | `cohort_manifest.json` |
| Method | Automated implicit stratification (volume tier → stockout tier → city → category → volume) with systematic sampling; proportional, self-weighting (design weight 10) | `cohort_manifest.json` |
| Tiers | Volume ABC at 80/15/5% cumulative volume; stockout tiers by 1-D k-means (Jenks), breaks 20.6% / 38.3% | `cohort_manifest.json` |
| Seed | 1000 (diagnostic draws 8000–8004) | `cohort_manifest.json` |
| Size rule | Smallest of {5,000, 7,000, 9,000} passing every predefined criterion; all passed, so 5,000; no model result used | `artifacts/cohort/size_selection.json` |
| Max \|SMD\| | **0.0069** (threshold 0.10) | `representativeness.json`, `size_selection.json` |
| Max TVD | **0.0087** (threshold 0.05; first-level category) | same |
| Stability (CV over 6 draws) | ≤ 0.26% (threshold 2%) | `size_selection.json` |
| Smallest volume × stockout cell | 68 series (threshold 30) | `size_selection.json` |
| Statistics window | TRAIN days 0–55 only (leakage control) | `cohort_manifest.json` |
| Split | TRAIN 56 d · VAL 14 d · ITEST 20 d · EXT 7 d (separate file) | `profile.json` `split` |
| Leakage controls | Recovery fit on TRAIN only; method selection and interval calibration on VAL only; EXT used only for final evaluation; no future weather or promotions in forecasts; tested in `tests/leakage/` | `docs/methodology.md` §3–4, §11 |
| Provenance | Every run recorded with dataset revision/checksum, cohort hash, seeds, model versions, commit; "clean" = no modified/untracked code or config | `artifacts/registry/experiments.jsonl` |

**Why this is rigour:** every representativeness gap is at least 10× inside its threshold, the cohort
size was fixed by a rule set before any model ran, and selection, calibration and testing used
disjoint time segments. Strongest resume metrics: 50,000 → 5,000 automated stratified cohort;
max SMD 0.007 / max TVD 0.009; 4-segment chronological split with an untouched external holdout.

---

## 5. Demand recovery models (Part 7)

Evaluation: controlled masking with real stockout patterns (167,204-episode library). Daily totals on
masked days. VAL pooled over 5 replications (92,695 masked days); test = single seed-3000 draw on
ITEST (25,275 masked days).

| Method | VAL WAPE | VAL WPE | Test WAPE | Test WPE | Test daily MAE | Test hourly MAE | ρDS days 0–89 | ρDS ITEST | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **Seasonal profile** | **19.6%** | +3.1% | **21.4%** | **+0.8%** | **0.234** | 0.0651 | **−0.026** | +0.036 | **Selected** |
| Tobit censored regression | 72.5% | +57.6% | 74.9% | +59.2% | 0.817 | 0.1375 | +0.435 | +0.320 | Not selected |
| Gradient-boosted ML (LightGBM) | 56.1% | +51.1% | 53.4% | +46.2% | 0.583 | 0.1058 | +0.435 | +0.389 | Not selected |

Source: `artifacts/reports/final_results.json` `rq2`; `artifacts/app/recovery_runs.parquet`; `artifacts/recovery/recovery_report.json`.

- **Selection rule (fixed in advance):** lowest VAL daily WAPE on masked days, pooled over 5
  replications; tie-break \|WPE\|. Ranking: seasonal profile → GBM → Tobit. (`artifacts/recovery/selection.json`)
- **Frozen before test:** selection frozen 2026-09-30 22:05:48 UTC, before test masking was scored.
- **Margin:** 36.5 points of VAL WAPE over GBM, 52.9 over Tobit [derived from `selection.json`].
- **Stability:** VAL WAPE across 5 replications 19.5–19.9%, SD 0.17 points (`recovery_report.json` `replication_sd`).
- **Stratified test (seasonal profile):** WAPE Volume A 20.0% / B 26.7% / C 25.8%; Stockout Low 21.3% /
  Medium 20.8% / High 24.2% (WPE High −10.8%, i.e. slight under-estimation) (`recovery_report.json`).
- **How to state the finding:** *under this controlled, demand-independent masking protocol*, the
  simpler seasonal profile was the only method that was both accurate and nearly unbiased; Tobit and
  GBM over-estimated hidden demand by roughly half and over-corrected ρDS. The ranking is conditional
  on the protocol (the project's own RQ2 finding).

**Strongest resume numbers:** benchmarked 3 recovery methods; selected method test WAPE 21.4% with
+0.8% bias on 25,275 masked store-SKU-days vs 53–75% WAPE for the alternatives; ρDS −0.559 → −0.026.

---

## 6. Latent demand findings (Part 8)

| Finding | Exact value | Scope | Source |
|---|---|---|---|
| Recovered demand vs recorded sales | **+19.5%** aggregate (576,208 vs 483,817 normalized units over 485,000 days); median series +16.7% | COH days 0–89 | `final_results.json` `rq1`; `store_skus.parquet`; Neon parity sums |
| By stockout tier | Low +14.1% (37.7% days censored) · Medium +20.4% (50.9%) · **High +48.8%** (67.0%) | COH | `docs/results_to_model_testing.md` §11 R4 (from `series_recovery.csv`) |
| Store-SKUs where recovered ≥ observed by 10% or ≥ 1 unit/day | 4,654 of 5,000 (93.1%) | COH | `portfolio_indicators.parquet` `flag_recovered_gt_observed` |

**Most compelling:** +19.5% hidden demand across the cohort; +48.8% for high-stockout items (recorded
sales capture about two-thirds of recovered demand there).

---

## 7. ρDS demand decoupling (Part 9)

| Signal | ρDS days 0–89 (9,806 groups) | ρDS ITEST days 70–89 (4,434 groups) |
|---|---:|---:|
| Raw recorded sales | −0.559 | −0.478 |
| Seasonal profile (selected) | −0.026 | +0.036 |
| Tobit | +0.435 | +0.320 |
| GBM | +0.435 | +0.389 |

Source: `recovery_report.json` `rho_ds` (undefined-weight share ≤ 0.006%).
ρDS is **a diagnostic of dependence between the demand signal and stockout hours on natural stockout
days, not an accuracy metric.** Raw sales fall as stockout hours rise (the censoring signature). The
selected recovery removes that dependence (≈ 0); Tobit and GBM over-correct (demand rises with
stockouts). It independently agrees with the masking result.

---

## 8. Uncertainty and recovery confidence (Part 10)

| Item | Value | Source |
|---|---|---|
| Method | 90% normalized split-conformal intervals on daily recovered demand, calibrated on VAL masking only | `docs/methodology.md` §10 |
| Test coverage | Seasonal profile **87.0%** (slightly below nominal); Tobit 89.2%; GBM 89.5% | `recovery_runs.parquet` |
| Mean interval width | Seasonal 0.70 units vs Tobit 2.02 and GBM 1.64 | `recovery_runs.parquet` |
| Width by stockout tier | High 1.20 vs Low 0.62 units | `docs/results_to_model_testing.md` §13 |
| Recovery Confidence | HIGH 2,641 (52.8%) · MEDIUM 1,936 (38.7%) · LOW 303 (6.1%) · NOT NEEDED 120 (2.4%) | `recovery_report.json` `recovery_confidence` |
| Thresholds | Relative-uncertainty terciles learned on VAL: 0.533 / 1.052 | same |
| Median relative uncertainty | HIGH 0.39 · MEDIUM 0.68 · LOW 1.29 | `store_skus.parquet` [derived] |

**Confidence-aware evidence:** 91.5% of store-SKUs HIGH or MEDIUM; LOW-confidence items are flagged
as a Decision Risk driver; LOW-confidence items show the largest forecast and order changes (§9–10).

---

## 9. Forecasting (Part 11)

**Setup:** LightGBM direct multi-horizon quantile models, one per horizon (T+1…T+7) and quantile
(0.10/0.25/0.50/0.75/0.90), plus critical-ratio quantiles (0.20/0.3333/0.6667/0.80) for h = 1–2;
isotonic crossing correction; fixed hyperparameters (400 trees, lr 0.05, 31 leaves), no tuning.
Pipeline A = raw sales; Pipeline B = recovered demand. **Only the demand signal differs.** Features:
lags/rolling stats, stockout and observability history, discount/activity history, target-day weekday
and holiday, store/SKU/city/category. Both scored on the same observable target days against actual sales.
(`docs/methodology.md` §11; `artifacts/forecast/forecast_report.json`)

| Segment (scored target-days) | WAPE raw → rec | WPE raw → rec | MAE raw → rec |
|---|---|---|---|
| VAL, dev model (172,711) | 32.8% → 34.1% | −1.4% → +11.0% | 0.329 → 0.343 |
| ITEST (281,933) | 33.9% → 34.4% | −7.1% → +4.6% | 0.359 → 0.363 |
| **EXT holdout (20,581)** | **33.1% → 33.2%** | **−9.7% → +0.8%** | 0.393 → 0.394 |

Source: `final_results.json` `rq3`.

- **Horizon (EXT):** raw under-forecasts at all 7 horizons (−6.2% to −13.2%); recovered stays within
  −2.1% to +5.5%; recovered WAPE lower at 3 of 7 horizons (`forecast_runs.parquet`).
- **High-stockout tier:** the only segment where recovery improves both accuracy and bias in every
  period: ITEST WAPE 32.3% → 27.9%, WPE −19.0% → −4.3%; EXT 32.3% → 31.6%, −16.0% → −5.5%; VAL 34.8% →
  32.2%, −21.2% → +4.3% (`forecast_runs.parquet`).
- **Low-stockout tier:** recovered WAPE slightly worse in every period.
- **80% interval coverage (EXT):** raw 71.2–75.8%, recovered 68.7–74.1% by horizon (both under-cover).
- **Divergence (material = ≥ 10% or ≥ 1 unit):** EXT 54.4–66.7% of store-SKUs by horizon (T+1 60.4%);
  ITEST 61.6–64.2%; recovered higher by +0.11 to +0.19 units on average; median relative divergence 11–15%
  (`forecast_report.json` `divergence`).
- **Divergence vs confidence (EXT T+1):** HIGH 50.3% · MEDIUM 71.0% · **LOW 85.5%** · NOT NEEDED 45.8%
  (`docs/results_to_model_testing.md` §17, from `forecast_results.parquet`).

**Precise conclusion:** recovery did **not** improve aggregate forecast accuracy (EXT WAPE 33.1% vs
33.2%). Its effect was to remove most of the systematic under-forecast on the test periods (EXT bias
−9.7% → +0.8%) and to change the forecast signal materially for about 60% of store-SKUs. On VAL the raw
pipeline was nearly unbiased and recovered over-forecast (+11.0%), so the bias benefit is period-dependent.

---

## 10. Replenishment decision layer (Part 12)

**Policy:** Newsvendor order-up-to. Critical ratio CR = Cu/(Cu+Co); Cu/Co ∈ {0.25, 0.5, 1, 2, 4} →
CR ∈ {0.20, 0.333, 0.50, 0.667, 0.80}. Order Q = max(0, q̂_CR(D_{t+1}) − usable on-hand) at L = 1; a
projected-inventory version at L = 2. (`docs/methodology.md` §12)

**A. Day-89 recommendations (one decision per store-SKU, L = 1)** — `artifacts/app/decision_recommendations.parquet` [derived aggregations]

| Cu/Co (CR) | S = 1: material change · aggregate order Δ | S = 3: material change · aggregate order Δ | S = 7: material change · aggregate order Δ |
|---|---|---|---|
| 0.25 (0.20) | 68.1% · +21.1% | 67.4% · +19.5% | 67.1% · +19.4% |
| 0.5 (0.33) | 64.4% · +15.9% | 63.7% · +13.4% | 63.2% · +13.3% |
| **1 (0.50)** | 60.4% · +12.4% | **59.2% · +9.2%** | 58.5% · +8.9% |
| 2 (0.67) | 59.7% · +11.1% | 54.5% · +7.0% | 53.5% · +6.6% |
| 4 (0.80) | 58.5% · +10.1% | 47.5% · +5.1% | 46.7% · +4.6% |

- **Default (Cu/Co 1, S 3):** 2,961 of 5,000 store-SKUs (59.2%) get a materially different order;
  recovered order higher for 72.2%, lower for 27.1%; total recommended quantity 4,601.5 → 5,023.5
  normalized units (+9.2%); total order-up-to level +12.4%. Neon returns the same 59.2%.
- **By stockout tier (default):** High 63.8% changed (+10.3% quantity) · Low 59.3% (+9.9%) · Medium 58.3% (+8.0%).
- **By volume tier:** A 56.1% (+8.3%) · B 64.7% (+12.8%) · C 60.9% (+11.8%).
- **By recovery confidence:** **LOW 81.2% changed (+56.2% quantity)** · MEDIUM 69.3% (+16.0%) · HIGH 49.7% (+5.3%) · NOT NEEDED 50.0% (+1.4%).

**B. All daily decisions over the scored simulation days** — `artifacts/app/scenario_value.parquet` (`share_decisions_material_order_change`)

| Setting | Share of daily orders materially changed |
|---|---|
| RB EXT default (Cu/Co 1, S 3, L 1; 35,000 decisions) | **47.7%** |
| RB EXT, L = 1, all 20 cells | 39.3% (Cu/Co 4) – 56.9% (Cu/Co 0.25) |
| RB EXT, L = 2 | 40.5% – 49.5% |
| RB ITEST, L = 1 / L = 2 | 44.5% – 63.2% / 54.5% – 65.0% |
| RA HIGH censoring, L = 1 | 47.9% – 84.4% |
| RA NONE (no artificial censoring), L = 1 | 26.1% – 65.7% |

**Answers to the eight decision questions**
1. *How often?* 59.2% of store-SKUs at the day-89 decision; 47.7% of all daily orders over the EXT week (default).
2. *By how much?* +9.2% total recommended quantity in the default; +4.6% to +21.1% across the grid; median per-store-SKU relative change 13.2% (`portfolio_indicators.order_change_rel`).
3. *Which store-SKUs?* LOW recovery confidence (+56.2%, 81.2% changed), high-stockout and lower-volume (B/C) items.
4. *Cost ratio:* the lower Cu/Co (cheap lost sales, costly spoilage), the more orders change (67.4% at 0.25 vs 47.5% at 4, S = 3).
5. *Shelf life:* S = 1 changes most; S = 3, 5, 7 are nearly identical (≤ 1.0 point apart).
6. *Lead time:* L = 2 narrows the range on EXT (40.5–49.5% vs 39.3–56.9%) and raises it on ITEST.
7. *Stockout intensity:* High tier changes most (63.8%); in RA, more artificial censoring → more order changes (HIGH up to 84.4% vs NONE up to 65.7%).
8. *Recovery confidence:* order change rises steeply as confidence falls (49.7% → 69.3% → 81.2%).

**Decision Risk Indicator (rule-based, not ML)** — `portfolio_indicators.parquet`: HIGH 2,689 (53.8%) ·
MEDIUM 872 (17.4%) · LOW 1,439 (28.8%). Driver counts: material forecast divergence 3,018; raw vs
recovered order differs 2,961; high stockout exposure 312; Recovery Confidence LOW 303; order sensitive
to cost ratio 205; major order change 21.

---

## 11. Inventory simulation (Part 13)

**Simulator** (`src/ldr/simulation/simulator.py`, `docs/methodology.md` §13): daily FEFO batches;
receive → issue FEFO → demand → sales = min(demand, available) → lost = demand − sales → age → expire →
spoilage → end-of-day on-hand → order. Shelf life S: a batch is sellable for S days. Zero initial
inventory; 7-day burn-in excluded. End-of-day ordering, next-morning arrival (L = 1) or +2 days (L = 2).
Invariants tested (sales ≤ demand and ≤ inventory, inventory ≥ 0, expired never sold; raw and
recovered runs identical except the demand signal). Open-loop (limitation L-3).

| | Regime A: controlled known demand | Regime B: reconstructed-demand counterfactual |
|---|---|---|
| Series | 120 store-SKUs whose 20 ITEST days are all observable | All 5,000 cohort store-SKUs |
| Evaluation demand | Known (observed) on every simulated day | Observed sales on stockout-free days; frozen recovered demand on censored days |
| Censoring | Artificial stockout episodes imposed on the forecast history (days 42–88) at NONE / LOW / MEDIUM / HIGH (day incidence 0 / 34.3% / 42.9% / 52.9%; seeds 3100–3103) | Natural |
| Windows | ITEST days 70–89 (scored 77–89) | ITEST (scored 77–89) and EXT (days 83–96, scored 90–96) |
| Why it exists | Clean causal test: true demand is known | Full-portfolio, realistic-censoring estimate |
| Limitation | Small, biased toward low-stockout series (13 High-tier) | Evaluation demand on censored days shares the recovered signal → upper-leaning |

Metrics: NTC = Cu·ΣLost + Co·ΣSpoilage (Co = 1); **REV = (NTC_raw − NTC_rec)/|NTC_raw|** (> 0 = recovered
cheaper); fill rate, lost-sales rate, spoilage rate, inventory exposure; paired series bootstrap 95% CI.
Runtime 48.4 s, peak RAM 0.58 GB (`artifacts/simulation/simulation_report.json`).

**Pipeline outcomes, Cu/Co 1, S 3, L 1** — `artifacts/app/simulation_runs.parquet` (Δ% [derived])

| Scenario | Fill rate raw → rec | Lost sales | Spoilage | NTC | REV (95% CI) |
|---|---|---|---|---|---|
| RB EXT (default) | 74.8% → **81.4%** | 11,714.8 → 8,642.5 (**−26.2%**) | 44.1 → 72.4 (+64.1%; rate 0.13% → 0.19%) | 11,758.9 → 8,714.8 | **+25.9%** (+24.6, +27.1) |
| RB ITEST | 74.0% → 81.7% | −29.6% | +46.0% | −29.2% | +29.2% (+28.2, +30.2) |
| RA NONE | 79.6% → 82.2% | 318.3 → 277.3 (−12.9%) | 8.1 → 9.5 (+17.9%) | 326.4 → 286.9 | **+12.1%** (+9.6, +14.6) |
| RA LOW | 71.2% → 82.0% | −37.7% [derived] | — | 457.1 → 289.9 | +36.6% (+33.0, +40.2) |
| RA MEDIUM | 68.6% → 81.8% | −41.9% [derived] | — | 495.6 → 294.6 | +40.5% (+36.7, +44.3) |
| RA HIGH | 66.2% → 81.8% | 527.1 → 283.6 (**−46.2%**) | 6.5 → 11.4 (+74.8%) | 533.6 → 295.0 | **+44.7%** (+40.9, +48.4) |

As the forecast history becomes more censored, the raw-sales policy's fill rate falls from 79.6% to
66.2%, while the recovered-demand policy holds 81.8–82.2% (RA, known demand).

---

## 12. Business value (Part 14)

**A. Regime A (controlled, known demand) — the credible causal test**
- *Measures:* normalized cost of ordering from raw vs recovered forecasts when the true demand is known
  and censoring of the history is controlled.
- *No artificial censoring (NONE), L = 1:*

  | S \ Cu/Co | 0.25 | 0.5 | 1 | 2 | 4 |
  |---|---|---|---|---|---|
  | 1 | −1.2% (−5.2, +2.5) | −1.3% (−4.2, +1.2) | +0.7% (−0.8, +2.1) | +1.2% (−0.1, +2.5) | +0.4% (−1.3, +2.1) |
  | 3 | +18.7% (+15.4, +22.5) | +17.4% (+14.5, +20.4) | **+12.1% (+9.6, +14.6)** | +7.8% (+5.2, +10.3) | **−1.1% (−6.2, +3.9)** |
  | 7 | +19.6% (+16.5, +22.9) | +18.1% (+15.4, +21.0) | +12.8% (+10.2, +15.4) | +8.3% (+5.6, +10.9) | −1.0% (−6.4, +4.5) |

  12 of 20 cells have CI > 0, 8 include zero, **0 are significantly negative**. Value shrinks as lost
  sales get more expensive and is indistinguishable from zero at Cu/Co = 4 (S ≥ 3) and for 1-day shelf life.
- *NONE, L = 2:* 15 of 20 cells CI > 0; at S ≥ 3 even Cu/Co 4 is positive (+10.5%, CI +7.2 to +14.0); S = 1 still includes zero.
- *With artificial censoring (LOW/MEDIUM/HIGH):* REV > 0 in **120 of 120** cells; CI > 0 in 112 of 120
  (all 60 at L = 1). Mean REV at L = 1, S ≥ 3 [derived]: NONE +11.3% · LOW +35.3% · MEDIUM +39.5% · **HIGH +43.6%**.
  Range at HIGH, L = 1: +8.7% (S 1, Cu/Co 4) to +48.5% (S 7, Cu/Co 0.5).
- *Limitation:* 120 series, fully observable windows (biased toward low stockout); artificial censoring
  is demand-independent; open-loop.

**B. Regime B (reconstructed demand) — full-portfolio counterfactual**

| Window, L | REV range across 20 cells | CI > 0 | Default cell (Cu/Co 1, S 3) |
|---|---|---|---|
| **EXT, L = 1** | **+8.7% (Cu/Co 0.25, S 1) to +33.7% (Cu/Co 4, S 7)** | 20/20 | +25.9% (+24.6, +27.1) |
| EXT, L = 2 | +8.0% to +32.8% | 20/20 | +26.5% |
| ITEST, L = 1 | +11.0% to +38.1% | 20/20 | +29.2% |
| ITEST, L = 2 | +10.5% to +36.1% | 20/20 | +28.9% |

- In the default cell, 90.4% of store-SKUs have positive individual REV (median per-series REV +24.2%).
- Mean EXT REV by cost ratio: 19.1% (0.25) → 20.1% → 22.0% → 24.9% → 28.5% (4) (`final_results.json` `rq5_mean_rev_by_ratio_external`).
- Segments (default): stockout High +33.0% vs Low +24.6%; volume A +26.5% / B +25.3% / C +21.9%;
  Recovery Confidence LOW +54.2% (fill 54.5% → 79.6%), MEDIUM +30.5%, HIGH +20.2% (`docs/results.md`, `segment_results.parquet`).
- *Limitation:* on censored days the evaluation demand is the same recovered demand the recovered
  pipeline learns from, so REV is an **upper-leaning** estimate. Regime A is the controlled test.

**Verification of previously remembered figures**

| Remembered | Verified final value | Status |
|---|---|---|
| Regime B REV ≈ +8.7% to +33.7% | +8.7% to +33.7% (EXT, L = 1); all 80 RB cells CI > 0 | Confirmed |
| Regime A ≈ +12% at Cu/Co = 1 | +12.1% (CI +9.6 to +14.6), NONE, S 3, L 1 | Confirmed |
| Regime A negligible at higher cost ratios | −1.1% (CI −6.2 to +3.9) at Cu/Co 4, S 3, L 1; also S = 1 cells | Confirmed (L = 1 only; at L = 2 Cu/Co 4 is +10.5%) |
| Benefit grows with censoring intensity | +12.1% → +36.6% → +40.5% → +44.7% (NONE → HIGH, Cu/Co 1, S 3, L 1) | Confirmed |

**When recovered-demand ordering is valuable:** censored history (the more censoring, the more value);
shelf life ≥ 3 days; low-confidence / high-stockout items. **When it is not:** with fully observable
history and expensive lost sales (Cu/Co 4) or 1-day shelf life, the controlled effect is not
distinguishable from zero. It is never significantly negative in any of the 240 cells. Higher orders
always raise spoilage; value comes from larger lost-sales reductions.

---

## 13. Scenario and sensitivity findings (Part 15)

1. **Censoring intensity is the strongest driver of value** (RA): REV +12.1% → +44.7% from no to high
   censoring at Cu/Co 1, S 3; raw fill rate drops 79.6% → 66.2% while recovered holds about 82%.
2. **Shelf life gates the value:** 1-day products gain least (RB EXT +8.7% to +13.7%; RA NONE ≈ 0);
   from 3 days up the effect plateaus (RB EXT S 3 vs S 7 differ by ≤ 0.7 points).
3. **Cost ratio cuts both ways:** under known demand (RA NONE) value falls as lost sales get pricier
   (+18.7% at 0.25 → −1.1% at 4); under reconstructed demand (RB) it rises (+22.5% → +33.0%, S 3). The
   controlled result is the conservative one to cite.
4. **Lead time:** a 2-day lead time leaves RB essentially unchanged (EXT +8.0% to +32.8%) and increases
   RA NONE value (Cu/Co 1, S 3: +12.1% → +19.4%).
5. **Target the right items:** value and order changes concentrate in LOW-confidence and high-stockout
   store-SKUs (RB REV +54.2% LOW vs +20.2% HIGH confidence; +33.0% High vs +24.6% Low stockout tier).

---

## 14. Decision-support features in the Streamlit app (Part 16)

App: `app/streamlit/Home.py` router, 11 views in 3 groups. The app reads validated results (Neon or
committed serving tables) and never runs research computation. Actual page names: 01 Executive
Summary · 02 The Problem · 03 Demand Recovery · 04 Forecast Impact · 05 Decision & Value · 06 Scenario
Lab · 07 Where Should We Act? · 08 Decision Room · 09 Methodology & Evidence · 10 Audit & Reproducibility ·
11 Ordering & Final Results.

| Feature (page) | Purpose | Business question | Evidence used | Decision enabled |
|---|---|---|---|---|
| Stockout Opportunity Map (07) | Show where evidence that recovery matters concentrates, by city × category | Where should we look first? | 5 explicit flags (no composite score): stockout exposure 2,081 · recovered > observed 4,654 · forecast divergence 3,018 · order change 2,961 · outcome change 4,105; 4,944 store-SKUs with ≥ 1 flag | Prioritise cities/categories for review |
| Portfolio view with filters (07) | Filter 5,000 store-SKUs by city, category, tiers, confidence, risk, flags, REV sign; drill-down; hand-off to Decision Room | Which store-SKUs need action? | `portfolio_indicators` | A ranked review list |
| Demand Visibility Score (02, 03, 07) | Share of trading hours in stock (0–100) | How much of the demand record can we see? | DVS; cohort mean 80.2; heatmap by volume × stockout tier | Know where sales history is unreliable |
| Recovery Confidence (03, 07, 08) | HIGH/MEDIUM/LOW/NOT NEEDED from conformal interval width | How far can we trust the recovered number? | 90% conformal intervals; 52.8/38.7/6.1/2.4% | Trust, review or override |
| Decision Risk Indicator (07, 08) | Rule-based LOW/MEDIUM/HIGH with named drivers | Should this order be automated or reviewed? | 5 drivers + major-change rule; 2,689 HIGH | Route HIGH-risk orders to a manager |
| Raw vs Recovered Decision Comparison (05, 08) | Side-by-side signal → forecast → order → fill rate → cost chain | What changes if we plan on recovered demand? | Recovered vs observed totals, forecasts, orders, simulated outcomes | Choose the planning signal |
| Order Recommendation Explanation (08, step 5) | Factor-by-factor Newsvendor breakdown | Why this quantity? | On-hand, outstanding, median forecast, Cu/Co, critical ratio, order-up-to, lead time, shelf life | Explainable sign-off |
| What-if Order Simulator / Manager override (08, steps 8–9) | Re-simulate the external week with Recommended, ±10% or a custom order using the validated research simulator | What happens if I order more or less? | Lost sales, spoilage, fill rate, NTC vs recommendation; day-by-day trajectory | Test an override before committing |
| Decision history (08 step 10, 10) | Save the decision, reason and simulated consequences to Neon; list in Audit | Who decided what, and why? | `manager_decisions`, `decision_history` tables | Human-in-the-loop audit trail |
| Scenario Lab (06) | REV heatmap for every regime/window/intensity/lead time; CI-based significance; sensitivity and censoring-intensity charts | Under what conditions does recovery pay? | 240 scenarios, bootstrap CIs | Set policy by cost ratio and shelf life |
| Methodology & Audit (09, 10) | Step cards, limitations, raw reports, experiment runs with commits and clean status, model versions | Can the result be trusted and reproduced? | Registry, 89 model versions, reports | Governance |

---

## 15. Technology stack (Part 17) — verified by imports and dependency pins

| Layer | Actually used |
|---|---|
| Data | FreshRetailNet-50K (Hugging Face, pinned revision); **Polars**, **NumPy**, **pandas**, PyArrow/Parquet |
| Modeling | **LightGBM** (GBM recovery, 86 quantile forecast models); **SciPy** (Tobit censored-likelihood optimisation); custom seasonal-profile estimator; split-conformal intervals |
| Analytics | Controlled masking experiments, ρDS diagnostic, Newsvendor optimisation, FEFO discrete-event simulation, paired bootstrap CIs, scenario/sensitivity analysis |
| Application | **Streamlit** (multi-page `st.navigation`), **Plotly** |
| Database | **PostgreSQL 18 on Neon** (free plan), **psycopg 3**, SQL migrations, COPY ingestion, least-privilege app role |
| Engineering | Git/GitHub, **GitHub Actions CI** (ruff + pytest on push to `main`), **pytest**, **ruff**, experiment registry with provenance checks, pinned dependencies |
| Deployment | Streamlit Community Cloud with a live Neon data layer (verified 2026-11-15; final UAT closed 2026-11-22 on `7781d97`) |
| BI export | Power BI-ready star-schema CSV exports (`artifacts/powerbi/`, 8 tables); no Power BI report file is in the repository |
| **Not used** | SHAP, scikit-learn, statsmodels, DuckDB (none imported) |

---

## 16. Engineering and productization metrics (Part 18)

| Metric | Value | Source |
|---|---|---|
| Automated tests | 179 total: unit, leakage, simulation, integration, data-quality. On `c542daa`: **160 passed offline**; 16 live-Neon and 3 scratch-database upgrade tests skipped (no credentials) | `tests/`; local run 2026-11-15 |
| CI | GitHub Actions `ci` workflow; latest run on `main` (#33, `c542daa`) succeeded | GitHub Actions API |
| Lint | ruff: all checks passed | this session |
| Neon validation | **18/18 checks pass** (committed report of 2026-10-04, before the final-phase load), incl. row-count parity, numeric parity on 14 columns, experiment/model/scenario ID match, no raw-scale tables, privilege denials (UPDATE/CREATE/TRUNCATE). The sim-1.1 production data was validated at the final acceptance (2026-11-15) | `artifacts/reports/neon_validation.json` |
| Neon schema | 28 tables (24 serving + `manager_decisions`, `decision_history`, `users`, `schema_migrations`); 36 indexes; 28 PK, 20 FK, 22 CHECK constraints; 3 migrations (re-verified valid after the UAT cleanup, 2026-11-22) | live catalog query, 2026-11-15; `docs/uat_closure_2026-11-22.md` §12; `db/migrations/` |
| Neon data | 1,100,469 rows (largest `recovery_results` 485,000), about 244 MB of the 512 MB free limit; no raw hourly data | `docs/deployment.md`; live query, 2026-11-15 |
| Security | Least-privilege `ldr_app` role (SELECT on serving tables, writes only HITL tables); owner credentials never used by the app (test-enforced); secrets git-ignored | `db/migrations/002_app_role.sql`; `docs/deployment.md` §3 |
| Data-quality checks | Nulls, duplicates, malformed hourly arrays, negative/non-finite sales, daily = Σ hourly (4,850,000 rows), stock-status encoding verified on 100% of rows; 17,373 discount anomalies flagged, nothing deleted or imputed | `profile.json`; `artifacts/reports/data_quality/` |
| Reproducibility | 8 registry records; every run used for results is `clean` (only the legacy 2026-09-26 dataset check is not); pinned dataset revision + SHA-256; fixed seeds; model checkpoints and content hashes | `artifacts/registry/experiments.jsonl` |
| Automation | Scripted end-to-end pipeline (14 scripts in `scripts/`); automated cohort selection; automated results report; automated Neon ingestion and validation | `scripts/` |
| Resource footprint | Full pipeline below 2 GB RAM (profiling peak 1.88 GB; recovery 1.38 GB; simulation 0.58 GB) | run reports |

---

## 17. Discrepancies, superseded runs and items that must not be claimed

**Discrepancies resolved**

| Item | Values seen | Authoritative | Explanation |
|---|---|---|---|
| Share of orders materially changed | 47.7% vs 59.2% | Both, different scope | 47.7% = all 35,000 daily decisions over EXT scored days (`scenario_value`); 59.2% = one day-89 decision per store-SKU (`decision_recommendations`, Neon) |
| Test count | 110/110, 112/112, 117/117 | 179 (current suite, `c542daa`) | Earlier counts are from earlier commits; tests were added on 2026-10-04/05 and in the final phase (2026-11-14) |
| Neon validation date | 2026-10-04 (artifact) vs 2026-10-05 (docs) | Same run | Artifact timestamp is UTC (20:15 on 10-04); docs use local date |
| Mean per-series REV | −69.8 (meaningless) | Use median +24.2% and share positive 90.4% | Per-series REV divides by near-zero raw cost for some series |
| `configs/application.yaml` page list | Legacy names (Executive Overview, Data & Cohort, …) | `app/streamlit/Home.py` | The config list predates the 2026-10-04 redesign and is not read by the app |
| ρDS spec header | "PROPOSED" in `docs/metrics/decoupling_score.md` | Methodology v2: owner-approved | Documentation only; values unaffected |

**Superseded — do NOT use:** `EXP-4-20260930T220041-2b3ff4c5` (recovery run 1): Tobit likelihood
bug; superseded by `EXP-4-20260930T220653-2b3ff4c5` (`artifacts/registry/supersessions.json`). It still
appears as a row in `experiment_runs` (and Neon) but no result uses it. The legacy record
`EXP-1-20260926T171909-20abdea5` is not clean; use `EXP-1-20260930T214402-20abdea5`.

**NOT VERIFIED — DO NOT USE ON RESUME**
- GBM "unbiased on out-of-time in-stock hours (WPE +0.2%)": stated in `docs/research_log.md` only, not in a committed artifact.
- Any user, adoption or usage numbers (`users`, `manager_decisions` and `decision_history` are empty; the test decisions were removed on 2026-11-15 and the temporary UAT records #22 and #23 on 2026-11-22).

*Resolved 2026-11-15:* "Deployed on Streamlit Community Cloud with a Neon-backed data layer" is now verified (live Neon connection
confirmed; all 11 pages passed the final acceptance test on `c542daa`). It may be claimed. The final UAT (317/317 cases, 11/11 live
sections, build `7781d97`) closed on 2026-11-22.

**MISSING FROM AUTHORITATIVE ARTIFACTS — DO NOT CLAIM**
- Any AED/USD or monetary saving; any absolute cost figure outside normalized units.
- SHAP or feature-attribution explanations (not implemented; explanations are rule- and formula-based).
- Overall forecast-accuracy improvement (not supported: EXT WAPE 33.1% vs 33.2%).
- A perfect-information or oracle benchmark (explicitly not run).
- A Power BI dashboard file (only exports and a modelling guide exist).

**Wording rules:** "AI" fits only the LightGBM components (and "machine learning" is more precise).
The seasonal profile is a statistical method; the Decision Risk Indicator and Opportunity flags are
rule-based; the simulator is a deterministic simulation.

---

## 18. Final resume evidence table (Part 19)

| # | Metric | Exact value | Scope | What it demonstrates | Source | Usefulness |
|---|---|---|---|---|---|---|
| **A. Scale** |||||||
| A1 | Data processed | 50,000 store-SKU series; 4.85M daily records; 116.4M hourly observations | POP | Large-scale data analysis | `profile.json` | High |
| A2 | Footprint | 898 stores, 18 cities, 865 products | POP | Breadth | `profile.json` | Medium |
| A3 | Scenario grid | 240 scenarios; 838,400 store-SKU simulations [derived] | COH | Analytical scale | `scenarios.parquet` | High |
| A4 | Models trained | 86 LightGBM quantile models + 3 recovery methods | COH | Modelling breadth | `model_versions.parquet` | Medium |
| **B. Problem magnitude** |||||||
| B1 | Censored days | 44.3% of store-SKU-days have a trading-hours stockout | POP | Size of the problem | `profile.json` | High |
| B2 | Hours out of stock | 19.9% of trading hours | POP | Lost selling time | `profile.json` | Medium |
| B3 | Evening blind spot | 5.0% (07:00) → 41.0% (21:00) out of stock | POP | Behavioural insight | `profile.json` | Medium |
| B4 | Hidden demand | Recovered demand +19.5% above recorded sales; +48.8% in high-stockout tier | COH | Business impact of censoring | `final_results.json`; results doc §11 | High |
| **C. Recovery performance** |||||||
| C1 | Recovery accuracy | Test WAPE 21.4%, bias +0.8% (25,275 masked days) | COH ITEST MASK | Model evaluation | `recovery_runs.parquet` | High |
| C2 | Model comparison | 3 methods; alternatives 53–75% WAPE, +46–59% bias | COH | Rigorous benchmarking | `final_results.json` | High |
| C3 | Decoupling | ρDS −0.559 → −0.026 | COH | Bias removal (diagnostic) | `recovery_report.json` | Medium |
| C4 | Cohort rigour | 50,000 → 5,000; max SMD 0.007, max TVD 0.009 | COH | Experimental design | `size_selection.json` | Medium |
| C5 | Confidence | 91.5% HIGH/MEDIUM; 90% conformal coverage 87.0% | COH | Uncertainty quantification | `recovery_report.json` | Medium |
| **D. Forecasting** |||||||
| D1 | Bias correction | EXT forecast bias −9.7% → +0.8% at equal WAPE (33.1% vs 33.2%) | COH EXT | Calibration, honest reporting | `final_results.json` | High |
| D2 | High-stockout gain | ITEST WAPE 32.3% → 27.9%; bias −19.0% → −4.3% | COH ITEST | Targeted improvement | `forecast_runs.parquet` | High |
| D3 | Signal change | ~60% of next-day forecasts change materially (T+1 60.4%) | COH EXT | Decision relevance | `forecast_report.json` | Medium |
| **E. Decision impact** |||||||
| E1 | Orders changed | 59.2% of store-SKU orders (day 89); 47.7% of daily orders (EXT week) | COH | Decisions actually change | `decision_recommendations`; `scenario_value` | High |
| E2 | Order uplift | +9.2% total recommended quantity (default); +4.6% to +21.1% across grid | COH | Magnitude | `decision_recommendations` [derived] | Medium |
| E3 | Risk triage | 2,689 HIGH-risk of 5,000; LOW-confidence items: 81.2% changed, +56.2% quantity | COH | Confidence-aware decisions | `portfolio_indicators` | Medium |
| **F. Business value** |||||||
| F1 | Controlled value | Regime A +12.1% lower normalized cost (CI +9.6 to +14.6), Cu/Co 1, S 3 | COH RA | Known-demand benchmark, conservative | `scenario_value` | **Highest** |
| F2 | Value vs censoring | Regime A +12.1% → +44.7% as censoring rises; raw fill 79.6% → 66.2% vs recovered ~82% | COH RA | When value appears | `scenario_value`, `simulation_runs` | High |
| F3 | Portfolio value | Regime B +8.6% to +33.8% ΔNTC% (sim-1.1), CI > 0 in 20/20 cells (EXT); default +25.9% | COH RB | Breadth of value (upper-leaning) | `artifacts/simulation/business_value_grid.csv` | High (with caveat) |
| F4 | Operational trade-off | Default: fill rate 74.8% → 81.4%; lost sales −26.2%; spoilage rate 0.13% → 0.19% | COH RB EXT | Trade-off reasoning | `simulation_runs` | High |
| F5 | Boundary | No value at Cu/Co 4 or 1-day shelf life under known demand; never significantly negative in 240 cells | COH RA | Honest limits | `scenario_value` | Medium |
| **G. Productization** |||||||
| G1 | App | 11-page Streamlit decision-support app with manager override what-if simulator and decision history | App | End-to-end product | `app/streamlit/` | High |
| G2 | Database | Neon PostgreSQL: 1,100,469 rows in 24 serving tables (28 tables), loaded and validated, least-privilege role | Neon | Data engineering | `docs/deployment.md`; live query | High |
| G3 | Quality | 179 automated tests; GitHub Actions CI green; clean provenance registry | Repo | Engineering discipline | `tests/`, CI | Medium |

---

## 19. Top 10 resume storylines (Part 20)

| # | Storyline | Supporting metrics | Why compelling | Target roles |
|---|---|---|---|---|
| 1 | Quantified the hidden cost of stockouts in sales data | B1, B2, B3, B4 | Frames a real business blind spot with numbers | BA, Strategy, Ops |
| 2 | Recovered hidden demand and benchmarked three methods | C1, C2, C3 | Rigorous model selection; the simplest method won under the stated protocol | Data Analytics, Decision Analytics |
| 3 | Designed a leakage-safe, representative experiment at scale | A1, C4, chronological 4-way split | Shows research rigour and statistical design | Analytics, Data Science-adjacent |
| 4 | Corrected systematic under-forecasting without overstating accuracy | D1, D2 | Honest calibration story; separates bias from error | Forecasting/Decision Analytics, BI |
| 5 | Turned forecasts into replenishment decisions | E1, E2, Newsvendor critical ratios | Links analytics to operational action | Business Operations, Supply Chain Analytics |
| 6 | Proved value with a controlled known-demand experiment | F1, F2, F5 | Causal-style evidence with CIs and boundaries | Strategy, Decision Analytics |
| 7 | Mapped when recovery pays: cost ratio × shelf life × lead time × censoring | 240 scenarios, F2, F3, §13 | Scenario thinking for executives | Strategy, Consulting, Ops |
| 8 | Built confidence-aware, explainable decision support | C5, E3, Decision Room explanation | Trust and governance, not black-box | BI, AI/Data + Business |
| 9 | Shipped an end-to-end analytics product | G1, G2 | From raw data to a deployed manager-facing tool | BI, Analytics Engineering, Product Analytics |
| 10 | Engineered reproducible, tested pipelines | G3, provenance registry, 18/18 parity checks | Reliability and auditability | Data Analytics, Analytics Engineering |

---

## 20. Recommended resume tech-stack lines (Part 21)

1. **Technical-heavy:** Python | Polars | NumPy | pandas | LightGBM (quantile regression) | SciPy (censored/Tobit likelihood) | Conformal Prediction | Monte Carlo/Discrete-Event Simulation | Bootstrap CIs | PostgreSQL (Neon) | psycopg | Streamlit | Plotly | pytest | GitHub Actions
2. **Business Analytics:** Python | Polars | LightGBM | Demand Forecasting | Newsvendor Inventory Optimization | Scenario & Sensitivity Analysis | PostgreSQL | Streamlit Dashboards | Power BI-ready Data Model
3. **Balanced AI + Data + Business:** Python | Machine Learning (LightGBM) | Statistical Modeling | Demand Forecasting | Inventory Simulation | Decision Analytics | PostgreSQL (Neon) | Streamlit | GitHub Actions CI

---

## 21. Project title (Part 22)

Confirmed display name: **DemandLens — Demand Recovery & Inventory Decision Intelligence**
(repository stays `CharviAditaDas/latent-demand-recovery`).

Ranking by professional clarity and accuracy:
1. **DemandLens — Demand Recovery & Inventory Decision Intelligence**: names both halves the evidence supports (recovery and decisions).
2. **DemandLens — Demand & Replenishment Decision Intelligence**: clear to operations readers; under-states the recovery work.
3. **DemandLens — Latent Demand & Inventory Analytics**: accurate but generic; "latent" needs explanation for business readers.

---

## 22. Authoritative provenance (Part 24)

| Item | Value |
|---|---|
| Dataset | FreshRetailNet-50K v1.0, revision `01a4be637d72261d180f14a96c3c1aec8c0c1e1e`; SHA-256 train `6706832d…`, eval `1b118840…` |
| Dataset verification | `EXP-1-20260930T214402-20abdea5` (commit `0c7c2af`) |
| Population profile | `EXP-2-20260930T214706-9a58e85d` (commit `eaa812c`) |
| Cohort | `EXP-3-20260930T214934-9b7c43db` (commit `321b605`); **COH-5000-7f0b57bf**, hash `7f0b57bff518…`, seed 1000 |
| Recovery | **`EXP-4-20260930T220653-2b3ff4c5`** (run 2, commit `be60253`; artifacts committed in `9489243`); `recovery-1.0`; masking `episode-library-1.0`; selected `seasonal_profile` |
| Forecasting | `EXP-5-20260930T222128-4df802c2` (commit `9489243`); `forecast-1.0`, `lightgbm_quantile_direct7` |
| Decisions, simulation, value | `EXP-7-20260930T222244-5788b2b7` (commit `0592d46`; artifacts committed in `736cbcc`); `sim-1.0`; scenario grid `grid` (240); default display scenario `B-external-NONE-R1.0-S3-L1` |
| Assumptions version | `AR-d44bf3f98dae` |
| Serving layer | Neon project `latent-demand-recovery` (`falling-sunset-49640331`), database `ldr`; validation `artifacts/reports/neon_validation.json` (18/18) |
| App and data-source fix | commit `d449efb` (117/117 tests incl. live Neon at that commit) |
| Model versions | 89: 3 recovery (`recovery-1.0`) + 86 forecast (`forecast-1.0`) |
| Superseded | `EXP-4-20260930T220041-2b3ff4c5` (do not use); legacy non-clean `EXP-1-20260926T171909-20abdea5` |

**Coverage check:** this pack contains authoritative findings from both the model-testing stage
(§5–9) and the decision, simulation and business-value stage (§10–13), plus the product layer (§14–16).

---

## 23. 60-second executive summary (Part 23)

**PROJECT:** DemandLens — Demand Recovery & Inventory Decision Intelligence

**PROBLEM:** When fresh products sell out, recorded sales understate demand, so forecasts and orders
built on sales history are biased low. DemandLens recovers the hidden demand and tests whether planning
on it changes orders and lowers the cost of lost sales plus spoilage.

**SCALE:** 50,000 store-SKU series · 4.85M daily / 116.4M hourly records · 898 stores, 18 cities ·
5,000-series frozen cohort · 240 inventory scenarios.

**KEY FINDINGS:**
1. 44.3% of store-SKU-days are censored by a stockout; out-of-stock rate climbs to 41.0% by 21:00.
2. Recovered demand is 19.5% above recorded sales overall and 48.8% above for high-stockout items.
3. A seasonal-profile recovery beat Tobit and LightGBM under controlled masking (21.4% WAPE, +0.8% bias).
4. Recovery leaves forecast WAPE unchanged (33.1% vs 33.2%) but removes most under-forecasting (−9.7% → +0.8%).
5. Recovered demand changes 59.2% of store-SKU orders (+9.2% quantity).
6. Under known demand, it lowers normalized cost by 12.1% (Cu/Co 1, 3-day shelf life), rising to 44.7% with heavy censoring.
7. No measurable benefit for 1-day shelf life or very expensive lost sales with uncensored history; never significantly worse.

**RECOVERY:** test WAPE 21.4% · bias +0.8% · ρDS −0.559 → −0.026 · 91.5% HIGH/MEDIUM confidence.

**FORECASTING:** EXT WAPE 33.1% → 33.2% · bias −9.7% → +0.8% · high-stockout ITEST WAPE 32.3% → 27.9% · ~60% of next-day forecasts change materially.

**DECISION IMPACT:** 59.2% of orders change (day 89) · 47.7% of daily orders (EXT week) · +9.2% order quantity · 2,689 store-SKUs flagged HIGH decision risk.

**BUSINESS VALUE:** Regime A +12.1% (CI +9.6 to +14.6) · Regime A HIGH censoring +44.7% · Regime B +8.6% to +33.8%, CI > 0 in 20/20 (upper-leaning) · fill rate 74.8% → 81.4%, lost sales −26.2% (Regime B default).

**PRODUCT:** 11-page Streamlit decision app on Streamlit Community Cloud · Decision Room with order explanation, what-if override and saved decision history · Stockout Opportunity Map and portfolio triage · Neon PostgreSQL (1,100,469 rows, live) · 179 tests, CI green.

**TECH STACK:** Python | Polars | LightGBM | SciPy | Simulation & Scenario Analysis | PostgreSQL (Neon) | Streamlit | Plotly | GitHub Actions

**FINAL RESEARCH CONCLUSION:** Stockouts hide a large, structured share of fresh-retail demand, and a
simple, well-validated recovery method can reconstruct it with little bias. Recovered demand does not
make forecasts more accurate in aggregate, but it removes systematic under-forecasting and changes most
replenishment orders. In a controlled known-demand experiment those orders lower normalized
lost-sales-plus-spoilage cost, and the benefit grows with censoring and shelf life. It disappears for
1-day products or when lost sales are very expensive and history is uncensored. All value is
normalized and scenario-based, not monetary.
