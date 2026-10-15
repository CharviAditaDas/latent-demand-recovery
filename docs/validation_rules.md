# DemandLens — Validation Rules

Checks that must pass at each phase gate. Tests live in `tests/<category>/`.
Targeted tests run during development, and broader suites run at phase boundaries.

## Data (Phase 1): `tests/data_quality/`
- Schema: all fields from the data dictionary are present with compatible types; hourly arrays have length 24.
- SHA-256 matches the manifest; row counts match the card.
- Missingness is reported per field. There is no silent imputation.
- No duplicate (store_id, product_id, dt).
- Dates parse, are contiguous per series, and each split's range is recorded.
- Stock-status values lie in the verified domain; Σ status over the 6–22 window equals `stock_hour6_22_cnt` (D-002).
- `sale_amount` ≈ Σ `hours_sale`, with the tolerance recorded and discrepancies logged.
- Every exclusion is logged with its reason, count, rule, timestamp and version.

## Leakage: `tests/leakage/`
- Temporal split: max(train dt) < min(val dt) ≤ max(val dt) < min(test dt).
- Features at origin T use only data ≤ T (a perturbation test: altering data > T must not change features).
- Test rows are unreachable without `allow_test=True`.
- Masking truth never appears in model input frames (column and value checks).

## Recovery (Phase 2): `tests/unit/`, `tests/integration/`
- Masks hit only fully observable hours and never naturally censored ones.
- Masked input: sales representation per D-008, stock status = 1, other covariates unchanged.
- Recovery outputs are finite and non-negative. Censored-hour recovery is ≥ observed sales.
- Conformal coverage is computed on validation only.

## Forecast (Phase 3)
- Exactly 7 horizons. The raw and recovered pipelines share origins, features, hyperparameters and eligibility masks (the config diff is only the demand signal).
- Eligible target days are fully observable.

## Simulation (Phase 4): `tests/simulation/`
- Sales ≤ available inventory, always.
- Lost sales = max(D − available, 0); sales + lost sales = demand.
- FEFO issues the oldest-expiring batch first.
- Expiry: units past their shelf life move to spoilage.
- Lead time: an order placed at the end of t is available at the start of t + L.
- Burn-in days are excluded from metrics.
- Orders are ≥ 0 and follow D-017.

## Economics (Phase 4)
- NTC is computed from the exact formula with the common D_eval denominator.
- CR = Cu / (Cu + Co) for each scenario, and the matching quantile is selected.
- Raw and recovered runs share D_eval.

## Reproducibility (all phases)
- Fixed seeds give identical outputs.
- Config hashes are stable under key reordering.
- Every result file has a registry record.
