"""M4 & Bonus: Experiment readout (SRM, balance, lift, CIs, novelty, cannibalization) + Halo & Forecast."""
from __future__ import annotations

import json
import math
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd
from scipy import stats

DB_PATH = Path("data/zippto.duckdb")
OUT_DIR = Path("outputs")


def diff_means_ci(x_treat: np.ndarray, x_ctrl: np.ndarray) -> dict:
    """Welch t-test, 95% CI on absolute difference, and delta-method 95% CI on % lift."""
    n1, n0 = len(x_treat), len(x_ctrl)
    m1, m0 = float(np.mean(x_treat)), float(np.mean(x_ctrl))
    v1, v0 = float(np.var(x_treat, ddof=1)), float(np.var(x_ctrl, ddof=1))
    se = math.sqrt(v1 / n1 + v0 / n0)
    t_stat, p_val = stats.ttest_ind(x_treat, x_ctrl, equal_var=False)
    diff = m1 - m0
    ci_low, ci_high = diff - 1.96 * se, diff + 1.96 * se

    # Delta method for relative lift = (m1 / m0) - 1
    lift_pct = (m1 / m0 - 1.0) * 100.0 if m0 != 0 else 0.0
    if m0 != 0:
        var_ratio = (v1 / n1) / (m0 ** 2) + ((m1 ** 2) * (v0 / n0)) / (m0 ** 4)
        se_lift_pct = math.sqrt(var_ratio) * 100.0
        lift_ci_low = lift_pct - 1.96 * se_lift_pct
        lift_ci_high = lift_pct + 1.96 * se_lift_pct
    else:
        lift_ci_low = lift_ci_high = 0.0

    return {
        "free_delivery_mean": round(m1, 6),
        "control_mean": round(m0, 6),
        "abs_diff": round(diff, 6),
        "abs_ci_95": [round(ci_low, 6), round(ci_high, 6)],
        "lift_pct": round(lift_pct, 4),
        "lift_ci_95_pct": [round(lift_ci_low, 4), round(lift_ci_high, 4)],
        "t_stat": round(float(t_stat), 4),
        "p_value": float(p_val),
    }


def diff_props_ci(k1: int, n1: int, k0: int, n0: int) -> dict:
    """Two-proportion z-test and 95% CI on percentage-point & relative difference."""
    p1, p0 = k1 / n1, k0 / n0
    p_pool = (k1 + k0) / (n1 + n0)
    se_pool = math.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n0))
    z_stat = (p1 - p0) / se_pool
    p_val = float(2 * (1 - stats.norm.cdf(abs(z_stat))))

    se_unpooled = math.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)
    diff_pp = (p1 - p0) * 100.0
    ci_low = diff_pp - 1.96 * se_unpooled * 100.0
    ci_high = diff_pp + 1.96 * se_unpooled * 100.0

    lift_pct = (p1 / p0 - 1.0) * 100.0
    var_ratio = (p1 * (1 - p1) / n1) / (p0 ** 2) + ((p1 ** 2) * (p0 * (1 - p0) / n0)) / (p0 ** 4)
    se_lift_pct = math.sqrt(var_ratio) * 100.0

    return {
        "free_delivery_rate_pct": round(p1 * 100.0, 4),
        "control_rate_pct": round(p0 * 100.0, 4),
        "diff_pp": round(diff_pp, 4),
        "diff_pp_ci_95": [round(ci_low, 4), round(ci_high, 4)],
        "lift_pct": round(lift_pct, 4),
        "lift_ci_95_pct": [round(lift_pct - 1.96 * se_lift_pct, 4), round(lift_pct + 1.96 * se_lift_pct, 4)],
        "z_stat": round(float(z_stat), 4),
        "p_value": p_val,
    }


def run_experiment_and_bonus() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH), read_only=True)

    # User-level dataset across all 42,000 assigned users
    users_df = con.execute("""
        WITH pre AS (
            SELECT
                customer_id,
                COUNT(*) AS pre_orders,
                SUM(gmv) AS pre_gmv,
                SUM(net_revenue - rider_cost - packaging_cost) AS pre_var_cm
            FROM orders_delivered
            WHERE NOT is_since_launch
            GROUP BY 1
        ),
        post_night AS (
            SELECT
                customer_id,
                COUNT(*) AS post_night_orders,
                SUM(gmv) AS post_night_gmv,
                SUM(net_revenue) AS post_night_net_rev,
                SUM(net_revenue - rider_cost - packaging_cost) AS post_night_var_cm,
                SUM(refunded_gmv) AS post_night_refund_gmv
            FROM orders_delivered
            WHERE is_since_launch AND period = 'Night'
            GROUP BY 1
        ),
        post_day AS (
            SELECT
                customer_id,
                COUNT(*) AS post_day_orders,
                SUM(gmv) AS post_day_gmv,
                SUM(net_revenue - rider_cost - packaging_cost) AS post_day_var_cm
            FROM orders_delivered
            WHERE is_since_launch AND period = 'Day'
            GROUP BY 1
        )
        SELECT
            e.customer_id,
            e.experiment_group,
            c.city,
            COALESCE(pre.pre_orders, 0) AS pre_orders,
            COALESCE(pre.pre_gmv, 0.0) AS pre_gmv,
            COALESCE(pre.pre_var_cm, 0.0) AS pre_var_cm,
            COALESCE(pn.post_night_orders, 0) AS post_night_orders,
            COALESCE(pn.post_night_gmv, 0.0) AS post_night_gmv,
            COALESCE(pn.post_night_net_rev, 0.0) AS post_night_net_rev,
            COALESCE(pn.post_night_var_cm, 0.0) AS post_night_var_cm,
            COALESCE(pn.post_night_refund_gmv, 0.0) AS post_night_refund_gmv,
            COALESCE(pd.post_day_orders, 0) AS post_day_orders,
            COALESCE(pd.post_day_gmv, 0.0) AS post_day_gmv,
            COALESCE(pd.post_day_var_cm, 0.0) AS post_day_var_cm
        FROM experiment_assignment e
        JOIN customers c ON e.customer_id = c.customer_id
        LEFT JOIN pre ON e.customer_id = pre.customer_id
        LEFT JOIN post_night pn ON e.customer_id = pn.customer_id
        LEFT JOIN post_day pd ON e.customer_id = pd.customer_id
    """).df()

    orders_post_night = con.execute("""
        SELECT
            order_id, customer_id, city, week_num, hour_ist,
            gmv, discount, delivery_fee, net_revenue,
            (net_revenue - rider_cost - packaging_cost) AS var_cm,
            is_on_time, delivered_minutes, refunded_gmv, experiment_group
        FROM orders_delivered
        WHERE is_since_launch AND period = 'Night'
    """).df()

    orders_pre_all = con.execute("""
        SELECT gmv, discount, net_revenue, is_on_time, refunded_gmv, experiment_group
        FROM orders_delivered
        WHERE NOT is_since_launch
    """).df()

    # 1. SRM & Randomization Balance
    t_mask = users_df["experiment_group"] == "free_delivery"
    c_mask = users_df["experiment_group"] == "control"
    n_t = int(t_mask.sum())
    n_c = int(c_mask.sum())
    srm_stat, srm_p = stats.chisquare([n_t, n_c], f_exp=[21000, 21000])

    city_ct = pd.crosstab(users_df["city"], users_df["experiment_group"])
    city_chi2, city_p, _, _ = stats.chi2_contingency(city_ct)

    pre_orders_bal = diff_means_ci(
        users_df.loc[t_mask, "pre_orders"].to_numpy(),
        users_df.loc[c_mask, "pre_orders"].to_numpy(),
    )
    pre_gmv_bal = diff_means_ci(
        users_df.loc[t_mask, "pre_gmv"].to_numpy(),
        users_df.loc[c_mask, "pre_gmv"].to_numpy(),
    )
    pre_aov_bal = diff_means_ci(
        orders_pre_all.loc[orders_pre_all["experiment_group"] == "free_delivery", "gmv"].to_numpy(),
        orders_pre_all.loc[orders_pre_all["experiment_group"] == "control", "gmv"].to_numpy(),
    )

    # 2. Primary Post-Launch Night Effects (ITT across all 42,000 users)
    night_conv = diff_props_ci(
        int((users_df.loc[t_mask, "post_night_orders"] >= 1).sum()), n_t,
        int((users_df.loc[c_mask, "post_night_orders"] >= 1).sum()), n_c,
    )
    night_repeat_itt = diff_props_ci(
        int((users_df.loc[t_mask, "post_night_orders"] >= 2).sum()), n_t,
        int((users_df.loc[c_mask, "post_night_orders"] >= 2).sum()), n_c,
    )
    # Conditional repeat rate among night buyers
    t_buyers = users_df[t_mask & (users_df["post_night_orders"] >= 1)]
    c_buyers = users_df[c_mask & (users_df["post_night_orders"] >= 1)]
    night_repeat_cond = diff_props_ci(
        int((t_buyers["post_night_orders"] >= 2).sum()), len(t_buyers),
        int((c_buyers["post_night_orders"] >= 2).sum()), len(c_buyers),
    )

    night_freq = diff_means_ci(
        users_df.loc[t_mask, "post_night_orders"].to_numpy(),
        users_df.loc[c_mask, "post_night_orders"].to_numpy(),
    )
    _, mann_u_p = stats.mannwhitneyu(
        users_df.loc[t_mask, "post_night_orders"].to_numpy(),
        users_df.loc[c_mask, "post_night_orders"].to_numpy(),
        alternative="two-sided",
    )
    night_freq["mann_whitney_p"] = float(mann_u_p)

    night_var_cm_per_user = diff_means_ci(
        users_df.loc[t_mask, "post_night_var_cm"].to_numpy(),
        users_df.loc[c_mask, "post_night_var_cm"].to_numpy(),
    )

    # Order-level AOV, var CM per order, and on-time %
    o_t = orders_post_night["experiment_group"] == "free_delivery"
    o_c = orders_post_night["experiment_group"] == "control"
    night_aov = diff_means_ci(
        orders_post_night.loc[o_t, "gmv"].to_numpy(),
        orders_post_night.loc[o_c, "gmv"].to_numpy(),
    )
    night_var_cm_per_order = diff_means_ci(
        orders_post_night.loc[o_t, "var_cm"].to_numpy(),
        orders_post_night.loc[o_c, "var_cm"].to_numpy(),
    )
    night_ontime = diff_props_ci(
        int(orders_post_night.loc[o_t, "is_on_time"].sum()), int(o_t.sum()),
        int(orders_post_night.loc[o_c, "is_on_time"].sum()), int(o_c.sum()),
    )

    # Total orders & Day orders (Cannibalization vs Halo ITT)
    post_day_orders_itt = diff_means_ci(
        users_df.loc[t_mask, "post_day_orders"].to_numpy(),
        users_df.loc[c_mask, "post_day_orders"].to_numpy(),
    )
    post_total_orders_itt = diff_means_ci(
        (users_df.loc[t_mask, "post_day_orders"] + users_df.loc[t_mask, "post_night_orders"]).to_numpy(),
        (users_df.loc[c_mask, "post_day_orders"] + users_df.loc[c_mask, "post_night_orders"]).to_numpy(),
    )
    post_total_var_cm_itt = diff_means_ci(
        (users_df.loc[t_mask, "post_day_var_cm"] + users_df.loc[t_mask, "post_night_var_cm"]).to_numpy(),
        (users_df.loc[c_mask, "post_day_var_cm"] + users_df.loc[c_mask, "post_night_var_cm"]).to_numpy(),
    )

    # 3. Novelty Effect Check: Week-by-week (Weeks 9 to 16)
    weekly_rows = []
    for wk in range(9, 17):
        wk_ord = orders_post_night[orders_post_night["week_num"] == wk]
        wk_t_cnt = int((wk_ord["experiment_group"] == "free_delivery").sum())
        wk_c_cnt = int((wk_ord["experiment_group"] == "control").sum())
        wk_user_t = wk_ord[wk_ord["experiment_group"] == "free_delivery"].groupby("customer_id").size().reindex(users_df.loc[t_mask, "customer_id"], fill_value=0).to_numpy()
        wk_user_c = wk_ord[wk_ord["experiment_group"] == "control"].groupby("customer_id").size().reindex(users_df.loc[c_mask, "customer_id"], fill_value=0).to_numpy()
        res = diff_means_ci(wk_user_t, wk_user_c)
        conv_res = diff_props_ci(int((wk_user_t >= 1).sum()), n_t, int((wk_user_c >= 1).sum()), n_c)
        weekly_rows.append({
            "week_num": wk,
            "post_week": wk - 8,
            "free_orders": wk_t_cnt,
            "control_orders": wk_c_cnt,
            "free_orders_per_user": res["free_delivery_mean"],
            "control_orders_per_user": res["control_mean"],
            "freq_lift_pct": res["lift_pct"],
            "freq_lift_ci_95_low": res["lift_ci_95_pct"][0],
            "freq_lift_ci_95_high": res["lift_ci_95_pct"][1],
            "freq_p_value": res["p_value"],
            "free_conv_pct": conv_res["free_delivery_rate_pct"],
            "control_conv_pct": conv_res["control_rate_pct"],
            "conv_lift_pct": conv_res["lift_pct"],
        })
    weekly_df = pd.DataFrame(weekly_rows)
    weekly_df.to_csv(OUT_DIR / "experiment_weekly_novelty.csv", index=False)

    # 4. City-level experiment lift
    city_exp_rows = []
    for city, cdf in users_df.groupby("city"):
        tm = cdf["experiment_group"] == "free_delivery"
        cm = cdf["experiment_group"] == "control"
        r = diff_means_ci(cdf.loc[tm, "post_night_orders"].to_numpy(), cdf.loc[cm, "post_night_orders"].to_numpy())
        vcm = diff_means_ci(cdf.loc[tm, "post_night_var_cm"].to_numpy(), cdf.loc[cm, "post_night_var_cm"].to_numpy())
        city_exp_rows.append({
            "city": city,
            "free_users": int(tm.sum()),
            "control_users": int(cm.sum()),
            "free_orders_per_user": r["free_delivery_mean"],
            "control_orders_per_user": r["control_mean"],
            "lift_pct": r["lift_pct"],
            "p_value": r["p_value"],
            "free_var_cm_per_user": vcm["free_delivery_mean"],
            "control_var_cm_per_user": vcm["control_mean"],
            "var_cm_diff_per_user": vcm["abs_diff"],
        })
    city_exp_df = pd.DataFrame(city_exp_rows)
    city_exp_df.to_csv(OUT_DIR / "experiment_by_city.csv", index=False)

    # 5. Bonus 1: Halo / Habit Effect ("Do night users order more during the day too?")
    # Method A (Causal ITT): Free delivery vs control daytime orders post-launch & DiD (Post Day - Pre Day)
    users_df["did_day_orders"] = users_df["post_day_orders"] - users_df["pre_orders"]
    halo_itt_did = diff_means_ci(
        users_df.loc[t_mask, "did_day_orders"].to_numpy(),
        users_df.loc[c_mask, "did_day_orders"].to_numpy(),
    )
    # Method B (Observational DiD): Night adopters (>=1 night order post) vs Non-adopters (0 night orders post)
    users_df["is_night_user"] = users_df["post_night_orders"] >= 1
    ad_mask = users_df["is_night_user"]
    non_mask = ~ad_mask
    halo_obs_pre = diff_means_ci(users_df.loc[ad_mask, "pre_orders"].to_numpy(), users_df.loc[non_mask, "pre_orders"].to_numpy())
    halo_obs_post_day = diff_means_ci(users_df.loc[ad_mask, "post_day_orders"].to_numpy(), users_df.loc[non_mask, "post_day_orders"].to_numpy())
    halo_obs_did = diff_means_ci(users_df.loc[ad_mask, "did_day_orders"].to_numpy(), users_df.loc[non_mask, "did_day_orders"].to_numpy())

    # 6. Bonus 2: 4-Week Night Demand Forecast (Weeks 17-20: Nov 23 - Dec 20, 2026)
    # Fit both Combined (all users) and Control-only (steady-state post-subsidy demand, scaled 2x to full user base)
    daily_night = con.execute("""
        SELECT
            order_date_ist AS dt,
            city,
            COUNT(*) AS night_orders,
            COUNT(*) FILTER (WHERE experiment_group = 'control') AS ctrl_night_orders
        FROM orders_delivered
        WHERE is_since_launch AND period = 'Night'
        GROUP BY 1, 2
        ORDER BY 1, 2
    """).df()
    daily_night["dt"] = pd.to_datetime(daily_night["dt"])
    all_dates = pd.date_range("2026-09-28", "2026-11-22", freq="D")

    forecast_rows = []
    forecast_summary = []
    future_dates = pd.date_range("2026-11-23", "2026-12-20", freq="D")  # 28 days = 4 weeks

    def fit_predict(train_df: pd.DataFrame, col: str, target_dates: pd.DatetimeIndex, t_start: int):
        X_tr = pd.get_dummies(train_df["dow"], prefix="dow", drop_first=True, dtype=float)
        X_tr["t"] = train_df["t"].astype(float)
        X_tr["const"] = 1.0
        y_tr = train_df[col].to_numpy(dtype=float)
        beta, _, _, _ = np.linalg.lstsq(X_tr.to_numpy(), y_tr, rcond=None)
        resid_std = float(np.std(y_tr - X_tr.to_numpy() @ beta, ddof=X_tr.shape[1]))

        pred_df = pd.DataFrame({"dow": target_dates.day_of_week, "t": np.arange(t_start, t_start + len(target_dates))})
        X_pr = pd.get_dummies(pred_df["dow"], prefix="dow", drop_first=True, dtype=float)
        for c_name in X_tr.columns:
            if c_name not in X_pr.columns and c_name not in ("t", "const"):
                X_pr[c_name] = 0.0
        X_pr["t"] = pred_df["t"].astype(float)
        X_pr["const"] = 1.0
        X_pr = X_pr[X_tr.columns]
        preds = np.maximum(0.0, X_pr.to_numpy() @ beta)
        return preds, resid_std, float(beta[list(X_tr.columns).index("t")])

    ctrl_scale = 42000.0 / 20902.0
    for city in sorted(daily_night["city"].unique()):
        cdf = daily_night[daily_night["city"] == city].set_index("dt").reindex(all_dates, fill_value=0).copy()
        cdf["t"] = np.arange(len(cdf))
        cdf["dow"] = cdf.index.day_of_week
        cdf["ctrl_scaled_orders"] = cdf["ctrl_night_orders"] * ctrl_scale
        train = cdf.iloc[:49]
        val = cdf.iloc[49:]

        val_preds, _, _ = fit_predict(train, "night_orders", val.index, 49)
        val_mape = float(np.mean(np.abs(val["night_orders"].to_numpy() - val_preds) / np.maximum(1.0, val["night_orders"].to_numpy())) * 100.0)

        fut_preds, resid_std, daily_slope = fit_predict(cdf, "night_orders", future_dates, 56)
        ctrl_preds, _, ctrl_slope = fit_predict(cdf, "ctrl_scaled_orders", future_dates, 56)
        for dt, y_hat, y_ctrl in zip(future_dates, fut_preds, ctrl_preds):
            forecast_rows.append({
                "date": dt.strftime("%Y-%m-%d"),
                "week_num": int(((dt - pd.Timestamp("2026-08-03")).days // 7) + 1),
                "city": city,
                "predicted_night_orders": round(float(y_hat), 2),
                "predicted_organic_control_orders": round(float(y_ctrl), 2),
                "ci_95_low": round(max(0.0, float(y_hat - 1.96 * resid_std)), 2),
                "ci_95_high": round(float(y_hat + 1.96 * resid_std), 2),
            })

        hist_total = int(cdf["night_orders"].sum())
        fut_total = float(fut_preds.sum())
        ctrl_fut_total = float(ctrl_preds.sum())
        forecast_summary.append({
            "city": city,
            "last_8w_total_orders": hist_total,
            "next_4w_forecast_orders": round(fut_total, 0),
            "next_4w_organic_control_orders": round(ctrl_fut_total, 0),
            "daily_trend_slope": round(daily_slope, 3),
            "organic_control_daily_slope": round(ctrl_slope, 3),
            "week8_holdout_mape_pct": round(val_mape, 2),
            "projected_4w_store_cost_inr": 4 * 28 * 2300.0,
        })

    pd.DataFrame(forecast_rows).to_csv(OUT_DIR / "night_demand_forecast_4w.csv", index=False)

    results = {
        "randomization_and_balance": {
            "assigned_users": {"free_delivery": n_t, "control": n_c, "total": n_t + n_c},
            "srm_chi2": round(float(srm_stat), 4),
            "srm_p_value": round(float(srm_p), 4),
            "city_balance_chi2": round(float(city_chi2), 4),
            "city_balance_p_value": round(float(city_p), 4),
            "pre_launch_orders_per_user": pre_orders_bal,
            "pre_launch_gmv_per_user": pre_gmv_bal,
            "pre_launch_aov": pre_aov_bal,
        },
        "post_launch_night_effects": {
            "night_conversion_itt": night_conv,
            "night_orders_per_user_itt": night_freq,
            "night_repeat_2plus_itt": night_repeat_itt,
            "night_repeat_2plus_conditional_on_buyer": night_repeat_cond,
            "night_aov": night_aov,
            "night_var_cm_per_order": night_var_cm_per_order,
            "night_var_cm_per_assigned_user": night_var_cm_per_user,
            "night_ontime_pct": night_ontime,
        },
        "cannibalization_and_total_effects": {
            "post_day_orders_per_user_itt": post_day_orders_itt,
            "post_total_orders_per_user_itt": post_total_orders_itt,
            "post_total_var_cm_per_user_itt": post_total_var_cm_itt,
        },
        "weekly_novelty": weekly_rows,
        "city_heterogeneity": city_exp_rows,
        "bonus_halo_effect": {
            "causal_itt_did_day_orders": halo_itt_did,
            "observational_pre_orders_night_vs_non": halo_obs_pre,
            "observational_post_day_orders_night_vs_non": halo_obs_post_day,
            "observational_did_day_orders_night_vs_non": halo_obs_did,
            "night_adopters_count": int(ad_mask.sum()),
            "non_adopters_count": int(non_mask.sum()),
        },
        "bonus_4w_forecast_summary": forecast_summary,
    }

    (OUT_DIR / "experiment_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    con.close()
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    run_experiment_and_bonus()
