# DemandLens — UAT closure record (2026-11-22)

This record closes the minor defects of the final UAT. It adds to the approved UAT report and does not change it. **No research
methodology, model output, simulation result, cohort, artifact or database research table was changed.**

**Status: IN PROGRESS — pre-deployment checks complete; live-deployment tests pending.** Sections 9–10 list what remains.

Status legend: **PASS** (tested and passed) · **FAIL** · **BLOCKED** (could not be run; reason given) · **PENDING** (scheduled after
deployment) · **N/A**.

## 1. Baseline (approved UAT, before this work)

317/317 approved cases PASS · 40/40 scenario cells PASS · 15/15 reference anchors matched · 0 Critical · 0 Major · 5 Minor (DL-01 to
DL-05). That UAT was read-only: it did not click *Save manager decision* or any CSV download, and it could not tell which commit the
deployed app ran.

## 2. Test environment (pre-deployment)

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

## 5. CSV exports — complete inventory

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

## 6. Manager decision

| Test | Evidence | Result |
|---|---|---|
| A. Save (replica, browser) | Store 6 · SKU 834, Cu/Co 2, shelf 1, recovered, +10% → "Saved decision #1 …"; row and `created` history row match the UI exactly | **PASS** |
| A. Save on production Neon (app role) | Same payload written as `ldr_app` with the app's insert + history transaction → decision 22 / history 22; read back from a new session, every field identical | **PASS** (not through the deployed UI) |
| B. Refresh persistence (replica) | After a full reload, the decision is listed under "Saved decisions for store 6 · SKU 834" | **PASS** |
| C. Audit (replica) | Page 10 lists decision #1 | **PASS** |
| D. History | Page 10 history shows *Created* for #1 (replica); production history query returns event 22 | **PASS** |
| E. Repeat / update | No update action exists. A repeat save created #2 with its own event; #1 unchanged | **N/A** (update) / **PASS** (repeat) |
| F. Invalid input | Browser refuses −5 and caps the reason at 500; the validator refuses 7 malformed payloads; DB CHECK/NOT NULL and missing DELETE privilege; counts unchanged | **PASS** |
| Save through the deployed app, refresh, Audit, history | Requires deployment | **PENDING** |

**Production probe record (kept until the live test, then to be removed with owner approval):** `manager_decisions.decision_id = 22`,
`decision_history.history_id = 22` (store 6, SKU 834, reason `[UAT-TEST 2026-11-22] production persistence probe (safe to delete)`).
While it exists, `manager_decisions` and `decision_history` each hold this one row.

## 7. Automated tests (pre-deployment)

ruff: clean. Full suite (offline backend): 183 passed, 19 skipped (the opt-in database tests), 0 failed. Product and page tests: 35
passed. Opt-in database tests against the replica (`ldr_app` + owner + scratch database): 19/19 passed, including `validate()` 18/18,
all 11 pages rendering through `ldr_app`, and HITL persistence with history. No existing test was modified, skipped or removed; 23
tests were added.

## 8. Research protection

Production fingerprints before and after this work: 26/28 tables identical (all 24 serving tables, `schema_migrations`, `users`); the
only difference is the probe row in the two HITL tables. Headline values checked unchanged in the rendered pages: 44.2% · 74.8% → 81.4%
· 47.7% · +25.9% · CI [24.6%, 27.1%] · WAPE 33.1% → 33.2% · bias −9.7% → +0.8% · Regime B 20/20 · Regime A 12/20, 8 contain zero, 0 below ·
2,689 high-risk · 4,944 flagged · 90.4% · 95.1%. The UAT workbook's own list of 15 anchors is not in the repository; these values were
checked instead.

Documentation correction: `docs/resume_evidence_pack.md` showed the sim-1.0 decision-risk counts (HIGH 2,688 · MEDIUM 873); corrected to
the final values (HIGH 2,689 · MEDIUM 872), with a note keeping the sim-1.0 figures. `docs/results.md` and
`docs/project_completion_audit.md` are historical records and keep 2,688.

## 9. Pending after deployment

1. Live build line shows the deployed commit.
2. All 11 live pages (01–11): no errors, live Neon connection, unchanged values, navigation; widths 390 / 768 / 1024 / desktop.
3. Live manager-decision save through the UI → refresh → page 10 decisions and history → confirm the row in production Neon.
4. Live CSV: at least one download of each export type.
5. Removal (owner role, approved) of probe 22 and the live UAT decision with their history rows; final clean-state verification.
6. Final documentation of the production HITL state.

## 10. Acceptance

Not yet declared. Pre-deployment checks all pass; final acceptance requires the items in §9.
