# DemandLens — Design Project: Results So Far

**DemandLens — Demand Recovery & Inventory Decision Intelligence** (research title: *From Censored Sales to Better Orders*)
Charvi Adita Das · Supervisor: Prof. Suyash Shukla · Status: data, cohort, demand recovery and forecast testing complete
The full evidence for every number is in `docs/results_to_model_testing.md`.

## Research question

When a perishable product sells out, recorded sales stop at the available stock, so the sales
history understates true demand. The project asks whether **recovering this hidden (latent) demand
changes replenishment decisions and creates measurable business value**. This summary covers the
first half of that chain: how much demand is hidden, whether it can be recovered, and whether the
recovered signal changes forecasts. Decisions and value are the next stage.

## 1. Dataset and problem evidence

FreshRetailNet-50K (Dingdong-Inc, v1.0). Full population figures:

| | |
|---|---|
| Store-SKU series | **50,000** (898 stores, 18 cities, 865 products) |
| Period | **97 days** (2024-03-28 → 2024-07-02), hourly sales and hourly stock status |
| Days with a daytime stockout | **44.3%** of store-SKU-days |
| Trading hours out of stock | **19.9%** |
| Data quality | No missing, duplicate or malformed records; nothing deleted or imputed |

**Findings**
- **Censoring is pervasive.** Nearly half of all store-SKU-days record sales that are only a lower
  bound on demand.
- **It is concentrated in the evening.** The out-of-stock rate climbs from 5% at 07:00 to 41% at
  21:00, so late-day demand is the most hidden.
- **Recorded sales are coupled to stock availability.** The decoupling score ρDS is −0.559 for raw
  sales; the dataset paper reports −0.57. More stockout hours means lower recorded sales: the
  signature of censoring.

## 2. Experimental cohort

| | |
|---|---|
| Population | 50,000 eligible series (none excluded) |
| Cohort | **COH-5000-7f0b57bf: 5,000 series**, selected automatically by stratified systematic sampling (volume tier, stockout tier, city, category; seed 1000) |
| Representativeness | Every gap is far inside its threshold: max standardized mean difference 0.007 (≤ 0.10); max distribution distance 0.009 (≤ 0.05) |
| Temporal split | Train 56 days · Validation 14 · Internal test 20 · External holdout 7 (chronological; holdout used only for final evaluation) |

**Key takeaway:** the cohort mirrors the population on volume, stockout intensity, observability,
city and category, so cohort results are representative of this dataset.

## 3. Demand recovery

**How it was tested.** True demand during a real stockout is never observed. We therefore took
fully in-stock days, hid part of them using the timing, duration and clustering of 167,204 real
stockout episodes, and measured how well each method recovered the hidden values.
- **Selection:** 5 validation replications.
- **Final test:** a separate run after the method was frozen.

| Method | Test WAPE (error) | Test WPE (bias) | ρDS (0 = decoupled) |
|---|---:|---:|---:|
| **Seasonal profile** | **21.4%** | **+0.8%** | **−0.026** |
| Tobit censored regression | 74.9% | +59.2% | +0.435 |
| Gradient-boosted ML | 53.4% | +46.2% | +0.435 |
| *Raw recorded sales (reference)* | n/a | n/a | −0.559 |

**Selected method: seasonal profile.** It was chosen by the pre-registered rule of lowest
validation WAPE (19.6%, against 56.1% and 72.5%) and frozen before testing. The test results and
ρDS independently confirm the choice.

**Key findings**
- **Hidden demand is recoverable** with about 21% daily error and almost no aggregate bias.
- **The more complex models over-estimated** hidden demand by roughly half and over-corrected the
  stockout coupling, so complexity did not help under this evaluation.
- **Recorded sales understate demand by 19.5%** across the cohort, rising to **48.8%** for
  high-stockout items.
- **Uncertainty is quantified.** 90% intervals cover 87% of test cases (slightly under nominal).
  91.5% of series have HIGH or MEDIUM recovery confidence; 6.1% are LOW.

## 4. Forecasting

Two identical LightGBM 7-day forecasting pipelines were built, one trained on raw sales and one on
recovered demand. Both are scored on the same stock-free days against actual sales.

| Forecast signal (external holdout) | WAPE (error) | WPE (bias) | MAE |
|---|---:|---:|---:|
| Raw recorded sales | 33.1% | **−9.7%** | 0.393 |
| Recovered demand | 33.2% | **+0.8%** | 0.394 |

Internal test, same direction: WAPE 33.9% → 34.4%, WPE −7.1% → +4.6%.

**Key findings**
- **Accuracy is unchanged.** WAPE is essentially the same, and slightly worse in every evaluation
  period.
- **Systematic under-forecasting is largely removed.** Raw forecasts are too low at all 7 horizons
  (−6% to −13%); recovered forecasts stay within −2% to +6%. On the earlier validation period,
  however, recovered demand over-forecast (+11.0%), so this benefit is not universal.
- **High-stockout items improve on both measures,** consistently across periods. For example,
  internal test WAPE goes from 32.3% to 27.9% and bias from −19.0% to −4.3%.
- **The forecast signal changes materially for about 60% of store-SKUs** (≥ 10% or ≥ 1 unit),
  almost always upward. The change is largest where recovery confidence is lowest.

## 5. What we have established

1. Stockouts censor a large share of the demand record (44.3% of days) and couple sales to stock
   availability.
2. The 5,000-series frozen cohort is a faithful, representative sample of the 50,000-series population.
3. Hidden demand can be recovered with useful accuracy (21.4% WAPE) and near-zero bias (+0.8%).
4. A simple seasonal-profile method outperformed Tobit and gradient-boosted recovery under
   controlled evaluation, and two independent checks agree.
5. Recorded sales understate demand by 19.5% overall and by 48.8% for high-stockout items.
6. Recovered demand changes the forecast for about 60% of items and removes most of the
   under-forecasting bias on the test periods. **It does not make forecasts more accurate overall.**
7. The clearest forecasting benefit is for high-stockout items, which improve in both error and bias.

**In one sentence:** recovery makes the demand signal *less biased* rather than *more accurate*.
Whether that matters is a question about decisions, not forecasts.

## 6. What comes next

The next stage tests whether these changed forecasts lead to **different replenishment orders** and
**measurable business value**. It uses Newsvendor ordering and a perishable-inventory simulation
that tracks lost sales, spoilage, fill rate and normalized cost, across cost-ratio, shelf-life and
lead-time scenarios. It includes a controlled known-demand experiment as well as a
reconstructed-demand evaluation.

No business-value claim is made on the basis of the results above. All values are in normalized
units; no AED/USD figures are possible because the dataset has no prices.
