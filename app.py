"""Zippto Night Owl — Interactive Executive & Operational Analytics Dashboard (M5 + Bonus)."""
from __future__ import annotations

import json
from pathlib import Path
import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.ask_data import answer_question
from src.config import (
    ALLOWED_EXPERIMENT_GROUPS,
    ALLOWED_HOUR_BANDS,
    CANONICAL_CITIES,
    load_cost_config,
)
from src.dashboard_queries import get_connection, query_filtered_summary

st.set_page_config(
    page_title="Zippto Night Owl | Unit Economics & Experiment Readout",
    page_icon="🌙",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Editorial light-paper CSS (avoiding generic dark-neon cards)
st.markdown(
    """
    <style>
    .stApp { background-color: #F8F7F4; color: #18181B; }
    h1, h2, h3 { font-family: Georgia, 'Times New Roman', serif; color: #18181B; letter-spacing: -0.01em; }
    .brief-sub { color: #52525B; font-size: 0.98rem; margin-top: -0.6rem; margin-bottom: 1.2rem; }
    .kpi-strip {
        display: grid; grid-template-columns: repeat(6, minmax(0, 1fr));
        gap: 0.85rem; margin: 0.6rem 0 1.2rem 0;
        border-top: 2px solid #18181B; border-bottom: 1px solid #D6D3CD; padding: 0.9rem 0;
    }
    @media (max-width: 1024px) {
        .kpi-strip { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    }
    @media (max-width: 640px) {
        .kpi-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
    .kpi-item { padding-right: 0.5rem; border-right: 1px solid #E4E1DA; }
    .kpi-item:last-child { border-right: none; }
    .kpi-label { font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.06em; color: #52525B; font-weight: 600; }
    .kpi-val { font-size: 1.55rem; font-weight: 700; font-variant-numeric: tabular-nums; margin: 0.15rem 0; color: #18181B; }
    .kpi-sub { font-size: 0.78rem; color: #52525B; }
    .pos { color: #0F766E !important; }
    .neg { color: #B91C1C !important; }
    .callout {
        background: #EFECE6; border-left: 3px solid #0F766E;
        padding: 0.85rem 1.05rem; margin: 0.75rem 0 1rem 0; font-size: 0.93rem;
    }
    .callout-warn {
        background: #FEF2F2; border-left: 3px solid #B91C1C;
        padding: 0.85rem 1.05rem; margin: 0.75rem 0 1rem 0; font-size: 0.93rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

PALETTE = {
    "Night": "#B91C1C",
    "Day": "#0F766E",
    "control": "#0F766E",
    "free_delivery": "#D97706",
    "Bengaluru": "#0F766E",
    "Mumbai": "#1D4ED8",
    "Gurugram": "#D97706",
    "Hyderabad": "#B91C1C",
}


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
    out = Path("outputs")
    return {
        "audit": json.loads((out / "cleaning_audit.json").read_text(encoding="utf-8")),
        "exp": json.loads((out / "experiment_results.json").read_text(encoding="utf-8")),
        "answers": pd.read_csv(out / "answer_table.csv"),
        "ue_city": pd.read_csv(out / "unit_economics_city_period.csv"),
        "ue_hour": pd.read_csv(out / "unit_economics_hour_band.csv"),
        "ue_night_city_exp": pd.read_csv(out / "unit_economics_night_city_exp.csv"),
        "ue_night_hourly": pd.read_csv(out / "unit_economics_night_hourly.csv"),
        "ue_promo": pd.read_csv(out / "unit_economics_promo.csv"),
        "novelty": pd.read_csv(out / "experiment_weekly_novelty.csv"),
        "city_exp": pd.read_csv(out / "experiment_by_city.csv"),
        "forecast": pd.read_csv(out / "night_demand_forecast_4w.csv"),
    }


def style_fig(fig: go.Figure, height: int = 385) -> go.Figure:
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#18181B", size=12),
        title=dict(y=0.96, yanchor="top", x=0.0, xanchor="left"),
        margin=dict(l=20, r=20, t=72, b=32),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0, title_text=""),
    )
    fig.update_xaxes(showgrid=False, linecolor="#D6D3CD")
    fig.update_yaxes(gridcolor="#E7E4DC", linecolor="#D6D3CD")
    return fig


def main() -> None:
    con = load_db()
    static = load_static_outputs()
    cost_cfg = load_cost_config()

    st.title("Zippto Night Owl: Midnight-to-4 AM Launch Readout")
    st.markdown(
        '<div class="brief-sub">Settling CFO vs. Growth with 316,981 cleaned delivered orders (16 weeks), unit economics, and a 42,000-user A/B test.</div>',
        unsafe_allow_html=True,
    )

    # Sidebar filters (M5)
    with st.sidebar:
        st.header("Slice & Filter")
        scope_preset = st.radio(
            "Time Window Preset",
            ["Since Launch (Weeks 9–16)", "All 16 Weeks (W1–W16)", "Pre-Launch (Weeks 1–8)", "Custom Range"],
            index=0,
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

        all_cities = list(CANONICAL_CITIES)
        selected_cities = st.multiselect("City", all_cities, default=all_cities)

        all_hour_bands = list(ALLOWED_HOUR_BANDS)
        selected_hours = st.multiselect("Hour Band", all_hour_bands, default=all_hour_bands)

        all_groups = list(ALLOWED_EXPERIMENT_GROUPS)
        selected_groups = st.multiselect("Experiment Group", all_groups, default=all_groups)

        st.divider()
        st.caption(
            "Night = 00:00–04:00 IST. Launch = 28 Sep 2026 (Week 9). "
            f"Night store overhead = ₹{cost_cfg.night_store_cost_per_store_per_night_inr:,.0f}/store-night across 16 night-enabled stores."
        )

    data = get_cached_summary(
        tuple(sorted(selected_cities)),
        tuple(sorted(selected_hours)),
        tuple(sorted(selected_weeks)),
        tuple(sorted(selected_groups)),
    )

    if data.get("empty"):
        st.warning("No orders match the current filter selection. Broaden your filters in the sidebar.")
        return

    kpis = data["kpis"]
    cm_cls = "pos" if kpis["cm_per_order"] >= 0 else "neg"
    st.markdown(
        f"""
        <div class="kpi-strip">
          <div class="kpi-item">
            <div class="kpi-label">Delivered Orders</div>
            <div class="kpi-val">{kpis['orders']:,}</div>
            <div class="kpi-sub">{kpis['active_customers']:,} active customers</div>
          </div>
          <div class="kpi-item">
            <div class="kpi-label">Net GMV</div>
            <div class="kpi-val">₹{kpis['net_gmv']/1e6:,.2f}M</div>
            <div class="kpi-sub">Gross ₹{kpis['gross_gmv']/1e6:,.2f}M · Refund {kpis['refund_rate_pct']:.2f}%</div>
          </div>
          <div class="kpi-item">
            <div class="kpi-label">AOV (Gross GMV)</div>
            <div class="kpi-val">₹{kpis['aov']:,.2f}</div>
            <div class="kpi-sub">Net rev ₹{kpis['net_revenue']/kpis['orders']:,.2f}/order</div>
          </div>
          <div class="kpi-item">
            <div class="kpi-label">Margin / Order</div>
            <div class="kpi-val {cm_cls}">₹{kpis['cm_per_order']:,.2f}</div>
            <div class="kpi-sub">Total CM ₹{kpis['total_cm']:,.0f}</div>
          </div>
          <div class="kpi-item">
            <div class="kpi-label">Repeat Rate (2+)</div>
            <div class="kpi-val">{kpis['repeat_rate_pct']:.2f}%</div>
            <div class="kpi-sub">Within selected slice</div>
          </div>
          <div class="kpi-item">
            <div class="kpi-label">On-Time SLA %</div>
            <div class="kpi-val">{kpis['on_time_pct']:.2f}%</div>
            <div class="kpi-sub">Store overhead ₹{kpis['store_cost']:,.0f}</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tabs = st.tabs([
        "Overview & Drill-Down",
        "Unit Economics",
        "Experiment & Novelty",
        "Data Quality & 12 Qs",
        "Bonus: Halo, Forecast & Ask Data",
    ])

    # TAB 1: OVERVIEW & DRILL-DOWN
    with tabs[0]:
        st.markdown(
            '<div class="callout"><strong>Verdict at a glance:</strong> Night delivery loses <strong>₹21.52/order</strong> overall (₹6.32L burn in 8 weeks), driven by <strong>Hyderabad (-₹52.14)</strong>, <strong>Gurugram (-₹50.65)</strong>, and the <strong>₹25 free-delivery waiver</strong>. Bengaluru (+₹10.67) and Mumbai (+₹4.52) are <strong>already profitable at ₹25 delivery fee</strong>.</div>',
            unsafe_allow_html=True,
        )

        c1, c2 = st.columns(2)
        with c1:
            wk_df = data["weekly_df"]
            fig_wk = px.bar(
                wk_df, x="week_num", y="orders", color="period",
                color_discrete_map=PALETTE, barmode="stack",
                title="Weekly Delivered Orders (Day vs. Night)",
                labels={"week_num": "Week", "orders": "Orders", "period": "Period"},
            )
            st.plotly_chart(style_fig(fig_wk), width="stretch")

        with c2:
            cp_df = data["city_period_df"]
            fig_cm = px.bar(
                cp_df, x="city", y="cm_per_order", color="period",
                color_discrete_map=PALETTE, barmode="group",
                title="Contribution Margin per Order by City & Period (₹)",
                labels={"city": "City", "cm_per_order": "Margin / Order (₹)", "period": "Period"},
                text="cm_per_order",
            )
            fig_cm.add_hline(y=0, line_dash="dash", line_color="#18181B")
            st.plotly_chart(style_fig(fig_cm), width="stretch")

        st.subheader("City & Period Breakdown")
        st.dataframe(
            cp_df,
            width="stretch",
            hide_index=True,
            column_config={
                "orders": st.column_config.NumberColumn("Orders", format="%d"),
                "net_gmv": st.column_config.NumberColumn("Net GMV", format="₹%.2f"),
                "aov": st.column_config.NumberColumn("AOV", format="₹%.2f"),
                "on_time_pct": st.column_config.NumberColumn("On-Time %", format="%.2f%%"),
                "refund_rate_pct": st.column_config.NumberColumn("Refund %", format="%.2f%%"),
                "allocated_store_cost": st.column_config.NumberColumn("Night Store Cost", format="₹%.2f"),
                "cm_per_order": st.column_config.NumberColumn("Margin / Order", format="₹%.2f"),
            },
        )

        st.subheader("Store-Level Drill-Down (Filtered Slice)")
        drill_city = st.selectbox("Drill down into city stores", ["All Filtered Cities"] + selected_cities)
        store_df = data["store_df"]
        if drill_city != "All Filtered Cities":
            store_df = store_df[store_df["city"] == drill_city]
        st.dataframe(
            store_df,
            width="stretch",
            hide_index=True,
            column_config={
                "orders": st.column_config.NumberColumn("Orders", format="%d"),
                "net_gmv": st.column_config.NumberColumn("Net GMV", format="₹%.2f"),
                "aov": st.column_config.NumberColumn("AOV", format="₹%.2f"),
                "on_time_pct": st.column_config.NumberColumn("On-Time %", format="%.2f%%"),
                "repeat_rate_pct": st.column_config.NumberColumn("Repeat %", format="%.2f%%"),
                "var_cm_per_order": st.column_config.NumberColumn("Var CM / Order", format="₹%.2f"),
            },
        )

    # TAB 2: UNIT ECONOMICS
    with tabs[1]:
        st.subheader("Night vs. Day Margin Build-Up (Since Launch)")
        col_w1, col_w2 = st.columns(2)
        ue_city = static["ue_city"]
        night_all = ue_city[ue_city["period"] == "Night"]
        day_all = ue_city[ue_city["period"] == "Day"]

        def build_waterfall(df_sub: pd.DataFrame, title: str, has_store: bool) -> go.Figure:
            n_ord = df_sub["orders"].sum()
            net_rev = (df_sub["net_revenue_per_order"] * df_sub["orders"]).sum() / n_ord
            rider = -(df_sub["rider_cost_per_order"] * df_sub["orders"]).sum() / n_ord
            pkg = -cost_cfg.packaging_cost_per_order
            store = -(df_sub["store_cost_per_order"] * df_sub["orders"]).sum() / n_ord if has_store else 0.0
            measures = ["absolute", "relative", "relative", "relative", "total"]
            x = ["Net Revenue", "Rider Cost", "Packaging", "Night Store Cost", "Contribution Margin"]
            y = [round(net_rev, 2), round(rider, 2), pkg, round(store, 2), 0]
            fig = go.Figure(go.Waterfall(
                orientation="v", measure=measures, x=x, y=y,
                text=[f"₹{v:+.2f}" if i in (1, 2, 3) else f"₹{net_rev if i==0 else net_rev+rider+pkg+store:.2f}" for i, v in enumerate(y)],
                textposition="outside",
                cliponaxis=False,
                increasing={"marker": {"color": "#0F766E"}},
                decreasing={"marker": {"color": "#B91C1C"}},
                totals={"marker": {"color": "#1D4ED8" if not has_store else "#B91C1C"}},
            ))
            y_low = min(-35.0, (net_rev + rider + pkg + store) - 18) if has_store else 0.0
            fig.update_layout(title=title, yaxis_title="₹ per Order", yaxis_range=[y_low, net_rev * 1.24])
            return style_fig(fig, height=385)

        with col_w1:
            st.plotly_chart(build_waterfall(night_all, "Night Order Waterfall (-₹21.52 / order)", True), width="stretch")
        with col_w2:
            st.plotly_chart(build_waterfall(day_all, "Day Order Waterfall (+₹97.17 / order)", False), width="stretch")

        st.subheader("The Turning Point: City × Experiment Group (Night Orders)")
        nce = static["ue_night_city_exp"]
        fig_nce = px.bar(
            nce, x="city", y="cm_after_city_store_per_order", color="experiment_group",
            barmode="group", color_discrete_map=PALETTE, text="cm_after_city_store_per_order",
            title="Night Margin / Order: Control (₹25 Fee) vs. Free Delivery (₹0 Fee)",
            labels={"cm_after_city_store_per_order": "Contribution Margin / Order (₹)", "city": "City"},
        )
        fig_nce.add_hline(y=0, line_dash="dash", line_color="#18181B")
        st.plotly_chart(style_fig(fig_nce), width="stretch")
        st.dataframe(
            nce,
            width="stretch",
            hide_index=True,
            column_config={
                "night_orders": st.column_config.NumberColumn("Night Orders", format="%d"),
                "aov": st.column_config.NumberColumn("AOV", format="₹%.2f"),
                "avg_delivery_fee": st.column_config.NumberColumn("Avg Fee", format="₹%.2f"),
                "net_rev_per_order": st.column_config.NumberColumn("Net Rev / Ord", format="₹%.2f"),
                "cm_before_store_per_order": st.column_config.NumberColumn("Var CM (Ex-Store)", format="₹%.2f"),
                "city_store_cost_per_order": st.column_config.NumberColumn("Store Cost / Ord", format="₹%.2f"),
                "cm_after_city_store_per_order": st.column_config.NumberColumn("Net CM / Ord", format="₹%.2f"),
            },
        )

        c_hr, c_sim = st.columns([1.1, 1.0])
        with c_hr:
            st.subheader("Night Hourly Drop-off (00:00–03:59 IST)")
            nh = static["ue_night_hourly"]
            fig_nh = px.bar(
                nh, x="hour_ist", y="orders", text="share_of_night_orders_pct",
                title="71.8% of Night Orders Happen Before 02:00 AM",
                labels={"hour_ist": "Hour (IST)", "orders": "Night Orders"},
                color_discrete_sequence=["#0F766E"],
            )
            fig_nh.update_traces(texttemplate="%{text:.1f}%", textposition="outside", cliponaxis=False)
            fig_nh.update_yaxes(range=[0, nh["orders"].max() * 1.18])
            st.plotly_chart(style_fig(fig_nh, 340), width="stretch")

        with c_sim:
            st.subheader("CFO Policy Simulator (8-Week Night Impact)")
            sim_cities = st.multiselect("Keep Night-Enabled Cities", ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"], default=["Bengaluru", "Mumbai"])
            sim_fee = st.radio("Night Delivery Fee Policy", ["Charge ₹25 Fee (End Free Delivery)", "Keep 50/50 Free Delivery"])
            if sim_cities:
                sub = nce[nce["city"].isin(sim_cities)]
                if sim_fee.startswith("Charge"):
                    # Estimate at control variable margin per order & control run-rate scaled to full 42k/20902 user base
                    ctrl_scale = 42000.0 / 20902.0
                    ctrl_sub = sub[sub["experiment_group"] == "control"]
                    est_orders = (ctrl_sub["night_orders"] * ctrl_scale).sum()
                    est_var_cm = (ctrl_sub["cm_before_store_per_order"] * ctrl_sub["night_orders"] * ctrl_scale).sum()
                else:
                    est_orders = sub["night_orders"].sum()
                    est_var_cm = (sub["cm_before_store_per_order"] * sub["night_orders"]).sum()
                est_store_cost = len(sim_cities) * 4 * 56 * cost_cfg.night_store_cost_per_store_per_night_inr
                est_net_cm = est_var_cm - est_store_cost
                st.metric("Projected 8-Week Night Orders", f"{est_orders:,.0f}")
                st.metric("Projected Night Store Fixed Cost", f"₹{est_store_cost:,.0f}")
                st.metric("Projected 8-Week Night Contribution Margin", f"₹{est_net_cm:,.0f}", delta=f"₹{est_net_cm/max(est_orders,1):,.2f}/order")

        st.subheader("Unit Economics by Hour Band (Since Launch)")
        st.dataframe(
            static["ue_hour"],
            width="stretch",
            hide_index=True,
            column_config={
                "orders": st.column_config.NumberColumn("Orders", format="%d"),
                "aov_gmv": st.column_config.NumberColumn("AOV", format="₹%.2f"),
                "net_revenue_per_order": st.column_config.NumberColumn("Net Rev / Ord", format="₹%.2f"),
                "rider_cost_per_order": st.column_config.NumberColumn("Rider / Ord", format="₹%.2f"),
                "packaging_cost_per_order": st.column_config.NumberColumn("Pkg / Ord", format="₹%.2f"),
                "allocated_night_store_cost_per_order": st.column_config.NumberColumn("Store / Ord", format="₹%.2f"),
                "cm_before_store_per_order": st.column_config.NumberColumn("Var CM / Ord", format="₹%.2f"),
                "cm_after_store_per_order": st.column_config.NumberColumn("Net CM / Ord", format="₹%.2f"),
            },
        )

        st.subheader("Promo Code Impact (NIGHT15 & SAVE15 Stacking)")
        st.dataframe(
            static["ue_promo"],
            width="stretch",
            hide_index=True,
            column_config={
                "orders": st.column_config.NumberColumn("Orders", format="%d"),
                "share_within_arm_pct": st.column_config.NumberColumn("Arm Share %", format="%.2f%%"),
                "aov": st.column_config.NumberColumn("AOV", format="₹%.2f"),
                "avg_discount": st.column_config.NumberColumn("Avg Discount", format="₹%.2f"),
                "avg_delivery_fee": st.column_config.NumberColumn("Avg Fee", format="₹%.2f"),
                "cm_before_store_per_order": st.column_config.NumberColumn("Var CM (Ex-Store)", format="₹%.2f"),
            },
        )

    # TAB 3: EXPERIMENT & NOVELTY
    with tabs[2]:
        exp = static["exp"]
        rand = exp["randomization_and_balance"]
        eff = exp["post_launch_night_effects"]
        can = exp["cannibalization_and_total_effects"]

        st.markdown(
            '<div class="callout-warn"><strong>Growth vs. Reality:</strong> Overall night orders/user rose <strong>+14.86%</strong> (p = 1.66e-10), '
            'but weekly lift collapsed from <strong>+36.57% in Week 1</strong> to <strong>-0.03% in Week 8 (p = 0.994)</strong>. '
            'Free delivery did not expand conversion (+0.35 pp, p = 0.377) or AOV (p = 0.707) and burned <strong>₹12.48/user</strong> in variable margin.</div>',
            unsafe_allow_html=True,
        )

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Randomization Split", "21,098 vs 20,902", f"SRM p = {rand['srm_p_value']:.3f} (Pass)")
        m2.metric("Night Orders / User Lift", f"+{eff['night_orders_per_user_itt']['lift_pct']:.2f}%", f"95% CI [{eff['night_orders_per_user_itt']['lift_ci_95_pct'][0]:.1f}%, {eff['night_orders_per_user_itt']['lift_ci_95_pct'][1]:.1f}%]")
        m3.metric("Night Buyer Conversion", f"{eff['night_conversion_itt']['free_delivery_rate_pct']:.2f}% vs {eff['night_conversion_itt']['control_rate_pct']:.2f}%", f"p = {eff['night_conversion_itt']['p_value']:.3f} (NS)")
        m4.metric("Night Var CM / User", f"₹{eff['night_var_cm_per_assigned_user']['free_delivery_mean']:.2f} vs ₹{eff['night_var_cm_per_assigned_user']['control_mean']:.2f}", f"₹{eff['night_var_cm_per_assigned_user']['abs_diff']:.2f} (-31.0%)")

        nov = static["novelty"]
        c_n1, c_n2 = st.columns(2)
        with c_n1:
            fig_nov = go.Figure()
            fig_nov.add_trace(go.Scatter(
                x=nov["post_week"], y=nov["freq_lift_pct"], mode="lines+markers",
                name="Orders/User Lift (%)", line=dict(color="#B91C1C", width=3),
            ))
            fig_nov.add_trace(go.Scatter(
                x=list(nov["post_week"]) + list(nov["post_week"][::-1]),
                y=list(nov["freq_lift_ci_95_high"]) + list(nov["freq_lift_ci_95_low"][::-1]),
                fill="toself", fillcolor="rgba(185, 28, 28, 0.14)", line=dict(color="rgba(0,0,0,0)"),
                name="95% CI",
            ))
            fig_nov.add_hline(y=0, line_dash="dash", line_color="#18181B")
            fig_nov.update_layout(title="Novelty Decay: Weekly Treatment Lift Over 8 Weeks", xaxis_title="Post-Launch Week", yaxis_title="% Lift vs. Control")
            st.plotly_chart(style_fig(fig_nov), width="stretch")

        with c_n2:
            fig_grp = go.Figure()
            fig_grp.add_trace(go.Scatter(x=nov["post_week"], y=nov["free_orders_per_user"], mode="lines+markers", name="Free Delivery", line=dict(color="#D97706", width=2.5)))
            fig_grp.add_trace(go.Scatter(x=nov["post_week"], y=nov["control_orders_per_user"], mode="lines+markers", name="Control (₹25 Fee)", line=dict(color="#0F766E", width=2.5)))
            fig_grp.update_layout(title="Weekly Night Orders / User by Arm (Convergence at Week 8)", xaxis_title="Post-Launch Week", yaxis_title="Orders / Assigned User")
            st.plotly_chart(style_fig(fig_grp), width="stretch")

        st.subheader("Weekly Experiment Table & City Heterogeneity")
        st.dataframe(nov, width="stretch", hide_index=True)
        st.dataframe(static["city_exp"], width="stretch", hide_index=True)

    # TAB 4: DATA QUALITY & 12 QUESTIONS
    with tabs[3]:
        audit = static["audit"]
        st.subheader("M1: Data Cleaning Waterfall (340,249 Raw → 316,981 Clean Delivered)")
        dq_rows = [
            {"Step": "0. Raw orders.csv", "Rows": audit["raw_rows"], "Delta": 0, "Issue & Fix": "16 weeks raw transactions across app & legacy_pos"},
            {"Step": "1. Timezone normalization", "Rows": audit["raw_rows"], "Delta": 0, "Issue & Fix": f"Converted {audit['utc_raw_rows']:,} legacy_pos UTC ('Z') timestamps +05:30 to IST"},
            {"Step": "2. City spelling cleanup", "Rows": audit["raw_rows"], "Delta": 0, "Issue & Fix": f"Standardized {audit['non_canonical_city_raw_rows']:,} rows across 13 variants (BLR/Bombay/Gurgaon/Hyd/case/spaces) to 4 cities"},
            {"Step": "3. Deduplicate order_id", "Rows": audit["rows_after_dedup"], "Delta": -audit["duplicate_rows_removed_total"], "Issue & Fix": "Removed 3,702 duplicate rows (1,133 exact + 2,569 differing only by city spelling or UTC/app mirror)"},
            {"Step": "4. Remove test orders", "Rows": audit["rows_after_dedup_and_no_test"], "Delta": -audit["test_rows_removed_after_dedup"], "Issue & Fix": "Removed 900 deduplicated QA test rows (is_test=True, customer C_TEST_QA, ₹1 GMV)"},
            {"Step": "5. Link refunds (-R)", "Rows": audit["rows_after_dedup_and_no_test"] - audit["refund_rows_linked_via_order_id"], "Delta": -audit["refund_rows_linked_via_order_id"], "Issue & Fix": "Linked 10,005 negative REFUNDED rows (Oxxxxxx-R) to parent DELIVERED orders"},
            {"Step": "6. Exclude CANCELLED", "Rows": audit["delivered_orders_clean_all_16_weeks"], "Delta": -audit["cancelled_rows_excluded"], "Issue & Fix": "Excluded 8,661 CANCELLED rows per delivered-order scope"},
        ]
        st.dataframe(pd.DataFrame(dq_rows), width="stretch", hide_index=True)

        st.subheader("M3: The 12 Business Questions & Canonical SQL")
        st.dataframe(static["answers"], width="stretch", hide_index=True)

    # TAB 5: BONUS (HALO, FORECAST & ASK THE DATA)
    with tabs[4]:
        st.subheader("Bonus 1: Do Night Users Order More During the Day Too? (Habit / Halo Test)")
        halo = static["exp"]["bonus_halo_effect"]
        hc1, hc2 = st.columns(2)
        with hc1:
            st.markdown(
                f"""
                **Causal ITT Difference-in-Differences (`free_delivery` vs. `control`)**
                - Post-Launch Day Orders/User: `{static['exp']['cannibalization_and_total_effects']['post_day_orders_per_user_itt']['free_delivery_mean']:.3f}` vs `{static['exp']['cannibalization_and_total_effects']['post_day_orders_per_user_itt']['control_mean']:.3f}` (`p = {static['exp']['cannibalization_and_total_effects']['post_day_orders_per_user_itt']['p_value']:.3f}`)
                - DiD (Post Day − Pre Day): `+{halo['causal_itt_did_day_orders']['abs_diff']:.4f}` orders/user (`p = {halo['causal_itt_did_day_orders']['p_value']:.3f}`, 95% CI `[{halo['causal_itt_did_day_orders']['abs_ci_95'][0]:.4f}, {halo['causal_itt_did_day_orders']['abs_ci_95'][1]:.4f}]`)
                - **Conclusion:** No statistically significant daytime halo from free-delivery night nudges.
                """
            )
        with hc2:
            st.markdown(
                f"""
                **Observational DiD (Night Adopters `n={halo['night_adopters_count']:,}` vs. Non-Adopters `n={halo['non_adopters_count']:,}`)**
                - Pre-Launch Orders/User: `{halo['observational_pre_orders_night_vs_non']['free_delivery_mean']:.3f}` vs `{halo['observational_pre_orders_night_vs_non']['control_mean']:.3f}`
                - Post-Launch Day Orders/User: `{halo['observational_post_day_orders_night_vs_non']['free_delivery_mean']:.3f}` vs `{halo['observational_post_day_orders_night_vs_non']['control_mean']:.3f}`
                - DiD: `{halo['observational_did_day_orders_night_vs_non']['abs_diff']:.4f}` (`p = {halo['observational_did_day_orders_night_vs_non']['p_value']:.3f}`) → **No daytime habit spillover.**
                """
            )

        st.subheader("Bonus 2: 4-Week Night Demand Forecast (Weeks 17–20)")
        fc = static["forecast"]
        fc_summary = pd.DataFrame(static["exp"]["bonus_4w_forecast_summary"])
        fc_view = st.radio(
            "Forecast Basis",
            ["Organic Steady-State (Control Scaled — Post-Subsidy)", "Combined (All Users — Includes Novelty Decay)"],
            horizontal=True,
        )
        y_col = "predicted_organic_control_orders" if fc_view.startswith("Organic") else "predicted_night_orders"
        fig_fc = px.line(
            fc, x="date", y=y_col, color="city",
            color_discrete_map=PALETTE, title="Forecasted Daily Night Orders by City (Nov 23 – Dec 20, 2026)",
            labels={"date": "Date", y_col: "Predicted Night Orders", "city": "City"},
        )
        st.plotly_chart(style_fig(fig_fc, 360), width="stretch")
        st.dataframe(fc_summary, width="stretch", hide_index=True)

        st.subheader("Bonus 3: Ask the Data (Live DuckDB Query Assistant)")
        presets = [
            "What is the night contribution margin by city?",
            "Show night orders and AOV by city since launch",
            "Which store has the lowest on-time % at night?",
            "Compare NIGHT15 and SAVE15 promo codes since launch",
            "Show Bengaluru night orders in week 12",
            "Compare night and day refund rate since launch",
            "What is the experiment lift per user for night orders?",
            "What is the repeat rate by city at night?",
        ]
        chosen = st.selectbox("Quick prompt suggestions", ["(Type your own below)"] + presets)
        user_q = st.text_input("Ask a question about Zippto orders, margin, cities, or experiment:", value="" if chosen == "(Type your own below)" else chosen)
        if user_q.strip():
            res = answer_question(con, user_q)
            st.success(res["summary"])
            if not res["df"].empty:
                st.dataframe(res["df"], width="stretch", hide_index=True)
            with st.expander("Generated DuckDB SQL"):
                st.code(res["sql"], language="sql")


if __name__ == "__main__":
    main()
