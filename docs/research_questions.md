# DemandLens — Research Questions (FROZEN, owner directive 2026-10-01)

## Primary research question

> Does latent-demand recovery from censored retail sales change replenishment decisions and create
> measurable business value in perishable retail inventory?

## Secondary research questions

| ID | Question | Evidence stage | Primary evidence |
|---|---|---|---|
| RQ1 | How much demand information is distorted by stockouts? | Censoring | Stockout incidence, duration and timing; DVS; observed-vs-recovered gap |
| RQ2 | Can latent demand be recovered under realistic censoring? | Recovery | Masked WAPE, WPE and MAE (hourly and daily); ρ_DS on natural stockouts; conformal coverage |
| RQ3 | Does recovered demand improve 7-day forecasting? | Forecast | WAPE, WPE and MAE, raw vs recovered, on identical observable targets |
| RQ4 | Do improved forecasts actually change inventory decisions and operational outcomes? | Decision → Value | Order divergence; lost sales, spoilage, fill rate, exposure, NTC and REV |
| RQ5 | Under what stockout, volume, category, cost-ratio, shelf-life and uncertainty conditions does recovery matter most? | Heterogeneity | REV by tier, category, Cu/Co, S, L, censoring intensity and Recovery Confidence |

## Evidence chain

```
Observed censored sales → Latent-demand recovery → Demand forecast → Replenishment decision
→ Perishable inventory simulation → Lost sales / spoilage / fill rate / exposure → Normalized business value
```

"Better" is never "lower WAPE" alone. Operationally, better means a favourable trade-off
between lost sales, spoilage, fill rate, inventory exposure and normalized cost, under a stated
cost ratio, lead time, shelf life and scenario. Statistical and operational improvement are
reported separately, and negative results are reported with equal prominence.
