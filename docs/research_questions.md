# Research Questions (FROZEN)

These questions are frozen. Changes require explicit approval from the project owner
and must be recorded in `docs/decision_log.md`.

## Primary research question

> Does recovering latent demand from stockout-censored sales change replenishment
> decisions and create measurable business value under defined inventory and
> relative-cost conditions?

## Secondary research questions

| ID | Question | Evidence stage | Primary metrics |
|---|---|---|---|
| RQ1 | How much does stockout censoring distort observed demand, and under what store-SKU conditions is the distortion greatest? | Censoring | Stockout incidence/duration; censoring exposure; observed-vs-recovered gap by segment |
| RQ2 | Can interpretable demand-recovery methods effectively reconstruct latent demand under controlled masking, and how does recovery performance vary across store-SKU segments? | Recovery | WAPE, WPE (bias), decoupling score ρ_DS; secondary MAE; conformal coverage |
| RQ3 | Does replacing raw censored demand with recovered demand improve seven-day forecasting accuracy and reduce systematic forecast bias under an otherwise identical forecasting protocol? | Forecast | WAPE, WPE; secondary MAE; by horizon / volume tier / stockout intensity |
| RQ4 | When forecasts are converted into replenishment orders, does recovered demand change inventory outcomes in terms of lost sales, fill rate, spoilage and relative economic value? | Decision → Value | NTC, ΔNTC %, lost-sales rate, fill rate, spoilage rate, inventory exposure, order divergence |
| RQ5 | How does the operational value of demand recovery vary across product-volume tiers and relative underage-to-overage cost conditions? | Value heterogeneity | ΔNTC % by volume tier × Cu/Co |

## Evidence chain

```
RQ1  Censoring exists; magnitude and conditions quantified
  ↓
RQ2  Recovery can / cannot reconstruct known hidden demand under controlled masking
  ↓
RQ3  Recovery does / does not improve 7-day forecasting under identical conditions
  ↓
RQ4  Forecast differences do / do not change orders and inventory outcomes
  ↓
RQ5  Operational value does / does not vary across volume tiers and Cu/Co
```

Statistical improvement (RQ2, RQ3) and operational improvement (RQ4, RQ5) are evaluated
**separately**. The project must not conclude "forecast accuracy improved, therefore
business value improved."
