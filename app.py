"""Zippto Night Owl — Clean Multi-Page Streamlit Executive Dashboard (M5 + Bonus)."""
from __future__ import annotations

import json
import duckdb
import pandas as pd
import streamlit as st

from src.config import (
    ALLOWED_EXPERIMENT_GROUPS,
    ALLOWED_HOUR_BANDS,
    CANONICAL_CITIES,
    OUT_DIR,
    load_cost_config,
)
from src.dashboard_queries import get_connection, query_filtered_summary
from src.ui_sections import (
    render_ask_data_view,
    render_data_quality_and_questions_view,
    render_experiment_view,
    render_halo_and_forecast_view,
    render_overview_view,
    render_unit_economics_view,
)

st.set_page_config(
    page_title="Zippto Night Owl | Unit Economics & Experiment Readout",
    page_icon="🌙",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .stApp { background-color: #F8F7F4; color: #18181B; }
    h1, h2, h3 { font-family: Georgia, 'Times New Roman', serif; color: #18181B; letter-spacing: -0.01em; }
    .brief-sub { color: #52525B; font-size: 0.98rem; margin-top: -0.6rem; margin-bottom: 1.0rem; }
    .kpi-strip {
        display: grid; grid-template-columns: repeat(6, minmax(0, 1fr));
        gap: 0.85rem; margin: 0.5rem 0 1.1rem 0;
        border-top: 2px solid #18181B; border-bottom: 1px solid #D6D3CD; padding: 0.85rem 0;
    }
    @media (max-width: 1024px) { .kpi-strip { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
    @media (max-width: 640px) { .kpi-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
    .kpi-item { padding-right: 0.5rem; border-right: 1px solid #E4E1DA; }
    .kpi-item:last-child { border-right: none; }
    .kpi-label { font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.06em; color: #52525B; font-weight: 600; }
    .kpi-val { font-size: 1.55rem; font-weight: 700; font-variant-numeric: tabular-nums; margin: 0.15rem 0; color: #18181B; }
    .kpi-sub { font-size: 0.78rem; color: #52525B; }
    .pos { color: #0F766E !important; }
    .neg { color: #B91C1C !important; }
    .callout { background: #EFECE6; border-left: 3px solid #0F766E; padding: 0.85rem 1.05rem; margin: 0.6rem 0 1rem 0; font-size: 0.93rem; }
    .callout-warn { background: #FEF2F2; border-left: 3px solid #B91C1C; padding: 0.85rem 1.05rem; margin: 0.6rem 0 1rem 0; font-size: 0.93rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def load_db() -> duckdb.DuckDBPyConnection:
    return get_connection()


@st.cache_data(ttl=3600)
def get_cached_summary(
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    weeks: tuple[int, ...],
    exp_groups: tuple[str, ...],
) -> dict:
    return query_filtered_summary(load_db(), list(cities), list(hour_bands), list(weeks), list(exp_groups))


@st.cache_data
def load_static_outputs() -> dict:
    return {
        "audit": json.loads((OUT_DIR / "cleaning_audit.json").read_text(encoding="utf-8")),
        "exp": json.loads((OUT_DIR / "experiment_results.json").read_text(encoding="utf-8")),
        "answers": pd.read_csv(OUT_DIR / "answer_table.csv"),
        "ue_city": pd.read_csv(OUT_DIR / "unit_economics_city_period.csv"),
        "ue_hour": pd.read_csv(OUT_DIR / "unit_economics_hour_band.csv"),
        "ue_night_city_exp": pd.read_csv(OUT_DIR / "unit_economics_night_city_exp.csv"),
        "ue_night_hourly": pd.read_csv(OUT_DIR / "unit_economics_night_hourly.csv"),
        "ue_promo": pd.read_csv(OUT_DIR / "unit_economics_promo.csv"),
        "cfo_scenarios": pd.read_csv(OUT_DIR / "cfo_scenarios.csv"),
        "novelty": pd.read_csv(OUT_DIR / "experiment_weekly_novelty.csv"),
        "city_exp": pd.read_csv(OUT_DIR / "experiment_by_city.csv"),
        "forecast": pd.read_csv(OUT_DIR / "night_demand_forecast_4w.csv"),
    }


def main() -> None:
    con = load_db()
    static = load_static_outputs()
    cost_cfg = load_cost_config()

    st.title("Zippto Night Owl: Midnight-to-4 AM Launch Readout")
    st.markdown(
        '<div class="brief-sub">Settling CFO vs. Growth with 316,981 cleaned delivered orders (16 weeks), unit economics, and a 42,000-user A/B test.</div>',
        unsafe_allow_html=True,
    )

    pages = [
        "1. Executive Overview",
        "2. Unit Economics & Simulator",
        "3. Experiment & Novelty",
        "4. Data Quality & 12 Questions",
        "5. Halo & 4-Week Forecast",
        "6. Ask the Data",
    ]
    with st.sidebar:
        page = st.radio("Navigate", pages, index=0, key="nav_page")

        if page == "1. Executive Overview":
            st.divider()
            st.subheader("Slice & Filter")
            scope_preset = st.radio(
                "Time Window",
                ["Since Launch (Weeks 9–16)", "All 16 Weeks (W1–W16)", "Pre-Launch (Weeks 1–8)", "Custom Range"],
                index=0,
                key="scope_preset",
            )
            if scope_preset == "Since Launch (Weeks 9–16)":
                selected_weeks = list(range(9, 17))
            elif scope_preset == "All 16 Weeks (W1–W16)":
                selected_weeks = list(range(1, 17))
            elif scope_preset == "Pre-Launch (Weeks 1–8)":
                selected_weeks = list(range(1, 9))
            else:
                wk_range = st.slider("Week Range", 1, 16, (9, 16))
                selected_weeks = list(range(wk_range[0], wk_range[1] + 1))

            selected_cities = st.multiselect("City", list(CANONICAL_CITIES), default=list(CANONICAL_CITIES))
            selected_hours = st.multiselect("Hour Band", list(ALLOWED_HOUR_BANDS), default=list(ALLOWED_HOUR_BANDS))
            selected_groups = st.multiselect("Experiment Group", list(ALLOWED_EXPERIMENT_GROUPS), default=list(ALLOWED_EXPERIMENT_GROUPS))
        else:
            selected_weeks = list(range(9, 17))
            selected_cities = list(CANONICAL_CITIES)
            selected_hours = list(ALLOWED_HOUR_BANDS)
            selected_groups = list(ALLOWED_EXPERIMENT_GROUPS)

        st.divider()
        st.caption(
            "Night = 00:00–04:00 IST · Launch = 28 Sep 2026 (W9) · "
            f"Night store overhead = ₹{cost_cfg.night_store_cost_per_store_per_night_inr:,.0f}/store-night"
        )

    if page == "1. Executive Overview":
        data = get_cached_summary(
            tuple(sorted(selected_cities)),
            tuple(sorted(selected_hours)),
            tuple(sorted(selected_weeks)),
            tuple(sorted(selected_groups)),
        )
        if data.get("empty"):
            st.warning("No orders match the current filter selection. Broaden your filters in the sidebar.")
            return
        render_overview_view(data, selected_cities)
    elif page == "2. Unit Economics & Simulator":
        render_unit_economics_view(static, cost_cfg)
    elif page == "3. Experiment & Novelty":
        render_experiment_view(static)
    elif page == "4. Data Quality & 12 Questions":
        render_data_quality_and_questions_view(static)
    elif page == "5. Halo & 4-Week Forecast":
        render_halo_and_forecast_view(static)
    elif page == "6. Ask the Data":
        render_ask_data_view(con)


if __name__ == "__main__":
    main()
