# D-001: Temporal split (owner-approved 2026-10-01): structural feasibility

Generated 2026-09-30 from `artifacts/reports/profiling/` (profiling commit `eaa812c`).

| Segment | Dates | Days | Complete 7-day origins | Observable target-day share | Use |
|---|---|---|---|---|---|
| TRAIN | 2024-03-28 → 2024-05-22 | 56 | training origins 27–48 (dev) | 53.7% | fitting |
| VALIDATION | 2024-05-23 → 2024-06-05 | 14 | 8 (T = 55–62) | 60.9% | selection, calibration |
| INTERNAL TEST | 2024-06-06 → 2024-06-25 | 20 | 14 (T = 69–82) | 57.8% | test |
| EXTERNAL | 2024-06-26 → 2024-07-02 | 7 | 1 (T = 89) | 59.0% | final holdout |

**Simulation feasibility (7-day burn-in, unscored):**
- Regime B internal: days 70–89, with burn-in 70–76 and **13 scored days** (77–89).
- Regime B external: days 83–96, with burn-in 83–89 (internal-test days, not scored) and **7 scored days** (90–96).
- Regime A: series with all 20 internal-test days observable. That is 120 cohort series (1,237 in the population). Regime A is viable but small, and biased toward low stockout.

**Leakage:** tiers and cohort use TRAIN days only. Validation drives selection and calibration.
Internal test and external are used for final evaluation only. The observability counts above are
structural (stock flags) and did not select the split; the owner fixed it in advance.
