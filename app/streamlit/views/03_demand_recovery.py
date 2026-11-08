import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app import story as S  # noqa: E402
from ldr.app import ui  # noqa: E402
from ldr.app.data import Repository, research_reports  # noqa: E402
from ldr.app.ui import fmt_pct  # noqa: E402
from ldr.recovery.conformal import CONFIDENCE_EXPLANATION  # noqa: E402

repo = Repository()
R = research_reports()
F = S.collect(repo, R)
ss = repo.table("store_skus")
NAMES = {"seasonal_profile": "Seasonal profile", "tobit": "Tobit censored regression", "gbm": "Gradient-boosted model"}
DESC = {"seasonal_profile": "Each store-SKU's own in-stock hourly and weekday pattern, learned from the training period only.",
        "tobit": "A statistical model that treats stockout hours as censored observations (demand ≥ sales).",
        "gbm": "A LightGBM model trained only on in-stock hours, using calendar, price, weather and same-day context."}

ui.page_header(st, "Story", "03", "Demand Recovery", "How much demand was hidden by stockouts?",
               "Recovering the demand signal is only useful if the estimate is accurate and unbiased enough to drive orders. Accuracy is "
               "measured where the truth is known, by deliberately hiding demand that was actually observed.")

if not F["method"]:
    ui.empty_state(st, "Recovery results are unavailable", "No validated recovery report was found.")
    st.stop()

ui.kpis(st, [
    {"label": "Demand hidden by stockouts", "value": f"+{fmt_pct(F['hidden_share'])}", "tone": "rec", "term": "Latent demand",
     "meaning": "Recovered demand above recorded sales across the cohort (days 0–89)."},
    {"label": "Recovery error", "value": fmt_pct(F["rec_wape"]), "tone": "rec", "term": "WAPE",
     "meaning": "Daily error on hidden-but-known demand in the final controlled test (seed 3000)."},
    {"label": "Recovery bias", "value": fmt_pct(F["rec_wpe"], signed=True), "tone": "pos" if abs(F["rec_wpe"]) < .05 else "warn", "term": "WPE",
     "meaning": "Systematic over- or under-estimation. Near zero is what ordering needs."},
    {"label": "90% interval coverage", "value": fmt_pct(F["coverage"]), "tone": "warn",
     "meaning": "Share of test days whose true demand fell inside the recovery interval (nominal 90%)."},
])

dt = repo.daily_totals()
if len(dt):
    dt = dt.sort_values("day")
    fig = go.Figure()
    seg = [(0, 55, "Train"), (56, 69, "Validation"), (70, 89, "Internal test"), (90, 96, "External holdout")]
    for a, b, lab in seg:
        sub = dt[(dt.day >= a) & (dt.day <= b)]
        if len(sub):
            fig.add_vrect(x0=sub.date.min(), x1=sub.date.max(), fillcolor="#F1F5F9" if lab != "External holdout" else "#F0FDFA",
                          opacity=.5, line_width=0, annotation_text=lab, annotation_position="top left", annotation_font_size=10)
    fig.add_scatter(x=dt.date, y=dt.recovered, name="Recovered demand", line=dict(color=ui.C["rec"], width=2.6))
    fig.add_scatter(x=dt.date, y=dt.observed, name="Recorded sales", line=dict(color=ui.C["raw"], width=2))
    fig.update_yaxes(title="daily demand, cohort total (normalized)")
    d89 = dt[dt.day <= 89]
    gap = float(d89.recovered.sum() / d89.observed.sum() - 1)
    ui.chart(st, ui.style_fig(fig, f"Across the cohort, recovered demand runs {fmt_pct(gap)} above recorded sales (days 0–89)", 380))

ui.section(st, "Three recovery methods", "Which estimate can the business trust?",
           "All three were tested the same way. The method used downstream was chosen on validation data before any test result was seen: "
           "<b>lowest validation daily error</b>.")
cards = []
for i, (m, v) in enumerate(F["methods"].items()):
    sel = m == F["method"]
    tone = "rec" if sel else "raw"
    head = ui.badge("SELECTED", "rec") if sel else ui.badge("TESTED", "neutral")
    bias_tone = "c-pos" if abs(v["wpe"]) < .05 else ("c-warn" if abs(v["wpe"]) < .2 else "c-neg")
    cards.append(f"""<div class="ldr-card ldr-kpi t-{tone} ldr-anim d{i + 1}"><div style="display:flex;justify-content:space-between;align-items:center">
    <div style="font-weight:700;color:#0F172A">{ui.esc(NAMES.get(m, m))}</div>{head}</div>
    <div class="m" style="margin:.35rem 0 .7rem">{ui.esc(DESC.get(m, ''))}</div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
    <div><div class="l">Error {ui.info('WAPE')}</div><div style="font-size:1.25rem;font-weight:750;color:#0F172A">{fmt_pct(v['wape'])}</div></div>
    <div><div class="l">Bias {ui.info('WPE')}</div><div style="margin-top:.3rem"><span class="ldr-chip {bias_tone}">{fmt_pct(v['wpe'], signed=True)}</span></div></div>
    <div><div class="l">Decoupling {ui.info('rho_DS')}</div><div style="font-size:1.05rem;font-weight:650;color:#334155">{v['rho']:+.2f}</div></div>
    <div><div class="l">Coverage</div><div style="font-size:1.05rem;font-weight:650;color:#334155">{fmt_pct(v['cov'])}</div></div></div></div>""")
ui.render(st, '<div class="ldr-grid">' + "".join(cards) + "</div>")
over = [NAMES[m] for m, v in F["methods"].items() if m != F["method"] and v["wpe"] > .2]
if over:
    ui.callout(st, f"<b>Why not the more complex models?</b> {' and '.join(over)} over-estimate hidden demand in the controlled test. "
                   "On real stockout days, demand in the remaining in-stock hours is genuinely higher, because stockouts happen when demand is high, "
                   "and the models learn that coupling. Controlled hiding is independent of demand, so the coupling does not carry over. "
                   "The validation protocol, fixed in advance, favours the method that stays unbiased.", "neutral")

ui.section(st, "Uncertainty", "How confident is each recovered estimate?",
           f"Every recovered day has a 90% interval calibrated on validation data only. Store-SKUs are graded by interval width relative to the estimate. "
           f"{ui.tip('Recovery Confidence', 'How is confidence graded?')}")
cc = F["conf_counts"] or {}
order = ["HIGH", "MEDIUM", "LOW", "NOT_NEEDED"]
labels = {"HIGH": "High", "MEDIUM": "Medium", "LOW": "Low", "NOT_NEEDED": "Not needed (fully observed)"}
colors = {"HIGH": ui.C["pos"], "MEDIUM": ui.C["warn"], "LOW": ui.C["neg"], "NOT_NEEDED": ui.C["raw_soft"]}
if cc:
    tot = sum(cc.values())
    fig = go.Figure()
    for k in order:
        if k in cc:
            fig.add_bar(y=["Store-SKUs"], x=[cc[k]], name=labels[k], orientation="h", marker_color=colors[k],
                        hovertemplate=f"{labels[k]}: {cc[k]:,} ({cc[k] / tot:.0%})<extra></extra>")
    fig.update_layout(barmode="stack", showlegend=False, bargap=0)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    ui.chart(st, ui.style_fig(fig, f"{cc.get('HIGH', 0) / tot:.0%} of store-SKUs have high recovery confidence; {cc.get('LOW', 0) / tot:.0%} need caution",
                              90, legend_top=False))
    ui.render(st, '<div class="ldr-legend">' + "".join(
        f'<span><i class="ldr-dot" style="background:{colors[k]}"></i>{ui.esc(labels[k])}: <b style="color:#0F172A">{cc[k]:,}</b> ({cc[k] / tot:.0%})</span>'
        for k in order if k in cc) + "</div>")

ui.section(st, "Store-SKU view", "What did recovery change for one product in one store?")
store, prod, row = ui.series_selector(st, ss, key="rec")
d = repo.recovery_series(store, prod)
if not len(d):
    ui.empty_state(st, "No recovery data for this store-SKU")
else:
    fig = go.Figure()
    fig.add_scatter(x=d.date, y=d.recovered_upper, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=d.date, y=d.recovered_lower, fill="tonexty", fillcolor="rgba(217,119,6,.13)", mode="lines", line=dict(width=0), name="90% recovery interval")
    fig.add_scatter(x=d.date, y=d.recovered_seasonal, name="Recovered demand (selected)", line=dict(color=ui.C["rec"], width=2.6))
    fig.add_scatter(x=d.date, y=d.observed_sales, name="Recorded sales", line=dict(color=ui.C["raw"], width=1.8), mode="lines")
    fig.add_scatter(x=d.date, y=d.recovered_tobit, name="Tobit", line=dict(color="#94A3B8", width=1, dash="dot"), visible="legendonly")
    fig.add_scatter(x=d.date, y=d.recovered_gbm, name="GBM", line=dict(color="#94A3B8", width=1, dash="dash"), visible="legendonly")
    cdays = d[d.censored]
    fig.add_scatter(x=cdays.date, y=cdays.observed_sales, mode="markers", name="Stockout day", marker=dict(color=ui.C["warn"], size=7, symbol="diamond"))
    fig.update_yaxes(title="daily demand (normalized units)")
    ui.chart(st, ui.style_fig(fig, f"Store {store} · SKU {prod}: recovery fills the gaps left by {int(d.censored.sum())} stockout days across the {len(d)}-day record", 400))
    conf = row.recovery_confidence
    ui.render(st, f"""<div class="ldr-grid"><div class="ldr-card"><div class="ldr-crumb">Recovery confidence</div>
    <div style="margin:.3rem 0 .45rem">{ui.badge(conf.replace('_', ' '), ui.CONF_TONE.get(conf, 'neutral'))}</div>
    <div class="ldr-sub">{ui.esc(CONFIDENCE_EXPLANATION.get(conf, ''))}</div></div>
    {ui.kpi_html('Hidden demand, this item', fmt_pct(row.recovery_gap_share, signed=True), 'Recovered vs recorded sales, days 0–89.', 'rec')}
    {ui.kpi_html('Demand visibility', f'{row.dvs:.1f}', f'{int(row.dvs_instock_hours):,} of {int(row.dvs_valid_hours):,} trading hours in stock.', 'raw', 'DVS')}</div>""")

ui.story(st,
         insight=f"Stockouts hid {fmt_pct(F['hidden_share'])} of demand relative to recorded sales. The selected method reconstructs hidden demand with "
                 f"{fmt_pct(F['rec_wape'])} error and {fmt_pct(F['rec_wpe'], signed=True)} bias.",
         evidence=f"Decoupling score {F['rho_raw']:+.2f} → {F['rho_sel']:+.2f}; interval coverage {fmt_pct(F['coverage'])} against a 90% target.",
         why="An unbiased recovered signal stops the forecast from mistaking stockouts for weak demand.",
         implication="Use recovered demand as the planning signal, and treat LOW-confidence store-SKUs with caution or review.")

with st.expander("Technical detail: validation vs test, replications, selection rule"):
    rows = []
    for m in F["methods"]:
        v, t = R["recovery"]["validation"][m], R["recovery"]["internal_test"][m]
        rows.append({"Method": NAMES.get(m, m), "Validation daily WAPE": v["pooled"]["daily"]["wape"], "Validation daily WPE": v["pooled"]["daily"]["wpe"],
                     "WAPE spread across 5 replications (SD)": v["replication_sd"]["daily"]["wape"], "Test daily WAPE": t["daily"]["wape"],
                     "Test daily WPE": t["daily"]["wpe"], "Test hourly MAE": t["hourly"]["mae"], "rho_DS (days 0–89)": R["recovery"]["rho_ds"]["days_0_89"][m]["rho_ds"]})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                 column_config={c: st.column_config.NumberColumn(format="percent") for c in rows[0] if "WAPE" in c or "WPE" in c} if rows else None)
    st.caption(R.get("selection", {}).get("rule", "") + ". Masking seeds 2000–2004 (validation) and 3000 (final test). Hidden values are taken only from "
               "genuinely observed (stockout-free) days, using empirical stockout episodes.")
ui.next_step(st, "views/04_forecast_impact.py", "Next: 04  Forecast Impact. Does the recovered signal change the forecast?")
