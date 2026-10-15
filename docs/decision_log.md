# DemandLens — Decision Log

**Status legend:**
- `APPROVED (owner, date)`: decided by the project owner.
- `IMPL (flagged)`: an implementation-level choice made by the engineering agent because the owner
  directive left it open. It is the smallest defensible choice, documented, and open to owner review.
- `SUPERSEDED`: replaced by a later entry.

History: v1 (2026-09-26) listed D-001 to D-020 as OPEN with engineering recommendations. The owner
explicitly did **not** auto-approve those recommendations (2026-09-26). The owner's master
execution directive (2026-10-01) then resolved most of them, as recorded below.

| ID | Topic | Decision | Status |
|---|---|---|---|
| D-001 | Temporal split | train.parquet: first 56 days TRAIN, next 14 VALIDATION, final 20 INTERNAL TEST. eval.parquet (7 days) is the EXTERNAL HOLDOUT. Boundaries are derived from the data. | APPROVED (owner, 2026-10-01) |
| D-002 | Stock-status encoding | Verified from data. See `decision_evidence/D-002_stock_status.md`. | VERIFIED (data-derived) after profiling |
| D-003 | Observable day | Source-defined: valid 24-hour arrays and no stockout hour in 06:00–21:59. The 24-hour variant is a diagnostic. This supersedes the v1 24-hour rule. | APPROVED (owner, 2026-10-01; "use the source-defined 06:00–21:59 observability definition") |
| D-004 | Tiers | Volume: ABC by cumulative TRAIN volume share (80/15/5). Stockout intensity: k = 3 natural breaks (1-D k-means) on TRAIN window stockout-hour share. Equal thirds are not used. | IMPL (flagged). The owner required population-aware tiers but did not name a method. |
| D-005 | Seeds | Cohort 1000; masking 2000–2004; final test masking 3000; training 4000+; Regime A censoring 3100+; cohort-size diagnostic draws 8000+; bootstrap 7000. The v1 date-based values are SUPERSEDED. | APPROVED (owner, 2026-10-01) for 1000/2000–2004/3000/4000+; IMPL (flagged) for 3100+/7000/8000+ |
| D-006 | Cohort size and sampling | Candidates 5k/7k/9k; choose the smallest that meets the predefined criteria (methodology §6.5); implicit stratification plus systematic sampling. | APPROVED (owner) for the principle; IMPL (flagged) for the thresholds and algorithm |
| D-007 | Representativeness criteria | SMD ≤ 0.10 for continuous variables; TVD ≤ 0.05 for categorical ones. | IMPL (flagged) |
| D-008 | Masked input representation | Sales 0 and status 1, as for a natural stockout. Truth is held in a separate array. | IMPL (flagged). Consistent with the owner methodology summary. |
| D-009 | Masking stratum fallback | VolumeTier×City×Category, then VolumeTier×Category, then VolumeTier, then global; each level needs ≥ 30 library episodes. | IMPL (flagged) |
| D-010 | ρ_DS | Source-faithful, on natural stockout days, per the owner's F1–F6 answers: holiday grouping, stockout days only, > 3 distinct SR, μ on days with no stockout in the window, undefined correlation = 0 with weight kept. It is separate from masking metrics. | APPROVED (owner, 2026-10-01) |
| D-011 | Conformal method | Normalized split conformal on daily recovered demand, scale = recovered portion + δ; ε = 1e-6. | IMPL (flagged). The owner required 90% conformal intervals on validation only. |
| D-012 | Future discount/activity | Excluded from forecasting features, since they are not known to be pre-planned. History ≤ T is used. | APPROVED (owner, 2026-10-01) |
| D-013 | Multi-horizon | 7 direct horizon-specific models; fixed hyperparameters with no tuning; identical for both pipelines. | APPROVED (owner) for the direct approach; IMPL (flagged) for the fixed hyperparameters |
| D-014 | Divergence materiality | Relative ≥ 10% OR absolute ≥ 1 normalized unit | APPROVED (owner, 2026-10-01) |
| D-015 | Tobit specification | log1p latent normal; left-censored at 0; right-censored at observed sales on stockout hours; MLE on a seeded TRAIN subsample; truncated-lognormal prediction | IMPL (flagged) |
| D-016 | GBM recovery | LightGBM trained only on in-stock TRAIN hours | APPROVED (owner) for training on in-stock hours only; IMPL (flagged) for the features |
| D-017 | Order equation | L = 1: Q = max(0, q̂_CR(D_{t+1}) − usable on-hand). L = 2: projected-inventory version (methodology §12). | IMPL (flagged) |
| D-018 | Initial inventory | Zero on-hand, zero outstanding; 7-day burn-in | APPROVED (owner, 2026-10-01) |
| D-019 | Cost normalization | Co = 1, Cu = ratio; NTC = Cu·Lost + Co·Spoil; REV relative to NTC_raw | APPROVED (owner, 2026-10-01). This supersedes the v1 demand-normalized NTC. |
| D-019b | Aggregation | Portfolio NTC pools over series; series-level paired bootstrap CI | IMPL (flagged) |
| D-020 | Complete series | All 97 dates, no duplicates, valid 24-element arrays | IMPL (flagged). The owner required "complete"; the definition is verified in profiling. |
| D-021 | CR-level quantiles | The owner quantile grid (0.10–0.90) does not contain the CR levels, and interpolation is prohibited. Extra direct quantile models at 0.20/0.3333/0.6667/0.80 are trained for h = 1, 2. | IMPL (flagged). **Owner review requested.** |
| D-022 | Lead time 0 | Identical to L = 1 under end-of-day ordering with next-morning arrival. Reported as equivalent, not simulated separately. | IMPL (flagged). **Owner review requested.** |
| D-023 | Overnight hours | Not recovered; observed overnight sales kept (source convention) | IMPL (flagged) |
| D-024 | Category field | `first_category_id`, the first product-category level below the management group | IMPL (flagged). Data-derived evidence is in the profiling report. |
| D-025 | Recovery method selection | Lowest validation daily WAPE on masked days; tie-break |WPE|; frozen before test | IMPL (flagged) |
| D-026 | Regime A design | Series with all 20 internal-test days observable; artificial censoring of their forecast history using the empirical episode generator; intensities NONE/LOW/MEDIUM/HIGH at p25/p50/p75 incidence | APPROVED (owner) for the principle; IMPL (flagged) for the details |
| D-027 | DRI/SOM thresholds | Rules in methodology §15 | APPROVED (owner) for the rule structure; IMPL (flagged) for the thresholds |
| D-028 | Perfect-information benchmark | None is implemented | APPROVED (owner, 2026-10-01) |
| D-029 | Lead-time sensitivity | L ∈ {0, 2} alongside the primary L = 1 | APPROVED (owner, 2026-10-01) |
| D-030 | Database security | Two roles: the owner for migrations/ingestion; `ldr_app` created by SQL (not neon_superuser) with read-only serving access plus HITL writes. Its password is generated locally and never committed. | IMPL (flagged); owner authorized the Neon setup 2026-10-01 |
| D-031 | Registry supersession | The append-only registry is never edited. Superseded runs are listed in `artifacts/registry/supersessions.json` and applied at packaging. Legacy v1 records are reported `clean = false`. | IMPL (flagged) |
