# Methodology Specification (FROZEN)

**Status:** Frozen as of 2026-09-26 (Phase 0).
**Authority:** This document transcribes the project owner's research specification.
Engineering may change *how* a rule is implemented, but never *what* the rule is.
Any conflict between the data and a frozen rule is a **STOP condition** (§16). It is
recorded in `docs/decision_log.md` and resolved only with the owner's approval.

Where the specification leaves a value unspecified, this document marks it
**[OPEN: D-xxx]** and links to the decision log. Such values must not be invented.

---

## 1. Assumption discipline

Every non-observed assumption is classified as:

| Class | Meaning |
|---|---|
| A | Data-derived fact (verified from the dataset, with evidence) |
| B | Literature / methodology-supported decision |
| C | Explicit simulation assumption |
| D | Unresolved decision requiring approval |

Each assumption is recorded in `docs/assumption_register.md` as:
Assumption → Reason → Evidence → Exact value/rule → Sensitivity test → Status.
No class-D assumption may enter a final experiment.

## 2. Data definitions

- `hours_sale[h]`, h = 0…23: normalized observed sales in hour h.
- `hours_stock_status[h]`: hourly stock status. The encoding (which value means
  out-of-stock) must be **verified from data** before use. **[OPEN: D-002]**
- `sale_amount`: daily normalized observed sales.
- Observed sales are **never** treated as demand during stockout hours.

### 2.1 Fully observable day

A store-SKU-day (i, t) is fully observable if and only if:

1. all 24 hourly sales observations are valid,
2. all 24 hourly stock-status observations are valid, and
3. no hour is a stockout: Stockout(i,t,h) = 0 for every h.

On such days, D_obs(i,t) = Σ_h Sales(i,t,h). It may be treated as an observable demand
realization **only for controlled evaluation**. A day with even one genuine stockout
hour is not ground-truth observable demand.

> Risk flagged in Phase 0: if stores report out-of-stock status during closed or
> overnight hours, very few days may satisfy the 24-hour rule. This is profiled in
> Phase 1. It is **not** relaxed without approval. **[OPEN: D-003]**

## 3. Data quality

A complete audit precedes all modelling. It checks missing values, missing hours,
duplicate (store, SKU, date) records, invalid values, IDs, dates and stock status,
sales and weather anomalies, logical inconsistencies, hourly sequence completeness,
and consistency between `hours_stock_status` and `stock_hour6_22_cnt`.

No observation is silently deleted, corrected or imputed. Outputs:
`data_quality_report`, `data_quality_log`, `exclusion_log`. Each exclusion, correction
or imputation records its reason, affected count, rule, timestamp and version.

## 4. Temporal splitting

The split is chronological only: TRAIN, then VALIDATION, then TEST, with no random
splitting. The test set stays untouched until final evaluation. Test information must
not influence preprocessing, feature selection, hyperparameters, masking calibration,
model selection, confidence thresholds, cohort selection or any methodology decision.

Exact split boundaries: **[OPEN: D-001]**. See the Phase 0 finding that `eval.parquet`
covers only 7 days per series.

## 5. Leakage prevention

A feature used at time t must have been available at t. The following are prohibited:
future sales, demand, stockout outcomes, inventory outcomes, simulation outcomes and
future-derived statistics. Lags and rolling windows are strictly historical.

- Future calendar information (for example `holiday_flag`) may be used if genuinely known.
- Future promotions and discounts may be used only if genuinely pre-planned. **[OPEN: D-012]**
- Future weather may be used only as a forecast that existed at prediction time. The
  dataset contains realized weather only, so **future weather is excluded from
  forecasting features** (A-013).

## 6. Frozen cohort

- The cohort contains 5,000–9,000 complete store-SKU series. The size is chosen by a
  predefined cohort-size sensitivity experiment over the candidates {5,000; 7,000; 9,000}.
  The size must not be chosen by model performance.
  Selection criteria: **[OPEN: D-006]**.
- The full eligible population is profiled by sales volume, stockout intensity, city,
  category and series completeness.
- Selection is automated stratified sampling with a fixed seed **[OPEN: D-005]**.
  Series are never selected manually.
- Stored with the cohort: dataset revision, checksum, generation date, algorithm,
  strata rules, target size, seed, member IDs and cohort hash.
- Representativeness is checked by comparing the population and the cohort on the
  same dimensions against predefined criteria **[OPEN: D-007]**.
  Proportional sampling needs no weights. Intentional oversampling uses
  w_h = N_h / n_h, frozen before analysis.
- Definitions of volume tiers and stockout intensity: **[OPEN: D-004]**.

## 7. Demand recovery

- The target is **latent hourly demand** at store-SKU-hour level, aggregated to daily demand afterwards.
- There are exactly three primary methods:
  1. a seasonal-profile baseline,
  2. Tobit-style censored regression, and
  3. a gradient-boosted ML recovery model.
- Permitted features, only when available at recovery time: historical sales,
  historical stockout patterns, calendar, promotion/activity, discount, weather,
  store, SKU and category.
- Prohibited: the hidden target, future sales, demand, stockouts or inventory, and simulation results.
- Detailed specifications: Tobit **[OPEN: D-015]**, GBM recovery objective and
  handling of censored training rows **[OPEN: D-016]**.

## 8. Controlled masking

- **Library:** empirical natural stockout episodes from TRAIN/VALIDATION only. Each
  episode records its start hour, duration, whether it crosses midnight, frequency,
  volume tier, city, category and surrounding demand intensity.
- **Eligibility:** only fully observable periods may be masked. Naturally censored
  periods are never masked.
- **Stratification:** VolumeTier × City × Category where sample sizes permit
  (fallback hierarchy **[OPEN: D-009]**).
- **Operation:** for the selected contiguous hours, sales are hidden and stock status
  is set to the synthetic stockout state. All other covariates are unchanged. The
  original sales are retained **only** as evaluation truth, which never enters model input.
- **Input representation** of masked sales (zero or hidden/NaN): **[OPEN: D-008]**.
- **Replications:** exactly 5, with Seed_r = Seed_0 + r for r = 0…4. Seed_0: **[OPEN: D-005]**.
- Final test masking uses a predefined fixed seed and never influences model selection.

## 9. Recovery metrics

- Primary: WAPE, WPE (bias) and decoupling score ρ_DS. The definition of ρ_DS: **[OPEN: D-010]**.
- Secondary: MAE.
- Stratified by sales volume, stockout intensity and relevant city and category groups.
  The report states where recovery succeeds and where it fails.

## 10. Recovery confidence

- 90% conformal prediction intervals, calibrated **only** on validation masking
  results. The conformal variant is **[OPEN: D-011]**.
- RU = (U − L) / max(ŷ, ε). The value of ε: **[OPEN: D-011]**.
- Thresholds come from the empirical validation distribution of RU: the bottom tercile
  is HIGH, the middle tercile MEDIUM and the top tercile LOW. The learned threshold
  values are stored with the calibration metadata.
- Reported: empirical 90% coverage, mean width, and width by volume tier and by stockout intensity.

## 11. Forecasting

- Pipeline A uses raw observed sales. Pipeline B uses recovered hourly demand. Both
  aggregate to daily totals and feed LightGBM.
- The two pipelines are identical in everything except the demand signal: features,
  split, origins, hyperparameters, training and selection.
- The horizon is exactly 7 daily periods, T+1…T+7. Hourly 168-step forecasting is not the primary task.
- Multi-horizon strategy (per-horizon models or horizon as a feature): **[OPEN: D-013]**.
- **Scoring eligibility:** a target day is scorable only if it is fully observable.
  The same eligibility mask is applied to both pipelines, and not all 7 days need to be observable.
- Metrics: WAPE and WPE are primary, MAE secondary. They are broken down by horizon,
  volume tier and stockout intensity.

## 12. Forecast divergence

At identical (store, SKU, origin, horizon), both absolute and relative differences
between the raw and recovered forecasts are computed. A materiality threshold is
defined **before** final test evaluation **[OPEN: D-014]**. The analysis also tests
whether divergence produces materially different order quantities. No causal claims
are made about why forecasts differ.

## 13. Inventory decision policy

- The policy is the newsvendor rule with CR = Cu / (Cu + Co). The order is the
  corresponding demand quantile.
- Directly estimated LightGBM quantile models are used for
  q ∈ {0.20, 0.3333, 0.50, 0.6667, 0.80}, matching Cu/Co ∈ {0.25, 0.5, 1, 2, 4}.
  There is no interpolation between quantiles.
- The order accounts for inventory position, outstanding orders, lead time and
  shelf-life rules. The exact order equation: **[OPEN: D-017]**.

## 14. Simulation

### 14.1 Regime A: controlled known-demand policy replay

The replay runs on fully observable demand trajectories:
policy → order → 1-day lead time → inventory → demand → sales → lost sales → spoilage.
Stockouts arise endogenously. Natural stockout statistics are **never** converted into
an assumed inventory capacity. A capacity-cap stress test, if run, is labelled as
optional sensitivity analysis.

### 14.2 Regime B: reconstructed-demand counterfactual

D_eval(t) is the observed demand if day t is fully observable and the recovered demand
if it is naturally censored. The recovery model is selected on validation, frozen
before test and applied out-of-sample. Raw and recovered policies are evaluated
against the **same** D_eval. D_eval is **not** perfect ground truth.

### 14.3 Common simulator rules

| Rule | Value | Register |
|---|---|---|
| Time step | daily | — |
| Burn-in | 7 days, fixed, not scored, not tuned | A-003 |
| Initial state | the same neutral initial inventory for both pipelines **[OPEN: D-018]** | — |
| Lead time | 1 day (order at end of t, arrives at start of t+1); sensitivity on alternatives | A-001 |
| Shelf life | scenarios of 1, 3, 5 and 7 days (not SKU facts) | A-002 |
| Issuing | FEFO, batch-level (quantity, arrival, expiry, remaining life) | A-006 |
| Ageing | daily; expired units count as spoilage | A-006 |
| Safeguard | Sales_t = min(Demand_t, Available_t); LostSales_t = max(Demand_t − Available_t, 0); never sales > available | — |

## 15. Economics

- NTC = (Cu · ΣLostSales + Co · ΣSpoilage) / ΣD_eval
- REV = −NTC
- ΔNTC % = (NTC_raw − NTC_rec) / NTC_raw × 100. A positive value means the recovered
  pipeline has the lower relative mismatch cost.
- Supporting metrics: lost-sales rate, fill rate, spoilage rate, average inventory exposure, order divergence.
- **No currency claims.** Results are never described as AED/USD savings.
- There is no global perfect-information benchmark. A controlled known-demand reference
  is used on fully observable trajectories only.
- Normalization of (Cu, Co) for a given ratio: **[OPEN: D-019]**.

## 16. Stop conditions

Work stops and the owner is asked when any of the following occurs: an ambiguous
methodology decision; a schema contradiction; a missing variable; detected leakage;
test information influencing design; failed representativeness; masking unable to
reproduce the censoring structure; a recovery model needing unsupported information;
an unapproved simulation assumption; NTC not computable as defined; unavailable remote
compute with heavy local compute required; a laptop thermal risk; credentials
required; an artifact too large for GitHub; or an implementation that would alter the
research question.

## 17. Negative results

A negative result is valid. If recovery improves but the forecast gain is small,
orders barely change, spoilage offsets lost-sales gains, or NTC does not improve, it
is reported honestly. The methodology is never modified to obtain a positive result.
