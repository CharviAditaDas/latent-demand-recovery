# Research Log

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
