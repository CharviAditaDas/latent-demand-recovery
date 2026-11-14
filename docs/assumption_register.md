# DemandLens — Assumption Register (v2, 2026-10-01)

**Class:** A = data-derived fact · B = literature/methodology-supported · C = explicit simulation assumption · D = unresolved.
**Status:**
- `APPROVED (owner)`: set by the owner.
- `VERIFIED`: a class-A fact established from data, with evidence.
- `IMPL (flagged)`: an engineering choice, documented and open to review. See the decision log.

Every experiment record carries `assumptions_version`, a content hash of this file and the decision log.

| ID | Class | Scope | Assumption | Reason | Evidence | Value / rule | Sensitivity test | Status | Ver. |
|---|---|---|---|---|---|---|---|---|---|
| A-001 | C | simulation | Replenishment lead time | No order data exists | none (scenario) | L = 1: order at end of t, arrives start of t+1 | L = 2; L = 0 is equivalent to L = 1 (D-022) | APPROVED (owner) | 2 |
| A-002 | C | simulation | Shelf life | Not observed | none (scenario) | S ∈ {1, 3, 5, 7}; a batch received on t is sellable on t…t+S−1 | full grid | APPROVED (owner) | 2 |
| A-003 | C | simulation | Burn-in | Removes initial-state bias | standard practice | 7 days; unscored | none | APPROVED (owner) | 1 |
| A-004 | B/C | economics | Relative costs | No prices or costs | Newsvendor theory | Co = 1, Cu ∈ {0.25, 0.5, 1, 2, 4} | full grid | APPROVED (owner) | 2 |
| A-005 | B | decision | Policy | Interpretable control | Newsvendor | rolling daily order-up-to at the direct quantile of the exact critical ratio: Q20, Q33.3, Q50, Q66.7, Q80 (D-017, D-032) | CR grid | APPROVED (owner) / IMPL | 3 |
| A-006 | C | simulation | Issuing | Perishables | operations practice | FEFO with batch ledger | shelf-life grid | APPROVED (owner) | 1 |
| A-007 | B | all | Observable day | True demand is observed only without stockout | source definition | no stockout in 06:00–21:59, valid arrays | 24-hour variant reported | APPROVED (owner) | 2 |
| A-008 | B | economics | Objective | Normalized data | relative-cost evaluation | NTC = (Cu·ΣLost + Co·ΣSpoil)/ΣDemand; ΔNTC% = (NTC_raw − NTC_rec)/NTC_raw × 100 (= 100 × REV); paired series bootstrap 95% CI (D-034, D-037) | Cu/Co × shelf-life grid | APPROVED (owner) | 3 |
| A-009 | B | recovery | Uncertainty | Calibrated intervals | conformal prediction | 90% normalized split conformal on validation masking; RU terciles | coverage on the test masking | APPROVED (owner) / IMPL D-011 | 2 |
| A-010 | B | masking | Replication | Sampling variability | design | 5 replications, seeds 2000–2004; test 3000 | spread across replications | APPROVED (owner) | 2 |
| A-011 | B | cohort | Scale | Compute vs stability | design | 5k/7k/9k; smallest meeting criteria | all three evaluated | APPROVED (owner) | 2 |
| A-012 | B | forecast | Task | Daily replenishment | design | 7 direct horizons; LightGBM quantiles | by horizon | APPROVED (owner) | 2 |
| A-013 | A+rule | forecast | No weather in forecasting | Realized weather only; no forecasts exist | dataset card | weather excluded from forecast features | none | APPROVED (owner) | 2 |
| A-014 | A/B | all | Units | Globally normalized sales | dataset card | normalized units throughout; no currency | none | APPROVED (owner) | 1 |
| A-015 | B | simulation | Regime B demand | Natural-stockout demand is unobservable | censoring logic | observed if observable, else frozen recovered; not ground truth | Regime A | APPROVED (owner) | 1 |
| A-016 | A | data | Hour index | Needed for window logic | profiling | index h ↔ clock hour h:00–h:59 | none | VERIFIED; see D-002 evidence | 2 |
| A-017 | A | data | Stock-status encoding | The card is silent | profiling | see `decision_evidence/D-002_stock_status.md` | none | VERIFIED | 2 |
| A-018 | — | compute | Execution location | No authorized remote environment | owner directive | local, guarded (≤ 3 threads, chunked, RAM-capped); remote preferred when available | none | APPROVED (owner) | 2 |
| A-019 | A | data | `hours_stock_status` storage type | The card (int32) disagrees with the file (int64) | manifest | list<int64>; storage width only | none | VERIFIED | 1 |
| A-020 | A | data | Split coverage | Split derivation | manifest | train 2024-03-28 to 2024-06-25 (90 days); eval 2024-06-26 to 2024-07-02 (7 days); contiguous | none | VERIFIED | 1 |
| A-021 | C | recovery | Recovery information set | Recovery is retrospective | design | day t may use same-day in-stock hours and realized weather; parameters come from TRAIN only | none | IMPL (flagged) | 1 |
| A-022 | C | recovery | Overnight hours | Source recovers 06:00–21:59 only | source code | overnight sales are not recovered | none | IMPL (flagged) D-023 | 1 |
| A-023 | C | simulation | Open-loop evaluation | A closed loop would need hourly re-simulation | design | forecasts use dataset history, not simulated sales | limitation L-3 | IMPL (flagged) | 1 |
| A-024 | C | Regime A | Artificial constraint | The owner requires calibrated censoring scenarios | episode library | stockout-day incidence at p25/p50/p75; empirical durations and timing | NONE/LOW/MEDIUM/HIGH | APPROVED (owner) / IMPL D-026 | 1 |
| A-025 | B | recovery | Recovery in-sample on TRAIN days | Pipeline B needs a recovered history for training | design | recovery parameters use TRAIN; applied to all days; no validation/test information enters them | none | IMPL (flagged) | 1 |
