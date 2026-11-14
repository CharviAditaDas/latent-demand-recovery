import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app import ui, whatif  # noqa: E402
from ldr.app.data import Repository  # noqa: E402
from ldr.app.ui import fmt_num, fmt_pct  # noqa: E402

repo = Repository()
sv = repo.table("scenario_value").merge(repo.table("scenarios"), on="scenario_id")
runs = repo.table("simulation_runs").merge(repo.table("scenarios"), on="scenario_id")
ss = repo.table("store_skus")

ui.page_header(st, "Story", "05", "Decision & Value", "Does the better signal actually change decisions, and does that create value?",
               "Both signals feed the same Newsvendor ordering rule and the same perishable inventory simulation. The only difference is the demand signal.")

with st.container(border=True):
    ui.render(st, '<div class="ldr-crumb" style="margin-bottom:0">Operating conditions</div>')
    a, b, c, d = st.columns(4)
    ratio = a.select_slider("Lost-sale cost vs spoilage cost (Cu/Co)", [0.25, 0.5, 1.0, 2.0, 4.0], value=1.0, key="dv_ratio",
                            help="How much worse a lost sale is than a spoiled unit. Sets the critical ratio CR = Cu/(Cu+Co).")
    shelf = b.select_slider("Shelf life (days, scenario)", [1, 3, 5, 7], value=3, key="dv_shelf")
    window = c.segmented_control("Evaluation window", ["external", "internal"], default="external", key="dv_win",
                                 format_func=lambda w: "External holdout" if w == "external" else "Internal test") or "external"
    lead = d.segmented_control("Lead time (days)", [1, 2], default=1, key="dv_lead",
                               help="Lead time 0 behaves identically to 1 under end-of-day ordering with next-morning delivery.") or 1
sid = f"B-{window}-NONE-R{ratio}-S{shelf}-L{lead}"
srow = sv[sv.scenario_id == sid]
rr = runs[runs.scenario_id == sid].set_index("pipeline")
if not len(srow) or not {"raw", "recovered"} <= set(rr.index):
    ui.empty_state(st, "No scenario result exists for this combination")
    st.stop()
srow = srow.iloc[0]
cr = srow.critical_ratio

ui.section(st, "From signal to value", "How each link in the chain changes",
           f"Critical ratio {cr:.2f}: the order covers the {cr:.0%} quantile of next-day demand. {ui.tip('Critical Ratio', 'Why?')}")
ui.legend(st)
dsum = repo.decision_summary()
dd = dsum[(dsum.cost_ratio == ratio) & (dsum.shelf_life == shelf)]
snap = "" if window == "external" and lead == 1 else (
    " Reference snapshot for the day-89 decision with next-day delivery; not recomputed for the selected window or lead time.")
fds = repo.forecast_divergence_summary()
f1 = fds[(fds.origin_day == fds.origin_day.max()) & (fds.horizon == 1)]
items = [{"label": "1 · Demand signal", "raw": fmt_num(ss.observed_total_0_89.sum(), 0), "rec": fmt_num(ss.recovered_total_0_89.sum(), 0),
          "chip": ui.delta_chip(ss.observed_total_0_89.sum(), ss.recovered_total_0_89.sum(), None, kind="num", digits=0),
          "meaning": "Cohort demand days 0–89: recorded vs recovered."}]
if len(f1):
    items.append({"label": "2 · Next-day forecast", "raw": fmt_num(f1.mean_raw_q50.iloc[0], 3), "rec": fmt_num(f1.mean_recovered_q50.iloc[0], 3),
                  "chip": ui.delta_chip(f1.mean_raw_q50.iloc[0], f1.mean_recovered_q50.iloc[0], None, kind="num", digits=3),
                  "meaning": "Mean median forecast per store-SKU for the first external day." + snap})
if len(dd):
    dd = dd.iloc[0]
    items.append({"label": "3 · Recommended order", "raw": fmt_num(dd.recommended_order_raw, 0), "rec": fmt_num(dd.recommended_order_recovered, 0),
                  "chip": f'<span class="ldr-chip c-rec">{fmt_pct(dd.share_material_order_change)} of day-89 orders changed</span>',
                  "meaning": "Total units ordered on day 89 across the cohort (next-day delivery)." + snap})
items += [
    {"label": "4 · Fill rate", "raw": fmt_pct(rr.loc["raw", "fill_rate"]), "rec": fmt_pct(rr.loc["recovered", "fill_rate"]), "term": "Fill rate",
     "chip": ui.delta_chip(rr.loc["raw", "fill_rate"], rr.loc["recovered", "fill_rate"], "higher"), "meaning": "Share of demand served from stock."},
    {"label": "5 · Normalized Total Cost", "raw": fmt_num(rr.loc["raw", "ntc_normalized"], 4), "rec": fmt_num(rr.loc["recovered", "ntc_normalized"], 4), "term": "NTC",
     "chip": ui.delta_chip(rr.loc["raw", "ntc_normalized"], rr.loc["recovered", "ntc_normalized"], "lower", kind="num", digits=4),
     "meaning": "(Cu × lost sales + spoilage) ÷ demand, over the scored days."},
]
ui.compares(st, items)
status = {"positive": ("pos", "lower cost with recovered demand"), "negative": ("neg", "higher cost with recovered demand"),
          "uncertain": ("warn", "no significant difference")}
stt = "positive" if srow.rev_ci_low > 0 else ("negative" if srow.rev_ci_high < 0 else "uncertain")
tone, txt = status[stt]
ui.render(st, f"""<div class="ldr-card" style="display:flex;flex-wrap:wrap;gap:24px;align-items:center;justify-content:space-between">
<div><div class="ldr-crumb">Recovery value · ΔNTC% {ui.info('REV')}</div><div style="font-size:2.2rem;font-weight:800;color:{ui.TONES[tone]};letter-spacing:-.02em">
{fmt_pct(srow.rev, signed=True)}</div><div class="ldr-sub">95% CI {fmt_pct(srow.rev_ci_low, signed=True)} to {fmt_pct(srow.rev_ci_high, signed=True)} · {ui.badge(txt, tone)}</div></div>
<div style="max-width:560px" class="ldr-sub">Positive ΔNTC% (REV) means the recovered-demand policy had the lower Normalized Total Cost in this scenario. {fmt_pct(srow.share_series_rev_positive)} of store-SKUs have a positive individual REV. {ui.esc(ui.ECON_LABEL)}</div></div>""")
ui.callout(st, "<b>How to read Regime B.</b> On stockout days, the evaluation demand is the same recovered estimate that feeds the recovered pipeline, "
               "so these values lean optimistic. The controlled known-demand test (Regime A) is in the Scenario Lab.", "warn")

ui.section(st, "The inventory trade-off", "Higher availability vs higher spoilage exposure",
           "Each pair of points is one cost ratio: the raw policy (slate) and the recovered policy (teal) under the same conditions.")
t = runs[(runs.regime == "B") & (runs.window_name == window) & (runs.intensity == "NONE") & (runs.lead_time == lead) & (runs.shelf_life == shelf)]
fig = go.Figure()
for rt in sorted(t.cost_ratio.unique()):
    p = t[t.cost_ratio == rt].set_index("pipeline")
    if {"raw", "recovered"} <= set(p.index):
        fig.add_annotation(x=p.loc["recovered", "spoilage_rate"], y=p.loc["recovered", "fill_rate"], ax=p.loc["raw", "spoilage_rate"],
                           ay=p.loc["raw", "fill_rate"], xref="x", yref="y", axref="x", ayref="y", showarrow=True, arrowhead=3, arrowsize=1,
                           arrowwidth=1.4, arrowcolor="#94A3B8", text="")
for pname in ("raw", "recovered"):
    g = t[t.pipeline == pname].sort_values("cost_ratio")
    fig.add_scatter(x=g.spoilage_rate, y=g.fill_rate, mode="markers+text", name=ui.PIPE_LABEL[pname], text=[f"Cu/Co {x:g}" for x in g.cost_ratio],
                    textposition="top center", textfont=dict(size=10, color=ui.PIPE_COLOR[pname]),
                    marker=dict(size=[16 if x == ratio else 10 for x in g.cost_ratio], color=ui.PIPE_COLOR[pname], line=dict(color="white", width=1.5)),
                    hovertemplate="spoilage %{x:.2%}<br>fill rate %{y:.1%}<extra>" + ui.PIPE_LABEL[pname] + "</extra>")
fig.update_xaxes(title="spoilage rate (share of received stock expiring)", tickformat=".1%")
fig.update_yaxes(title="fill rate (share of demand served)", tickformat=".0%")
dfill = rr.loc["recovered", "fill_rate"] - rr.loc["raw", "fill_rate"]
dsp = rr.loc["recovered", "spoilage_rate"] - rr.loc["raw", "spoilage_rate"]
ui.chart(st, ui.style_fig(fig, f"At Cu/Co {ratio:g}, recovered ordering changes fill rate by {dfill * 100:+.1f} pp and spoilage by {dsp * 100:+.2f} pp", 420))
ui.compares(st, [
    {"label": "Lost-sales rate", "raw": fmt_pct(rr.loc["raw", "lost_sales_rate"]), "rec": fmt_pct(rr.loc["recovered", "lost_sales_rate"]),
     "chip": ui.delta_chip(rr.loc["raw", "lost_sales_rate"], rr.loc["recovered", "lost_sales_rate"], "lower")},
    {"label": "Spoilage rate", "raw": fmt_pct(rr.loc["raw", "spoilage_rate"], 2), "rec": fmt_pct(rr.loc["recovered", "spoilage_rate"], 2), "term": "Spoilage rate",
     "chip": ui.delta_chip(rr.loc["raw", "spoilage_rate"], rr.loc["recovered", "spoilage_rate"], "lower", digits=2)},
    {"label": "Inventory exposure", "raw": fmt_num(rr.loc["raw", "inventory_exposure"], 3), "rec": fmt_num(rr.loc["recovered", "inventory_exposure"], 3),
     "chip": ui.delta_chip(rr.loc["raw", "inventory_exposure"], rr.loc["recovered", "inventory_exposure"], "lower", kind="num", digits=3),
     "meaning": "Mean end-of-day stock per store-SKU (normalized units)."},
    {"label": "Mean daily order", "raw": fmt_num(rr.loc["raw", "mean_daily_order"], 3), "rec": fmt_num(rr.loc["recovered", "mean_daily_order"], 3), "term": "Order divergence",
     "chip": f'<span class="ldr-chip c-rec">{srow.rel_total_order_diff * 100:+.1f}% order volume</span>',
     "meaning": f"{fmt_pct(srow.share_decisions_material_order_change)} of daily orders differ materially."},
])

w0, w1 = whatif.WINDOWS[window]
ui.section(st, "What happens after the order?", "Day-by-day outcome for one store-SKU",
           f"Seven unscored warm-up days, then the scored days {w0 + 7}–{w1} of the {'external-holdout' if window == 'external' else 'internal-test'} window. "
           "A new order is placed every day. Both policies face exactly the same demand.")
if lead != 1:
    ui.callout(st, "The day-by-day view uses next-day delivery (lead time 1). Lead time 2 results appear in the portfolio figures above.", "neutral")
store, prod, row = ui.series_selector(st, ss, key="dv")
wi = repo.whatif_series(store, prod)
if not whatif.covers(wi, window):
    ui.empty_state(st, "Simulation inputs are unavailable for this store-SKU")
else:
    res = {p: whatif.run(wi, p, ratio, shelf, window=window) for p in ("raw", "recovered")}
    tabs = st.tabs(["Recovered-demand policy", "Raw-sales policy"])
    for tab, p in zip(tabs, ("recovered", "raw")):
        tr = res[p]["trajectory"]
        fig = go.Figure()
        fig.add_vrect(x0=w0 - .5, x1=w0 + 6.5, fillcolor="#F1F5F9", opacity=.6, line_width=0, annotation_text="warm-up (not scored)",
                      annotation_position="top left", annotation_font_size=10)
        fig.add_bar(x=tr.day, y=tr.sales, name="Sales", marker_color=ui.PIPE_COLOR[p])
        fig.add_bar(x=tr.day, y=tr.lost, name="Lost sales", marker_color=ui.C["warn"])
        fig.add_bar(x=tr.day, y=tr.spoilage, name="Spoilage", marker_color=ui.C["neg"])
        fig.add_scatter(x=tr.day, y=tr.demand, name="Demand", mode="lines+markers", line=dict(color=ui.C["text"], width=2, dash="dot"))
        fig.add_scatter(x=tr.day, y=tr.end_on_hand, name="Ending inventory", mode="lines", line=dict(color="#94A3B8", width=2))
        fig.update_layout(barmode="stack")
        fig.update_xaxes(title=f"day ({w0 + 7}–{w1} scored)", dtick=1)
        fig.update_yaxes(title="units (normalized)")
        tot = res[p]["totals"]
        ui.chart(tab, ui.style_fig(fig, f"{ui.PIPE_LABEL[p]}: fill rate {fmt_pct(tot['fill_rate'])}, NTC {fmt_num(tot['ntc_normalized'], 3)}", 380))
    a, b = res["raw"]["totals"], res["recovered"]["totals"]
    ui.compares(st, [
        {"label": "Lost sales (scored days)", "raw": fmt_num(a["lost"]), "rec": fmt_num(b["lost"]), "chip": ui.delta_chip(a["lost"], b["lost"], "lower", kind="num")},
        {"label": "Spoilage (scored days)", "raw": fmt_num(a["spoilage"]), "rec": fmt_num(b["spoilage"]), "chip": ui.delta_chip(a["spoilage"], b["spoilage"], "lower", kind="num")},
        {"label": "Fill rate", "raw": fmt_pct(a["fill_rate"]), "rec": fmt_pct(b["fill_rate"]), "chip": ui.delta_chip(a["fill_rate"], b["fill_rate"], "higher")},
        {"label": "Normalized Total Cost", "raw": fmt_num(a["ntc_normalized"], 3), "rec": fmt_num(b["ntc_normalized"], 3), "term": "NTC",
         "chip": ui.delta_chip(a["ntc_normalized"], b["ntc_normalized"], "lower", kind="num", digits=3)},
    ])
    with st.expander("Exact daily values"):
        tbl = pd.concat([res[p]["trajectory"].assign(policy=ui.PIPE_LABEL[p]) for p in ("raw", "recovered")])
        st.dataframe(tbl[["policy", "day", "demand", "received", "sales", "lost", "spoilage", "end_on_hand", "order_up_to", "inventory_position", "order_placed",
                          "scored"]].round(3),
                     hide_index=True, width="stretch")

with st.expander("How the simulation works (technical)"):
    st.markdown(
        "- **Daily cycle:** receive arrivals → FEFO issue → demand → sales = min(demand, available stock) → lost sales = demand − sales → "
        "ageing → expiry (spoilage) → end-of-day stock → place the next order.\n"
        "- **Order rule (Newsvendor):** order-up-to level = the forecast quantile at CR = Cu/(Cu+Co); order = max(0, level − stock on hand − on order).\n"
        "- **Shelf life S:** a batch received on day t can be sold on days t…t+S−1. **Lead time:** order at end of day, delivery next morning.\n"
        "- **Start:** zero stock and nothing on order, with a 7-day unscored warm-up. Both policies use identical demand, conditions and initial state.\n"
        "- **Regime B demand:** observed on stockout-free days, recovered on stockout days (reconstructed, not ground truth).")

ui.story(st,
         insight=f"Under Cu/Co {ratio:g} and a {shelf}-day shelf life, the recovered signal changes the order and moves fill rate "
                 f"{fmt_pct(rr.loc['raw', 'fill_rate'])} → {fmt_pct(rr.loc['recovered', 'fill_rate'])} with REV {fmt_pct(srow.rev, signed=True)}.",
         evidence=f"Lost-sales rate {fmt_pct(rr.loc['raw', 'lost_sales_rate'])} → {fmt_pct(rr.loc['recovered', 'lost_sales_rate'])}; spoilage rate "
                  f"{fmt_pct(rr.loc['raw', 'spoilage_rate'], 2)} → {fmt_pct(rr.loc['recovered', 'spoilage_rate'], 2)}.",
         why="A higher, unbiased demand signal buys availability, and pays for it with spoilage exposure. Which effect wins depends on costs and shelf life.",
         implication="Test the conditions that match your business in the Scenario Lab before adopting recovered-demand ordering. "
                     "The daily ordering ledger and the full result matrix are in 11 Ordering & Final Results.")
ui.next_step(st, "views/06_scenario_lab.py", "Next: 06  Scenario Lab. When does recovery create value?")
