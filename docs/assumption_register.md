# Assumption Register

Every non-observed assumption that can affect results is listed here.
**Class:** A = data-derived fact · B = literature/methodology-supported · C = explicit simulation assumption · D = unresolved, needs approval.
**Status:** `APPROVED (spec)` = fixed by the owner's frozen specification · `APPROVED (owner, date)` · `PROPOSED` · `PENDING-VERIFICATION` (class A awaiting data evidence) · `OPEN` (see `decision_log.md`).

No class-D or OPEN item may enter a final experiment.

| ID | Cat. | Description | Reason | Evidence | Exact value / rule | Sensitivity analysis | Status | Approval / reference | Affected components |
|---|---|---|---|---|---|---|---|---|---|
| A-001 | C | Replenishment lead time | The dataset has no order or delivery records | None in the data; this is a scenario | L = 1 day: order at end of day t, arrives at start of t+1 | Alternative lead times (values to fix in Phase 6, e.g. L ∈ {0, 2}) | APPROVED (spec) | Spec §20 | simulation, inventory, economics |
| A-002 | C | Shelf life | Not observed at SKU level | None; this is a scenario | Scenarios of {1, 3, 5, 7} days, applied uniformly, not as SKU facts | Full grid is reported | APPROVED (spec) | Spec §21 | simulation, economics |
| A-003 | C | Simulation burn-in | Removes initial-state bias | Standard simulation practice | 7 days fixed; not scored; not tuned on results | None (fixed by design) | APPROVED (spec) | Spec §19 | simulation |
| A-004 | B/C | Relative-cost framework | The dataset has no prices or costs | Newsvendor theory | Cu/Co ∈ {0.25, 0.5, 1, 2, 4} gives CR ∈ {0.20, 0.3333, 0.50, 0.6667, 0.80} | Full grid is reported (RQ5) | APPROVED (spec) | Spec §16 | inventory, economics |
| A-005 | B | Replenishment policy | Controlled, interpretable decision rule | Newsvendor literature | Order target = directly estimated LightGBM quantile at q = CR; no interpolation | Across the CR grid | APPROVED (spec) | Spec §15 | forecasting, inventory |
| A-006 | C | Issuing and perishability | Perishable retail practice | Operations literature | FEFO; batch-level tracking; daily ageing; expired units become spoilage | Across the shelf-life grid | APPROVED (spec) | Spec §22 | simulation |
| A-007 | B | Fully observable day | True demand is observable only when there is no stockout | Censoring logic | All 24 hours valid and no stockout hour | Observable share reported; see D-003 | APPROVED (spec) | Spec §4 | masking, forecast scoring, Regime A/B |
| A-008 | B | Economic objective | No defensible currency parameters | Relative-cost evaluation | NTC = (Cu·ΣLost + Co·ΣSpoil)/ΣD_eval; REV = −NTC; no currency claims | Across Cu/Co | APPROVED (spec) | Spec §24 | economics, app |
| A-009 | B | Recovery uncertainty | Calibrated, distribution-free intervals | Conformal prediction literature | 90% intervals calibrated on validation masking only; RU terciles give HIGH/MEDIUM/LOW; thresholds learned | Coverage and width by tier/intensity | APPROVED (spec); variant and ε OPEN (D-011) | Spec §12 | recovery confidence, app |
| A-010 | B | Masking replication | Captures sampling variability of synthetic episodes | Experimental design | 5 replications, Seed_r = Seed_0 + r | Spread across replications reported | APPROVED (spec); Seed_0 OPEN (D-005) | Spec §10 | masking, recovery |
| A-011 | B | Cohort scale | Balances compute load against statistical stability | Design choice | 5,000–9,000 series; size fixed by predefined sensitivity criteria | Candidates {5k, 7k, 9k} | APPROVED (spec); criteria OPEN (D-006) | Spec §7 | cohort, all downstream |
| A-012 | B | Forecast task | Matches the daily replenishment cadence | Design choice | 7 daily horizons T+1…T+7; one LightGBM model per demand signal | By horizon | APPROVED (spec) | Spec §13 | forecasting |
| A-013 | A + rule | No future weather in forecasting | The dataset holds realized weather, not forecasts | Dataset card: `precpt`, `avg_temperature`, etc. are daily realized values | Weather for target days after origin T is excluded from forecast features. Historical (≤ T) weather is allowed. | None | PROPOSED (direct consequence of spec §6) | Spec §6 | forecasting, leakage tests |
| A-014 | A/B | Units | Sales are globally normalized by an undisclosed coefficient | Dataset card | All quantities stay in normalized units. NTC and ΔNTC % are ratios, so they are unit-free. | None | PROPOSED | Dataset card | simulation, economics, app |
| A-015 | B | Regime B evaluation demand | True demand is unobservable during natural stockouts | Censoring logic | D_eval = observed if fully observable, else frozen out-of-sample recovered demand; never called ground truth | Regime A as the controlled reference | APPROVED (spec) | Spec §18 | simulation, economics |
| A-016 | A | Hour indexing | Needed for the stockout-hour and stock_hour6_22_cnt consistency check | To be verified in the Phase 1 audit | Array index h ∈ 0…23 corresponds to clock hour h:00–h:59 | None | PENDING-VERIFICATION | Phase 1 audit | data quality, masking |
| A-017 | A | Stock-status encoding | The dataset card says only "hourly out-of-stock status" | To be verified against `stock_hour6_22_cnt` | Expected: 1 = out of stock, 0 = in stock | None | PENDING-VERIFICATION (see D-002) | Phase 1 audit | everything downstream |
| A-019 | A | Physical type of `hours_stock_status` | The dataset card and the Parquet file disagree | `scripts/verify_dataset.py` 2026-09-26: Arrow type `list<int64>` in train and eval; card says `Sequence(int32)` | The expected schema uses `list<int64>`. This is only the storage width, with no methodological effect. The value domain is checked in the Phase 1 audit. | None | APPROVED (data-derived; documented discrepancy) | `artifacts/manifests/dataset_manifest.json` | data loading |
| A-020 | A | Split coverage | Needed for D-001 | Manifest: train is 2024-03-28 to 2024-06-25 (90 dates); eval is 2024-06-26 to 2024-07-02 (7 dates); 50,000 series in each; 0 duplicate keys | 97 contiguous calendar dates in total, with eval immediately after train | None | APPROVED (data-derived) | Manifest | temporal split (D-001) |
| A-018 | — | Remote compute environment | Protects the laptop and keeps runs reproducible | Owner choice | Heavy jobs run in Claude Code cloud sessions, which clone the repo and download the pinned revision | None | APPROVED (owner, 2026-09-26) | Session 1 | computation policy |

## Change log

| Date | Change |
|---|---|
| 2026-09-26 | Register created (Phase 0). |
