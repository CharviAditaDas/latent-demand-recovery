"""DemandLens — Demand Recovery & Inventory Decision Intelligence: decision-support application (router).

Run locally:  streamlit run app/streamlit/Home.py
Streamlit Community Cloud: main file path = app/streamlit/Home.py

Navigation is grouped as STORY → DECISION → EVIDENCE. Each view lives in app/streamlit/views/.
The app reads validated research outputs (Neon, or the committed serving tables) and never runs
research computation.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

import streamlit as st  # noqa: E402

from ldr.app import ui  # noqa: E402
from ldr.app.data import Repository  # noqa: E402

st.set_page_config(page_title="DemandLens — Demand Recovery & Inventory Decision Intelligence", page_icon=str(HERE / "assets" / "icon.svg"),
                   layout="wide", initial_sidebar_state="auto")
ui.inject_theme(st)
st.logo(str(HERE / "assets" / "logo.svg"), size="large", icon_image=str(HERE / "assets" / "icon.svg"))


def page(file: str, title: str, icon: str, url: str, default: bool = False):
    return st.Page(f"views/{file}", title=title, icon=icon, url_path=url, default=default)


PAGES = {
    "Story": [
        page("01_executive_summary.py", "01  Executive Summary", ":material/insights:", "executive-summary", default=True),
        page("02_the_problem.py", "02  The Problem", ":material/report:", "the-problem"),
        page("03_demand_recovery.py", "03  Demand Recovery", ":material/healing:", "demand-recovery"),
        page("04_forecast_impact.py", "04  Forecast Impact", ":material/trending_up:", "forecast-impact"),
        page("05_decision_and_value.py", "05  Decision & Value", ":material/swap_horiz:", "decision-and-value"),
    ],
    "Decision": [
        page("06_scenario_lab.py", "06  Scenario Lab", ":material/tune:", "scenario-lab"),
        page("07_where_to_act.py", "07  Where Should We Act?", ":material/target:", "where-to-act"),
        page("08_decision_room.py", "08  Decision Room", ":material/inventory_2:", "decision-room"),
    ],
    "Evidence": [
        page("09_methodology.py", "09  Methodology & Evidence", ":material/science:", "methodology"),
        page("10_audit.py", "10  Audit & Reproducibility", ":material/verified:", "audit"),
        page("11_ordering_and_results.py", "11  Ordering & Final Results", ":material/receipt_long:", "ordering-results"),
    ],
}

nav = st.navigation(PAGES, position="sidebar", expanded=True)
ui.sidebar_status(st, Repository())
nav.run()
