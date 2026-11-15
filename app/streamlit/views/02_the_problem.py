import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app import ui  # noqa: E402
from ldr.app.data import Repository, research_reports  # noqa: E402
from ldr.app.ui import fmt_pct  # noqa: E402

repo = Repository()
R = research_reports()
ss = repo.table("store_skus")
prof = R.get("profile", {})
h = prof.get("hourly", {})

ui.page_header(st, "Story", "02", "The Problem", "Why are observed sales not always true demand?",
               "When a product is unavailable, the sales record stops at the available stock. Everything a customer would have bought "
               "beyond that point disappears from the data that forecasts and orders are built on.")

ui.section(st, "The business problem", "The system records sales. The customer brought demand.")
c1, c2 = st.columns([1.05, 1], gap="large")
with c1:
    ui.render(st, f"""<div class="ldr-grid two" style="margin-top:0">
    <div class="ldr-card"><div class="ldr-crumb" style="color:#64748B">What the system observes</div>
    <div style="font-size:1.35rem;font-weight:750;color:#64748B">Sales</div>
    <div class="ldr-sub" style="margin-top:.35rem">Units actually sold. Capped by what was on the shelf.</div></div>
    <div class="ldr-card"><div class="ldr-crumb" style="color:#0F766E">What the customer wanted</div>
    <div style="font-size:1.35rem;font-weight:750;color:#0F766E">{ui.tip('Latent demand')}</div>
    <div class="ldr-sub" style="margin-top:.35rem">Units customers would have bought had stock been available.</div></div></div>
    <div class="ldr-card" style="margin-top:14px;text-align:center"><div class="ldr-crumb">The censoring mechanism</div>
    <div style="font-size:1.45rem;font-weight:750;color:#0F172A;letter-spacing:-.01em">Sales = min(<span style="color:#0F766E">Demand</span>, <span style="color:#64748B">Available stock</span>)</div>
    <div class="ldr-sub" style="margin:.4rem auto 0">Once stock runs out, the recorded number stops growing, however many customers arrive.</div></div>""")
with c2:
    # conceptual illustration (not data): demand above the stock line is hidden from the sales record
    demand = [3, 4, 6, 7, 5, 8, 9]
    stock = 6
    fig = go.Figure()
    fig.add_bar(x=list(range(1, 8)), y=[min(v, stock) for v in demand], name="Recorded sales", marker_color=ui.C["raw_soft"])
    fig.add_bar(x=list(range(1, 8)), y=[max(v - stock, 0) for v in demand], name="Hidden demand", marker_color=ui.C["warn"], opacity=.75)
    fig.add_hline(y=stock, line=dict(color=ui.C["text"], dash="dash", width=1.5), annotation_text="available stock", annotation_position="top left")
    fig.update_layout(barmode="stack")
    fig.update_xaxes(title="period (illustrative)")
    fig.update_yaxes(title="units", showticklabels=False)
    ui.chart(st, ui.style_fig(fig, "Illustration: when demand exceeds stock, the excess goes unrecorded", 300))

ui.section(st, "Evidence from FreshRetailNet-50K", "How often, and when, does the record go blind?")
vd, od = h.get("valid_days", {}), h.get("observable_days_window", {})
pop_obs = od.get("train_file", 0) / vd["train_file"] if vd.get("train_file") else float("nan")
cens = float(ss.censored_days_0_89.sum() / (len(ss) * 90)) if len(ss) else float("nan")
ui.kpis(st, [
    {"label": "Fully visible days (population)", "value": fmt_pct(pop_obs), "tone": "raw",
     "meaning": "Share of the 4.5M store-SKU-days in the 90-day training file (days 0–89) with no stockout during 06:00–21:59. On every other day, demand is partly hidden."},
    {"label": "Censored days (cohort)", "value": fmt_pct(cens), "tone": "warn", "term": "Censoring",
     "meaning": "Cohort store-SKU-days with at least one daytime stockout hour."},
    {"label": "High stockout-intensity series", "value": fmt_pct(float((ss.stockout_tier == 'High').mean())), "tone": "neg",
     "meaning": "Share of cohort series in the highest natural-break tier of stockout hours."},
    {"label": "Mean demand visibility", "value": f"{ss.dvs.mean():.1f}", "tone": "rec", "term": "DVS",
     "meaning": "Average share of trading hours in stock (0–100)."},
])

if h.get("stockout_rate_by_hour") and h.get("trn_mean_sales_by_hour_instock"):
    hours = pd.DataFrame({"hour": range(24), "stockout": h["stockout_rate_by_hour"]["train_file"], "demand": h["trn_mean_sales_by_hour_instock"]})
    day = hours[(hours.hour >= 6) & (hours.hour <= 21)]
    peak_d = int(day.loc[day.demand.idxmax(), "hour"])
    peak_s = int(day.loc[day.stockout.idxmax(), "hour"])
    fig = go.Figure()
    fig.add_bar(x=hours.hour, y=hours.demand, name="Mean sales when in stock", marker_color=ui.C["rec_soft"], yaxis="y")
    fig.add_scatter(x=hours.hour, y=hours.stockout, name="Share of store-SKUs out of stock", mode="lines+markers",
                    line=dict(color=ui.C["warn"], width=3), yaxis="y2")
    fig.add_vrect(x0=5.5, x1=21.5, fillcolor="#F0FDFA", opacity=.35, line_width=0, annotation_text="trading window 06:00–21:59",
                  annotation_position="top left", annotation_font_size=11)
    fig.update_layout(yaxis=dict(title="mean hourly sales (normalized)"), yaxis2=dict(title="out-of-stock share", overlaying="y", side="right",
                                                                                      tickformat=".0%", showgrid=False))
    fig.update_xaxes(title="hour of day", dtick=2)
    ui.chart(st, ui.style_fig(fig, f"Demand peaks around {peak_d:02d}:00; stockouts keep building until {peak_s:02d}:00", 380))
else:
    ui.empty_state(st, "Hourly stockout profile unavailable", "The population profiling report was not found.")

ui.section(st, "Where is demand least visible?", "Visibility by product volume and stockout intensity",
           "Average Demand Visibility Score for each segment of the cohort. Lower means a larger share of the planning signal is hidden.")
g = ss.groupby(["volume_tier", "stockout_tier"]).agg(dvs=("dvs", "mean"), n=("dvs", "size")).reset_index()
g["stockout_tier"] = pd.Categorical(g.stockout_tier, ["Low", "Medium", "High"], ordered=True)
hm = g.pivot_table(index="volume_tier", columns="stockout_tier", values="dvs", observed=False)
cnt = g.pivot_table(index="volume_tier", columns="stockout_tier", values="n", observed=False)
text = [[f"DVS {hm.iloc[i, j]:.0f} · {int(cnt.iloc[i, j])} SKUs" if hm.iloc[i, j] == hm.iloc[i, j] else "" for j in range(hm.shape[1])]
        for i in range(hm.shape[0])]
fig = go.Figure(go.Heatmap(z=hm.values, x=[f"{c} stockout" for c in hm.columns], y=[f"Volume tier {i}" for i in hm.index], text=text,
                           texttemplate="%{text}", textfont=dict(color="#0F172A", size=12),
                           colorscale=[[0, "#FDE68A"], [0.5, "#E6FAF6"], [1, "#5EEAD4"]], showscale=False,
                           hovertemplate="%{y} · %{x}<br>mean DVS %{z:.1f}<extra></extra>"))
fig.update_yaxes(autorange="reversed")
every = bool(hm.shape[1] > 1 and (hm.iloc[:, -1] < hm.iloc[:, 0]).all())
ui.chart(st, ui.style_fig(fig, "Demand is least visible for high-stockout series in every volume tier" if every
                          else "Demand visibility by volume tier and stockout intensity", 300, legend_top=False))

with st.expander("Population vs cohort: is the cohort representative?"):
    rep = repo.table("cohort_representativeness")
    dims = {"volume_tier": "Volume tier", "stockout_tier": "Stockout intensity", "city_id": "City", "first_category_id": "Category"}
    dim = st.segmented_control("Dimension", list(dims), format_func=dims.get, default="volume_tier", key="rep_dim") or "volume_tier"
    d = rep[rep.dimension == dim].melt(id_vars=["level"], value_vars=["population_share", "cohort_share"], var_name="group", value_name="share")
    d["group"] = d.group.map({"population_share": "Population (50,000)", "cohort_share": "Frozen cohort"})
    fig = px.bar(d, x="level", y="share", color="group", barmode="group", color_discrete_map={"Population (50,000)": ui.C["raw_soft"], "Frozen cohort": ui.C["rec"]})
    ui.chart(st, ui.style_fig(fig, f"Cohort mirrors the population by {dims[dim].lower()}", 320, pct_y=True))
    r = R.get("representativeness", {})
    if r:
        st.caption("Total variation distance: " + ", ".join(f"{dims.get(k, k)} {v:.3f}" for k, v in r["tvd"].items()) +
                   " · standardized mean difference: " + ", ".join(f"{k.replace('_', ' ')} {v:+.3f}" for k, v in r["smd"].items()) +
                   " · acceptance criteria: TVD ≤ 0.05, |SMD| ≤ 0.10.")
    sz = pd.DataFrame([{"Candidate size": s["n"], "Meets all criteria": "Yes" if s["passes"] else "No", "Max |SMD|": round(s["max_abs_smd"], 4),
                        "Max TVD": round(s["max_tvd"], 4), "Smallest tier cell": s["min_cell"]} for s in R.get("size_selection", [])])
    if len(sz):
        st.dataframe(sz, hide_index=True, width="stretch")
        st.caption("Rule fixed in advance: the smallest candidate meeting every criterion is chosen. Model results played no part.")

with st.expander("How volume and stockout tiers are defined"):
    thr = R.get("cohort", {}).get("config", {}).get("tiers", {})
    if thr:
        st.markdown(f"- **Volume tiers (ABC):** series ranked by TRAIN-period sales; A = the series making up the first 80% of volume, B = the next 15%, C = the long tail "
                    f"(A ≥ {thr['volume']['A_min_volume']:.1f}, B ≥ {thr['volume']['B_min_volume']:.1f} normalized units).\n"
                    f"- **Stockout intensity:** natural breaks in the share of trading hours out of stock (breaks at "
                    f"{', '.join(f'{b:.1%}' for b in thr['stockout']['breaks'])}). These are not equal thirds.")

ui.story(st,
         insight=f"Recorded sales are an incomplete demand signal. {fmt_pct(cens)} of store-SKU-days in the cohort were censored by a stockout.",
         evidence=f"Only {fmt_pct(pop_obs)} of store-SKU-days in the population's 90-day training file (days 0–89) were fully visible, and visibility is lowest where stockouts are frequent.",
         why="Forecasts trained on censored sales learn the stockout pattern instead of the demand pattern, and under-order the products that sell out.",
         implication="Before trusting a sales-based forecast, check how visible demand was. Low-visibility store-SKUs need a recovered demand signal.")
ui.next_step(st, "views/03_demand_recovery.py", "Next: 03  Demand Recovery. How much demand can we recover?")
