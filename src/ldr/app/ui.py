"""Shared presentation helpers: every insight answers what happened, why it matters, what it means
for the business and which decision it supports."""

from __future__ import annotations

import math
import sys
from pathlib import Path

ECON_LABEL = "Normalized, relative, counterfactual, scenario-based. Not AED/USD savings."


def ensure_path() -> None:
    src = Path(__file__).resolve().parents[2]
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))


def fmt_pct(x, digits: int = 1, signed: bool = False) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "NA"
    return f"{x * 100:+.{digits}f}%" if signed else f"{x * 100:.{digits}f}%"


def fmt_num(x, digits: int = 2) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "NA"
    return f"{x:,.{digits}f}"


def insight(st, what: str, why: str, business: str, decision: str) -> None:
    with st.container(border=True):
        c1, c2 = st.columns(2)
        c1.markdown(f"**What happened?**  \n{what}")
        c1.markdown(f"**Why does it matter?**  \n{why}")
        c2.markdown(f"**What does it mean for the business?**  \n{business}")
        c2.markdown(f"**What decision does this support?**  \n{decision}")


def kpi(col, label: str, value: str, interpretation: str, delta: str | None = None) -> None:
    col.metric(label, value, delta=delta)
    col.caption(interpretation)


def page_setup(st, title: str, icon: str = ":material/insights:") -> None:
    st.set_page_config(page_title=f"{title} | Latent Demand Recovery", page_icon=icon, layout="wide")
    st.title(title)


def select_series(st, store_skus, key: str = "series", where=None):
    """Store → SKU selector over the cohort (sidebar). Returns (store_id, product_id, row)."""
    where = where or st.sidebar
    stores = sorted(store_skus.store_id.unique())
    default_store = st.session_state.get("sel_store", stores[0])
    store = where.selectbox("Store", stores, index=stores.index(default_store) if default_store in stores else 0, key=f"{key}_store")
    prods = sorted(store_skus[store_skus.store_id == store].product_id.unique())
    default_prod = st.session_state.get("sel_product", prods[0])
    prod = where.selectbox("SKU (product)", prods, index=prods.index(default_prod) if default_prod in prods else 0, key=f"{key}_prod")
    st.session_state["sel_store"], st.session_state["sel_product"] = store, prod
    row = store_skus[(store_skus.store_id == store) & (store_skus.product_id == prod)].iloc[0]
    return int(store), int(prod), row


def backend_badge(st, repo) -> None:
    if repo.backend == "neon":
        st.sidebar.success("Data: Neon PostgreSQL (validated research outputs)")
    else:
        st.sidebar.info("Data: committed serving tables (Neon not configured)")
    st.sidebar.caption(ECON_LABEL)
