import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import numpy as np  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app import ui  # noqa: E402
from ldr.app.data import Repository  # noqa: E402
from ldr.app.ui import fmt_pct  # noqa: E402
from ldr.recovery.conformal import CONFIDENCE_EXPLANATION  # noqa: E402

repo = Repository()
meta = repo.metadata()
df = (repo.table("store_skus").merge(repo.table("stores"), on="store_id").merge(repo.table("skus"), on="product_id")
      .merge(repo.table("portfolio_indicators"), on=["store_id", "product_id"]))
FLAGS = {"flag_stockout_exposure": "Stockout exposure", "flag_recovered_gt_observed": "Recovered > observed demand",
         "flag_material_divergence": "Material forecast divergence", "flag_order_change": "Order changes materially",
         "flag_outcome_change": "Simulated outcome changes"}

ui.page_header(st, "Decision", "07", "Where Should We Act?", "Which store-SKUs should a manager look at first?",
               "Prioritisation uses explicit evidence flags and a rule-based decision risk. There is no composite score. "
               f"Economic impact refers to the reference scenario ({ui.esc(meta.get('default_scenario', ''))}).", crumb="Portfolio")

with st.container(border=True):
    ui.render(st, '<div class="ldr-crumb" style="margin-bottom:0">Refine the portfolio</div>')
    a, b, c, d = st.columns(4)
    f = df.copy()
    # (field, label, business order or None for numeric/alphabetical order, display labels or None). Options keep the stored
    # values, so filtering is unchanged; only the text shown and the option order differ (UAT DL-03).
    for col, (field, label, order, names) in zip((a, b, c, d), (
            ("city_id", "City", None, None), ("first_category_id", "Category", None, None),
            ("volume_tier", "Volume tier", ("A", "B", "C"), None), ("stockout_tier", "Stockout intensity", ui.STOCKOUT_ORDER, None))):
        vals = df[field].dropna().unique().tolist()
        chosen = col.multiselect(label, ui.ordered(vals, order) if order else sorted(vals), key=f"pf_{field}",
                                 format_func=(lambda v, n=names: n.get(v, str(v))) if names else str)
        if chosen:
            f = f[f[field].isin(chosen)]
    a, b, c = st.columns(3)
    for col, (field, label, names) in zip((a, b), (("recovery_confidence", "Recovery confidence", ui.CONF_LABEL),
                                                    ("dri_level", "Decision risk", ui.RISK_LABEL))):
        chosen = col.multiselect(label, ui.ordered(df[field].dropna().unique().tolist(), list(names)), key=f"pf_{field}",
                                 format_func=lambda v, n=names: n.get(v, str(v)))
        if chosen:
            f = f[f[field].isin(chosen)]
    min_flags = c.select_slider("Minimum evidence flags", [0, 1, 2, 3, 4, 5], value=0, key="pf_flags",
                                help="Number of the five evidence flags present. This is a count of evidence, not a score.")
    f = f[f.opportunity_flags >= min_flags]
    t1, t2, t3 = st.columns([1, 1, 2])  # the impact selector gets a wide slot so its selected label is not cut off (UAT DL-04)
    if t1.toggle("Material forecast divergence only", key="pf_div"):
        f = f[f.flag_material_divergence.astype(bool)]
    if t2.toggle("Order change only", key="pf_ord"):
        f = f[f.flag_order_change.astype(bool)]
    # Every store-SKU falls in exactly one of the three REV classes, so the options partition the view (UAT DL-04).
    IMPACT = {"any": "Any", "recovered": "Recovered better (REV > 0)", "raw": "Raw better (REV < 0)", "equal": "Equal cost (REV = 0)"}
    impact = t3.selectbox("Economic impact", list(IMPACT), format_func=IMPACT.get, key="pf_impact",
                          help="Reference-scenario REV per store-SKU. Recovered better: the recovered-demand policy has the lower normalized cost. "
                               "Raw better: the raw-sales policy has the lower cost. Equal cost: both policies have exactly the same cost (REV = 0).")
    before_impact = f
    if impact == "recovered":
        f = f[f.default_rev > 0]
    elif impact == "raw":
        f = f[f.default_rev < 0]
    elif impact == "equal":
        f = f[f.default_rev == 0]
    r = before_impact.default_rev
    n_pos, n_neg, n_eq = int((r > 0).sum()), int((r < 0).sum()), int((r == 0).sum())
    ui.render(st, f'<div class="ldr-sub" style="max-width:none">Economic impact of the {len(before_impact):,} store-SKUs matching the other filters: '
                  f'<b>{n_pos:,}</b> recovered better · <b>{n_neg:,}</b> raw better · <b>{n_eq:,}</b> equal cost '
                  f'({n_pos:,} + {n_neg:,} + {n_eq:,} = {n_pos + n_neg + n_eq:,}).</div>')

if not len(f):
    ui.empty_state(st, "No store-SKU meets the current filters", "Relax a filter to widen the view.")
    st.stop()

ui.kpis(st, [
    {"label": "Store-SKUs in view", "value": f"{len(f):,}", "tone": "neutral", "meaning": f"of {len(df):,} in the frozen cohort."},
    {"label": "High decision risk", "value": f"{(f.dri_level == 'HIGH').sum():,}", "tone": "neg", "term": "Decision Risk",
     "meaning": "Two or more risk drivers, or a major order change. Review before acting."},
    {"label": "With ≥ 1 evidence flag", "value": f"{(f.opportunity_flags > 0).sum():,}", "tone": "warn",
     "meaning": "At least one sign that recovery matters for this item."},
    {"label": "Recovered policy better", "value": fmt_pct((f.default_rev > 0).mean()), "tone": "pos", "term": "REV",
     "meaning": "Share with a positive individual REV in the reference scenario."},
])

ui.section(st, "Opportunity map", "Where does the evidence concentrate?",
           "Each flag is a separate, observable reason why demand recovery matters for an item. Counts, not scores.")
cnt = {lab: int(f[k].astype(bool).sum()) for k, lab in FLAGS.items()}
top_flag = max(cnt, key=cnt.get)
fig = go.Figure(go.Bar(x=list(cnt.values()), y=list(cnt.keys()), orientation="h", marker_color=ui.C["rec"],
                       text=[f"{v / len(f):.0%}" for v in cnt.values()], textposition="outside", cliponaxis=False,
                       hovertemplate="%{y}<br>%{x:,} store-SKUs<extra></extra>"))
fig.update_yaxes(autorange="reversed")
fig.update_xaxes(visible=False, range=[0, max(cnt.values()) * 1.18 or 1])
ui.chart(st, ui.style_fig(fig, f"Most common evidence: {top_flag.lower()} ({cnt[top_flag] / len(f):.0%} of store-SKUs in view)", 250,
                          legend_top=False))

agg = (f.groupby(["city_id", "first_category_id"])
       .agg(n=("store_id", "size"), mean_flags=("opportunity_flags", "mean"), high=("dri_level", lambda x: int((x == "HIGH").sum())))
       .reset_index())
piv = agg.pivot_table(index="city_id", columns="first_category_id", values="mean_flags")
npiv = agg.pivot_table(index="city_id", columns="first_category_id", values="n").reindex_like(piv)
hpiv = agg.pivot_table(index="city_id", columns="first_category_id", values="high").reindex_like(piv)
fig = go.Figure(go.Heatmap(z=piv.values, x=[f"cat {c}" for c in piv.columns], y=[f"city {c}" for c in piv.index],
                           customdata=np.dstack([npiv.values, hpiv.values]),
                           colorscale=[[0, "#F1F5F9"], [0.5, "#5EEAD4"], [1, "#0F766E"]], zmin=0, zmax=5, xgap=1, ygap=1,
                           colorbar=dict(title="Mean flags", thickness=10),
                           hovertemplate="%{y} · %{x}<br>Mean evidence flags %{z:.2f} of 5<br>%{customdata[0]:.0f} store-SKUs · "
                                         "%{customdata[1]:.0f} high decision risk<extra></extra>"))
fig.update_xaxes(tickangle=-45, tickfont=dict(size=10))
fig.update_yaxes(tickfont=dict(size=10))
solid = agg[agg.n >= 20]
if len(solid):
    top = solid.sort_values("mean_flags", ascending=False).iloc[0]
    headline = (f"Densest evidence: city {int(top.city_id)}, category {int(top.first_category_id)} "
                f"({top.mean_flags:.1f} of 5 flags on average across {int(top.n)} store-SKUs)")
else:
    headline = "Mean number of evidence flags by city and category"
ui.chart(st, ui.style_fig(fig, headline, 460, legend_top=False))
st.caption("Colour is the mean number of evidence flags per store-SKU in each city × category cell; blank cells have no store-SKUs in view. "
           "The headline considers only cells with at least 20 store-SKUs. Hover for counts and high-risk items.")

ui.section(st, "Prioritised store-SKUs", "Select a row to see the drill-down",
           "Sorted by number of evidence flags, then decision risk. Every flag is shown; nothing is hidden in a score.")
order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
tbl = f.assign(_r=f.dri_level.map(order)).sort_values(["opportunity_flags", "_r", "default_rev"], ascending=[False, True, False])
view = tbl[["store_id", "product_id", "city_id", "first_category_id", "volume_tier", "stockout_tier", "dvs", "recovery_confidence", "dri_level",
            "opportunity_flags", *FLAGS, "default_rev"]].reset_index(drop=True)
view_shown = view.assign(recovery_confidence=view.recovery_confidence.map(lambda v: ui.CONF_LABEL.get(v, v)),
                         dri_level=view.dri_level.map(lambda v: ui.RISK_LABEL.get(v, v)))  # display labels only (UAT DL-03)
event = st.dataframe(
    view_shown, hide_index=True, width="stretch", height=380, on_select="rerun", selection_mode="single-row", key="pf_table",
    column_config={"store_id": "Store", "product_id": "SKU", "city_id": "City", "first_category_id": "Category", "volume_tier": "Volume",
                   "stockout_tier": "Stockouts", "dvs": st.column_config.ProgressColumn("Visibility (DVS)", min_value=0, max_value=100, format="%.0f"),
                   "recovery_confidence": "Confidence", "dri_level": "Decision risk", "opportunity_flags": st.column_config.NumberColumn("Flags", format="%d"),
                   **{k: st.column_config.CheckboxColumn(v) for k, v in FLAGS.items()},
                   "default_rev": st.column_config.NumberColumn("REV (reference)", format="percent")})
st.download_button("Download filtered portfolio (CSV)", tbl.drop(columns="_r").to_csv(index=False), "portfolio.csv", "text/csv")

rows = event.selection.rows if event and hasattr(event, "selection") else []
if rows:
    pick = view.iloc[rows[0]]
    st.session_state["sel_store"], st.session_state["sel_product"] = int(pick.store_id), int(pick.product_id)
cur = (st.session_state.get("sel_store"), st.session_state.get("sel_product"))
sel = f[(f.store_id == cur[0]) & (f.product_id == cur[1])]
item = sel.iloc[0] if len(sel) else tbl.iloc[0]

ui.section(st, "Store-SKU drill-down", f"Store {int(item.store_id)} · SKU {int(item.product_id)}", "")
present = [lab for k, lab in FLAGS.items() if bool(item[k])]
gap = item.recovery_gap_share
what = (f"{item.stockout_tier} stockout intensity with demand visibility {item.dvs:.0f}/100; recovered demand is "
        f"{fmt_pct(gap, signed=True)} versus recorded sales.")
why = (("Evidence present: " + ", ".join(present) + ". ") if present else "No evidence flag is present. ") + \
      f"Recovery confidence {ui.CONF_LABEL.get(item.recovery_confidence, item.recovery_confidence).lower()}: {CONFIDENCE_EXPLANATION.get(item.recovery_confidence, '')}"
if item.default_rev == 0:  # REV exactly zero: neither policy is cheaper (UAT DL-04)
    who = "both policies have exactly the same normalized cost for this item"
else:
    who = f"the {'recovered' if item.default_rev > 0 else 'raw'} policy has the lower normalized cost for this item"
impact_txt = (f"Reference-scenario REV {fmt_pct(item.default_rev, signed=True)}: {who}. "
              f"Order changes by {fmt_pct(item.order_change_rel)} between signals.")
dec = {"HIGH": "Review before accepting the recommendation; drivers: ", "MEDIUM": "Check the single risk driver: ",
       "LOW": "Recommendation is stable across signals; low review priority. Drivers: "}.get(item.dri_level, "") + item.dri_drivers + "."
ui.render(st, f"""<div class="ldr-grid two">
<div class="ldr-card"><div class="ldr-crumb">What is happening</div><div class="ldr-sub" style="color:#334155">{ui.esc(what)}</div></div>
<div class="ldr-card"><div class="ldr-crumb">Why</div><div class="ldr-sub" style="color:#334155">{ui.esc(why)}</div></div>
<div class="ldr-card"><div class="ldr-crumb">Business impact</div><div class="ldr-sub" style="color:#334155">{ui.esc(impact_txt)}</div></div>
<div class="ldr-card"><div class="ldr-crumb">Decision · risk {ui.badge(item.dri_level, ui.RISK_TONE.get(item.dri_level, 'neutral'))}</div>
<div class="ldr-sub" style="color:#334155">{ui.esc(dec)}</div></div></div>""")
if st.button("Open in Decision Room", type="primary", icon=":material/arrow_forward:", key="pf_open"):
    st.session_state["sel_store"], st.session_state["sel_product"] = int(item.store_id), int(item.product_id)
    try:
        st.switch_page("views/08_decision_room.py")
    except Exception:
        st.info("Open 08 Decision Room from the navigation; this store-SKU is pre-selected.")
