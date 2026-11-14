# DemandLens — Methodology Specification: Version 2 (FROZEN)

**Authority:** the project owner's master execution directive of **2026-10-01**. It supersedes v1
(2026-09-26), which remains in git history. Owner decisions are marked **[OWNER]**.

Where the directive left an implementation detail open, the smallest technically defensible
choice was made. It is marked **[IMPL D-xxx]**, recorded in `docs/decision_log.md`, and open to
owner review. No value in this document was tuned on validation, internal-test or external
results.

**Final-phase addendum:** the owner's final-phase directive of **2026-11-14** froze the ordering,
simulation and business-value specification. It is recorded in **§19**, which supersedes the
statements it names in §11, §12 and §16 and leaves everything else in this document unchanged.

---

## 1. Research questions [OWNER]

**Primary:** Does latent-demand recovery from censored retail sales change replenishment decisions
and create measurable business value in perishable retail inventory?

**Secondary:**
1. How much demand information is distorted by stockouts?
2. Can latent demand be recovered under realistic censoring?
3. Does recovered demand improve 7-day forecasting?
4. Do improved forecasts actually change inventory decisions and operational outcomes?
5. Under what stockout, volume, category, cost-ratio, shelf-life and uncertainty conditions does recovery matter most?

Evidence chain: censored sales → recovery → forecast → order → perishable simulation →
lost sales, spoilage, fill rate and exposure → normalized business value. Statistical and
operational improvement are reported separately, and a negative result is a valid result.

## 2. Data, units and observability

- **Dataset:** FreshRetailNet-50K v1.0, revision `01a4be63…`. See `artifacts/manifests/dataset_manifest.json`.
- **Units:** normalized sales, as published. There are no prices or costs, so all economics are
  relative (§16).
- **Hourly stockout [OWNER]:** hour h is a stockout when `hours_stock_status[h]` indicates
  out-of-stock. The encoding is verified from data in `docs/decision_evidence/D-002_stock_status.md`.
  Stock flags never reveal inventory quantities, and no historical inventory level is reconstructed.
- **Operating window [OWNER, source-defined]:** 06:00–21:59, which is array indices 6–21 (16 hours).
  This is the window of `stock_hour6_22_cnt` and of the source paper's recovery and evaluation.
- **Observable day [OWNER, source-defined; D-003]:** a day is observable when all 24 hourly
  values are present and valid **and** there is no stockout hour in 06:00–21:59. Its observed
  daily sales `sale_amount` (all 24 hours) is then treated as known demand. The stricter
  24-hour variant is reported as a diagnostic.
- **Censored day:** a valid day with at least one stockout hour in 06:00–21:59. Its observed
  sales are a **lower bound** on demand and are never used as demand ground truth.
- **Overnight hours (22:00–05:59) [IMPL D-023]:** these are not recovered. Observed overnight
  sales enter daily totals unchanged in both pipelines. This follows the source (recovery
  covers 06:00–21:59 only).

## 3. Temporal split [OWNER; D-001]

Boundaries are derived from the data (`ldr.data.splits`):

| Segment | Source | Days (0-based within train.parquet) | Use |
|---|---|---|---|
| TRAIN | train.parquet, first 56 days | 0–55 | Model fitting, cohort statistics, tier thresholds |
| VALIDATION | next 14 days | 56–69 | Recovery method selection, masking replications, conformal calibration |
| INTERNAL TEST | last 20 days | 70–89 | Final recovery masking test, forecast test, Regime A/B simulation |
| EXTERNAL HOLDOUT | eval.parquet, all 7 days | 90–96 | Final forecast and simulation evaluation only |

The external holdout is never used for cohort selection, tuning, thresholds, calibration or
methodology decisions. Only structural and schema validation touches it before final evaluation.

## 4. Information availability and leakage [OWNER]

| Information | Recovery of day t | Forecast at origin T for T+h |
|---|---|---|
| Sales and stock status of days < t, or ≤ T | allowed | allowed (lags, rolling) |
| Same-day (t) in-stock hours | allowed (recovery is retrospective at end of day t) | n/a |
| Discount, activity | same day allowed | history ≤ T only. Future values are **excluded** because they are not known to be pre-planned. |
| Holiday flag | same day | **target-day value allowed** (known calendar) |
| Day of week | allowed | target-day value allowed |
| Weather | same-day realized value allowed (retrospective) | **excluded entirely**. No future actual weather is used, and no forecasts exist in the data. |
| IDs and hierarchy | allowed | allowed |
| Model parameters | fitted on TRAIN only | fitted on origins whose targets lie in TRAIN (dev) or TRAIN+VALIDATION (final) |

Code enforcement: split boundaries are checked in `ldr.data.splits`. Features are built from
arrays truncated at the origin, and a perturbation test in `tests/leakage` enforces this.
External-holdout rows are loaded only by explicit request.

## 5. Population profiling (Phase 2)

The whole population (50,000 series) is profiled for structure, validity, stock-status
encoding, the hour-of-day stockout profile, stockout episodes (duration, timing, crossing
midnight), observability, sparsity, completeness, city and category. **Statistics that drive
tiers and cohort selection are computed on TRAIN days (0–55) only.** Outputs are in
`artifacts/reports/profiling/`. The category field is identified from the schema; see §6.3.

## 6. Frozen cohort (Phase 3)

### 6.1 Eligibility [IMPL D-020]
A series is **complete**, and therefore eligible, when:
- all 97 dates are present (90 train + 7 eval);
- there are no duplicate dates;
- every hourly array has length 24 with valid values: sales finite and ≥ 0, status in the verified domain.

Eval-date presence is a structural check only. Ineligible series are listed in the exclusion log.

### 6.2 Tiers (population-aware, not equal thirds) [IMPL D-004]
- **Volume tier:** ABC classification by cumulative share of TRAIN observed sales. Series are
  sorted by TRAIN total sales: A = the series making up the first 80% of volume, B = the next
  15%, C = the remaining 5% (the long tail). This is classical inventory ABC analysis.
- **Stockout-intensity tier:** natural breaks (1-D k-means with k = 3, Jenks-equivalent objective,
  deterministic quantile initialisation) on each series' TRAIN share of stockout hours within
  06:00–21:59, giving Low, Medium and High.

### 6.3 Category field [IMPL D-024]
`first_category_id` is the stratification category. It is the first *product-category* level
below `management_group_id`, the organisational grouping. Its hierarchy consistency and level
counts are documented in the profiling report.

### 6.4 Sampling [OWNER + IMPL D-006]
Selection uses implicit stratification with systematic sampling:
1. Sort eligible series by (volume tier, stockout tier, city, category, TRAIN volume) with seeded random tie-breaking.
2. Take every k-th series from a seeded random start. The seed is **1000**.

The allocation is proportional (self-weighting), so the sampling weight is w_h = N_h/n_h = N/n,
constant, and no reweighting is needed. The weights are stored anyway.

### 6.5 Size selection [OWNER + IMPL D-006]
For each n ∈ {5000, 7000, 9000}, the main draw (seed 1000) and 5 diagnostic replicate draws
(seeds 8000–8004) are evaluated. The **smallest n meeting all criteria** is chosen. No model
result is used at any point.
- **Representativeness:** SMD ≤ 0.10 for TRAIN volume (log1p), stockout share and observable-day
  share, and total-variation distance ≤ 0.05 for volume tier, stockout tier, city and category.
- **Stability:** the coefficient of variation across the 6 draws of cohort mean log-volume,
  stockout share and observable-day share is ≤ 2%.
- **Coverage:** every volume tier × stockout tier cell has ≥ 30 series.
- **Feasibility:** the estimated hourly working set (n × 90 × 16 × 4 B × 12 arrays) is ≤ 2.5 GB.

### 6.6 Representativeness report
Population and cohort distributions, SMD, TVD and weights are stored in
`artifacts/cohort/representativeness.json`.

## 7. Demand recovery (Phase 4) [OWNER + IMPL D-015/D-016/D-025]

- **Target:** latent hourly demand for hours 06:00–21:59 of censored hours. Daily recovered
  demand = observed sales in in-stock hours + observed overnight sales + recovered demand in
  stockout hours. For natural stockout hours, recovery is floored at the observed sales,
  because demand ≥ sales.
- **All parameters are fitted on TRAIN days (0–55) only.**
- **M1, seasonal-profile baseline:** ŷ(i,d,h) = P_i(h) · F_i(dow(d)).
  - P_i(h) is the mean in-stock sales of series i at hour h on TRAIN days, shrunk toward its
    category-hour mean with weight n/(n+5).
  - F_i is the day-of-week factor from observable TRAIN days, shrunk the same way.
  - The baseline uses only historical in-stock demand.
- **M2, Tobit-style censored regression:**
  - Model: latent z = log1p(D) ~ N(xᵀβ, σ²).
  - In-stock hours are exact observations, left-censored at 0 when sales are 0.
  - Natural stockout hours are right-censored at log1p(observed sales).
  - Features: hour, day of week, holiday, discount, activity, standardized same-day weather,
    log1p(P_i(h)) and the leave-one-out same-day level ratio (§7.1).
  - Fitted by maximum likelihood (L-BFGS) on a seeded subsample (seed 4001) of TRAIN hours.
  - Prediction for a censored hour with lower bound c uses the exact truncated-lognormal mean
    E[e^z | z ≥ c] − 1.
- **M3, gradient-boosted recovery:**
  - LightGBM regression (seed 4002) trained **only on in-stock hours of TRAIN days**.
  - Features: hour, day of week, holiday, discount, activity, same-day weather, city, category,
    P_i(h), series TRAIN mean daily sales, same-hour sales on the previous day, 7-day same-hour
    in-stock mean, previous-day stockout hours, the leave-one-out same-day level ratio and the
    count of in-stock hours.
- **§7.1 Same-day level ratio:** for hour h,
  (Σ in-stock sales in the day's other window hours) / (Σ P_i over the same hours).
  It is computed identically for training and prediction, and the target hour never enters its
  own feature.
- **Selection [IMPL D-025]:** the recovery method feeding Pipeline B, and Regime B, is the one
  with the lowest **validation daily WAPE** on masked days, pooled over the 5 replications.
  Ties are broken by |WPE|. The choice is frozen before any test evaluation.

## 8. Controlled masking [OWNER + IMPL D-008/D-009]

- **Episode library** (TRAIN + VALIDATION days only, never test):
  - maximal runs of stockout hours within 06:00–21:59, with start hour, duration and stratum;
  - day-level stockout incidence, episodes per stockout day, and day-to-day persistence
    P(stockout day | previous stockout day);
  - 24-hour episodes crossing midnight, recorded for diagnostics.
- **Strata:** volume tier × city × category, falling back to volume tier × category, then volume
  tier, then global. A stratum is used only when it holds at least 30 library episodes, and every
  fallback is logged.
- **Eligible days:** observable days only, where the true values are genuinely observed.
- **Generator:**
  1. For each series, the stockout-day state follows a two-state Markov chain calibrated to the
     stratum's incidence and persistence, which reproduces temporal clustering.
  2. Each masked day receives k episodes, with k drawn from the empirical distribution.
  3. Each episode's (start, duration) pair is drawn jointly from the stratum library, which
     reproduces timing, duration and intensity.
- **Masked input:** sales set to 0 and stock status set to 1, exactly like a natural stockout.
  The true sales are kept in a separate truth array that is never passed to a model.
- **Replications:** r = 0…4 with seeds 2000 + r on VALIDATION days. The final test masking uses
  seed 3000 on INTERNAL TEST days.

## 9. Recovery metrics [OWNER]

- WAPE = Σ|y − ŷ| / Σ|y|; WPE = Σ(ŷ − y) / Σ|y|; MAE = mean|y − ŷ|.
- Computed at the hourly level on masked hours and at the daily level on masked days (daily
  recovered total vs true total).
- Stratified by volume tier, stockout tier, city and category.
- **ρ_DS [OWNER]:** source-faithful and computed on **natural stockout days** (see
  `docs/metrics/decoupling_score.md`). Its settings:
  - SR = `stock_hour6_22_cnt`;
  - μ_i = mean observed daily sales on days with no stockout in 06:00–21:59;
  - weights μ_i/Σμ;
  - correlation per (store, SKU, holiday flag), keeping only groups with more than 3 distinct SR values;
  - undefined correlations contribute 0 but keep their weight.

  ρ_DS is not a masking metric. It is computed for raw sales and for each method on
  (a) days 0–89 and (b) INTERNAL TEST days, with the undefined-weight share reported.

## 10. Recovery uncertainty [OWNER + IMPL D-011]

- **Normalized split-conformal intervals** on daily recovered demand, calibrated on the
  **validation masking results only**:
  - score s = |y − ŷ| / (ŷ_rec + δ), where ŷ_rec is the recovered portion of the day and δ is
    the median ŷ_rec over the calibration set;
  - q̂ = the ⌈(n+1)·0.9⌉-th smallest score;
  - 90% interval [max(observed part, ŷ − q̂(ŷ_rec+δ)), ŷ + q̂(ŷ_rec+δ)].
- **Relative uncertainty:** RU = (U − L) / max(ŷ, 1e-6).
- **Recovery Confidence:** HIGH / MEDIUM / LOW by validation RU terciles, with the learned
  thresholds stored.
- The same interval rule applies to natural stockout days. Coverage is reported on the final
  test masking; it is never tuned.

## 11. Forecasting (Phase 5) [OWNER + IMPL D-013/D-021]

- **Pipelines:** Pipeline A forecasts raw daily sales; Pipeline B forecasts recovered daily
  demand from the selected method. Everything else is identical:
  - the same features, including stockout history;
  - the same hyperparameters, origins, models and evaluation masks.
- **Direct multi-horizon:** 7 horizon-specific LightGBM models per quantile per pipeline.
- **Features at origin T:**
  - signal on days T−k (k = 0…6, 13, 20, 27);
  - rolling mean over 7/14/28 days and rolling standard deviation over 7 days;
  - share of window hours in stockout (mean over the last 7 and 28 days, plus day T);
  - share of observable days over 28 days;
  - discount and activity history (mean over the last 7 days, plus day T);
  - target-day day of week and holiday flag;
  - city, category, store and SKU as categorical features.

  At least 28 days of history are required, so the first origin is day 27.
- **Quantiles [OWNER]:** 0.10, 0.25, 0.50, 0.75 and 0.90, each a separate model. The point
  forecast is q0.50.
- **CR quantiles [IMPL D-021]:** the Newsvendor CRs (0.20, 0.3333, 0.6667, 0.80) are not in the
  owner grid, and interpolation is prohibited. Separate direct quantile models are therefore
  trained at those levels for the horizons the policy uses (h = 1, 2). CR 0.50 uses q0.50.
- **Crossing:** a minimum-change monotone correction (L2 isotonic projection across the sorted
  quantile levels of each row) is applied.
- **Hyperparameters (fixed, no tuning):** 400 trees, learning rate 0.05, 31 leaves,
  min_child_samples 50, feature and bagging fraction 0.8, bagging frequency 1, λ₂ = 1,
  deterministic, 3 threads, seed 4000 + model index. The same values are used for both pipelines.
- **Fits:**
  - *Dev* model: trained on origins whose targets lie in TRAIN, evaluated on VALIDATION origins
    55–62.
  - *Final* model: trained on origins whose targets lie in TRAIN ∪ VALIDATION, evaluated on
    INTERNAL TEST origins 69–82 and the EXTERNAL origin 89.
  - Only complete origins (T+1…T+7 all inside the segment) are evaluated.
- **Scoring:** target days are scored only when they are observable (§2). The same mask applies
  to both pipelines. Metrics are WAPE, WPE and MAE by horizon, tier and segment.
- **Divergence [OWNER]:**
  - absolute divergence = |q50_rec − q50_raw|;
  - relative divergence = |q50_rec − q50_raw| / max(|q50_raw|, 1e-6);
  - a divergence is material when the relative value is ≥ 10% **or** the absolute value is ≥ 1.

## 12. Inventory decision layer (Phase 6) [OWNER + IMPL D-017/D-022]

- CR = Cu/(Cu+Co). Cu/Co ∈ {0.25, 0.5, 1, 2, 4} gives CR ∈ {0.20, 0.3333, 0.50, 0.6667, 0.80}.
- **L = 1 (primary):** at the end of day t, the order-up-to level is S = q̂_CR(D_{t+1}), the h = 1
  forecast from origin t. The order is Q = max(0, S − I), where I is the on-hand inventory still
  usable on day t+1 after tonight's expiry. Nothing is outstanding, because yesterday's order
  arrived this morning.
- **L = 2:** the order placed at the end of day t arrives at the start of day t+2. The projected
  usable on-hand at t+2 is max(0, usable on-hand + arrival due on t+1 − q̂₀.₅(D_{t+1})), minus
  units expiring before t+2. The order is Q = max(0, q̂_CR(D_{t+2}) − projected on-hand).
- **L = 0 [IMPL D-022]:** under end-of-day ordering with next-morning delivery, a zero-day lead
  time is informationally identical to L = 1: the same forecast horizon, the same information set
  and the same inventory state. It is therefore reported as equivalent to L = 1, not simulated
  separately.

## 13. Perishable simulator (Phase 7) [OWNER]

- Daily steps with FEFO batches (quantity, arrival day, expiry day), in this order each day:
  1. receive arrivals;
  2. add the batch;
  3. issue FEFO;
  4. demand;
  5. sales = min(demand, available);
  6. lost sales = demand − sales;
  7. age;
  8. expire;
  9. spoilage;
  10. record end-of-day on-hand;
  11. place the order.
- **Shelf life S:** a batch received on day t can be sold on days t…t+S−1 and expires at the end
  of day t+S−1. The scenarios are S ∈ {1, 3, 5, 7}.
- **Initial state:** zero on-hand and zero outstanding. The 7-day burn-in is excluded from metrics.
- **Invariants (tested):**
  - sales ≤ demand;
  - sales ≤ available inventory;
  - lost = demand − sales;
  - inventory ≥ 0;
  - expired units are never sold;
  - raw and recovered runs use identical demand, window, S, L, CR and initial state.
- **Evaluation mode:** open-loop, meaning forecasts use the dataset history, not the simulator's
  own sales (limitation L-3).

## 14. Simulation regimes [OWNER + IMPL D-026]

- **Regime B, reconstructed-demand counterfactual:**
  - D_eval(t) = observed daily sales if day t is observable, otherwise the frozen recovered
    daily demand from the selected method. It is never called ground truth.
  - Internal window: days 70–89, with burn-in 70–76 and scoring 77–89.
  - External window: days 83–96, with burn-in 83–89 and scoring 90–96.
- **Regime A, controlled known demand:**
  - Uses series whose 20 INTERNAL TEST days (70–89) are **all observable**, so demand is known
    on every simulated day.
  - An artificial inventory constraint is imposed as stockout episodes on the hourly history
    those forecasts see (days 42–88, 06:00–21:59). The episodes use the §8 generator.
  - Censoring-intensity scenarios:
    - NONE;
    - LOW, MEDIUM and HIGH, whose stockout-day incidence equals the 25th, 50th and 75th
      percentiles of cohort series' TRAIN+VALIDATION stockout-day incidence.
    - Duration and timing come from the episode library, using the seed 3100 + scenario index.
  - Both pipelines, the selected recovery for B and the final forecasting models run on the same
    censored history. Orders go to the simulator against the **known** demand. No historical
    inventory is reconstructed.
- **No perfect-information benchmark [OWNER].** Regime A is a controlled experiment, not an
  oracle bound.

## 15. Decision-support indicators [OWNER + IMPL D-027]

- **DVS:** 100 × (valid in-stock hours in 06:00–21:59) / (valid hours in 06:00–21:59), over days
  0–89. Its components are displayed.
- **Recovery Confidence:** a series' confidence is the tercile category of its median RU over
  natural stockout days in days 70–89. A series with no recovered day is labelled "not needed
  (fully observed)".
- **Decision Risk Indicator (rule-based):** the drivers are:
  1. Recovery Confidence = LOW;
  2. material forecast divergence at the decision origin (day 89, h = 1);
  3. stockout tier = High;
  4. material order change between raw and recovered at CR 0.50;
  5. cost-ratio sensitivity: (Q_CR0.80 − Q_CR0.20)/max(Q_CR0.50, 1e-6) ≥ 1.

  LOW means no driver, MEDIUM means one driver, and HIGH means two or more drivers **or** a
  major order change (|ΔQ| ≥ max(0.5·Q_raw, 1)).
- **Stockout Opportunity Map:** each flag is shown with its evidence. The flags are:
  - stockout tier Medium or High;
  - recovered − observed ≥ 10% of observed, or ≥ 1 unit per day (days 0–89);
  - material forecast divergence;
  - material order change;
  - a material simulated-outcome change, |ΔNTC|/max(NTC_raw, 1e-6) ≥ 10% in the default scenario.

  There is no composite score.
- **Default display scenario:** Cu/Co = 1, L = 1, S = 3, Regime B external. This is a display
  default only; every scenario is selectable.

## 16. Economics (Phase 8) [OWNER]

- Co = 1 and Cu = Cu/Co ratio.
- **NTC** = Cu·ΣLostSales + Co·ΣSpoilage, over scored days.
- **REV** = (NTC_raw − NTC_rec) / max(|NTC_raw|, 1e-6). REV > 0 means the recovered policy has
  the lower normalized counterfactual cost.
- **Supporting metrics:**
  - fill rate = ΣSales/ΣDemand;
  - lost-sales rate = ΣLost/ΣDemand;
  - spoilage rate = ΣSpoilage/ΣReceived;
  - inventory exposure = mean end-of-day on-hand;
  - a zero denominator gives NA, never 0.
- **Aggregation [IMPL D-019b]:** the portfolio NTC pools sums over series within a scenario.
  Per-series REV is also reported. There is a paired series-level bootstrap 95% CI for portfolio
  REV (seed 7000, 1,000 resamples).
- All results are labelled **normalized, relative, counterfactual, scenario-based**. There are
  no AED/USD claims.

## 17. Invalid-experiment conditions

A run is **invalid** and excluded from results if:
- its provenance is not clean;
- test or external data influenced a fitted or selected quantity;
- a censored observation was used as demand ground truth;
- raw and recovered conditions differ in anything but the demand signal;
- a simulator invariant fails;
- the cohort, split, seeds or protocol changed without a decision-log entry.

## 18. Limitations

- **L-1:** one retailer, one quarter.
- **L-2:** normalized units, with no prices.
- **L-3:** open-loop simulation, so censoring feedback is not closed.
- **L-4:** shelf life and lead time are scenarios, not facts.
- **L-5:** Regime B demand is reconstructed.
- **L-6:** Regime A covers only fully observable windows, which are biased toward lower stockout.

## 19. Final-phase addendum (owner directive 2026-11-14) [OWNER + IMPL D-032…D-038]

Sections 1–10 (data, cohort, recovery) and the forecast-1.0 results of §11 are frozen and were not
re-run. This addendum specifies the decision quantiles, the rolling ordering policy, the
simulation and the business-value analysis of the final phase. Results are in
`docs/results_final_phase.md`.

### 19.1 Decision quantiles (forecast-1.1) [D-032]

- **What is new:** direct LightGBM quantile models at the exact critical ratios **Q20 (0.20),
  Q33.3 (1/3), Q66.7 (2/3) and Q80 (0.80)**, for **all seven horizons T+1…T+7**, for **both
  pipelines** (A: raw sales; B: recovered demand).
- **What is reused:** **Q50** is the frozen forecast-1.0 median. It is not refitted.
- **Framework:** exactly forecast-1.0 (§11): the same features, the same fixed hyperparameters
  (400 trees, learning rate 0.05, 31 leaves, and so on), no tuning, no early stopping, the same
  training origins, and the same seed scheme (4000 + slot·10 + h, identical across pipelines).
  The only intended difference between the pipelines is the demand target.
- **No interpolation, no nearest-quantile substitution.** The rounded 0.3333/0.6667 models of
  forecast-1.0 (D-021) are not used by the decision layer any more. Forecast-1.0 itself is left
  untouched: the extension run rebuilds it only as a working cache and verifies it against the
  committed model hashes and display forecasts before use.
- **Fits:** a *dev* fit (targets in TRAIN) for VALIDATION origins 55–62, and a *final* fit (targets
  in TRAIN ∪ VALIDATION, last target day 69) for INTERNAL TEST origins 69–82, the EXTERNAL origin 89
  and every decision origin 69–95 of the simulation. No model sees a target day after day 69.
- **Crossing [D-033]:** the four new levels are moved by the smallest amount (L2 projection) onto
  q20 ≤ q33 ≤ q50 ≤ q67 ≤ q80 with the frozen q50 held fixed, then floored at 0. The frozen
  quantiles are never modified. Crossing rates are reported.
- **Evaluation:** pinball loss and empirical coverage (share of observations at or below the
  forecast) for every decision quantile, horizon, pipeline and segment.
  - *Primary target:* observed sales on observable target days, the Phase 3 scoring mask,
    identical for both pipelines.
  - *Diagnostic target:* the Regime B evaluation demand on every target day. It is reconstructed,
    not ground truth, and on censored days it is the signal Pipeline B is trained on.
  - These are diagnostics. No model, feature or hyperparameter is selected with them, and no
    inventory result is ever used to select or tune a forecasting model.

### 19.2 Newsvendor mapping [D-032] (supersedes the rounded levels of §12)

| Cu/Co | CR = Cu/(Cu+Co) | forecast quantile |
|---|---|---|
| 0.25 | 0.20 | Q20 |
| 0.50 | 1/3 | Q33.3 |
| 1.00 | 0.50 | Q50 |
| 2.00 | 2/3 | Q66.7 |
| 4.00 | 0.80 | Q80 |

There are exactly these five cost scenarios. Any other ratio is rejected by the code.

### 19.3 Rolling daily ordering

For every store-SKU and every simulated day t:

1. **Start of day t:** the order placed at the end of day t−1 arrives (lead time 1 day) as a new
   batch that can be sold on days t…t+S−1.
2. Demand of day t occurs and is served **FEFO** (earliest-expiring batch first).
   Sales = min(demand, available stock); lost sales = demand − sales.
3. **End of day t:** units at the end of their last usable day expire and are recorded as
   spoilage. The end-of-day on-hand is recorded.
4. The **T+1 forecast made at origin t** is read at the quantile of the cost ratio. It uses only
   information available through day t.
5. **Order_t = max(0, Q*_t − InventoryPosition_t)**, where Q*_t is that forecast quantile and the
   inventory position is the usable on-hand after tonight's expiry plus stock on order (nothing is
   on order under next-day delivery). The order is never negative and arrives at the start of t+1.

A new decision is taken every day; no order is fixed in advance for the period. The simulator
records the inventory position and the order-up-to level of every decision. Its dynamics are those
of §13 (unchanged). The decision for day t never reads demand, sales, inventory, forecasts or
outcomes of a later day (tested by changing the future and checking that nothing up to t moves).
The evaluation is open-loop (limitation L-3): forecasts use the dataset history, not the
simulator's own sales.

### 19.4 Simulation design (unchanged from §13–§14, restated)

- Daily end-of-day review; lead time **1 day**; **FEFO**; shelf lives **1, 3, 5, 7 days**, run
  separately; **7-day burn-in**, simulated but not scored; zero initial stock.
- **Primary grid per demand regime:** 2 pipelines × 5 cost ratios × 4 shelf lives = 40
  pipeline/scenario cells, that is 20 paired raw-vs-recovered comparisons.
- **Regime B, main natural-stockout experiment:** the realized demand of both policies is the
  frozen evaluation demand (observed sales on observable days, recovered demand otherwise), on the
  internal-test window (days 70–89, scored 77–89) and on the external holdout (days 83–96, scored
  90–96). All 5,000 cohort series.
- **Regime A, known-demand reference:** the cohort series whose 20 internal-test days are all
  observable, so demand is known on every simulated day (§14). It is a reference experiment on a
  low-stockout subset; it is not evidence about natural stockouts. The NONE intensity is the plain
  reference; LOW/MEDIUM/HIGH add artificial censoring to the forecast history.
- **Identical conditions:** for a given series, day, shelf life, cost ratio and regime, both
  policies face the same realized demand, window, burn-in, lead time, shelf life and initial
  state. Only the forecast signal differs. The simulation has no random component.
- **Lead time 2 [D-036]:** the L = 2 runs of D-029 are kept as a secondary sensitivity outside
  the primary grid.

### 19.5 Business-value metrics [D-034, D-035] (supersedes the NTC definition of §16)

All metrics use scored days only and pool sums over series.

- **Normalized Total Cost (primary):** NTC = (Cu·ΣLostSales + Co·ΣSpoilage) / ΣDemand, with Co = 1.
- **ΔNTC%** = (NTC_raw − NTC_recovered) / NTC_raw × 100. Positive: the recovered-demand policy has
  the lower NTC. About 0: no meaningful difference. Negative: it has the higher NTC. Because both
  policies face the same demand, ΔNTC% = 100 × REV (the sim-1.0 name).
- **Secondary (mechanisms):** lost sales and lost-sales rate (ΣLost/ΣDemand); fill rate
  (ΣSales/ΣDemand); spoilage; spoilage rate per received unit (ΣSpoilage/ΣReceived) and per unit
  of demand (ΣSpoilage/ΣDemand); average inventory exposure (mean end-of-day on-hand per series);
  order quantity (total and mean daily order); order divergence (share of daily orders that
  differ materially, ≥ 10% or ≥ 1 unit; mean absolute difference; relative difference in total
  order volume).
- A zero denominator gives NA, never 0. No value is converted to AED, USD or any currency.

### 19.6 Statistical comparison [D-037]

- **Unit:** the store-SKU series. Raw and recovered outcomes of a series are a pair.
- **Paired bootstrap per cell:** draw the series with replacement; each drawn series contributes
  its raw outcome, its recovered outcome and its demand together; recompute the pooled NTC_raw,
  NTC_recovered and ΔNTC%. 1,000 replicates, seed 7000, percentile 95% interval. Days are never
  resampled independently.
- **Interpretation rule:** interval entirely above 0: evidence of lower cost with recovered
  demand. Interval contains 0: no statistically clear difference. Interval entirely below 0:
  evidence of higher cost with recovered demand. Intervals and effect sizes are primary; no single
  p-value is used.
- **Multiple cells:** the grid is a predefined sensitivity analysis. No multiple-testing
  correction is applied, and no single favourable cell is reported as the overall result. The
  conclusion rests on consistency, magnitude and intervals across cost ratios and shelf lives.

### 19.7 Reproducibility and artifacts [D-038]

- Run order: `scripts/run_quantile_extension.py` → `scripts/run_simulation.py` →
  `scripts/package_results.py` → `scripts/write_final_phase_report.py`. Each experiment run is
  registered with its code commit, configuration hash, seeds and versions, and must come from a
  clean working tree.
- Forecast artifacts: `artifacts/forecast/quantile_extension_report.json`,
  `quantile_extension_eval.csv`, `newsvendor_quantiles_display.parquet` (seven horizons at
  origins 82 and 89) and `newsvendor_quantiles_h1.parquet` (the T+1 decision quantiles of every
  decision origin 69–95).
- Simulation artifacts: `artifacts/simulation/business_value_grid.csv` (the complete grid),
  `scenario_results.csv`, `segment_results.csv`, `series_results_L1.parquet`,
  `daily_portfolio.csv`, `whatif_inputs.parquet` (demand and order-up-to level of every decision
  day), `daily_orders_reference.parquet`, `decisions.parquet` and `simulation_report.json`.
- Every daily order of every cell replays exactly from `whatif_inputs.parquet` with
  `scripts/export_daily_trajectories.py`; the full set is about 73 MB and is therefore exported on
  demand.

### 19.8 Scope of the conclusions

The results hold for this frozen 5,000-series cohort, this dataset and period, this recovery
method, this forecasting framework, these five cost ratios, these four shelf lives and this
simulation design. They are normalized and relative. They do not establish monetary savings,
real-world causal savings, general retail applicability, or perfect recovery of demand during
natural stockouts. Recovery changes the centring of the forecast signal; Phase 3 did not show a
lower forecast error, and nothing in the final phase should be read as "better accuracy".
