# Decoupling Score ρ_DS: Verified Definition and Implementation Specification (D-010)

**STATUS: PROPOSED.** The formula is fixed by the source paper. Six implementation
details are **flagged** (§6) and need owner approval before ρ_DS is used in any experiment.

## 1. Sources inspected

| Source | Location | What it gives |
|---|---|---|
| Paper | *FreshRetailNet-50K: A Censored Demand Dataset with Stockout Interventions…*, Sec. 5.1, Eq. (6), p. 7 (local copy `../FreshRetail.pdf`) | Formula and variable meanings |
| Paper | Sec. 5.2, Table 2, p. 8 | Reported values: raw sales −0.57, TimesNet 0.07, DLinear −0.16 … "near-zero = successful elimination of spurious demand–stockout linkage" |
| Official code | `github.com/Dingdong-Inc/frn-50k-baseline`, commit `8af694a09a5a427d1d50648d348c022565a781f2`, `latent_demand_recovery/exp/app.py`, function `evaluation_decoupling` (Apache-2.0) | Actual implementation, which resolves the paper's unspecified details |

## 2. Exact mathematical definition (paper, Eq. 6)

$$
\rho_{DS} \;=\; \sum_{i \in P} w_i \cdot \mathrm{Pearson}(SR_i,\, d_i), \qquad
w_i \;=\; \frac{\mu_i}{\sum_{j \in P} \mu_j}
$$

## 3. Variables

| Symbol | Paper meaning | Operationalisation in the reference implementation |
|---|---|---|
| P | Set of all store-product pairs | Pairs that survive the filters in §4. A pair can contribute **one group per `holiday_flag` value**. |
| SR_i | Stockout ratio of pair i | A **daily** series: `stock_hour6_22_cnt`, the count of stockout hours in 06:00–21:59 (indices 6–21). Pearson is invariant to positive scaling, so the count is equivalent to the ratio count/16. |
| d_i | Recovered demand of pair i | A **daily** series: recovered daily demand (the reference replaces hours 6–21 with imputations and sums all 24 hours). |
| Pearson(SR_i, d_i) | Correlation for pair i | Pearson correlation **across days** within the group, computed only on days with SR > 0 |
| μ_i | Mean sales of pair i | Mean **observed** daily `sale_amount` over the pair's days with `stock_hour6_22_cnt == 0` |
| w_i | Weight | μ_i / Σμ over all retained groups |

Interpretation (paper and project): **closer to 0 = better decoupling**. A negative value
means recovered demand still falls as stockout hours rise, which suggests residual
censoring. Raw sales score −0.57 in the paper.

## 4. Implementation formula (reference-faithful)

For each pair i and each holiday value h ∈ {0, 1}:

1. μ_i = mean(`sale_amount`[t]) over days t of pair i with SR[t] = 0. If no such day exists, the pair is **excluded**.
2. G_{i,h} = the days t of pair i with SR[t] > 0 and holiday_flag[t] = h.
3. Keep G_{i,h} only if the number of **distinct** SR values in G_{i,h} is > 3.
4. r_{i,h} = Pearson({SR[t]}, {d[t]}) over t ∈ G_{i,h}.
5. ρ_DS = Σ_{(i,h)} μ_i · r_{i,h} / Σ_{(i,h)} μ_i. In the numerator an undefined r counts as 0 (NumPy `nansum`), but its μ_i **stays in the denominator**.

The code is `src/ldr/evaluation/decoupling.py`: `DecouplingSpec` (defaults = reference) and `decoupling_score()`.

## 5. Edge cases (as implemented)

| Case | Handling | Source |
|---|---|---|
| Pair never has an SR = 0 day | μ undefined, so the pair is excluded | Reference (inner merge) |
| Group has ≤ 3 distinct SR values (including SR constant) | Group excluded, which also removes SR zero variance | Reference (`nunique > 3`) |
| Recovered demand constant within a group (zero variance) | Pearson undefined, contributes 0 to the numerator, weight kept in the denominator | Reference (pandas `corr` → NaN; `np.nansum`) |
| Other undefined or non-finite Pearson | Same as above; set to null explicitly, never ±inf | Reference behaviour, made explicit |
| μ_i = 0 | Weight 0, so no contribution | Follows from the formula |
| Σ μ = 0 or no groups | ρ_DS = NaN (reported, never imputed) | Engineering guard **(flag F6)** |
| Hourly vs aggregated | **Daily aggregated** (SR = daily count, d = daily demand) | Reference |
| Per-pair first, then weighted | **Yes**: per (pair × holiday) correlation, then μ-weighted mean | Reference |

The implementation also reports audit diagnostics with every score: the number of
groups, the number of undefined correlations, the weight share of undefined groups, and
the number of pairs.

## 6. Flagged details requiring owner decision

The paper formula alone does **not** determine these. The reference code does, but some
reference choices may not suit this project.

| Flag | Issue | Reference behaviour | Why it matters | Recommendation |
|---|---|---|---|---|
| F1 | Grouping by `holiday_flag` is not in the paper | Correlate within (pair, holiday); a pair can contribute twice | Changes what "Pearson(SR_i, d_i)" means and double-weights pairs | Adopt the reference for comparability with the paper's Table 2. Report the paper-literal variant (no holiday split) as a sensitivity. |
| F2 | Days used for the correlation | Only days with SR > 0 | Measures within-stockout dose–response, not stockout vs no-stockout | Adopt the reference |
| F3 | Minimum distinct SR values > 3 | Excludes low-variation groups | Determines which pairs enter P | Adopt the reference |
| F4 | NaN policy | Undefined correlations count as 0 **but keep their weight**. This pulls ρ_DS toward 0. | **A degenerate recovery (for example a constant) looks "perfectly decoupled".** | Adopt the reference as the primary for comparability, but **always report** `undefined_weight_share` next to ρ_DS, plus the `renormalize` variant. A score with a high undefined share must not be read as good decoupling. |
| F5 | SR window | 06:00–21:59 count (`stock_hour6_22_cnt`), although this project's recovery target is 24-hour | Overnight stockouts are ignored by SR | Adopt the reference (paper comparability). Decide separately whether a 24-hour SR sensitivity is wanted. |
| F6 | Which data ρ_DS is computed on | The paper computes it on **naturally censored** days of the full 90-day series (`missing_rate = 0`), not on masked days | Our spec lists ρ_DS among controlled-masking metrics. On masked days SR is synthetic, which changes its meaning. | Compute ρ_DS on **naturally censored days** of the evaluation window (validation for selection, test for final reporting) for each recovery method and for raw sales. Controlled masking remains the basis for WAPE, WPE and MAE. **Owner decision required.** |

## 7. Unit tests (`tests/unit/test_decoupling.py`, all passing)

| Test | Synthetic example | Expected |
|---|---|---|
| Perfect negative coupling | d = 10 − SR | −1 |
| Perfect positive coupling | d = 2·SR | +1 |
| μ-weighting | pair A r = −1, μ = 3; pair B r = +1, μ = 1 | −0.5 |
| Scale invariance | SR as count vs count/16 | identical |
| Distinct-SR filter | 3 distinct SR values | excluded (NaN, 0 groups) |
| No SR = 0 day | pair lacks μ | pair excluded |
| Zero-variance demand | reference vs renormalize | 0.5 vs 1.0; undefined share 0.5 |
| Σμ = 0 | all observed sales 0 | NaN |
| Holiday split | r = −1 (non-holiday), +1 (holiday) | 0 with 2 groups; 1 group without the split |
| Cross-check | 40 random pairs | equals an independent NumPy re-derivation of the reference logic (1e-12) |
