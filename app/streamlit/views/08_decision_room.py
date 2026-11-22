import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app import ui, whatif  # noqa: E402
from ldr.app.data import REASON_MAX_CHARS, InvalidDecision, Repository  # noqa: E402
from ldr.app.ui import fmt_num, fmt_pct  # noqa: E402
from ldr.recovery.conformal import CONFIDENCE_EXPLANATION  # noqa: E402

repo = Repository()
meta = repo.metadata()
ss = repo.table("store_skus")
pi = repo.table("portfolio_indicators")

ui.page_header(st, "Decision", "08", "Decision Room", "What would I order, why, and what could happen?",
               f"Decision at the end of day 89 ({ui.esc(meta.get('decision_date', ''))}), delivered the next morning. Consequences are simulated over the "
               "external-holdout week with the same validated engine as the research.", crumb="Store-SKU")

ui.section(st, "1 · Select item", "Store, SKU and operating conditions")
with st.container(border=True):
    store, prod, row = ui.series_selector(st, ss, key="dr")
    a, b, c = st.columns([1.2, 1, 1.2])
    ratio = a.select_slider("Lost-sale cost vs spoilage cost (Cu/Co)", [0.25, 0.5, 1.0, 2.0, 4.0], value=1.0, key="dr_ratio",
                            help="Normalized costs: spoilage = 1, a lost sale = Cu/Co.")
    shelf = b.select_slider("Shelf life (days)", [1, 3, 5, 7], value=3, key="dr_shelf")
    pipeline = c.segmented_control("Demand signal used", ["recovered", "raw"], default="recovered", key="dr_signal",
                                   format_func=lambda p: "Recovered demand" if p == "recovered" else "Raw sales") or "recovered"

rec = repo.recovery_series(store, prod)
f = repo.forecast_series(store, prod)
dec = repo.decisions_series(store, prod)
wi = repo.whatif_series(store, prod)
d = dec[(dec.cost_ratio == ratio) & (dec.shelf_life == shelf)]
if not len(d) or not whatif.covers(wi, "external"):
    ui.empty_state(st, "No decision data for this store-SKU and condition")
    st.stop()
d = d.iloc[0]
risk = pi[(pi.store_id == store) & (pi.product_id == prod)]
risk = risk.iloc[0] if len(risk) else None

c2, c3 = st.columns(2, gap="large")
with c2:
    ui.section(st, "2 · Demand signal", "Recorded sales vs recovered demand (last 28 days)")
    r = rec[rec.day.between(62, 89)]
    fig = go.Figure()
    fig.add_scatter(x=r.date, y=r.recovered_seasonal, name="Recovered demand", line=dict(color=ui.C["rec"], width=2.6))
    fig.add_scatter(x=r.date, y=r.observed_sales, name="Recorded sales", line=dict(color=ui.C["raw"], width=1.8))
    cd = r[r.censored]
    fig.add_scatter(x=cd.date, y=cd.observed_sales, mode="markers", name="Stockout day", marker=dict(color=ui.C["warn"], size=7, symbol="diamond"))
    ui.chart(st, ui.style_fig(fig, f"{int(r.censored.sum())} of {len(r)} recent days had a stockout", 300))
with c3:
    ui.section(st, "3 · Forecast", "Seven-day forecast from day 89")
    g = f[f.origin_day == f.origin_day.max()].sort_values("horizon") if len(f) else f
    if len(g):
        x = [f"T+{v}" for v in g.horizon]
        fig = go.Figure()
        for p, fill in (("raw", "rgba(100,116,139,.14)"), ("recovered", "rgba(15,118,110,.14)")):
            fig.add_scatter(x=x, y=g[f"{p}_q90"], mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip")
            fig.add_scatter(x=x, y=g[f"{p}_q10"], fill="tonexty", fillcolor=fill, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip")
            fig.add_scatter(x=x, y=g[f"{p}_q50"], name=ui.PIPE_LABEL[p], line=dict(color=ui.PIPE_COLOR[p], width=2.6), mode="lines+markers")
        ui.chart(st, ui.style_fig(fig, f"Next-day median: raw {fmt_num(g.raw_q50.iloc[0])} vs recovered {fmt_num(g.recovered_q50.iloc[0])}", 300))
    else:
        ui.empty_state(st, "Forecast data is unavailable for this store-SKU")

ui.section(st, "4 · Recommendation", "What each demand signal would order")
chg = bool(d.material_order_change)
ui.compares(st, [{"label": "Recommended order (units, normalized)", "raw": fmt_num(d.recommended_order_raw), "rec": fmt_num(d.recommended_order_recovered),
                  "chip": f'<span class="ldr-chip {"c-rec" if chg else "c-neutral"}">{"material change" if chg else "no material change"}</span>',
                  "meaning": "Material = differs by ≥ 10% or ≥ 1 unit."},
                 {"label": "Order-up-to level", "raw": fmt_num(d.order_up_to_raw), "rec": fmt_num(d.order_up_to_recovered),
                  "meaning": f"Forecast quantile at critical ratio {d.critical_ratio:.2f}.", "term": "Critical Ratio"}])

ui.section(st, "5 · Why this order?", f"The {('recovered-demand' if pipeline == 'recovered' else 'raw-sales')} recommendation, factor by factor")
facts = [
    ("Current on-hand", fmt_num(d[f"on_hand_{pipeline}"]), "Usable stock carried into tomorrow after tonight's expiry."),
    ("Outstanding inventory", fmt_num(d[f"outstanding_{pipeline}"]), "Nothing in transit under next-day delivery."),
    ("Forecast (median, next day)", fmt_num(d[f"forecast_q50_{pipeline}"]), "Most likely demand tomorrow."),
    ("Cost ratio Cu/Co", f"{ratio:g}", "How much worse a lost sale is than a spoiled unit."),
    ("Critical ratio", f"{d.critical_ratio:.2f}", "Share of demand outcomes the order should cover: Cu ÷ (Cu + Co)."),
    ("Order-up-to level", fmt_num(d[f"order_up_to_{pipeline}"]), "Forecast quantile at the critical ratio."),
    ("Lead time · shelf life", f"{ui.days(1)} · {ui.days(shelf)}", "Scenario assumptions, not observed facts."),
    ("Recommended order", fmt_num(d[f"recommended_order_{pipeline}"]), "max(0, order-up-to − on-hand − outstanding)."),
]
ui.render(st, '<div class="ldr-card" style="padding:6px 0"><table style="width:100%;border-collapse:collapse;font-size:.88rem">'
              '<tr style="color:#64748B;font-size:.7rem;letter-spacing:.1em;text-transform:uppercase"><td style="padding:10px 20px">Decision factor</td>'
              '<td style="padding:10px 12px">Value</td><td style="padding:10px 20px">Business interpretation</td></tr>'
              + "".join(f'<tr style="border-top:1px solid #E2E8F0"><td style="padding:10px 20px;font-weight:600;color:#0F172A">{ui.esc(k)}</td>'
                        f'<td style="padding:10px 12px;font-weight:700;color:{ui.PIPE_COLOR[pipeline]}">{ui.esc(v)}</td>'
                        f'<td style="padding:10px 20px;color:#334155">{ui.esc(t)}</td></tr>' for k, v, t in facts) + "</table></div>")

ui.section(st, "6 · Expected consequences", "Simulated outcome over the external-holdout week (normalized units)")
ui.compares(st, [
    {"label": "Lost sales", "raw": fmt_num(d.sim_lost_raw), "rec": fmt_num(d.sim_lost_recovered), "chip": ui.delta_chip(d.sim_lost_raw, d.sim_lost_recovered, "lower", kind="num")},
    {"label": "Spoilage", "raw": fmt_num(d.sim_spoilage_raw), "rec": fmt_num(d.sim_spoilage_recovered), "chip": ui.delta_chip(d.sim_spoilage_raw, d.sim_spoilage_recovered, "lower", kind="num")},
    {"label": "Fill rate", "raw": fmt_pct(d.sim_fill_rate_raw), "rec": fmt_pct(d.sim_fill_rate_recovered), "chip": ui.delta_chip(d.sim_fill_rate_raw, d.sim_fill_rate_recovered, "higher")},
    {"label": "Mismatch cost", "raw": fmt_num(d.sim_ntc_raw), "rec": fmt_num(d.sim_ntc_recovered), "term": "NTC",
     "chip": ui.delta_chip(d.sim_ntc_raw, d.sim_ntc_recovered, "lower", kind="num"),
     "meaning": "Cu × lost sales + spoilage for this item over the week (the numerator of NTC)."},
])

ui.section(st, "7 · Risk", "How much should this recommendation be trusted?")
conf = row.recovery_confidence
drivers = (risk.dri_drivers if risk is not None else "none")
chips = "".join(f'<span class="ldr-chip c-warn" style="margin:3px 6px 0 0">{ui.esc(x.strip())}</span>' for x in drivers.split(";") if x.strip() and drivers != "none") \
    or '<span class="ldr-chip c-pos">no risk drivers</span>'
ui.render(st, f"""<div class="ldr-grid two"><div class="ldr-card"><div class="ldr-crumb">Recovery confidence {ui.info('Recovery Confidence')}</div>
<div style="margin:.35rem 0 .45rem">{ui.badge(conf.replace('_', ' '), ui.CONF_TONE.get(conf, 'neutral'))}</div>
<div class="ldr-sub">{ui.esc(CONFIDENCE_EXPLANATION.get(conf, ''))}</div></div>
<div class="ldr-card"><div class="ldr-crumb">Decision risk {ui.info('Decision Risk')}</div>
<div style="margin:.35rem 0 .45rem">{ui.badge(risk.dri_level if risk is not None else 'NA', ui.RISK_TONE.get(risk.dri_level if risk is not None else '', 'neutral'))}</div>
<div>{chips}</div></div></div>""")

ui.section(st, "8 · Manager override", "Test a different order quantity")
base = whatif.run(wi, pipeline, ratio, shelf)
rec_q = base["totals"]["recommended_order"]
choice = st.radio("Order to evaluate", ["Recommended", "+10%", "-10%", "Custom"], horizontal=True, key="dr_choice")
q = {"Recommended": rec_q, "+10%": rec_q * 1.1, "-10%": rec_q * 0.9}.get(choice)
if choice == "Custom":
    q = st.number_input("Custom order quantity (normalized units)", min_value=0.0, value=float(round(rec_q, 2)), step=0.1, key="dr_custom")
ui.callout(st, "<b>Why an override may not change the weekly outcome proportionally.</b> The override changes only today's order (the day-89 decision). "
               "Those extra or missing units change tomorrow's inventory position, and the rolling policy sets each following order from that "
               "position, so the next recommendation can offset the difference. A +10% override therefore does not necessarily produce a "
               "proportional change in later lost sales, spoilage or cost. This is the expected behaviour of a rolling replenishment policy, not an error.",
           "neutral")
res = whatif.compare(wi, pipeline, ratio, shelf, float(q))
o, bt = res["override"]["totals"], res["recommended"]["totals"]

ui.section(st, "9 · Consequence simulation", f"Order {fmt_num(q)} vs recommended {fmt_num(rec_q)}")
ui.render(st, '<div class="ldr-grid">'
              + ui.kpi_html("Lost sales", fmt_num(o["lost"]), ui.delta_chip(bt["lost"], o["lost"], "lower", kind="num") + " vs recommended", "warn")
              + ui.kpi_html("Spoilage", fmt_num(o["spoilage"]), ui.delta_chip(bt["spoilage"], o["spoilage"], "lower", kind="num") + " vs recommended", "neg")
              + ui.kpi_html("Fill rate", fmt_pct(o["fill_rate"]), ui.delta_chip(bt["fill_rate"], o["fill_rate"], "higher") + " vs recommended", "pos")
              + ui.kpi_html("Mismatch cost", fmt_num(o["ntc"]), ui.delta_chip(bt["ntc"], o["ntc"], "lower", kind="num") + " vs recommended", "rec", "NTC")
              + "</div>")
tr = res["override"]["trajectory"]
tr = tr[tr.scored]
fig = go.Figure()
fig.add_bar(x=tr.day, y=tr.sales, name="Sales", marker_color=ui.PIPE_COLOR[pipeline])
fig.add_bar(x=tr.day, y=tr.lost, name="Lost sales", marker_color=ui.C["warn"])
fig.add_bar(x=tr.day, y=tr.spoilage, name="Spoilage", marker_color=ui.C["neg"])
fig.add_scatter(x=tr.day, y=tr.end_on_hand, name="Ending inventory", line=dict(color="#94A3B8", width=2))
fig.update_layout(barmode="stack")
fig.update_xaxes(title="external-holdout day", dtick=1)
ui.chart(st, ui.style_fig(fig, "What happens over the week with this order", 300))

ui.section(st, "10 · Save decision", "Record the decision and its rationale")
reason = st.text_input("Reason for override (optional)", key="dr_reason", max_chars=REASON_MAX_CHARS)
if st.button("Save manager decision", type="primary", icon=":material/save:", key="dr_save"):
    payload = {"store_id": store, "product_id": prod, "decision_day": 89, "cost_ratio": ratio, "shelf_life": shelf, "lead_time": 1,
               "pipeline": pipeline, "recommended_order": float(rec_q), "override_order": float(q), "reason": (reason or "").strip() or None,
               "simulated_lost": o["lost"], "simulated_spoilage": o["spoilage"], "simulated_fill_rate": o["fill_rate"],
               "simulated_ntc": o["ntc"], "recommended_ntc": bt["ntc"]}
    problems = repo.validate_manager_decision(payload)
    did, err = None, False
    if not problems:
        try:
            did = repo.save_manager_decision(payload)
        except InvalidDecision as e:
            problems = e.problems
        except Exception:
            err = True  # never show driver messages: they can contain connection details
    if problems:
        st.error("The decision was not saved. " + " ".join(problems))
    elif did:
        st.success(f"Saved decision #{did} to Neon for store {store} · SKU {prod}: order {fmt_num(q)} (recommended {fmt_num(rec_q)}), "
                   f"Cu/Co {ratio:g}, shelf life {ui.days(shelf)}, {ui.PIPE_LABEL[pipeline].lower()}. Decision history updated.")
    elif err:
        st.error("The decision could not be saved right now. Nothing was recorded; please try again.")
    else:
        st.session_state.setdefault("local_decisions", []).append(payload)
        st.warning("Live database not configured: the decision is kept for this session only.")

# Decisions already saved for this store-SKU, read back from the database on every run (they survive refreshes and new sessions).
ui.render(st, f'<div class="ldr-crumb" style="margin-top:1rem">Saved decisions for store {store} · SKU {prod}</div>')
try:
    saved = repo.manager_decisions(store, prod) if repo.backend == "neon" else pd.DataFrame(
        [d for d in st.session_state.get("local_decisions", []) if d["store_id"] == store and d["product_id"] == prod])
except Exception:
    saved = None
    st.warning("Saved decisions could not be loaded right now.")
if saved is not None and len(saved):
    cols = [c for c in ("decision_id", "created_at", "cost_ratio", "shelf_life", "pipeline", "recommended_order", "override_order", "simulated_ntc",
                        "recommended_ntc", "reason") if c in saved.columns]
    st.dataframe(saved[cols].assign(**({"reason": saved.reason.fillna("—")} if "reason" in saved.columns else {})), hide_index=True, width="stretch",
                 column_config={"decision_id": st.column_config.NumberColumn("Decision #", format="%d"), "created_at": "Saved (UTC)", "cost_ratio": "Cu/Co",
                                "shelf_life": "Shelf life (days)", "pipeline": "Signal",
                                "recommended_order": st.column_config.NumberColumn("Recommended", format="%.2f"),
                                "override_order": st.column_config.NumberColumn("Decided", format="%.2f"),
                                "simulated_ntc": st.column_config.NumberColumn("Cost (decided)", format="%.2f"),
                                "recommended_ntc": st.column_config.NumberColumn("Cost (recommended)", format="%.2f"), "reason": "Reason"})
elif saved is not None:
    ui.render(st, '<div class="ldr-sub">No decision has been saved for this store-SKU yet.</div>')
ui.render(st, f'<div class="ldr-sub" style="margin-top:.4rem">{ui.esc(ui.ECON_LABEL)} Each save adds a new decision record (the log is append-only); '
              'all decisions and their history events appear in 10 Audit & Reproducibility.</div>')
