# Zippto Night Owl Analytics (10-Minute Midnight Delivery)

End-to-end data audit, unit economics waterfall, A/B experiment readout, 1-page CFO decision memo, and interactive Streamlit dashboard settling the **CFO vs. Growth** debate on Zippto's midnight–4 AM IST launch.

**Live Links:**
- **Interactive Dashboard:** https://zippto-night-owl-yen66ute5ktxgcyl2gkank.streamlit.app/
- **Report PDF (CFO Memo + M1–M7 + Bonus):** [report/Zippto_Night_Owl_Report.pdf](report/Zippto_Night_Owl_Report.pdf)
- **12 Business Questions & SQL:** [outputs/answer_table.md](outputs/answer_table.md) · [sql/12_questions.sql](sql/12_questions.sql)

## Key Verdict

- **Overall Night Performance (Weeks 9–16):** 29,343 delivered night orders (16.89% of post-launch volume), **-₹21.52 contribution margin per order** (-₹6.32L over 8 weeks) vs. **+₹97.17/order** during the day.
- **Most Negative City:** **Hyderabad (-₹52.14/order)**, followed by **Gurugram (-₹50.65/order)**—crushed by ₹2,300/store-night fixed costs at ~23 orders/store-night.
- **The Hidden Profit Pocket:** **Bengaluru (+₹10.67/order)** and **Mumbai (+₹4.52/order)** are *already margin-positive* in the **Control group (₹25 delivery fee)**. Waiving the fee pushed them into losses (-₹12.79 and -₹20.95).
- **Experiment Novelty Decay:** Free delivery lifted pooled night orders/user by **+14.86%** (0.7467 vs. 0.6501, *p* = 1.66e-10), but weekly lift decayed from **+36.57% in Week 1** to **-0.03% in Week 8** (*p* = 0.994), with **no daytime habit halo** (*p* = 0.125).
- **Recommendation:** End blanket free delivery; keep Night Owl in Bengaluru & Mumbai at ₹25 fee; pause or consolidate Hyderabad & Gurugram until density clears 37.1 orders/store-night.

---

## Repository Structure

```text
├── app.py                              # Interactive Streamlit dashboard (M5 + Bonus Ask-the-Data)
├── sql/12_questions.sql                # Canonical DuckDB SQL for all 12 business questions (M3)
├── src/
│   ├── clean_data.py                   # M1 data quality audit & Parquet/DuckDB export
│   ├── run_questions_and_economics.py  # M2 unit economics & M3 answer table generator
│   ├── experiment_and_bonus.py         # M4 statistical readout, novelty curve, halo & 4W forecast
│   ├── dashboard_queries.py            # Shared DuckDB filter/drill-down engine for Streamlit
│   ├── ask_data.py                     # Natural-language-to-DuckDB-SQL engine (Bonus)
│   └── generate_report.py              # Publication-grade PDF generator (M1-M7 + CFO Memo)
├── outputs/
│   ├── answer_table.md / .csv          # Exact answers & SQL queries for Q1-Q12
│   ├── cleaning_audit.json             # Before/after counts for every data quality issue
│   ├── unit_economics_*.csv            # Margin waterfalls by city, hour band, & experiment arm
│   └── experiment_results.json         # Full statistical test outputs, CIs, and bonus metrics
├── report/
│   ├── Zippto_Night_Owl_Report.pdf     # Public PDF report (Page 1 = 1-Page CFO Memo)
│   └── CFO_Memo.md                     # Markdown version of the 1-page CFO Memo
├── tests/test_pipeline.py              # Automated pytest verification (cleaning, SQL, AppTest)
└── requirements.txt                    # Dependencies for Streamlit Cloud deployment
```

---

## Quickstart & Reproduction

1. **Run the interactive dashboard locally:**
   ```bash
   pip install -r requirements.txt
   streamlit run app.py
   ```
2. **Verify all metrics, SQL queries, and dashboard rendering:**
   ```bash
   pytest -v
   ```
3. **Rebuild everything from the raw dataset zip:**
   Place raw CSVs in `dataset/` and run:
   ```bash
   python src/clean_data.py
   python src/run_questions_and_economics.py
   python src/experiment_and_bonus.py
   python src/generate_report.py
   ```
