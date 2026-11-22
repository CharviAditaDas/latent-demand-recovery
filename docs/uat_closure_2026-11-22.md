# DemandLens — UAT closure record (2026-11-22)

This is the **authoritative closure record** of the final UAT and deployment verification. It adds to the approved UAT report and does
not change it. **No research methodology, model output, simulation result, cohort, artifact or database research table was changed.**

**Status: CLOSED — final UAT complete, live deployment verified, production database clean. No blocking defect remains.**

Status legend: **PASS** (tested and passed) · **FAIL** · **BLOCKED** (could not be run; reason given) · **PENDING** (scheduled after
deployment) · **N/A**. No item in this record is FAIL, BLOCKED or PENDING.

## 0. Identification and final status

| Item | Value |
|---|---|
| Project | DemandLens — Demand Recovery & Inventory Decision Intelligence |
| Repository / branch | `CharviAditaDas/latent-demand-recovery` / `main` |
| Version | 0.2.0 (`pyproject.toml`) |
| Application / UAT-tested build | `7781d97046201ae52394800ec236852ef8f6b1ba` (`7781d97`): the code that passed the live UAT on Streamlit Community Cloud |
| Final repository commit | The documentation-only closure commit *docs: finalize DemandLens UAT and deployment closure*, the direct child of `7781d97` on `main`. It changes Markdown documentation only, so the application code it serves is the tested build. A commit cannot contain its own SHA; it is recorded in the Git history and the closure hand-off. |
| Production database | Neon project `falling-sunset-49640331`, branch `main`, database `ldr` (AWS `us-east-2`) |
| Final UAT | 317/317 approved cases PASS · 40/40 scenario cells PASS · 11/11 live Streamlit sections PASS |
| Production state at closure | Serving data loaded and verified; app connected to Neon; `manager_decisions` = 0 rows, `decision_history` = 0 rows; no UAT record remains; research outputs unchanged |

How this record is organised:

| Layer | Where |
|---|---|
| Frozen research methodology and Phase 1–3 / forecast-1.0 results | Unchanged; `docs/methodology.md`, `docs/results.md` (RQ1–RQ3 sections) |
| Final Phase 4–5 analysis (forecast-1.1, sim-1.1, business value) | Unchanged; `docs/results_final_phase.md`. Anchors re-read from production in §13 |
| Neon production serving state | §4, §12 |
| Completed UAT (pre-deployment defect closure and replica tests) | §1–§8 |
| Live Streamlit verification | §9, §10 |
| Controlled UAT cleanup | §11 |
| Final deployment and closure status | §15 |

## 1. Baseline (approved UAT, before this work)

317/317 approved cases PASS · 40/40 scenario cells PASS · 15/15 reference anchors matched · 0 Critical · 0 Major · 5 Minor (DL-01 to
DL-05). That UAT was read-only: it did not click *Save manager decision* or any CSV download, and it could not tell which commit the
deployed app ran.

## 2. Test environment (pre-deployment; live environment in §9)

| Item | Value |
|---|---|
| Code | `main` at `f102676` plus the uncommitted changes in the pre-commit report |
| Local app | Streamlit 1.50.0, Python 3.11, Chromium (Playwright), widths 390 / 768 / 1024 / 1440 px |
| Replica database | Local PostgreSQL 16 loaded with the repository's `ingest_neon.py` and migrations 001–003, used through role `ldr_app` with the production grants. **28/28 table fingerprints (row counts, float8 column sums, ID-set MD5s) equal production**, and the HITL table schema is byte-identical to production. |
| Production | Neon project `falling-sunset-49640331`, branch `main`, database `ldr`, AWS `us-east-2`, PostgreSQL 18.7, through the Neon integration (as `ldr_owner` for read-only checks, as `ldr_app` for one write) |
| Not available here | A PostgreSQL connection from this environment to Neon (port 5432 refused). The deployed Streamlit URL. The two Neon URLs in this environment point to an unrelated eu-central-1 database and were not used. |

## 3. Defect closure

| Defect | Original issue | Fix | Retest (replica) | Result |
|---|---|---|---|---|
| DL-01 | Decision Room "1 day · 1 days" at shelf life 1 | `ui.days(n)`; the same bug in the Scenario Lab caption fixed too | Shelf 1 → "1 day · 1 day", shelf 5 → "1 day · 5 days"; headless test at 1 and 7 | **PASS** |
| DL-02 | Sidebar toggle over scrolled content at ≤ 768 px | CSS: when the sidebar is collapsed the header is opaque and the page starts below it | 11 pages × 4 widths (44/44): no horizontal overflow, nothing wider than the content column, first content below the header; desktop with sidebar collapsed by hand; navigation through the toggle at 390 and 768 px | **PASS** |
| DL-03 | Page 07 raw codes (`NOT_NEEDED`) in alphabetical order | Display labels only, in business order; stored values still drive the filter | Options in business order; "Not needed" filter gives 120 rows (DB: 120) | **PASS** |
| DL-04 | 21 REV = 0 store-SKUs not selectable; 4,519 + 460 ≠ 5,000; label truncated | "Equal cost (REV = 0)" option, reconciliation line, wider slot, drill-down wording for REV = 0 | 4,519 · 460 · 21 · 5,000 at 4 widths; no truncation; export of "Equal cost" = 21 rows, all REV = 0 | **PASS** |
| DL-05 | Page 11 says forecast-1.1, page 10 only forecast-1.0 | Page 10 shows active forecast-1.1 / sim-1.1 from `app_metadata`, the frozen forecast-1.0 base and the superseded runs; version column | Pages 10 and 11 consistent; history still visible | **PASS** |
| DL-06 (new) | Primary-button text slate on teal, 2.0:1 contrast | Label colour white (5.3:1) | Measured `rgb(255,255,255)` | **PASS** |

forecast-1.0 is labelled *frozen*, not *superseded*: forecast-1.1 extends it and still serves its Q50, and pages 03/04 show its
forecasts. Only sim-1.0 and one early recovery run are superseded in the registry.

## 4. Production schema check (before live testing)

| Check | Result |
|---|---|
| `manager_decisions` (18 columns) and `decision_history` (7 columns) | Identical to migration 001 and to the replica (MD5 of name/type/nullability list equal). Every field the code writes exists; every NOT NULL column without a default is sent. |
| Constraints | `override_order >= 0`, `pipeline IN (raw, recovered)`, `action IN (created, updated, withdrawn)`, both primary keys, FK `decision_history → manager_decisions`, FK `user_id → users`; index `ix_manager_decisions_series` |
| `ldr_app` | SELECT on all serving tables; SELECT/INSERT/UPDATE only on `users`, `manager_decisions`, `decision_history`; sequence USAGE; no DELETE, TRUNCATE or CREATE; not superuser or `neon_superuser` |
| Migration needed | **No.** Migrations 001–003 present; the change uses the existing schema only. No research table is read for writing or written. |

## 5. CSV exports — complete inventory (pre-deployment, replica)

Every download control in the app was triggered in the browser, the file saved and parsed. Explicit buttons were checked against the
database and the simulation engine. Table toolbar CSVs (Streamlit's built-in *Download as CSV*) were compared cell by cell with the
exact DataFrame the page displayed in the same state, captured with Streamlit's AppTest on the same replica. A negative control (one
altered value, one truncated file) failed as expected. Every file: valid CSV, one header row, uniform column count, no credential,
host, role or connection pattern.

**Explicit download buttons (3)**

| Page | Export | Tested | Result | Rows | Validation |
|---|---|---|---|---|---|
| 07 | *Download filtered portfolio* — no filter | Yes | PASS | 5,000 | 33 cols; values diff 0 vs DB; REV 4,519/460/21; `;` in `dri_drivers` parsed |
| 07 | same — "Equal cost" filter | Yes | PASS | 21 | = KPI; all REV = 0 |
| 07 | same — confidence "Not needed" | Yes | PASS | 120 | = KPI; stored code kept in file |
| 07 | same — empty result (Equal cost + 5 flags) | Yes | PASS | — | empty state; no download offered |
| 11 | *Download this ordering ledger* — external, store 6 · SKU 834, Cu/Co 2, shelf 1 | Yes | PASS | 26 | 19 cols; diff 0 vs engine; mean order 1.975 → 2.097 and 5 of 13 material = UI |
| 11 | same — internal window | Yes | PASS | 38 | diff 0 vs engine |
| 11 | *Download the result matrix* | Yes | PASS | 120 | 28 cols; ΔNTC% and verdicts = DB; reference +25.9% [24.6, 27.1] |

**Table toolbar CSVs (28 tables rendered on the Neon backend; 35 downloads including filtered states)**

| Page | Export (table) | Tested | Result | Rows | Validation (cells compared with the displayed table) |
|---|---|---|---|---|---|
| 02 | Cohort size selection | Yes | PASS | 3 | 15/15 |
| 03 | Recovery methods: validation vs test | Yes | PASS | 3 | 24/24 |
| 04 | Largest material divergences | Yes | PASS | 100 | 700/700 |
| 04 | Accuracy by volume tier and stockout intensity | Yes | PASS | 6 | 36/36 |
| 05 | Exact daily values (day-by-day) | Yes | PASS | 28 | 336/336 |
| 06 | Exact values for every condition — Regime B | Yes | PASS | 20 | 200/200 |
| 06 | same — Regime A selected | Yes | PASS | 20 | 200/200; differs from Regime B as expected |
| 07 | Prioritised store-SKUs | Yes | PASS | 5,000 | 80,000/80,000; display labels (e.g. "Not needed (fully observed)") |
| 07 | same — "Equal cost" filter | Yes | PASS | 21 | 336/336 |
| 08 | Saved decisions for the store-SKU | Yes | PASS | 2 | 20/20; equal to `manager_decisions` |
| 09 | Data segments | Yes | PASS | 4 | 20/20 |
| 09 | Cohort representativeness checks | Yes | PASS | 7 | 21/21 |
| 09 | Recovery methods | Yes | PASS | 3 | 18/18 |
| 09 | Forecast accuracy by segment | Yes | PASS | 3 | 18/18 |
| 09 | Economic evaluation summary | Yes | PASS | 12 | 96/96 |
| 09 | Experiment registry | Yes | PASS | 10 | 100/100; 9 quoted fields with commas parsed |
| 09 | All scenario results | Yes | PASS | 240 | 6,240/6,240 |
| 09 | Segment results | Yes | PASS | 3,320 | 36,520/36,520 |
| 09 | Recovery runs | Yes | PASS | 12 | 168/168 |
| 09 | Forecast runs | Yes | PASS | 84 | 1,008/1,008 |
| 09 | Model versions | Yes | PASS | 145 | 1,160/1,160 |
| 10 | Experiment runs (with version column) | Yes | PASS | 10 | 80/80 |
| 10 | Model versions | Yes | PASS | 145 | 1,160/1,160 |
| 10 | Manager decisions | Yes | PASS | 2 | 24/24 |
| 10 | Decision history events | Yes | PASS | 2 | 18/18 |
| 10 | Session-only decisions (offline backend only) | — | N/A | — | not rendered when connected to Neon |
| 11 | Newsvendor rule (Cu/Co → quantile) | Yes | PASS | 5 | 15/15 (both states) |
| 11 | Ordering ledger table — default and store 6 · SKU 834 | Yes | PASS | 26 / 26 | 338/338 each; state reflected (store, Cu/Co, shelf) |
| 11 | Complete result matrix table | Yes | PASS | 120 | 3,360/3,360 (both states) |
| 11 | Decision-quantile check | Yes | PASS | 5 | 25/25 (both states) |
| 11 | Pinball loss and coverage by horizon | Yes | PASS | 70 | 560/560 (both states) |

Page 01 has no table or download. Tables that are not shown when a selection is empty (page 07 table, page 08 saved list when none
exist) are replaced by an empty-state message, so there is nothing to export.

## 6. Manager decision (pre-deployment)

| Test | Evidence | Result |
|---|---|---|
| A. Save (replica, browser) | Store 6 · SKU 834, Cu/Co 2, shelf 1, recovered, +10% → "Saved decision #1 …"; row and `created` history row match the UI exactly | **PASS** |
| A. Save on production Neon (app role) | Same payload written as `ldr_app` with the app's insert + history transaction → decision 22 / history 22; read back from a new session, every field identical | **PASS** (not through the deployed UI) |
| B. Refresh persistence (replica) | After a full reload, the decision is listed under "Saved decisions for store 6 · SKU 834" | **PASS** |
| C. Audit (replica) | Page 10 lists decision #1 | **PASS** |
| D. History | Page 10 history shows *Created* for #1 (replica); production history query returns event 22 | **PASS** |
| E. Repeat / update | No update action exists. A repeat save created #2 with its own event; #1 unchanged | **N/A** (update) / **PASS** (repeat) |
| F. Invalid input | Browser refuses −5 and caps the reason at 500; the validator refuses 7 malformed payloads; DB CHECK/NOT NULL and missing DELETE privilege; counts unchanged | **PASS** |
| Save through the deployed app, refresh, Audit, history | Completed in the live UAT with decision #23 (§10) | **PASS** |

**Production probe record (historical).** `manager_decisions.decision_id = 22`, `decision_history.history_id = 22` (store 6, SKU 834,
reason `[UAT-TEST 2026-11-22] production persistence probe (safe to delete)`) was written as `ldr_app` to prove production persistence
before the live test. It was a deliberately temporary UAT record and was **removed** in the controlled cleanup (§11). It no longer exists.

## 7. Automated tests (pre-deployment)

ruff: clean. Full suite (offline backend): 183 passed, 19 skipped (the opt-in database tests), 0 failed. Product and page tests: 35
passed. Opt-in database tests against the replica (`ldr_app` + owner + scratch database): 19/19 passed, including `validate()` 18/18,
all 11 pages rendering through `ldr_app`, and HITL persistence with history. No existing test was modified, skipped or removed; 23
tests were added.

## 8. Research protection

Production fingerprints before and after the pre-deployment work (probe #22 present): 26/28 tables identical (all 24 serving tables, `schema_migrations`, `users`); the
only difference is the probe row in the two HITL tables. Headline values checked unchanged in the rendered pages: 44.2% · 74.8% → 81.4%
· 47.7% · +25.9% · CI [24.6%, 27.1%] · WAPE 33.1% → 33.2% · bias −9.7% → +0.8% · Regime B 20/20 · Regime A 12/20, 8 contain zero, 0 below ·
2,689 high-risk · 4,944 flagged · 90.4% · 95.1%. The UAT workbook's own list of 15 anchors is not in the repository; these values were
checked instead.

After the controlled cleanup the two HITL tables returned to their pre-UAT empty state, and all 28 tables match the pre-UAT baseline
again (§11, §12).

Documentation correction: `docs/resume_evidence_pack.md` showed the sim-1.0 decision-risk counts (HIGH 2,688 · MEDIUM 873); corrected to
the final values (HIGH 2,689 · MEDIUM 872), with a note keeping the sim-1.0 figures. `docs/results.md` and
`docs/project_completion_audit.md` are historical records and keep 2,688.

## 9. Live deployment verification (deployed Streamlit Community Cloud app, build `7781d97`)

| Area | Scope | Result |
|---|---|---|
| Build / provenance | Build line on the live app identifies `main@7781d97`, version 0.2.0 | **PASS** |
| Live Neon connection | Sidebar status verified with a live query; serving data read from Neon | **PASS** |
| Pages 01–11 | All 11 live sections load and render from Neon without errors; values unchanged | **11/11 PASS** |
| Manager decision | Save through the real UI, persistence after reload, listing on page 10 (§10) | **PASS** |
| CSV exports | Live CSV verification | **PASS** |
| Responsive layout | 390, 768, 1024 and 1440 px | **PASS** |
| Navigation and state | Page navigation and state hand-over between pages | **PASS** |
| Security | Security smoke test | **PASS** |
| Research regression anchors | §13 | **PASS** |

**Runtime recovery (no code change).** During live testing, pages 06, 07, 08 and 10 first showed runtime / module-cache errors on the
deployed instance. They disappeared after the Streamlit app was rebooted, and pages 06, 07, 08 and 10 then passed live verification.
No code fix was required.

## 10. Live manager-decision test

| Step | Evidence | Result |
|---|---|---|
| Save through the deployed UI | Decision **#23** created with *Save manager decision* in the live Decision Room | **PASS** |
| Persistence after reload | #23 still listed after a full page reload | **PASS** |
| Audit (page 10) | #23 appears on page 10 | **PASS** |
| Earlier production probe | #22 (§6) present alongside #23 before cleanup | verified |
| Cleanup | #22 and #23, with their history events, removed in the controlled owner-side cleanup (§11) | **PASS** |

Both #22 and #23 were intentionally temporary UAT records. They were verified and then removed.

## 11. Controlled UAT cleanup

| Item | Result |
|---|---|
| Rows removed | `manager_decisions` #22 and #23 and their corresponding `decision_history` events; nothing else |
| Method | Controlled owner-side cleanup (the app role `ldr_app` has no DELETE privilege) |
| `manager_decisions` / `decision_history` | 2 → 0 rows each, their pre-UAT empty state |
| Research / serving / metadata tables | Not touched; unchanged |
| Fingerprints | Post-cleanup fingerprints match the pre-UAT baseline |

## 12. Database integrity (after cleanup)

| Check | Result |
|---|---|
| Tables checked | 28 (24 serving + `users`, `schema_migrations`, `manager_decisions`, `decision_history`) |
| Changes during cleanup | Only the two temporary UAT decision tables changed (2 → 0 rows); research, serving and metadata tables unchanged |
| Migrations | `001`, `002`, `003` applied |
| Primary keys | 28 valid |
| Foreign keys | 20 valid |
| CHECK constraints | 22 valid |
| Unique constraints | 1 valid |
| NOT NULL constraints | 141 valid |
| Indexes | 36 valid |
| Cohort | COH-5000-7f0b57bf, 5,000 members, unchanged |
| Active versions | `sim-1.1`, `forecast-1.1` |
| App-role permissions | Unchanged |
| Repository | Working tree clean; `main` and `origin/main` at `7781d97` before the closure documentation |

## 13. Research regression anchors (verified from production)

| Anchor | Value |
|---|---|
| External WAPE, raw → recovered | 33.1% → 33.2% |
| External bias, raw → recovered | −9.7% → +0.8% |
| Reference Regime B NTC, raw → recovered | 0.2525 → 0.1871 |
| ΔNTC (reference cell) | +25.9%, 95% CI [24.6%, 27.1%] |
| Lost sales | 25.2% → 18.6% |
| Fill rate | 74.8% → 81.4% |
| Spoilage (per unit of demand) | 0.09% → 0.16% |
| Inventory exposure | 0.094 → 0.140 |
| Order volume | +9.0% |
| Materially different orders | 47.7% |
| Regime B external cells with 95% CI above zero | 20/20 |
| Regime A | 12 above zero · 8 contain zero · 0 below zero |
| High-risk store-SKUs | 2,689 |
| Flagged store-SKUs | 4,944 |
| Recovered policy better | 90.4% overall · 95.1% among high-risk |
| Page 07 reconciliation | 4,519 + 460 + 21 = 5,000 |

All values equal `docs/results_final_phase.md` and the served tables. How to read them:

- **Recovery does not improve aggregate forecast WAPE** (33.1% → 33.2%); it mainly corrects demand bias (−9.7% → +0.8%). Recovered
  forecasts are not claimed to be universally more accurate.
- **Regime B** is the main business-value comparison. It uses the recovered evaluation demand as the common realized-demand proxy for
  both policies.
- **Regime A** is a known-demand benchmark on 120 fully observable series. It is not a causal test of natural stockout conditions.
- The research-question structure is unchanged: one primary question and RQ1–RQ5 (`docs/research_questions.md`).

## 14. Known non-blocking observation

- **Page 07 CSV confidence codes.** The page 07 *Download filtered portfolio* CSV contains the stored confidence codes (for example
  `HIGH`), while the UI shows readable labels. This matches the DL-03 design, which keeps stored codes in the export (§3, §5). It is
  recorded as an observation, not a defect, and does not block closure.

## 15. Final status and acceptance

**Accepted.** The final UAT is complete: 317/317 approved cases, 40/40 scenario cells and 11/11 live Streamlit sections passed. The live
manager-decision save, persistence after reload, CSV, responsive, navigation/state, security and research-anchor checks passed. No
blocking defect remains.

Final production state:

- Neon serving data (sim-1.1 / forecast-1.1) is loaded and verified, and the deployed application connects to Neon.
- The production database is clean: `manager_decisions` and `decision_history` hold 0 rows, and no UAT record remains.
- Research outputs, serving data, cohort and migrations are unchanged.

The project is closed for development and ready for the final academic report.
