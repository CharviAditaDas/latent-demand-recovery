# DemandLens — Research Log

Chronological, concise. Newest entries at the bottom.

## 2026-09-26: Session 1
- Inspected the environment. gh is authenticated as CharviAditaDas with `repo` scope. No existing project repo.
- Created the private repo `CharviAditaDas/latent-demand-recovery` and cloned it next to the DATASET folder (owner choice).
- Remote compute: Claude Code cloud sessions (owner choice, A-018).
- HF metadata at the pinned revision: train.parquet 106,436,287 B; eval.parquet 8,440,124 B; LFS SHA-256 values recorded in `docs/reproducibility.md`.
- **Phase 0 finding:** per the dataset card, eval covers 7 days per series. Using it as the only test set conflicts with the 7-day horizon plus 7-day burn-in. Logged as D-001 (critical).
- **Phase 0 finding:** `stock_hour6_22_cnt` covers only 06:00–22:00. The consistency check must use that window (D-002).
- Wrote the frozen methodology, the assumption register (A-001…A-018) and the decision log (D-001…D-020).
- Downloaded the pinned revision to the local DATASET folder (plain HTTPS stream, no HF cache). SHA-256 matches the HF LFS pointers for both files.
- `scripts/verify_dataset.py`: **VERIFIED** (EXP-1-20260926T171909-20abdea5). train has 4,500,000 rows, 50,000 series and 90 dates (2024-03-28 to 2024-06-25). eval has 350,000 rows, 50,000 series and 7 dates (2024-06-26 to 2024-07-02). No duplicate store-SKU-date keys. Peak RSS < 1 GB.
- Schema discrepancy with the card: `hours_stock_status` is `list<int64>`, not int32. Recorded as A-019 (storage width only).
- D-001 is confirmed by data (A-020): eval is exactly 7 days, immediately after train.
- **Next:** Phase 1 profiling and data-quality audit (remote), after the owner rules on the decisions needed for Phase 1.

## 2026-10-01: Session 2 (build)
- Phase 0: repository integrity fixed (`src/ldr/data/` tracked; strict provenance check), dependencies pinned, CI added, methodology v2 recorded.
- Phase 1–3: dataset re-verified (clean provenance); population profiled (24 s); cohort COH-5000-7f0b57bf selected automatically (all sizes pass; smallest = 5,000).
- Phase 4, run 1 (commit 08910da, EXP-4 record in the registry) is **SUPERSEDED**. It had a Tobit likelihood bug: stockout hours with zero sales were treated as right-censored at 0, i.e. informative. They carry no information and are now excluded. The GBM and seasonal methods are unchanged.
- Diagnostic (validation data only): GBM recovery is unbiased on out-of-time in-stock hours (WPE +0.2%) but over-predicts on masked hours. The model learns the natural MNAR coupling "fewer in-stock hours ⇒ higher demand", which controlled masking (demand-independent) does not reproduce. This is a substantive finding, and no post-hoc feature change was made.
- Phase 5: forecasting (EXP-5, clean). External holdout bias −9.7% → +0.8%; WAPE 33.1% → 33.2%.
- Phases 6–8: simulation (EXP-7, clean). Regime B REV > 0 with CI > 0 in every cell (caveat: the evaluation demand shares the recovery signal). Regime A (known demand) REV +12% at Cu/Co = 1, about 0 at Cu/Co = 4, growing with artificial censoring.
- Phase 10: Neon project created on the free plan (owner-authorized, org "Bharat"). Ingested, validated 18/18, live tests 13/13.
- Remaining owner action: Streamlit Community Cloud sign-in, app creation and secret entry (docs/deployment.md §2).

## 2026-11-14: final phase
- Audit first: the repository already held a decision layer (sim-1.0). The final-phase directive differs from it in four ways: exact critical-ratio quantiles for all seven horizons, the demand-normalized NTC, order divergence and daily ordering artifacts, and the explicit calibration check of the decision quantiles.
- Reproduced forecast-1.0 and sim-1.0 bit for bit before changing anything, so every later difference is attributable to the new specification.
- The decision quantiles of the two pipelines differ in centring, not in sharpness. Against recorded sales on stockout-free days the raw quantiles are calibrated and the recovered ones sit 7–10 pp high; against the simulation's evaluation demand the raw quantiles sit 14 pp low and the recovered ones 4–5 pp low. Neither target is neutral, and both are reported.
- Regime B: lower NTC with recovered demand in every cell, growing with the cost ratio. Regime A reference: the gain shrinks as the cost ratio rises and is not established at Cu/Co = 4 or at a 1-day shelf life. The two regimes bound the answer from above and below; no cell shows a significantly higher cost.
- Open items for the owner: D-035 (two spoilage-rate denominators reported), D-036 (the L = 2 sensitivity is kept outside the primary grid), the Neon update, and the pre-final-phase documents that still quote sim-1.0 values (`docs/results.md` RQ4–RQ5, `docs/resume_evidence_pack.md`, `docs/professor_results_summary.md`).
