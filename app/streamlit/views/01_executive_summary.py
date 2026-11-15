import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app import story as S  # noqa: E402
from ldr.app import ui  # noqa: E402
from ldr.app.data import Repository, research_reports  # noqa: E402
from ldr.app.ui import fmt_pct  # noqa: E402

repo = Repository()
R = research_reports()
F = S.collect(repo, R)

ui.hero(
    st,
    kicker="DemandLens · Demand recovery & inventory decision intelligence",
    title="From censored sales to better orders",
    question_html="Can recovering demand <em>hidden by stockouts</em> improve replenishment decisions and create measurable business value in perishable retail?",
    journey=[("Observed sales", "raw"), ("Hidden demand", "raw"), ("Recovery", "rec"), ("Forecast", "rec"), ("Replenishment", "rec"),
             ("Inventory outcome", "rec"), ("Business value", "val")],
    meta=f"FreshRetailNet-50K · {F['n_series']:,} store-SKUs in frozen cohort {ui.esc(F['cohort_id'])} · "
         f"{F['population']:,} eligible series profiled" if F["population"] else "",
)

verdict, paragraphs = S.the_answer(F)
ui.answer(st, verdict, paragraphs)

ui.section(st, "Research journey", "From an incomplete sales record to a business decision",
           "Each step changes the planning signal. The numbers below are the evidence for each step.")
fx, d = F["fc_external"] or {}, F["default"] or {}
ui.flow(st, [
    ("Observed sales", f"{fmt_pct(F['censored_share'])} of store-SKU-days in the frozen {F['n_series']:,}-series cohort (days 0–89) "
                       "had a stockout (censored)"),
    ("Stockout censoring", f"mean visibility {F['mean_dvs']:.0f}/100"),
    ("Latent demand", f"+{fmt_pct(F['hidden_share'])} vs recorded sales"),
    ("Forecast", f"bias {fmt_pct(fx.get('wpe_raw'), signed=True)} → {fmt_pct(fx.get('wpe_rec'), signed=True)}" if fx else ""),
    ("Replenishment", f"{fmt_pct(d.get('order_change'))} of orders change" if d else ""),
    ("Inventory outcome", f"fill rate {fmt_pct(d.get('fill_rate_raw'))} → {fmt_pct(d.get('fill_rate_recovered'))}" if d else ""),
    ("Business value", f"{F['B_ext']['ci_pos']}/{F['B_ext']['n']} scenarios lower cost" if F["B_ext"]["n"] else ""),
], active={"Latent demand", "Forecast", "Replenishment", "Inventory outcome", "Business value"}, raw={"Observed sales", "Stockout censoring"})

ui.section(st, "Demand visibility", "How much of the demand signal was missing?")
ui.kpis(st, [
    {"label": "Store-SKUs analysed", "value": f"{F['n_series']:,}", "tone": "neutral",
     "meaning": "An automatically selected, representative cohort; the full population was profiled first."},
    {"label": "Days with a stockout", "value": fmt_pct(F["censored_share"]), "tone": "warn", "term": "Censoring",
     "meaning": "Cohort store-SKU-days 0–89. On these days recorded sales stop at available stock, so demand is understated."},
    {"label": "Demand visibility", "value": f"{F['mean_dvs']:.1f}", "tone": "raw", "term": "DVS",
     "meaning": "Average share of trading hours in stock (0–100). The rest of the signal must be inferred."},
    {"label": "Hidden demand recovered", "value": f"+{fmt_pct(F['hidden_share'])}", "tone": "rec", "term": "Latent demand",
     "meaning": "Recovered demand over recorded sales across the cohort, days 0–89."},
])

ui.section(st, "Model impact", "Can hidden demand be recovered reliably?")
if F["method"]:
    ui.kpis(st, [
        {"label": "Recovery error", "value": fmt_pct(F["rec_wape"]), "tone": "rec", "term": "WAPE",
         "meaning": f"{F['method'].replace('_', ' ').title()} model, on demand that was known but hidden in a controlled test."},
        {"label": "Recovery bias", "value": fmt_pct(F["rec_wpe"], signed=True), "tone": "pos" if abs(F["rec_wpe"]) < 0.05 else "warn", "term": "WPE",
         "meaning": "Close to zero: recovered demand is neither inflated nor suppressed overall."},
        {"label": "Interval coverage", "value": fmt_pct(F["coverage"]), "tone": "warn",
         "meaning": "Share of hidden test days inside the 90% recovery interval. Uncertainty is quantified per store-SKU."},
    ])
    ui.compares(st, [{"label": "Decoupling from stockouts", "raw": f"{F['rho_raw']:+.2f}", "rec": f"{F['rho_sel']:+.2f}", "term": "rho_DS",
                      "chip": ui.delta_chip(F["rho_raw"], F["rho_sel"], better="closer0", kind="num", digits=2),
                      "meaning": "Near zero means the demand signal no longer rises and falls with stock availability. Natural stockout days, days 0–89."}])
else:
    ui.empty_state(st, "Recovery results are unavailable", "No validated recovery report was found.")

ui.section(st, "Decision impact", "Did the better signal change orders and outcomes?",
           "Reference scenario: lost sale and spoiled unit weighted equally (Cu/Co = 1), 3-day shelf life, next-day delivery, external holdout.")
if d:
    ui.compares(st, [
        {"label": "Fill rate", "raw": fmt_pct(d["fill_rate_raw"]), "rec": fmt_pct(d["fill_rate_recovered"]), "term": "Fill rate",
         "chip": ui.delta_chip(d["fill_rate_raw"], d["fill_rate_recovered"], "higher"), "meaning": "Share of demand served from stock."},
        {"label": "Lost-sales rate", "raw": fmt_pct(d["lost_sales_rate_raw"]), "rec": fmt_pct(d["lost_sales_rate_recovered"]),
         "chip": ui.delta_chip(d["lost_sales_rate_raw"], d["lost_sales_rate_recovered"], "lower"), "meaning": "Share of demand not served."},
        {"label": "Spoilage rate", "raw": fmt_pct(d["spoilage_rate_raw"], 2), "rec": fmt_pct(d["spoilage_rate_recovered"], 2), "term": "Spoilage rate",
         "chip": ui.delta_chip(d["spoilage_rate_raw"], d["spoilage_rate_recovered"], "lower", digits=2), "meaning": "Share of received stock that expired."},
        {"label": "Orders changed", "raw": "—", "rec": fmt_pct(d["order_change"]), "meaning": "Daily orders over the scored external week where the two signals differ by ≥ 10% or ≥ 1 unit."},
    ])

ui.section(st, "Economic impact", "When does recovered-demand replenishment lower normalized cost?",
           "Recovery value (REV) with 95% bootstrap intervals, 3-day shelf life, next-day delivery. " + ui.tip("REV", "What is REV?"))
sv = F["sv"]
fig = go.Figure()
for regime, window, inten, name, color in (("B", "external", "NONE", "Reconstructed demand (Regime B, external holdout)", ui.C["rec"]),
                                           ("A", "internal", "NONE", "Known demand (Regime A, controlled, no added censoring)", ui.C["text"])):
    g = sv[(sv.regime == regime) & (sv.window_name == window) & (sv.intensity == inten) & (sv.lead_time == 1) & (sv.shelf_life == 3)].sort_values("cost_ratio")
    if len(g):
        fig.add_trace(go.Scatter(x=[f"{r:g}" for r in g.cost_ratio], y=g.rev, name=name, mode="lines+markers", line=dict(color=color, width=2.5),
                                 marker=dict(size=9), error_y=dict(type="data", symmetric=False, array=g.rev_ci_high - g.rev, arrayminus=g.rev - g.rev_ci_low,
                                                                   color=color, thickness=1.2, width=5),
                                 hovertemplate="Cu/Co %{x}<br>REV %{y:.1%}<extra>" + name + "</extra>"))
fig.add_hline(y=0, line=dict(color=ui.C["neg"], width=1, dash="dot"))
fig.update_xaxes(title="Cost of a lost sale relative to a spoiled unit (Cu/Co)")
fig.update_yaxes(title="Recovery value (REV)")
ui.chart(st, ui.style_fig(fig, S.rev_title(F), 400, pct_y=True))
if d:
    ui.callout(st, f"<b>Reference scenario REV {fmt_pct(d['rev'], signed=True)}</b> (95% CI {fmt_pct(d['lo'], signed=True)} to {fmt_pct(d['hi'], signed=True)}). "
                   "Regime B measures value against reconstructed demand that shares the recovery signal, so it leans optimistic. "
                   "Regime A uses known demand and is the controlled test. " + ui.ECON_LABEL, "warn")

ui.section(st, "Key findings", "What the evidence says")
cards = []
for i, k in enumerate(S.key_findings(F)):
    cards.append(f"""<div class="ldr-card ldr-anim d{i + 1}"><div style="font-size:.68rem;letter-spacing:.14em;text-transform:uppercase;color:#0F766E;font-weight:700">Finding {i + 1}</div>
    <div style="font-weight:700;color:#0F172A;font-size:1.02rem;margin:.25rem 0 .55rem">{ui.esc(k['title'])}</div>
    <div style="font-size:.84rem;color:#334155;line-height:1.5"><b>What happened.</b> {k['what']}</div>
    <div style="font-size:.84rem;color:#334155;line-height:1.5;margin-top:.35rem"><b>Why it matters.</b> {k['why']}</div>
    <div style="font-size:.84rem;color:#334155;line-height:1.5;margin-top:.35rem"><b>Business meaning.</b> {k['business']}</div></div>""")
ui.render(st, '<div class="ldr-grid two">' + "".join(cards) + "</div>")

a = F["A_none"] or {}
ui.story(
    st, label="Executive takeaway",
    insight=f"Recovered demand is {fmt_pct(F['hidden_share'])} above recorded sales. Recovering it changes the forecast and the orders, and that lowers cost "
            f"in {F['B_ext']['ci_pos']} of {F['B_ext']['n']} reconstructed-demand scenarios and in {a.get('ci_pos', 0)} of {a.get('n', 0)} known-demand scenarios.",
    evidence=f"Known demand, controlled test: the CI includes zero in {a.get('ci_zero', 0)} scenarios and is below zero in {a.get('ci_neg', 0)}.",
    why="Value comes from availability. Where lost sales are cheap relative to waste, or demand is already well observed, the gain shrinks.",
    implication="Use recovered demand for replenishment where the Scenario Lab shows a positive, significant effect, and prioritise the store-SKUs flagged in “Where should we act?”.",
)
ui.next_step(st, "views/02_the_problem.py", "Next: 02  The Problem. Why sales are not demand")
