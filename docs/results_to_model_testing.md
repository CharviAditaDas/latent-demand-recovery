# DemandLens — Results Through Model Testing

**Project:** DemandLens — Demand Recovery & Inventory Decision Intelligence. Research title: From Censored Sales to Better Orders: Quantifying the Business Value of Latent Demand Recovery in Perishable Retail Inventory Decisions
**Scope:** from the start of the project through demand recovery and forecast testing. Inventory decisions, the perishable simulation and business value are later stages. They are deliberately excluded here and reported separately.
**Evidence base:** committed, validated artifacts on `main`. Every number below was read from them; nothing was re-estimated (see the provenance note at the end).

Two scopes are used and always labelled:
- **Population:** all 50,000 store-SKU series of FreshRetailNet-50K.
- **Cohort:** the frozen experimental cohort **COH-5000-7f0b57bf** of 5,000 series. All model
  results refer to the cohort.

---

## 1. Research objective

**Problem.** Recorded sales are not demand. When a product is out of stock, sales stop at what was
available, so the observed sales history is *censored* and understates true demand. Forecasts and
replenishment orders built on that history inherit the understatement.

**Primary research question.** Does latent-demand recovery from censored retail sales change
replenishment decisions and create measurable business value in perishable retail inventory?

**Logic tested in this document:**

Observed sales → stockout censoring → latent (recovered) demand → forecasting → *(next stage:
replenishment decisions and value)*

This document establishes the first four links: how much censoring exists, whether hidden demand
can be recovered, and whether the recovered signal changes forecasts.

## 2. Dataset and initial findings

| Item | Value (population) |
|---|---|
| Dataset | FreshRetailNet-50K v1.0 (Dingdong-Inc), CC BY 4.0; revision `01a4be63…`, SHA-256 verified |
| Store-SKU series | 50,000 (all complete: 97 contiguous dates each, no duplicates) |
| Stores · cities · products | 898 · 18 · 865 |
| Category hierarchy | 7 management groups → 32 first-level → 84 second-level → 233 third-level categories (strictly nested) |
| Period | 2024-03-28 → 2024-07-02 (97 days): 90 days in the training file, 7 days in the evaluation file |
| Daily records | 4,850,000 store-SKU-days (4,500,000 training file + 350,000 evaluation file) |
| Hourly structure | 24 hourly sales values and 24 hourly stock-status flags per day (116.4 million hourly observations) |
| Stockout annotation | Hourly in-stock/out-of-stock flag; daily count of out-of-stock hours in 06:00–21:59 |
| Context fields | Discount, promotion activity, holiday flag, store-level weather |
| Units | Normalized sales; no prices or costs |

**Headline population findings**
- **44.3%** of store-SKU-days in the training file (and 41.0% in the evaluation file) have at least
  one out-of-stock hour during trading hours (06:00–21:59). Only 55.7% of days are fully observable.
- Out-of-stock hours make up **19.9%** of all trading-window hours, and **4.0%** of store-SKU-days are
  out of stock for the entire trading window.
- Sales volume is highly concentrated: skewness 5.38, Gini 0.391. The top 20% of series carry
  48.4% of volume.

Source: dataset manifest (verified 2026-09-30) and population profile (EXP-2, commit `eaa812c`).

## 3. Data quality and censoring findings

**Data quality.** No observation was deleted, corrected or imputed.
- **Clean checks:** no nulls, no duplicate store-SKU-dates, no malformed hourly arrays and no
  negative or non-finite sales. The daily sales total equals the sum of the hourly values on every row.
- **Stock-status encoding:** verified on all 4,850,000 rows. The daily out-of-stock count equals the
  sum of hourly flags over 06:00–21:59 on 100% of rows.
- **Retained anomalies:** 17,373 rows have a discount outside (0, 1]; they were kept and flagged.
  Separately, 2.9% of out-of-stock hours still record a sale (the product ran out partway through
  the hour). These are treated as a lower bound on demand, not as true demand.

**Censoring findings**

| Finding | Evidence | Interpretation |
|---|---|---|
| Censoring is pervasive | 44.3% of store-SKU-days have a daytime stockout | Nearly half of the sales history is a lower bound, not demand |
| Censoring is concentrated late in the day | The hourly out-of-stock rate rises from 5.0% at 07:00 to 41.0% at 21:00 | Evening demand is the most hidden, so recorded sales systematically miss it |
| Stockouts are usually single, multi-hour events | 93.8% of stockout days have one episode; 9.0% of episodes last the full 16-hour window; 25.3% last ≤ 3 hours | Lost selling time is substantial, not a brief blip |
| Episodes start at opening or in the evening | 13.6% of episodes start at 06:00 (opened out of stock); 16:00–18:00 accounts for 30.7% | Both replenishment timing and evening sell-outs drive censoring |
| Recorded sales are coupled to stockouts | ρDS = −0.559 for raw sales in the cohort (dataset paper reports −0.57) | More stockout hours lead to lower recorded sales: the classic censoring signature |

Together these show that demand censoring is a large, structured problem rather than noise.
Ignoring it would bias any model trained on recorded sales.

Source: population profile and data-quality report (EXP-2); ρDS from the recovery report (EXP-4, run 2).

## 4. Population profiling

The findings below drove cohort design. They are computed on TRAIN days 0–55 only, to avoid leakage.

- **Volume (ABC tiers by cumulative 80/15/5% of volume):**
  - A: 57.9% of series, carrying 80% of volume.
  - B: 28.8% of series.
  - C: 13.2% of series, the long tail.
  - Median daily sales by tier: A 0.92, B 0.49, C 0.37 (normalized units).
- **Stockout intensity** (series share of trading hours out of stock; mean 21.3%, median 19.1%):
  - Natural breaks fall at 20.6% and 38.3%, giving Low 58.4%, Medium 35.4% and High 6.3% of series.
  - High-tier series have a median stockout episode of 10.8 hours (Low tier: 6.4 hours), and 1,352
    series are out of stock more than half the time.
- **Observability falls steeply with stockout intensity:**
  - The mean share of fully observable TRAIN days is 62.6% for Low, 44.2% for Medium and 24.8% for High.
  - 244 series have no observable TRAIN day at all.
- **Geography and category:**
  - Geography is concentrated: city 0 holds 51.6% of series.
  - The three largest first-level categories are 4 (21.8%), 16 (14.4%) and 20 (11.1%).
  - Observability varies by category: category 29 (3,496 series) is fully observable on only 31.4%
    of TRAIN days, against 55.7% for category 4, the largest.

**Implication.** Volume, stockout intensity, city and category all vary strongly, so the cohort had
to be stratified on all four to stay representative.

Source: population profile and tier analysis (EXP-2; decision evidence D-003, D-004).

## 5. Experimental cohort

| | |
|---|---|
| Cohort ID | **COH-5000-7f0b57bf** (hash `7f0b57bf…`, frozen 2026-09-30, EXP-3) |
| Size | **5,000** store-SKU series out of 50,000 eligible (0 excluded) |
| Coverage | 867 stores, 18 cities, 542 products, 29 of 32 first-level categories |
| Selection | Automatic: implicit stratification (volume tier → stockout tier → city → category → volume) with systematic sampling, seed 1000; proportional, so self-weighting (constant design weight 10) |
| Size rule | The smallest of {5,000, 7,000, 9,000} meeting every predefined criterion. All three passed, so 5,000 was chosen. No model result was used. |

**Representativeness (cohort vs population)**

| Dimension | Population | Cohort | Gap metric (threshold) |
|---|---:|---:|---:|
| Mean log1p TRAIN daily sales | 0.599 | 0.597 | SMD −0.007 (≤ 0.10) |
| Mean TRAIN stockout-hour share | 21.3% | 21.2% | SMD −0.007 (≤ 0.10) |
| Mean TRAIN observable-day share | 53.7% | 53.8% | SMD +0.002 (≤ 0.10) |
| Volume tier A / B / C | 57.9 / 28.8 / 13.2% | 57.9 / 28.9 / 13.2% | TVD 0.0002 (≤ 0.05) |
| Stockout tier Low / Medium / High | 58.4 / 35.4 / 6.3% | 58.4 / 35.4 / 6.2% | TVD 0.0001 (≤ 0.05) |
| City (18 levels) | n/a | n/a | TVD 0.0018 (≤ 0.05) |
| First-level category (32 levels) | n/a | n/a | TVD 0.0087 (≤ 0.05) |

The table compares means and shares; the full city and category distributions are in the
representativeness report.

**Further checks**
- **Stability:** coefficient of variation across 6 independent draws is at most 0.26% (threshold 2%).
- **Cell coverage:** the smallest volume × stockout cell holds 68 series (threshold 30).
- **Categories:** the three missing categories (1, 2, 9) hold 12 series in the whole population (0.02%).

**Key takeaway:** every representativeness gap is at least an order of magnitude below its
threshold. The frozen cohort therefore reasonably reflects the population on volume, stockout
intensity, observability, city and category. It is still a sample, and cohort results are
cohort estimates.

Source: cohort manifest, size selection and representativeness reports (EXP-3, commit `321b605`).

## 6. Temporal experimental design

| Segment | Dates | Days | Use |
|---|---|---:|---|
| TRAIN | 2024-03-28 → 2024-05-22 | 56 | Fit recovery models; tiers and cohort statistics |
| VALIDATION | 2024-05-23 → 2024-06-05 | 14 | Recovery method selection (5 masking replications); interval calibration; forecast dev evaluation |
| INTERNAL TEST | 2024-06-06 → 2024-06-25 | 20 | Final recovery masking test; forecast test |
| EXTERNAL HOLDOUT | 2024-06-26 → 2024-07-02 | 7 | Final forecast evaluation only (separate file) |

**Rules**
- **Forecasting:** the horizon is 7 days ahead. At least 28 days of history are required, so the
  first origin is day 27. Only complete 7-day origins are evaluated.
- **Observable days:** a day is observable when no hour in 06:00–21:59 is out of stock. Only
  observable days are used as known demand, in recovery testing and in forecast scoring.

**Why it matters.** Everything is chronological. Models never see data after their decision point:
recovery parameters come from TRAIN only, method selection and calibration use VALIDATION only, and
the external holdout was touched only for final evaluation. Future weather and future promotions
are excluded from forecasts.

Source: split evidence D-001; methodology v2 §3–4.

---

# Demand recovery results

## 7. What was tested

| Method | Idea |
|---|---|
| **Seasonal profile** (baseline) | Each series' typical in-stock sales by hour × day-of-week from TRAIN, shrunk toward its category |
| **Tobit-style censored regression** | Log-demand regression that treats out-of-stock hours as "demand ≥ observed sales" (right-censored) |
| **Gradient-boosted ML** (LightGBM) | Learns hourly demand from in-stock TRAIN hours using calendar, promotion, weather, history and same-day level features |

All three recover hourly demand for out-of-stock hours in 06:00–21:59 and are fitted on TRAIN only.

## 8. Recovery evaluation design

True demand during a natural stockout is never observed, so a recovered value cannot be checked
against it directly. Recovery was therefore tested by **controlled masking**:
1. Take days that were genuinely fully in stock.
2. Hide part of each day exactly as a real stockout would look: sales set to 0, status set to out of stock.
3. Ask each method to recover the hidden demand.
4. Compare the recovered values with the hidden true values, which no model ever sees.

**Realistic masking patterns**
- **Library:** stockout patterns come from a library of **167,204 real stockout episodes** (TRAIN and
  VALIDATION days, 572 strata of volume tier × city × category).
- **What is reproduced:** start time, duration, episodes per day and day-to-day clustering (day
  incidence 44.8%, persistence 62.2%).

**Runs**
- **Selection:** 5 masking replications on VALIDATION days (seeds 2000–2004; 92,695 masked
  store-SKU-days in total).
- **Final test:** a single draw on INTERNAL TEST days (seed 3000; 25,275 masked store-SKU-days).
- **Frozen before test:** the method was selected and frozen (2026-09-30 22:05 UTC) before the
  final test was scored.

**Metrics** (daily recovered total vs true total on masked days)
- **WAPE** (accuracy) = Σ|error| / Σ demand.
- **WPE** (bias) = Σ(recovered − true) / Σ demand; positive means over-estimation.
- **MAE**, in normalized units per masked day.

## 9. Recovery model results

| Recovery method | Validation WAPE | Test WAPE | Validation WPE | Test WPE | Test MAE | Result |
|---|---:|---:|---:|---:|---:|---|
| **Seasonal profile** | **19.6%** | **21.4%** | +3.1% | **+0.8%** | **0.234** | Selected |
| Tobit | 72.5% | 74.9% | +57.6% | +59.2% | 0.817 | Large over-estimation |
| Gradient-boosted ML | 56.1% | 53.4% | +51.1% | +46.2% | 0.583 | Large over-estimation |

Validation is pooled over 5 replications; the test is the single seed-3000 draw. MAE is the daily
value in normalized units.

**Key takeaway:** the seasonal profile reconstructs hidden daily demand with about 21% WAPE and
almost no aggregate bias (+0.8%). Both more complex models over-estimate hidden demand by roughly
half under this evaluation protocol. The ranking is the same on validation and test.

**Stability.** The seasonal profile's validation WAPE varies little across the 5 replications: the
range is 19.5–19.9% and the SD is 0.17 points.

**Stratified test (seasonal profile)**

| Segment | Masked days | WAPE | WPE |
|---|---:|---:|---:|
| Volume A | 14,420 | 20.0% | +0.5% |
| Volume B | 7,219 | 26.7% | +6.5% |
| Volume C | 3,636 | 25.8% | −7.2% |
| Stockout Low | 14,440 | 21.3% | +3.5% |
| Stockout Medium | 9,251 | 20.8% | +1.0% |
| Stockout High | 1,584 | 24.2% | −10.8% |

Source: recovery report and selection (EXP-4-20260930T220653, run 2, commit `be60253`).

## 10. Selected recovery method

**Selected: seasonal profile.**

The selection rule was fixed before any result was seen: lowest **validation daily WAPE** on masked
days, pooled over the 5 replications, with ties broken by |WPE|. On that rule the ranking is:
- seasonal profile: 19.6%;
- gradient-boosted ML: 56.1%;
- Tobit: 72.5%.

The margin is decisive, so the tie-break was never needed. The choice was frozen before the test
masking.

**Later confirmation (not selection criteria).** The out-of-sample results agree with the choice:
- on test the seasonal profile is again the most accurate (21.4%) and the least biased (+0.8%);
- it is the only method that decouples recovered demand from stockouts (ρDS ≈ 0, §12).

## 11. Recovery: key findings

### R1. Hidden demand is recoverable with useful accuracy
- **Finding:** under realistic masking, the selected method recovers hidden daily demand closely.
- **Evidence:** test WAPE 21.4%, WPE +0.8% on 25,275 masked store-SKU-days.
- **Interpretation:** total recovered demand is nearly unbiased; individual days carry about 21% error.
- **Implication:** censored days can be given a credible demand estimate instead of being treated
  as true demand or discarded.

### R2. Model complexity did not help here
- **Finding:** Tobit and gradient-boosted recovery systematically over-estimate hidden demand.
- **Evidence:** test WPE +59.2% (Tobit) and +46.2% (GBM), against +0.8% for the seasonal profile.
- **Interpretation:** under demand-independent masking, the richer models attribute too much demand
  to stockout hours.
- **Implication:** recovery methods must be judged on bias, not only on flexibility. Which method
  looks best also depends on the validation protocol (§21).

### R3. Recovered demand is materially higher than recorded sales
- **Finding:** correcting for censoring raises the demand signal.
- **Evidence:** over cohort days 0–89, 44.2% of store-SKU-days are censored, and recovered demand
  exceeds recorded sales by **+19.5%** in aggregate (median series +16.7%).
- **Interpretation:** recorded sales understate demand by about one sixth across the cohort.
- **Implication:** a planning signal built on recorded sales starts biased low.

### R4. The understatement is concentrated in high-stockout series
- **Finding:** the recovery gap grows with stockout intensity.

  | Stockout tier | Series | Censored days | Recovered vs recorded |
  |---|---:|---:|---:|
  | Low | 2,919 | 37.7% | +14.1% |
  | Medium | 1,769 | 50.9% | +20.4% |
  | High | 312 | 67.0% | **+48.8%** |

- **Interpretation:** for high-stockout items, recorded sales capture only about two-thirds of
  recovered demand.
- **Implication:** censoring is not a uniform shift; it distorts some items far more than others.
  In masking, the method slightly *under*-estimates High-tier demand (WPE −10.8%), so the High-tier
  gap is unlikely to be overstated by the method.

Sources: recovery report (EXP-4 run 2); cohort series recovery table (aggregated by tier; it
matches the final results report exactly).

## 12. ρDS (decoupling score) results

**Definition.** ρDS is the source paper's diagnostic (FreshRetailNet-50K paper, Eq. 6, implemented
faithfully to the official code).
- **Calculation:** for each store-SKU (split by holiday flag) it correlates daily stockout hours
  with the daily demand signal on **natural stockout days**, then weights by series sales.
- **Reading:** a value near 0 means the demand signal no longer moves with stockouts. A negative
  value means residual censoring; a positive value means over-correction.

ρDS is **not** a masking metric. It answers a different question: does the recovered signal still
depend on stockouts in the real, unmasked data?

| Signal | ρDS, days 0–89 | ρDS, internal test (days 70–89) |
|---|---:|---:|
| Raw recorded sales | −0.559 | −0.478 |
| **Seasonal profile** | **−0.026** | **+0.036** |
| Tobit | +0.435 | +0.320 |
| Gradient-boosted ML | +0.435 | +0.389 |

The days 0–89 window covers 9,806 store-SKU × holiday groups and the internal-test window 4,434;
both have essentially no undefined correlations.

**Key takeaway:** raw sales are strongly coupled to stockouts, as expected under censoring. The
seasonal profile removes that coupling almost entirely. Tobit and GBM over-correct: their recovered
demand *rises* with stockout hours, which is consistent with their over-estimation under masking.
Both independent checks, masking and ρDS, point to the same method.

## 13. Recovery uncertainty

- **Method:** 90% normalized split-conformal intervals on daily recovered demand. They were
  calibrated **only on validation masking** (92,695 masked days) and then checked on the test masking.
- **Coverage (seasonal profile):** **87.0%** of test-masked days fall inside the 90% interval,
  slightly below nominal.
  - Tobit (89.2%) and GBM (89.5%) cover more, but only because their intervals are much wider: mean
    width 2.02 and 1.64 units, against 0.70 for the seasonal profile.
- **Where uncertainty is larger:** mean interval width is 1.20 units for High-stockout series against
  0.62 for Low.
- **Recovery Confidence:** each series is classed by its median relative interval width on days
  70–89, using thresholds learned on validation terciles:

  | Recovery Confidence | Series | Share |
  |---|---:|---:|
  | HIGH (narrow interval) | 2,641 | 52.8% |
  | MEDIUM | 1,936 | 38.7% |
  | LOW (wide interval; use with caution) | 303 | 6.1% |
  | NOT NEEDED (no censored day in the window) | 120 | 2.4% |

**Key takeaway:** recovery is reliable enough to use for most of the cohort (91.5% HIGH or MEDIUM).
A small LOW-confidence group needs caution, and intervals are honestly wider where censoring is heavy.

Source: recovery report, conformal and confidence sections (EXP-4 run 2).

---

# Forecasting results

## 14. Forecasting objective

Test whether forecasting from **recovered demand** instead of **raw recorded sales** changes
7-day-ahead forecast performance and the forecast signal itself.

## 15. Forecasting design

- **Model:** LightGBM direct multi-horizon models, one per horizon (T+1 … T+7) and per quantile
  (0.10, 0.25, 0.50, 0.75, 0.90). The point forecast is the median.
- **Two pipelines.** Pipeline A learns from raw sales; Pipeline B learns from recovered demand (the
  seasonal profile). **Only the demand signal differs.** Features, stockout-history features,
  hyperparameters (fixed, no tuning), seeds, origins and scoring masks are identical.
- **Features:**
  - lags and rolling statistics of the signal;
  - recent stockout and observability shares;
  - recent discount and activity;
  - target-day weekday and holiday;
  - store, SKU, city and category.

  No future weather or future promotions are used.
- **Evaluation:**
  - *Dev model:* scored on the VALIDATION origins.
  - *Final model:* trained on TRAIN + VALIDATION and scored on INTERNAL TEST (14 origins) and the
    EXTERNAL HOLDOUT (origin day 89, all 7 horizons).
- **Fairness:** both pipelines are scored on the **same observable target days**, against actual
  recorded sales on days with no stockout. Those sales are genuine demand, so neither pipeline is
  judged against its own signal.

## 16. Forecast results: raw vs recovered

**Authoritative evaluation: external holdout (2024-06-26 → 07-02; 20,581 scored target-days)**

| Forecast signal | WAPE | WPE (bias) | MAE |
|---|---:|---:|---:|
| Raw recorded sales | 33.1% | **−9.7%** | 0.393 |
| Recovered demand | 33.2% | **+0.8%** | 0.394 |

**All evaluation segments**

| Segment (scored target-days) | WAPE raw → recovered | WPE raw → recovered |
|---|---|---|
| Validation, dev model (172,711) | 32.8% → 34.1% | −1.4% → +11.0% |
| Internal test (281,933) | 33.9% → 34.4% | −7.1% → +4.6% |
| External holdout (20,581) | 33.1% → 33.2% | −9.7% → +0.8% |

**Key takeaway:** recovered demand **does not improve forecast accuracy**; WAPE is equal or slightly
worse in every segment. On the test periods it **largely removes the systematic under-forecast** of
the raw pipeline (−9.7% → +0.8% external; −7.1% → +4.6% internal test). On the earlier validation
period the raw pipeline was nearly unbiased and the recovered pipeline over-forecast (+11.0%), so
the bias benefit is period-dependent, not universal. The result is best read as **better-calibrated
demand levels, not lower error**.

**By horizon (external holdout)**

| Horizon | Raw WAPE | Recovered WAPE | Raw WPE | Recovered WPE |
|---|---:|---:|---:|---:|
| T+1 | 30.8% | 31.5% | −8.7% | −0.2% |
| T+2 | 31.8% | 31.0% | −11.9% | −2.1% |
| T+3 | 33.0% | 33.6% | −8.8% | +0.6% |
| T+4 | 31.8% | 32.1% | −8.2% | +1.9% |
| T+5 | 34.7% | 34.0% | −13.2% | −1.7% |
| T+6 | 34.1% | 35.0% | −6.2% | +5.5% |
| T+7 | 36.3% | 36.0% | −11.1% | +1.9% |

The raw pipeline under-forecasts at all 7 horizons (−6.2% to −13.2%). The recovered pipeline stays
within −2.1% to +5.5%. WAPE is lower with recovered demand at 3 of 7 horizons.

**By stockout tier.** The only segment where recovered demand improves *both* accuracy and bias, in
every evaluation period, is **high-stockout series**:

| High-stockout tier | WAPE raw → recovered | WPE raw → recovered |
|---|---|---|
| Validation | 34.8% → 32.2% | −21.2% → +4.3% |
| Internal test | 32.3% → 27.9% | −19.0% → −4.3% |
| External holdout | 32.3% → 31.6% | −16.0% → −5.5% |

In the Low-stockout tier, recovered WAPE is slightly worse in every period. Examples: external
33.8% → 33.9%; internal test 34.4% → 35.4%.

**Forecast intervals.** The 80% intervals (q0.10–q0.90) under-cover for both pipelines on the
external holdout. Raw covers 71.2–75.8% by horizon; recovered covers 68.7–74.1%.

Source: forecast report (EXP-5-20260930T222128, commit `9489243`).

## 17. Forecast divergence

**Definition (fixed in advance).** A median forecast changes *materially* when recovered and raw
differ by ≥ 10% relative **or** ≥ 1 normalized unit.

| Evaluation | Material divergence, by horizon | Direction |
|---|---|---|
| External holdout (origin day 89, 5,000 series) | 54.4% – 66.7% (T+1: **60.4%**) | Recovered higher on average by +0.11 to +0.19 units |
| Internal test (14 origins × 5,000 series per horizon) | 61.6% – 64.2% | Recovered higher on average by +0.14 to +0.15 units |

The median relative divergence is 11–15% at every horizon.

**Where it concentrates.** T+1 at the external origin, by segment:

| Segment | Materially divergent |
|---|---:|
| Stockout tier: Low / Medium / High | 59.6% / 61.3% / 62.5% |
| Volume tier: A / B / C | 57.9% / 64.9% / 61.2% |
| Recovery Confidence: HIGH / MEDIUM / LOW | 50.3% / 71.0% / **85.5%** |
| Recovery Confidence: NOT NEEDED | 45.8% |

**Key takeaway:** recovering demand **materially changes the forecast signal for about 60% of
store-SKUs**, almost always upward. Divergence is *not* confined to high-stockout items; it is
broadly spread across stockout tiers. It rises with recovery uncertainty, so the most-changed
forecasts are also the least certain.

Divergence also occurs for series with no recent censoring. That is consistent with the pooled
models learning from a recovered training signal that is higher across the whole cohort.

Source: forecast report, divergence section (EXP-5). Segment shares come from the validated
per-series divergence flag (origin day 89, T+1; it equals the report's 60.4%).

## 18. Forecast testing: key findings

1. **Accuracy is unchanged.** External WAPE moves from 33.1% to 33.2%, and recovered demand is
   slightly worse in every segment. *Recovery does not make forecasts more accurate in aggregate.*
2. **Systematic under-forecasting is largely removed on the test periods.** External WPE goes from
   −9.7% to +0.8%, and internal test from −7.1% to +4.6%. *The raw signal plans too low; the
   recovered signal is close to unbiased.*
3. **The bias effect depends on the period.** On validation, raw bias was −1.4% while recovered was
   +11.0%. *Recovered demand can over-forecast when raw sales happen to be unbiased.*
4. **High-stockout items benefit on both measures.** Internal test WAPE improves from 32.3% to 27.9%
   and bias from −19.0% to −4.3%, with the same direction in all three periods. *Recovery helps most
   where censoring is heaviest.*
5. **The forecast signal changes materially for most items.** About 60% of store-SKU next-day
   forecasts change by ≥ 10% or ≥ 1 unit, mostly upward. *Recovery changes what a planner would see.*
6. **The changes track uncertainty.** 85.5% of LOW-confidence series diverge, against 50.3% of
   HIGH-confidence series. *Large forecast changes deserve review rather than automatic adoption.*

---

## 19. Overall findings through model testing

1. **Stockouts materially censor demand.** 44.3% of population store-SKU-days have a daytime
   stockout. Censoring is heaviest in the evening and couples sales to stock availability (raw
   ρDS −0.559).
2. **The frozen cohort is representative.** All SMD and TVD gaps are ≤ 0.009, far inside the
   0.10 / 0.05 thresholds, so cohort results can be read as representative of this dataset.
3. **Hidden demand is recoverable with useful accuracy.** Under realistic masking, the selected
   seasonal profile recovers hidden daily demand with 21.4% WAPE and +0.8% bias. It also removes
   the stockout coupling (ρDS −0.026).
4. **The simplest method was best under this evaluation.** Tobit and gradient-boosted recovery
   over-estimate hidden demand (+59% and +46%) and over-correct ρDS (+0.43). Both checks agree on
   the seasonal profile.
5. **Recorded sales understate demand, unevenly.** Recovered demand is +19.5% above recorded sales
   across the cohort, and +48.8% in the high-stockout tier.
6. **Recovery changes the forecast signal, not its accuracy.** About 60% of next-day forecasts
   change materially, and external bias moves from −9.7% to +0.8%, but WAPE is unchanged (33.1%
   vs 33.2%).
7. **Benefits concentrate where censoring is heaviest.** High-stockout items improve in both forecast
   error and bias in every evaluation period. Elsewhere, recovered demand trades a lower bias for
   slightly higher error.
8. **Accuracy and bias must be judged separately.** A signal can be equally accurate yet better
   centred. For ordering, systematic under-forecasting matters as much as error size, which is
   exactly what the next stage tests.

## 20. Research question status

**Established so far**
- **Censoring (RQ1):** yes. Stockouts distort a large share of the demand record, and recorded sales
  are measurably coupled to stock availability.
- **Recoverability (RQ2):** yes, under controlled masking. Hidden demand can be reconstructed with
  about 21% WAPE and near-zero bias by the selected method, with calibrated (slightly
  under-covering) uncertainty.
- **Forecast signal (RQ3, part 1):** recovered demand changes the forecast materially for about 60%
  of store-SKUs and raises forecast levels.
- **Forecast impact (RQ3, part 2):**
  - Recovery does not improve aggregate forecast accuracy.
  - It reduces systematic under-forecasting on the test periods.
  - It improves both accuracy and bias for high-stockout items.

**Not yet established by this document**
- Whether these forecast changes lead to **better replenishment decisions**.
- Whether those decisions produce **measurable business value**: lost sales, spoilage, fill rate
  and normalized cost (RQ4, RQ5 and the primary question).

Better-centred forecasts alone do not prove value. Higher forecasts can reduce lost sales but can
also increase spoilage of perishables. That trade-off is the subject of the inventory experiments.

## 21. Limitations and qualifications

- **True demand on natural stockout days is unobservable.** Recovery accuracy is therefore measured
  by controlled masking of observed days. Masking is demand-independent, which may not reproduce
  demand-driven stockouts, so method rankings are conditional on this protocol.
- **Units are normalized and there are no prices.** No absolute (AED/USD) value can be claimed at
  any stage.
- **Cohort results are estimates.** They describe the 5,000-series cohort; representativeness is
  strong, but full-population figures are labelled separately.
- **Forecasting is scored only on observable target days.** This is unavoidable without true
  demand, and it means forecasts are never scored on the stockout days where demand is hardest to
  see.
- **One retailer, one quarter.** The dataset covers 97 days of a single fresh-retail chain.
- **Forecast accuracy is not business value.** No conclusion about orders or value is drawn here.

## Items requiring verification

1. **Why Tobit and GBM over-estimate.** The research log records a validation-only diagnostic: GBM
   is unbiased on out-of-time in-stock hours (WPE +0.2%), which suggests it learns the natural
   link between fewer in-stock hours and higher demand, a link that masking does not reproduce.
   That diagnostic number is **not stored in a committed artifact**, so the explanation is stated
   above only as a hypothesis. The over-estimation itself is fully verified.
2. **ρDS documentation status.** `docs/metrics/decoupling_score.md` still carries a "PROPOSED"
   header, while methodology v2 records ρDS as owner-approved. This is a documentation
   inconsistency only; the computed values are unaffected.

---

### Provenance

| Result | Authoritative source |
|---|---|
| Dataset facts | Dataset manifest (status VERIFIED, 2026-09-30) |
| Population profile, data quality | EXP-2-20260930T214706 (commit `eaa812c`) |
| Cohort and representativeness | EXP-3-20260930T214934 (commit `321b605`) |
| Demand recovery, ρDS, uncertainty | **EXP-4-20260930T220653** (run 2, commit `be60253`; artifacts committed in `9489243`) |
| Forecasting and divergence | EXP-5-20260930T222128 (commit `9489243`) |

- **Superseded run:** EXP-4-20260930T220041 (recovery run 1) had a Tobit likelihood bug. It is
  formally superseded and **none of its results is used**; its outputs were overwritten by run 2.
- **Clean provenance:** all listed runs are recorded `clean` (code identical to the commit).
- **Neon parity:** the Neon serving database matches these artifacts, with 18/18 validation checks
  passing on 2026-10-05.
