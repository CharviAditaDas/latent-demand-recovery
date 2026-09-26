# Decision Log (open and resolved methodological decisions)

Each item is a point where the frozen specification leaves a value or rule unspecified,
or where the data may conflict with it. Items are resolved **only** by the project owner.
Each entry states the issue, why it matters, options, the engineering recommendation,
and the phase that needs it. Recommendations are **not** applied until approved.

Status legend: `OPEN` · `APPROVED (date, option)` · `SUPERSEDED`.

---

### D-001: Temporal split boundaries (CRITICAL)
- **Issue:** `train.parquet` has 4,500,000 rows (50,000 series × 90 days). `eval.parquet` has 350,000 rows (50,000 × **7 days**), according to the dataset card and to be verified in Phase 1. If TEST = `eval.parquet` only, there is exactly **one** 7-day forecast origin. Regime A/B simulation with a 7-day unscored burn-in would then have **zero** scored test days.
- **Why it matters:** Test-set size, statistical power of RQ3–RQ5, and whether the simulation can be scored at all.
- **Options:** (a) TEST = the 7 eval days only, with simulation burn-in taken from the last validation days. This is a single origin and weak. (b) TEST = the last *k* days of `train.parquet` plus the 7 eval days (for example k = 21, so 28 test days). VALIDATION is the preceding window, TRAIN the rest. This gives multiple rolling origins and room for burn-in plus scoring. (c) Other owner-defined boundaries.
- **Recommendation:** (b). Final lengths are to be proposed after the Phase 1 profile confirms dates, and fixed **before** any modelling.
- **Needed by:** Phase 1 (before cohort-level statistics that touch test) · **Status:** OPEN

### D-002: Stock-status encoding
- **Issue:** The dataset card does not state which value means out of stock.
- **Plan:** Verify from data: Σ_{h∈6..21 or 6..22} status[h] should equal `stock_hour6_22_cnt`. If the check is consistent, record it as data-derived fact A-017. If it contradicts expectations, STOP.
- **Needed by:** Phase 1 audit · **Status:** OPEN (verification pending)

### D-003: Fully observable day under overnight or closed-hour status
- **Issue:** If stock status is flagged during closed or overnight hours, the frozen 24-hour rule may leave very few observable days. That would weaken masking eligibility, forecast scoring and Regime A.
- **Plan:** Profile the observable-day share. The 24-hour rule is **not** relaxed without approval. If the share is too small, present options (for example, an operating-hours window) with their impact.
- **Needed by:** Phase 1 · **Status:** OPEN (profiling pending)

### D-004: Definitions of volume tier and stockout intensity
- **Issue:** The spec uses both for stratification and reporting but does not define them.
- **Recommendation:** Volume tier = terciles (Low/Medium/High) of mean daily observed sales over TRAIN days. Stockout intensity = terciles of the share of stockout hours over TRAIN days. Thresholds are computed on the eligible population in TRAIN only.
- **Needed by:** Phase 1 (cohort) · **Status:** OPEN

### D-005: Random seeds
- **Issue:** The spec fixes the seed *schedule* but not the values.
- **Recommendation:** Cohort seed = 20260926. Masking Seed_0 = 20260927, so r = 0…4 gives 20260927…20260931. Final test-masking seed = 20261031. Model-training seed = 20260926. All are fixed now, before any data is seen.
- **Needed by:** Phase 1 · **Status:** OPEN

### D-006: Criteria for choosing cohort size
- **Issue:** The spec requires predefined computational and statistical stability criteria but does not list them.
- **Recommendation:** For each candidate n ∈ {5k, 7k, 9k}, draw B = 5 stratified bootstrap cohorts. Criteria: (i) every stratum cell used for masking has at least 30 series, or the fallback applies; (ii) the between-draw coefficient of variation of key population statistics (mean volume, stockout share, observable-day share) is ≤ 2%; (iii) the estimated end-to-end remote runtime fits the compute budget. Choose the **smallest** n that meets all three. No model results are used.
- **Needed by:** Phase 1 · **Status:** OPEN

### D-007: Representativeness criteria
- **Recommendation:** Categorical dimensions (city, category, tiers): the absolute share difference per level is ≤ 1 percentage point, or a chi-square goodness-of-fit test is not rejected at α = 0.01. Continuous dimensions (volume, stockout share, completeness): the standardized mean difference is ≤ 0.1 and the KS statistic ≤ 0.05. Use proportional allocation, so no weights are needed.
- **Needed by:** Phase 1 · **Status:** OPEN

### D-008: Representation of masked sales in model input
- **Options:** (a) Zero, which mimics how natural stockouts appear (sales are often zero). (b) NaN / missing with an explicit mask channel.
- **Recommendation:** Zero sales plus stock status = 1. Masked hours then look exactly like natural stockout hours, which is the point of the spec ("as if a stockout occurred"). The truth is held in a separate evaluation-only column that is physically dropped before model input.
- **Needed by:** Phase 2 · **Status:** OPEN

### D-009: Fallback for masking stratification
- **Recommendation:** If a VolumeTier × City × Category cell has fewer than 30 library episodes, fall back to VolumeTier × Category, then VolumeTier, then global. Log every fallback.
- **Needed by:** Phase 2 · **Status:** OPEN

### D-010: Definition of the decoupling score ρ_DS
- **Resolved source (2026-09-26):** paper Eq. 6, ρ_DS = Σ w_i·Pearson(SR_i, d_i) with w_i = μ_i/Σμ, verified against the official code (frn-50k-baseline @ 8af694a). The earlier Spearman candidate is **SUPERSEDED**.
- **Evidence and specification:** `docs/metrics/decoupling_score.md`. Implementation: `src/ldr/evaluation/decoupling.py` (defaults = reference implementation).
- **Open sub-decisions:** flags F1–F6 (holiday grouping, stockout-day restriction, distinct-SR filter, NaN weighting, SR window, computation on natural stockouts vs masked days).
- **Needed by:** Phase 2 · **Status:** PROPOSED (formula verified; F1–F6 await approval)

### D-011: Conformal variant and ε
- **Recommendation:** Split-conformal on absolute residuals of daily recovered demand, calibrated on validation-masking replications. Use conformalized quantile regression (CQR) for the GBM if quantile heads are trained. ε = 1e-6 in normalized units, and the share of predictions hitting the ε floor is reported.
- **Needed by:** Phase 2 · **Status:** OPEN

### D-012: Availability of future discount and activity at forecast time
- **Issue:** It is unknown whether `discount` and `activity_flag` were pre-planned.
- **Options:** (a) Exclude future values; use lags only. This is conservative. (b) Treat them as known in advance.
- **Recommendation:** (a) for the primary analysis, with (b) as a labelled sensitivity.
- **Needed by:** Phase 3 · **Status:** OPEN

### D-013: Multi-horizon strategy and tuning protocol
- **Recommendation:** Direct strategy, with one model per horizon h = 1…7 per quantile, since the spec requires direct quantiles. A fixed small hyperparameter grid is tuned on validation for the raw pipeline, and the **same** selected hyperparameters are applied to the recovered pipeline. The alternative is tuning each on its own validation set under an identical procedure. The owner chooses.
- **Needed by:** Phase 3 · **Status:** OPEN

### D-014: Materiality threshold for forecast divergence
- **Recommendation:** A divergence is material if |Δ| / max(raw forecast, ε) ≥ 10% **and** the resulting order changes by at least 1 normalized unit-equivalent. The threshold is fixed from validation before test.
- **Needed by:** Phase 3 (before test) · **Status:** OPEN

### D-015: Tobit-style censored regression specification
- **Recommendation:** Hourly Tobit with right-censoring at observed sales for stockout hours (observed sales are a lower bound on demand), and uncensored otherwise. Features follow spec §9. Fit by maximum likelihood on TRAIN; select on VALIDATION.
- **Needed by:** Phase 2 · **Status:** OPEN

### D-016: Gradient-boosted recovery specification
- **Recommendation:** Train LightGBM on in-stock hours only, where the target is observed, so the model learns demand conditional on availability. Predict on stockout and masked hours. Predictions are floored at observed sales in censored hours. This is interpretable through feature importances and SHAP.
- **Needed by:** Phase 2 · **Status:** OPEN

### D-017: Order equation
- **Recommendation (L = 1):** At the end of day t, Q_t = max(0, q̂_CR(D_{t+1}) − usable on-hand at the start of t+1 after expiry removal). Use the T+1 quantile forecast. For L > 1, use the sum of horizon quantiles over the protection period, minus inventory position including outstanding orders, less units expiring before use.
- **Needed by:** Phase 4 · **Status:** OPEN

### D-018: Neutral initial inventory
- **Options:** (a) Zero on-hand. (b) On-hand equal to the median observed demand of the pre-burn-in week, identical for both pipelines.
- **Recommendation:** (a) zero. It is the most neutral option, and the 7-day burn-in absorbs the transient.
- **Needed by:** Phase 4 · **Status:** OPEN

### D-019: Normalization of (Cu, Co)
- **Issue:** Only the ratio is fixed. Absolute NTC depends on scaling, although ΔNTC % does not.
- **Recommendation:** Cu + Co = 1, so Cu = CR and Co = 1 − CR. This keeps NTC comparable across scenarios.
- **Needed by:** Phase 4 · **Status:** OPEN

### D-020: Definition of a "complete" store-SKU series for cohort eligibility
- **Recommendation:** A series is eligible if it has all 97 dates (90 train + 7 eval) with no duplicate or missing days, and all 24-element hourly arrays are present and valid. Store-SKUs failing this are logged in the exclusion log and never silently dropped.
- **Needed by:** Phase 1 · **Status:** OPEN
