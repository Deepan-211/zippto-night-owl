# Zippto Night Owl Analytics — Architecture & Requirements Spec (PRD)

## 1. Objective
Settle the internal debate between **Finance (CFO)** and **Growth** on Zippto's midnight-to-4 AM IST delivery launch (launched 28 Sep 2026 across 4 cities, with a 50/50 free-delivery experiment) using cleaned transactional data, unit economics, and statistical experiment analysis.

## 2. Data Model & Definitions
- **Raw Tables (`dataset/`):**
  - `orders.csv` (~340k rows, 16 weeks starting 3 Aug 2026)
  - `customers.csv` (42k customers)
  - `experiment_assignment.csv` (42k customers: `free_delivery` vs `control`)
  - `stores.csv` (28 stores across 4 cities, `night_enabled` flag)
  - `riders.csv` (240 riders)
  - `cost_sheet.json` & `cost_rider_by_hour.csv`
- **Canonical Definitions (`dataset/questions.md`):**
  - **Night window:** `00:00` to `04:00` IST (`hour_ist IN (0, 1, 2, 3)` — verified against `cost_rider_by_hour.csv` and dataset boundaries during audit). Everything else is **Day**.
  - **Since launch:** Orders placed `>= 2026-09-28 00:00:00 IST`.
  - **Cleaned scope:** Delivered orders only, duplicates removed, test orders excluded, city spellings normalized, timestamps converted to IST. Refunds are negative rows linked by `order_id`.
  - **Net Revenue:** `0.22 * (GMV - discount) + delivery_fee`.
  - **Night Store Cost:** `2300.0` INR per `night_enabled` store per night since launch, including store-nights with zero orders.

## 3. Deliverables & Architecture
| Requirement | Artifact |
|---|---|
| M1: Data Quality Audit | `src/clean_data.py`, `outputs/cleaning_audit.json`, `data/*.parquet` |
| M2: Unit Economics | `src/run_questions_and_economics.py`, `outputs/unit_economics_*.csv` |
| M3: 12 Business Questions | `sql/12_questions.sql`, `outputs/answer_table.csv` & `outputs/answer_table.md` |
| M4: Experiment Readout | `src/experiment_and_bonus.py`, `outputs/experiment_results.json` |
| M5: Live Dashboard | `app.py` (Streamlit + Plotly, filters, drill-down, Ask-the-Data tab) |
| M6: 1-Page CFO Memo | `report/Zippto_Night_Owl_Report.pdf` (Page 1) & `report/CFO_Memo.md` |
| M7: AI Judgment | Documented in `report/Zippto_Night_Owl_Report.pdf` |
| Bonus | Halo effect, 4-week organic/combined forecast, `src/ask_data.py` |
| Verification | `tests/test_pipeline.py` (pytest verifying counts, SQL parity, margin math, `AppTest`) |
