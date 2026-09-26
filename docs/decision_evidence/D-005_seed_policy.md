# D-005: Random Seed Policy

**Classification:** Methodological decision (reproducibility). **STATUS: PROPOSED** (not frozen).

## Requirements

1. Every stochastic step has its own deterministic seed. Namespaces never overlap.
2. The masking schedule must satisfy the frozen rule **Seed_r = Seed_0 + r, r = 0…4** (spec §10).
3. Final test masking uses a separate predefined seed that is never used during development.
4. Once approved, seeds are **frozen**. They are never changed after any result is seen.
   A change would require a new decision-log entry, and all affected runs would be re-labelled.
5. The numeric values carry no meaning. Any fixed integers are equally valid, provided
   they are fixed **before** results exist.

## Recommended scheme: non-overlapping integer blocks

| Namespace | Seed(s) | Used by | Notes |
|---|---|---|---|
| Cohort selection | **1000** | Stratified sampling of the frozen cohort | One draw for the selected size |
| Cohort-size stability draws (D-006) | **8000 + b**, b = 0…B−1 | Repeated diagnostic draws per candidate size | Diagnostic only. Never reused for the frozen cohort. |
| Masking replications (validation) | **Seed_0 = 2000**, so Seed_r = 2000…2004 | Masked-episode sampling, r = 0…4 | Satisfies Seed_r = Seed_0 + r |
| Final test masking | **3000** | The single test-period masking draw | Fixed now; never executed before the selection freeze |
| Model training | **4000** | LightGBM (recovery GBM and forecasting), including `bagging_seed` and `feature_fraction_seed` derived as 4000 + k | The same seed for the raw and recovered pipelines |
| Simulation randomness | **5000** (reserved) | Only if a stochastic element is ever approved. The primary simulator is deterministic. | Not currently used |
| Sensitivity experiments | **6000 + j** | The j-th sensitivity analysis that needs randomness | Assigned in the Phase 6 plan before running |
| Bootstrap confidence intervals | **7000** | Series-level bootstrap for reported CIs | |

Each block spans 1000 integers, so a namespace can never collide with another. All seeds are
stored in `configs/*.yaml` and copied into every experiment-registry record.

## Implementation rules

- Use explicit generator objects (`numpy.random.default_rng(seed)`). There is no global `np.random.seed` and no unseeded randomness.
- LightGBM runs use `deterministic=True` and a fixed `num_threads` for bit-reproducibility.
- A leakage/reproducibility test re-runs each stochastic step twice and asserts identical output.

## Alternative (not recommended)

Derive seeds by hashing (for example `SeedSequence(master, spawn_key=(namespace, r))`).
This is statistically clean but violates the literal Seed_r = Seed_0 + r schedule and is less transparent.

## Decision requested

Approve the block scheme and its values, or supply alternative integers.
