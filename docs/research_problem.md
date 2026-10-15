# DemandLens — Research Problem

## Context

In perishable (fresh) retail, a store-SKU that runs out of stock records **sales**, not
**demand**. During stockout hours, observed sales are a lower bound on what customers
wanted, and they are often exactly zero. Retailers train forecasts on these censored
sales, and those forecasts drive replenishment orders. Censoring can therefore
propagate into systematic under-forecasting, under-ordering, more stockouts, and
further censoring. This feedback loop is sometimes called the *spiral-down effect*.

## Gap

Much demand-unconstraining work stops at **statistical** evidence, such as better
imputation error or better forecast accuracy. Retailers care about **operational**
value: fewer lost sales without disproportionate spoilage. The link from recovered
demand to better orders to measurable value is rarely tested under controlled,
leakage-safe conditions. It is rarer still with an explicit account of what is observable.

## Objective

Quantify, under controlled and reproducible conditions, whether recovering latent
hourly demand from stockout-censored sales:

1. reconstructs known hidden demand (controlled masking),
2. changes and improves seven-day forecasts under an identical protocol,
3. changes newsvendor replenishment orders, and
4. changes perishable inventory outcomes and relative economic value (Normalized Total Cost),

and how that value varies across volume tiers and relative cost conditions.

## Scope boundaries

- Economic results are **relative** (normalized mismatch cost). The dataset contains
  no prices, procurement costs or salvage values, so no AED/USD claims are made.
- Lead time and shelf life are **simulation scenarios**, not historical facts.
- True demand during natural stockouts is **never observed**. Evaluation relies on
  controlled masking of fully observable periods and on a frozen reconstructed-demand
  trajectory, which is explicitly **not** perfect ground truth.
- A negative result, where recovery does not translate into operational value, is a valid finding.

## Data

FreshRetailNet-50K v1.0 (Dingdong-Inc). It has hourly sales and hourly stock status for
50,000 store-SKU series, plus discount, activity, holiday and weather covariates.
See `docs/data_dictionary.md`.
