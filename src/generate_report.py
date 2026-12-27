"""Generate publication-grade PDF report (Page 1 = 1-Page CFO Memo, Pages 2+ = M1-M4, M7, Bonus)."""
from __future__ import annotations

import json
from pathlib import Path
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUT_DIR = Path("outputs")
REPORT_DIR = Path("report")

INK = colors.HexColor("#18181B")
MUTED = colors.HexColor("#52525B")
TEAL = colors.HexColor("#0F766E")
RED = colors.HexColor("#B91C1C")
PAPER = colors.HexColor("#F8F7F4")
SAND = colors.HexColor("#EFECE6")
BORDER = colors.HexColor("#D6D3CD")


def styled_table(data: list[list], col_widths: list[float] | None = None, font_size: int = 8) -> Table:
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), INK),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), font_size),
        ("LEADING", (0, 0), (-1, -1), font_size + 2.5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PAPER]),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def build_pdf() -> Path:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    pdf_path = REPORT_DIR / "Zippto_Night_Owl_Report.pdf"

    audit = json.loads((OUT_DIR / "cleaning_audit.json").read_text(encoding="utf-8"))
    exp = json.loads((OUT_DIR / "experiment_results.json").read_text(encoding="utf-8"))
    answers_df = pd.read_csv(OUT_DIR / "answer_table.csv")
    ue_city = pd.read_csv(OUT_DIR / "unit_economics_city_period.csv")
    ue_night_exp = pd.read_csv(OUT_DIR / "unit_economics_night_city_exp.csv")
    novelty_df = pd.read_csv(OUT_DIR / "experiment_weekly_novelty.csv")

    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontName="Times-Bold", fontSize=17, leading=20, textColor=INK, spaceAfter=4)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontName="Times-Bold", fontSize=12.5, leading=15, textColor=TEAL, spaceBefore=8, spaceAfter=4)
    sub = ParagraphStyle("Sub", parent=styles["Normal"], fontName="Helvetica", fontSize=9, leading=12, textColor=MUTED, spaceAfter=6)
    body = ParagraphStyle("Body", parent=styles["Normal"], fontName="Helvetica", fontSize=9, leading=12.5, textColor=INK, spaceAfter=4)
    bullet = ParagraphStyle("Bullet", parent=body, leftIndent=10, bulletIndent=0, spaceAfter=3)
    cell_p = ParagraphStyle("CellP", parent=styles["Normal"], fontName="Helvetica", fontSize=7.5, leading=9.5, textColor=INK)
    cell_bold = ParagraphStyle("CellB", parent=cell_p, fontName="Helvetica-Bold", textColor=colors.white)
    memo_box = ParagraphStyle("MemoBox", parent=body, backColor=SAND, borderPadding=6, fontSize=9, leading=12.5)

    doc = SimpleDocTemplate(
        str(pdf_path), pagesize=A4,
        leftMargin=15 * mm, rightMargin=15 * mm, topMargin=13 * mm, bottomMargin=13 * mm,
        title="Zippto Night Owl Analytics Report",
    )
    story = []

    # ==================== PAGE 1: STRICTLY 1-PAGE CFO MEMO (M6) ====================
    story.append(Paragraph("MEMORANDUM — ZIPPTO NIGHT OWL (00:00–04:00 IST) GO-FORWARD DECISION", h1))
    story.append(Paragraph("<b>To:</b> Chief Financial Officer &amp; VP Growth &nbsp;|&nbsp; <b>From:</b> Data Analytics &nbsp;|&nbsp; <b>Scope:</b> 16 Weeks (316,981 Delivered Orders; 42,000 Experiment Users)", sub))

    story.append(Paragraph(
        "<b>EXECUTIVE DECISION: End the free-delivery subsidy immediately, keep Night Owl live in Bengaluru and Mumbai at the standard Rs 25 fee, and pause Night Owl in Hyderabad and Gurugram</b> (unless restricted to 00:00–02:00 IST at top stores until density exceeds 37 orders/store-night). Both sides of the debate are half-right: <i>blanket night ops and free delivery burn cash, but Bengaluru and Mumbai are already profitable without subsidies.</i>",
        memo_box,
    ))
    story.append(Spacer(1, 5))

    memo_kpis = [
        ["Metric (Weeks 9–16)", "Day (06–24h)", "Night (00–04h)", "BLR Control (Rs 25)", "HYD Overall"],
        ["Delivered Orders", "144,383 (83.1%)", "29,343 (16.9%)", "4,731", "5,061"],
        ["AOV / Refund Rate", "Rs 575.30 / 1.81%", "Rs 475.08 / 2.72%", "Rs 473.65 / —", "Rs 478.21 / —"],
        ["Contribution Margin / Order", "+Rs 97.17", "-Rs 21.52", "+Rs 10.67 (Profitable)", "-Rs 52.14 (Worst)"],
    ]
    story.append(styled_table(memo_kpis, col_widths=[45 * mm, 34 * mm, 34 * mm, 36 * mm, 31 * mm], font_size=8))
    story.append(Spacer(1, 5))

    story.append(Paragraph("Three Pieces of Evidence", h2))
    story.append(Paragraph(
        "<b>1. Nights lose Rs 21.52/order overall (-Rs 6.32L in 8 weeks), but Control orders in Bengaluru and Mumbai are already margin-positive.</b> "
        "Every night-enabled store incurs Rs 2,300/night in fixed cost (Rs 20.61L across 896 store-nights = Rs 70.23/order). In Hyderabad (22.6 orders/store-night) and Gurugram (23.4), fixed overhead eats Rs 101.80 and Rs 98.34 per order, yielding -Rs 52.14 and -Rs 50.65 CM/order. By contrast, Bengaluru (45.0 orders/store-night) and Mumbai (40.1) generate <b>+Rs 10.67</b> and <b>+Rs 4.52</b> CM/order in Control (Rs 25 fee); waiving the fee pushed them into losses (-Rs 12.79 and -Rs 20.95).",
        bullet,
    ))
    story.append(Paragraph(
        "<b>2. Free delivery produced a short-lived novelty spike that decayed to zero by Week 8, while destroying margin.</b> "
        "Across all 8 launch weeks, free delivery lifted night orders/user by +14.86% (0.7467 vs. 0.6501, 95% CI [+9.99%, +19.72%], p = 1.66e-10). However, week-by-week lift collapsed monotonically from <b>+36.57% in Week 1</b> (p = 5.6e-17) to <b>-0.03% in Week 8</b> (0.0842 vs. 0.0843, p = 0.994). It did not acquire new night buyers (conversion 21.53% vs. 21.18%, p = 0.377) or raise AOV (p = 0.707), and cut variable CM by <b>Rs 12.48/user</b> (-31.0%, p = 5.5e-48).",
        bullet,
    ))
    story.append(Paragraph(
        "<b>3. Night delivery creates no daytime habit halo.</b> "
        "Growth's thesis that night orders spill into daytime habit fails both tests: causal ITT DiD on daytime orders between treatment and control is +0.039 orders/user (p = 0.125), and observational DiD comparing night adopters (n=8,968) vs. non-adopters (n=33,032) is -0.053 orders/user (p = 0.089). Night orders also suffer a 50% higher refund rate (2.72% vs. 1.81% day).",
        bullet,
    ))

    story.append(Paragraph("Key Risks &amp; Mitigations", h2))
    story.append(Paragraph(
        "<b>• Retention risk when removing free delivery:</b> Low—Week 8 Control volume (1,761 orders) already matched Free Delivery (1,777). Pair fee restoration with a Rs 499+ minimum-order waiver to protect larger baskets.<br/>"
        "<b>• Refund erosion:</b> Under the cost-sheet formula, refunds are excluded from net revenue; deducting 100% of refunded GMV pushes night CM from -Rs 21.52 to -Rs 34.44/order (Hyderabad -Rs 63.64). Audit night dark-store picking accuracy.<br/>"
        "<b>• Late-hour idle burn (02:00–04:00):</b> 71.8% of night orders arrive between 00:00 and 02:00 IST. Trimming 02:00–04:00 hours if store costs are proratable—or keeping only 1–2 flagship stores open in HYD/GUR—protects competitive presence without full-fleet cash burn.",
        body,
    ))
    story.append(PageBreak())

    # ==================== PAGE 2: M1 DATA QUALITY & M2 UNIT ECONOMICS ====================
    story.append(Paragraph("M1. Data Quality Audit &amp; Cleaning Summary", h1))
    story.append(Paragraph(
        "Raw orders.csv contains 340,249 rows over 16 weeks (3 Aug – 22 Nov 2026). Every planted anomaly was isolated, quantified before/after, and verified against dimensions.",
        sub,
    ))
    dq_raw = [
        ["Cleaning Step / Issue", "Rows Affected", "Before -> After", "Fix Applied"],
        ["1. Mixed UTC & IST timestamps", f"{audit['utc_raw_rows']:,} UTC rows", "340,249 -> 340,249", "Shifted legacy_pos ('Z') timestamps +05:30 to IST; verified 0 pre-launch 00-04h orders"],
        ["2. City spelling variants", f"{audit['non_canonical_city_raw_rows']:,} rows", "13 strings -> 4 cities", "Mapped BLR/Bangalore/bengaluru -> Bengaluru; Bombay/mumbai -> Mumbai; Gurgaon -> Gurugram; Hyd -> Hyderabad"],
        ["3. Duplicate order_id rows", f"{audit['duplicate_rows_removed_total']:,} duplicates", "340,249 -> 336,547", "Removed 3,702 extra rows (1,133 exact + 2,569 differing only by city spelling or UTC/IST source mirror)"],
        ["4. QA Test orders", f"{audit['test_rows_removed_after_dedup']:,} test rows", "336,547 -> 335,647", "Excluded is_test=True (C_TEST_QA, Rs 1.00 GMV); 917 raw / 900 post-dedup"],
        ["5. Negative refund rows (-R)", f"{audit['refund_rows_linked_via_order_id']:,} refunds", "335,647 -> 325,642", "Linked Oxxxxxx-R to parent order_id so refunds inherit original order city/period/date"],
        ["6. Cancelled orders", f"{audit['cancelled_rows_excluded']:,} cancelled", "325,642 -> 316,981", "Filtered to status='DELIVERED' per cleaned delivered-order scope"],
    ]
    dq_table = [
        [Paragraph(c, cell_bold) for c in dq_raw[0]],
        *[[Paragraph(c, cell_p) for c in row] for row in dq_raw[1:]],
    ]
    story.append(styled_table(dq_table, col_widths=[42 * mm, 28 * mm, 33 * mm, 77 * mm], font_size=7.5))
    story.append(Spacer(1, 8))

    story.append(Paragraph("M2. Unit Economics Waterfall (Since Launch: Weeks 9–16)", h1))
    story.append(Paragraph(
        "Formula: Net Revenue = 22% x (GMV - discount) + delivery_fee. Night store cost = Rs 2,300 x 16 night-enabled stores x 56 nights = Rs 2,060,800 (Rs 515,200/city), allocated across all night orders including store-nights.",
        sub,
    ))
    ue_rows = [["City", "Period", "Orders", "AOV", "Net Rev", "Rider", "Pkg", "Store/Ord", "CM / Order", "CM (100% Ref Adj)"]]
    for _, r in ue_city.iterrows():
        ue_rows.append([
            r["city"], r["period"], f"{int(r['orders']):,}",
            f"Rs {r['aov_gmv']:.2f}", f"Rs {r['net_revenue_per_order']:.2f}",
            f"Rs {r['rider_cost_per_order']:.2f}", "Rs 7.00",
            f"Rs {r['store_cost_per_order']:.2f}", f"Rs {r['cm_per_order']:.2f}",
            f"Rs {r['cm_per_order_refund_100pct']:.2f}",
        ])
    story.append(styled_table(ue_rows, col_widths=[20 * mm, 13 * mm, 16 * mm, 17 * mm, 18 * mm, 15 * mm, 13 * mm, 19 * mm, 22 * mm, 27 * mm], font_size=7.5))
    story.append(Spacer(1, 6))

    story.append(Paragraph("Night Contribution Margin by City x Experiment Arm (Rs / Order)", h2))
    nce_rows = [["City", "Experiment Group", "Night Orders", "Avg Fee", "Net Rev", "CM Before Store", "Store Cost/Ord", "CM After Store"]]
    for _, r in ue_night_exp.iterrows():
        nce_rows.append([
            r["city"], r["experiment_group"], f"{int(r['night_orders']):,}",
            f"Rs {r['avg_delivery_fee']:.2f}", f"Rs {r['net_rev_per_order']:.2f}",
            f"Rs {r['cm_before_store_per_order']:.2f}", f"Rs {r['city_store_cost_per_order']:.2f}",
            f"Rs {r['cm_after_city_store_per_order']:.2f}",
        ])
    story.append(styled_table(nce_rows, col_widths=[22 * mm, 26 * mm, 21 * mm, 18 * mm, 20 * mm, 25 * mm, 24 * mm, 24 * mm], font_size=7.5))
    story.append(PageBreak())

    # ==================== PAGE 3: M3 12 BUSINESS QUESTIONS ====================
    story.append(Paragraph("M3. The 12 Business Questions — Answer Table", h1))
    story.append(Paragraph("All metrics computed via DuckDB SQL (sql/12_questions.sql) on cleaned delivered orders (and raw orders for Q10–Q11).", sub))
    q_rows = [[Paragraph("<b>#</b>", cell_bold), Paragraph("<b>Question</b>", cell_bold), Paragraph("<b>Answer</b>", cell_bold), Paragraph("<b>Core SQL Logic</b>", cell_bold)]]
    for _, r in answers_df.iterrows():
        short_sql = " ".join(str(r["sql_query"]).split())
        if len(short_sql) > 155:
            short_sql = short_sql[:152] + "..."
        ans_txt = str(r["answer"]).replace("₹", "Rs ")
        q_rows.append([
            Paragraph(str(int(r["question_num"])), cell_p),
            Paragraph(str(r["question"]).replace("₹", "Rs "), cell_p),
            Paragraph(ans_txt, cell_p),
            Paragraph(f"<font name='Courier' size='6.5'>{short_sql}</font>", cell_p),
        ])
    story.append(styled_table(q_rows, col_widths=[8 * mm, 48 * mm, 64 * mm, 60 * mm], font_size=7))
    story.append(PageBreak())

    # ==================== PAGE 4: M4 EXPERIMENT READOUT, M7 AI JUDGMENT & BONUS ====================
    story.append(Paragraph("M4. Experiment Readout &amp; Novelty Effect (Free Delivery vs. Control)", h1))
    rand = exp["randomization_and_balance"]
    eff = exp["post_launch_night_effects"]
    can = exp["cannibalization_and_total_effects"]
    story.append(Paragraph(
        f"<b>Randomization &amp; Pre-Period Balance (Pass):</b> {rand['assigned_users']['free_delivery']:,} free_delivery vs. {rand['assigned_users']['control']:,} control users "
        f"(SRM chi2={rand['srm_chi2']}, p={rand['srm_p_value']}; city balance p={rand['city_balance_p_value']}; pre-launch orders/user 3.408 vs. 3.414, p={rand['pre_launch_orders_per_user']['p_value']:.3f}; pre-launch AOV p={rand['pre_launch_aov']['p_value']:.3f}).",
        body,
    ))
    exp_rows = [
        ["Metric (Post-Launch ITT)", "Free Delivery", "Control", "Lift / Diff", "95% CI", "p-value"],
        ["Night Orders / User (Q12)", "0.7467", "0.6501", "+14.86%", "[+9.99%, +19.72%]", "1.66e-10"],
        ["Night Buyer Conversion (%)", "21.53%", "21.18%", "+0.35 pp", "[-0.43, +1.14 pp]", "0.377 (NS)"],
        ["Night Repeat 2+ (% of Users)", "18.97%", "17.63%", "+1.34 pp", "[+0.60, +2.08 pp]", "0.0004"],
        ["Night AOV (Rs)", "Rs 475.54", "Rs 474.54", "+0.21%", "[-0.88%, +1.30%]", "0.707 (NS)"],
        ["Night Var CM / User (Rs)", "Rs 27.82", "Rs 40.30", "-Rs 12.48 (-31.0%)", "[-Rs 14.16, -Rs 10.80]", "5.5e-48"],
        ["Post Day Orders / User", "3.4539", "3.4213", "+0.95%", "[-0.77%, +2.67%]", "0.275 (NS)"],
    ]
    story.append(styled_table(exp_rows, col_widths=[45 * mm, 24 * mm, 22 * mm, 31 * mm, 34 * mm, 24 * mm], font_size=7.5))
    story.append(Spacer(1, 5))

    nov_rows = [["Post Week", "Free Ord/User", "Ctrl Ord/User", "Freq Lift %", "95% CI", "p-value"]]
    for _, r in novelty_df.iterrows():
        nov_rows.append([
            f"Wk {int(r['post_week'])} (W{int(r['week_num'])})",
            f"{r['free_orders_per_user']:.4f}", f"{r['control_orders_per_user']:.4f}",
            f"{r['freq_lift_pct']:+.2f}%", f"[{r['freq_lift_ci_95_low']:+.1f}%, {r['freq_lift_ci_95_high']:+.1f}%]",
            f"{r['freq_p_value']:.4g}",
        ])
    story.append(styled_table(nov_rows, col_widths=[28 * mm, 28 * mm, 28 * mm, 25 * mm, 43 * mm, 28 * mm], font_size=7.5))
    story.append(Spacer(1, 6))

    story.append(Paragraph("Bonus Analyses: Daytime Halo &amp; 4-Week Night Forecast (Weeks 17–20)", h2))
    fc_rows = [["City", "Last 8W Orders", "Next 4W Forecast", "Wk 8 Holdout MAPE", "4W Fixed Store Cost"]]
    for r in exp["bonus_4w_forecast_summary"]:
        fc_rows.append([
            r["city"], f"{r['last_8w_total_orders']:,}", f"{int(r['next_4w_forecast_orders']):,}",
            f"{r['week8_holdout_mape_pct']:.2f}%", f"Rs {r['projected_4w_store_cost_inr']:,.0f}",
        ])
    story.append(styled_table(fc_rows, col_widths=[32 * mm, 34 * mm, 38 * mm, 38 * mm, 38 * mm], font_size=7.5))
    story.append(Spacer(1, 6))

    story.append(Paragraph("M7. AI Judgment: How AI Helped, Verification &amp; One Concrete Failure Caught", h1))
    story.append(Paragraph(
        "<b>Where AI helped:</b> Automated raw schema profiling across 340,249 rows, generated parameterized DuckDB SQL queries for all 12 metrics, implemented Welch/delta-method CI tests and 4-week OLS+DOW forecasts, and built the Streamlit dashboard + Ask-the-Data SQL assistant.<br/>"
        "<b>How we verified it:</b> Audited every cleaning step with exact row accounting (340,249 -&gt; 336,547 -&gt; 335,647 -&gt; 316,981), confirmed zero pre-launch 00:00–04:00 orders after +05:30 IST shifting, reconciled DuckDB outputs against pandas/scipy, and added an automated pytest suite (tests/test_pipeline.py).<br/>"
        "<b>One place AI was wrong:</b> In our initial exploratory pass, AI assumed refund rows used an '_R' suffix (REPLACE(order_id, '_R', '')) and checked refund linkage directly against raw timestamps—returning <b>0 matches</b>. Inspecting raw REFUNDED rows uncovered two subtle truths: (1) refund IDs actually use a hyphen ('O0306630-R'), and (2) refund rows are stamped ~6 hours after order placement, shifting 35 pre-launch Sep 27 orders into post-launch and flipping 4,374 orders across the Day/Night boundary. Fixing the parent join prevented misstating Net GMV and refund rates.",
        body,
    ))

    doc.build(story)
    print(f"PDF generated at {pdf_path}")
    return pdf_path


if __name__ == "__main__":
    build_pdf()
