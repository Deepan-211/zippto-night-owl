"""Verification tests for Zippto Night Owl cleaning, SQL answers, unit economics, and dashboard."""
from __future__ import annotations

import json
from pathlib import Path
import duckdb
import pandas as pd
import pytest

from src.ask_data import answer_question
from src.config import load_cost_config, parse_named_queries
from src.dashboard_queries import get_connection, query_filtered_summary


def test_cleaning_audit_counts():
    audit = json.loads(Path("outputs/cleaning_audit.json").read_text(encoding="utf-8"))
    assert audit["raw_rows"] == 340249
    assert audit["utc_raw_rows"] == 102224
    assert audit["duplicate_rows_removed_total"] == 3702
    assert audit["delivered_orders_clean_all_16_weeks"] == 316981


def test_12_sql_queries_execute_and_match_margin():
    queries = parse_named_queries(Path("sql/12_questions.sql").read_text(encoding="utf-8"))
    assert len(queries) == 12

    db_file = Path("data/zippto.duckdb")
    if db_file.exists():
        con = duckdb.connect(str(db_file), read_only=True)
        results = {name: con.execute(stmt).df() for name, stmt in queries}
        assert int(results["q10_duplicate_order_rows_removed"]["duplicate_order_rows_removed"].iloc[0]) == 3702
        assert int(results["q11_raw_rows_in_utc"].iloc[0, 0]) == 102224
    else:
        # In CI (without gitignored raw CSVs / zippto.duckdb), verify Q1-Q9 & Q12 against committed Parquet
        con = get_connection()
        results = {
            name: con.execute(stmt).df()
            for name, stmt in queries
            if name not in ("q10_duplicate_order_rows_removed", "q11_raw_rows_in_utc")
        }

    assert int(results["q01_delivered_orders_16w"].iloc[0, 0]) == 316981

    q6 = results["q06_contribution_margin_night_vs_day"].set_index("period")
    assert round(float(q6.loc["Night", "contribution_margin_per_order"]), 2) == -21.52
    assert round(float(q6.loc["Day", "contribution_margin_per_order"]), 2) == 97.17

    q7 = results["q07_most_negative_city_night_margin"]
    assert q7.iloc[0]["city"] == "Hyderabad"
    assert round(float(q7.iloc[0]["contribution_margin_per_night_order"]), 2) == -52.14
    con.close()


def test_dashboard_queries_and_store_cost_parity():
    con = get_connection()
    all_cities = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
    all_hours = [
        "00:00-04:00 (Night)",
        "06:00-12:00 (Morning)",
        "12:00-17:00 (Afternoon)",
        "17:00-22:00 (Evening)",
        "22:00-24:00 (Late Day)",
    ]
    post_weeks = list(range(9, 17))
    res = query_filtered_summary(con, all_cities, ["00:00-04:00 (Night)"], post_weeks, ["control", "free_delivery"])
    assert not res["empty"]
    assert res["kpis"]["orders"] == 29343
    assert round(res["kpis"]["store_cost"], 2) == 2060800.0
    assert round(res["kpis"]["cm_per_order"], 2) == -21.52

    res_empty = query_filtered_summary(con, [], all_hours, post_weeks, ["control"])
    assert res_empty["empty"]
    con.close()


def test_ask_data_presets():
    con = get_connection()
    for prompt in [
        "What is the night contribution margin?",
        "Compare night and day contribution margin",
        "What is the night contribution margin by city?",
        "Show night orders and AOV by city since launch",
        "Which store has the lowest on-time % at night?",
        "Compare NIGHT15 and SAVE15 promo codes since launch",
        "Show Bengaluru night orders in week 12",
        "Compare night and day refund rate since launch",
        "What is the experiment lift per user for night orders?",
        "What is the repeat rate by city at night?",
    ]:
        out = answer_question(con, prompt)
        assert not out["df"].empty
        assert out["sql"]

    night_cm = answer_question(con, "What is the night contribution margin?")
    assert round(float(night_cm["df"]["contribution_margin_per_order"].iloc[0]), 2) == -21.52
    con.close()


def test_cloud_parquet_and_markdown_table():
    assert Path("data/experiment_assignment.parquet").exists()
    md_lines = Path("outputs/answer_table.md").read_text(encoding="utf-8").splitlines()
    q7_line = [ln for ln in md_lines if ln.startswith("| 7 |")][0]
    assert "\\|" in q7_line


def test_promo_and_organic_forecast_outputs():
    promo_df = pd.read_csv("outputs/unit_economics_promo.csv")
    assert set(["NIGHT15", "SAVE15", "NONE"]).issubset(set(promo_df["promo_code"]))
    hb_df = pd.read_csv("outputs/unit_economics_hour_band.csv")
    assert {"discount_per_order", "delivery_fee_per_order", "cm_after_store_per_order"}.issubset(set(hb_df.columns))
    scen_df = pd.read_csv("outputs/cfo_scenarios.csv")
    assert len(scen_df) == 4
    exp_json = json.loads(Path("outputs/experiment_results.json").read_text(encoding="utf-8"))
    fc = exp_json["bonus_4w_forecast_summary"]
    assert len(fc) == 4
    assert all("next_4w_organic_control_orders" in row for row in fc)


def test_streamlit_app_renders_cleanly():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(Path(__file__).resolve().parent.parent / "app.py", default_timeout=30)
    at.run()
    assert not at.exception, f"Streamlit raised exception: {at.exception}"
    assert len(at.title) == 1

    # Verify every navigation view renders cleanly with zero runtime errors
    options = list(at.sidebar.radio("nav_page").options)
    for opt in options[1:]:
        page_at = AppTest.from_file(Path(__file__).resolve().parent.parent / "app.py", default_timeout=30)
        page_at.run()
        page_at.sidebar.radio("nav_page").set_value(opt).run()
        assert not page_at.exception, f"Exception on page {opt}: {page_at.exception}"


def test_production_config_and_filter_validation():
    cfg = load_cost_config()
    assert cfg.gross_margin_on_goods == 0.22
    assert cfg.packaging_cost_per_order == 7.0
    assert cfg.night_store_cost_per_store_per_night_inr == 2300.0

    con = get_connection()
    with pytest.raises(ValueError, match="Invalid city"):
        query_filtered_summary(con, ["InvalidCity"], ["00:00-04:00 (Night)"], [9], ["control"])
    with pytest.raises(ValueError, match="Invalid week"):
        query_filtered_summary(con, ["Bengaluru"], ["00:00-04:00 (Night)"], [99], ["control"])
    con.close()

