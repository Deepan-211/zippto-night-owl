"""Generate publication-grade PDF report (Page 1 = 1-Page CFO Memo, Pages 2+ = M1-M4, Bonus, M7, Full SQL)."""
from __future__ import annotations

import json
from pathlib import Path
import pandas as pd

from src.config import OUT_DIR, REPORT_DIR, SQL_PATH, parse_named_queries
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, String
from reportlab.graphics.widgets.markers import makeMarker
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

INK = colors.HexColor("#18181B")
MUTED = colors.HexColor("#52525B")
TEAL = colors.HexColor("#0F766E")
AMBER = colors.HexColor("#D97706")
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
        ("LEADING", (0, 0), (-1, -1), font_size + 2.3),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PAPER]),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def build_city_exp_bar_chart(ue_night_exp: pd.DataFrame) -> Drawing:
    """Vector grouped bar chart: Night Margin/Order by City x Experiment Arm."""
    cities = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
    ctrl_vals, free_vals = [], []
    for c in cities:
        sub = ue_night_exp[ue_night_exp["city"] == c].set_index("experiment_group")
        ctrl_vals.append(float(sub.loc["control", "cm_after_city_store_per_order"]))
        free_vals.append(float(sub.loc["free_delivery", "cm_after_city_store_per_order"]))

    d = Drawing(175 * mm, 44 * mm)
    d.add(String(0, 39 * mm, "Night Contribution Margin / Order: Control (Rs 25 Fee) vs. Free Delivery", fontName="Helvetica-Bold", fontSize=8.5, fillColor=INK))
    d.add(String(118 * mm, 39 * mm, "■ Control", fontName="Helvetica-Bold", fontSize=7.2, fillColor=TEAL))
    d.add(String(142 * mm, 39 * mm, "■ Free Delivery", fontName="Helvetica-Bold", fontSize=7.2, fillColor=AMBER))

    bc = VerticalBarChart()
    bc.x = 16 * mm
    bc.y = 7 * mm
    bc.height = 29 * mm
    bc.width = 152 * mm
    bc.data = [ctrl_vals, free_vals]
    bc.categoryAxis.categoryNames = cities
    bc.categoryAxis.labelAxisMode = "low"
    bc.categoryAxis.labels.boxAnchor = "n"
    bc.categoryAxis.labels.dy = -4
    bc.categoryAxis.labels.fontName = "Helvetica"
    bc.categoryAxis.labels.fontSize = 8
    bc.valueAxis.valueMin = -75
    bc.valueAxis.valueMax = 25
    bc.valueAxis.valueStep = 25
    bc.valueAxis.labels.fontName = "Helvetica"
    bc.valueAxis.labels.fontSize = 7.5
    bc.groupSpacing = 14
    bc.barSpacing = 2
    bc.bars[0].fillColor = TEAL
    bc.bars[1].fillColor = AMBER
    bc.barLabels.nudge = 4
    bc.barLabelFormat = "%+.1f"
    bc.barLabels.fontName = "Helvetica"
    bc.barLabels.fontSize = 6.5
    d.add(bc)
    return d


def build_novelty_line_chart(novelty_df: pd.DataFrame) -> Drawing:
    """Vector line chart: Weekly treatment lift decay across post-launch Weeks 1-8."""
    pts = [(float(r["post_week"]), float(r["freq_lift_pct"])) for _, r in novelty_df.iterrows()]
    zero_line = [(1.0, 0.0), (8.0, 0.0)]

    d = Drawing(175 * mm, 45 * mm)
    d.add(String(0, 40 * mm, "Novelty Decay: Night Orders / User Lift % (Post-Launch Weeks 1–8)", fontName="Helvetica-Bold", fontSize=8.5, fillColor=INK))

    lp = LinePlot()
    lp.x = 16 * mm
    lp.y = 7 * mm
    lp.height = 29 * mm
    lp.width = 152 * mm
    lp.data = [pts, zero_line]
    lp.xValueAxis.valueMin = 1
    lp.xValueAxis.valueMax = 8
    lp.xValueAxis.valueStep = 1
    lp.xValueAxis.labels.fontName = "Helvetica"
    lp.xValueAxis.labels.fontSize = 7.5
    lp.yValueAxis.valueMin = -10
    lp.yValueAxis.valueMax = 45
    lp.yValueAxis.valueStep = 15
    lp.yValueAxis.labels.fontName = "Helvetica"
    lp.yValueAxis.labels.fontSize = 7.5
    lp.lines[0].strokeColor = RED
    lp.lines[0].strokeWidth = 2
    lp.lines[0].symbol = makeMarker("Circle")
    lp.lines[0].symbol.fillColor = RED
    lp.lines[0].symbol.size = 4
    lp.lines[1].strokeColor = MUTED
    lp.lines[1].strokeWidth = 0.8
    lp.lines[1].strokeDashArray = [3, 2]
    d.add(lp)
    d.add(String(20 * mm, 33 * mm, "+36.6% (Wk 1)", fontName="Helvetica-Bold", fontSize=7, fillColor=RED))
    d.add(String(142 * mm, 17 * mm, "-0.03% (Wk 8)", fontName="Helvetica-Bold", fontSize=7, fillColor=RED))
    return d


def build_pdf() -> Path:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    pdf_path = REPORT_DIR / "Zippto_Night_Owl_Report.pdf"

    audit = json.loads((OUT_DIR / "cleaning_audit.json").read_text(encoding="utf-8"))
    exp = json.loads((OUT_DIR / "experiment_results.json").read_text(encoding="utf-8"))
    answers_df = pd.read_csv(OUT_DIR / "answer_table.csv")
    ue_city = pd.read_csv(OUT_DIR / "unit_economics_city_period.csv")
    ue_hour = pd.read_csv(OUT_DIR / "unit_economics_hour_band.csv")
    ue_night_exp = pd.read_csv(OUT_DIR / "unit_economics_night_city_exp.csv")
    ue_promo = pd.read_csv(OUT_DIR / "unit_economics_promo.csv")
    scenarios_df = pd.read_csv(OUT_DIR / "cfo_scenarios.csv")
    city_exp_df = pd.read_csv(OUT_DIR / "experiment_by_city.csv")
    novelty_df = pd.read_csv(OUT_DIR / "experiment_weekly_novelty.csv")
    full_queries = parse_named_queries(SQL_PATH.read_text(encoding="utf-8"))

    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontName="Times-Bold", fontSize=16, leading=19, textColor=INK, spaceAfter=3)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontName="Times-Bold", fontSize=11.5, leading=14, textColor=TEAL, spaceBefore=6, spaceAfter=3)
    sub = ParagraphStyle("Sub", parent=styles["Normal"], fontName="Helvetica", fontSize=8.6, leading=11.2, textColor=MUTED, spaceAfter=4)
    body = ParagraphStyle("Body", parent=styles["Normal"], fontName="Helvetica", fontSize=8.7, leading=12.0, textColor=INK, spaceAfter=4)
    bullet = ParagraphStyle("Bullet", parent=body, leftIndent=10, bulletIndent=0, spaceAfter=3)
    cell_p = ParagraphStyle("CellP", parent=styles["Normal"], fontName="Helvetica", fontSize=7.2, leading=9.2, textColor=INK)
    cell_bold = ParagraphStyle("CellB", parent=cell_p, fontName="Helvetica-Bold", textColor=colors.white)
    sql_style = ParagraphStyle("SqlCode", parent=styles["Normal"], fontName="Courier", fontSize=6.6, leading=8.4, textColor=INK, backColor=PAPER, borderPadding=4, spaceBefore=3, spaceAfter=6)
    memo_box = ParagraphStyle("MemoBox", parent=body, backColor=SAND, borderPadding=6, fontSize=8.8, leading=12)

    doc = SimpleDocTemplate(
        str(pdf_path), pagesize=A4,
        leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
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
    story.append(Spacer(1, 4))

    story.append(Paragraph("Three Pieces of Evidence", h2))
    story.append(Paragraph(
        "<b>1. Nights lose Rs 21.52/order overall (-Rs 6.32L in 8 weeks), but Control orders in Bengaluru and Mumbai are already margin-positive.</b> "
        "Every night-enabled store incurs Rs 2,300/night in fixed cost (Rs 20.61L across 896 store-nights = Rs 70.23/order). In Hyderabad (22.6 orders/store-night) and Gurugram (23.4), fixed overhead eats Rs 101.80 and Rs 98.34/order, yielding -Rs 52.14 and -Rs 50.65 CM/order. By contrast, Bengaluru (45.0 orders/store-night) and Mumbai (40.1) generate <b>+Rs 10.67</b> and <b>+Rs 4.52</b> CM/order in Control (Rs 25 fee); waiving the fee pushed them into losses (-Rs 12.79 and -Rs 20.95), worsened when stacked with NIGHT15 promos (Rs 25.15 variable CM). Implementing our recommendation swings 8-week night CM from <b>-Rs 6.32L to +Rs 63.5k</b>.",
        bullet,
    ))
    story.append(Paragraph(
        "<b>2. Free delivery produced a short-lived novelty spike that decayed to zero by Week 8, while destroying margin.</b> "
        "Across all 8 launch weeks, free delivery lifted night orders/user by +14.86% (0.7467 vs. 0.6501, 95% CI [+9.99%, +19.72%], p = 1.66e-10). However, week-by-week lift collapsed monotonically from <b>+36.57% in Week 1</b> (p = 5.6e-17) to <b>-0.03% in Week 8</b> (0.0842 vs. 0.0843, p = 0.994), while organic Control demand actually grew (+0.02 to +0.23 orders/day in BLR/MUM/GUR). Free delivery did not lift buyer conversion (p = 0.377) or AOV (p = 0.707) and cut variable CM by <b>Rs 12.48/user</b> (-31.0%, p = 5.5e-48).",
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
        "<b>• Refund erosion:</b> Deducting 100% of refunded GMV pushes night CM from -Rs 21.52 to -Rs 34.44/order (Hyderabad -Rs 63.64). Audit night dark-store picking accuracy.<br/>"
        "<b>• Late-hour idle burn (02:00–04:00):</b> 71.8% of night orders arrive between 00:00 and 02:00 IST. Trimming 02:00–04:00 hours—or keeping 1–2 flagship stores in HYD/GUR—protects presence while capping cash burn.",
        body,
    ))
    story.append(PageBreak())

    # ==================== PAGE 2: M1 DATA QUALITY & CITY/DUPLICATE AUDIT ====================
    story.append(Paragraph("M1. Data Quality Audit &amp; Cleaning Summary", h1))
    story.append(Paragraph(
        "Raw orders.csv contains 340,249 rows over 16 weeks (3 Aug – 22 Nov 2026). Every planted anomaly was isolated, verified against dimensions, and logged before/after.",
        sub,
    ))
    dq_raw = [
        ["Cleaning Step / Issue", "Rows Affected", "Before -> After", "Fix Applied"],
        ["1. Mixed UTC & IST timestamps", f"{audit['utc_raw_rows']:,} UTC rows", "340,249 -> 340,249", "Shifted legacy_pos ('Z') timestamps +05:30 to IST; verified 0 pre-launch 00-04h orders"],
        ["2. City spelling variants", f"{audit['non_canonical_city_raw_rows']:,} rows", "13 strings -> 4 cities", "Normalized BLR/Bangalore/bengaluru -> Bengaluru; Bombay/mumbai -> Mumbai; Gurgaon/gurugram -> Gurugram; Hyd/hyderabad -> Hyderabad"],
        ["3. Duplicate order_id rows", f"{audit['duplicate_rows_removed_total']:,} duplicates", "340,249 -> 336,547", "Removed 3,702 extra rows (1,133 exact + 2,569 differing only by city spelling or UTC/IST source mirror)"],
        ["4. QA Test orders", f"{audit['test_rows_removed_after_dedup']:,} test rows", "336,547 -> 335,647", "Excluded is_test=True (C_TEST_QA, Rs 1.00 GMV); 917 raw / 900 post-dedup"],
        ["5. Negative refund rows (-R)", f"{audit['refund_rows_linked_via_order_id']:,} refunds", "335,647 -> 325,642", "Linked Oxxxxxx-R to parent order_id so refunds inherit original order city/period/date (prevented 35 pre-launch leaks & 4,374 Day/Night flips)"],
        ["6. Cancelled orders", f"{audit['cancelled_rows_excluded']:,} cancelled", "325,642 -> 316,981", "Filtered to status='DELIVERED' per cleaned delivered-order scope"],
    ]
    dq_table = [[Paragraph(c, cell_bold) for c in dq_raw[0]], *[[Paragraph(c, cell_p) for c in row] for row in dq_raw[1:]]]
    story.append(styled_table(dq_table, col_widths=[40 * mm, 26 * mm, 32 * mm, 84 * mm], font_size=7.0))
    story.append(Spacer(1, 5))

    story.append(Paragraph("Planted Issue Detail: Raw City Variants &amp; Duplicate Breakdown", h2))
    city_map_rows = [["Raw City String", "Canonical City", "Raw Rows", "Duplicate Breakdown Segment", "Raw Rows", "Unique IDs", "Removed"]]
    dup_list = audit["duplicate_breakdown"]
    city_list = audit["city_spellings"]
    max_len = max(len(city_list), len(dup_list))
    for i in range(max_len):
        c_row = [city_list[i]["raw"], city_list[i]["clean"], f"{city_list[i]['raw_rows']:,}"] if i < len(city_list) else ["", "", ""]
        if i < len(dup_list):
            d_item = dup_list[i]
            d_row = [f"{d_item['status']} (test={d_item['is_test']})", f"{d_item['raw_rows']:,}", f"{d_item['distinct_ids']:,}", f"{d_item['dup_removed']:,}"]
        else:
            d_row = ["", "", "", ""]
        city_map_rows.append(c_row + d_row)
    story.append(styled_table(city_map_rows, col_widths=[27 * mm, 24 * mm, 19 * mm, 44 * mm, 22 * mm, 23 * mm, 23 * mm], font_size=6.8))
    story.append(PageBreak())

    # ==================== PAGE 3: M2 UNIT ECONOMICS WATERFALL & SCENARIOS ====================
    story.append(Paragraph("M2. Unit Economics Waterfall (Since Launch: Weeks 9–16)", h1))
    story.append(Paragraph(
        "<b>Are night orders margin-positive? No overall (-Rs 21.52/order, -Rs 6.32L burn)</b>, because Rs 2,300/store-night fixed overhead across 896 store-nights (Rs 20.61L) adds Rs 70.23/order. However, <b>Control orders (Rs 25 fee) in Bengaluru (+Rs 10.67) and Mumbai (+Rs 4.52) are already margin-positive.</b>",
        sub,
    ))

    story.append(Paragraph("Contribution Margin Build-Up by Hour Band (Full Waterfall)", h2))
    hb_rows = [["Hour Band", "Orders", "GMV", "Discount", "Fee", "Net Rev", "Rider", "Pkg", "Store/Ord", "CM / Order"]]
    for _, r in ue_hour.iterrows():
        hb_rows.append([
            r["hour_band"], f"{int(r['orders']):,}",
            f"Rs {r['aov_gmv']:.2f}", f"Rs {r['discount_per_order']:.2f}", f"Rs {r['delivery_fee_per_order']:.2f}",
            f"Rs {r['net_revenue_per_order']:.2f}", f"Rs {r['rider_cost_per_order']:.2f}",
            f"Rs {r['packaging_cost_per_order']:.2f}", f"Rs {r['allocated_night_store_cost_per_order']:.2f}",
            f"Rs {r['cm_after_store_per_order']:.2f}",
        ])
    story.append(styled_table(hb_rows, col_widths=[34 * mm, 15 * mm, 17 * mm, 16 * mm, 14 * mm, 17 * mm, 15 * mm, 14 * mm, 18 * mm, 22 * mm], font_size=6.8))
    story.append(Spacer(1, 4))

    story.append(Paragraph("Unit Economics by City &amp; Period (Including Refund Sensitivity)", h2))
    ue_rows = [["City", "Period", "Orders", "AOV", "Net Rev", "Rider", "Pkg", "Store/Ord", "CM / Order", "CM (100% Ref Adj)"]]
    for _, r in ue_city.iterrows():
        ue_rows.append([
            r["city"], r["period"], f"{int(r['orders']):,}",
            f"Rs {r['aov_gmv']:.2f}", f"Rs {r['net_revenue_per_order']:.2f}",
            f"Rs {r['rider_cost_per_order']:.2f}", "Rs 7.00",
            f"Rs {r['store_cost_per_order']:.2f}", f"Rs {r['cm_per_order']:.2f}",
            f"Rs {r['cm_per_order_refund_100pct']:.2f}",
        ])
    story.append(styled_table(ue_rows, col_widths=[20 * mm, 13 * mm, 16 * mm, 17 * mm, 18 * mm, 15 * mm, 13 * mm, 19 * mm, 22 * mm, 29 * mm], font_size=6.8))
    story.append(Spacer(1, 3))
    story.append(build_city_exp_bar_chart(ue_night_exp))

    story.append(Paragraph("8-Week CFO Policy Scenarios &amp; Promo Stacking Impact", h2))
    sc_rows = [["Policy Scenario (8-Week Projection)", "Night Orders", "Var CM (Ex-Store)", "Night Store Cost", "Net Night CM", "CM / Order"]]
    for _, r in scenarios_df.iterrows():
        sc_rows.append([
            r["scenario"], f"{int(r['projected_8w_orders']):,}",
            f"Rs {r['var_cm_before_store_inr']:,.0f}", f"Rs {r['night_store_cost_inr']:,.0f}",
            f"Rs {r['net_cm_8w_inr']:,.0f}", f"Rs {r['net_cm_per_order_inr']:.2f}",
        ])
    story.append(styled_table(sc_rows, col_widths=[64 * mm, 20 * mm, 28 * mm, 26 * mm, 24 * mm, 20 * mm], font_size=6.8))
    story.append(PageBreak())

    # ==================== PAGE 4: M3 12 BUSINESS QUESTIONS ====================
    story.append(Paragraph("M3. The 12 Business Questions — Answer Table", h1))
    story.append(Paragraph("All metrics computed via DuckDB SQL (sql/12_questions.sql) on cleaned delivered orders (and raw orders for Q10–Q11). Full untruncated SQL queries are in the Appendix.", sub))
    q_rows = [[Paragraph("#", cell_bold), Paragraph("Question", cell_bold), Paragraph("Verified Answer", cell_bold)]]
    for _, r in answers_df.iterrows():
        q_rows.append([
            Paragraph(str(int(r["question_num"])), cell_p),
            Paragraph(str(r["question"]).replace("₹", "Rs "), cell_p),
            Paragraph(str(r["answer"]).replace("₹", "Rs "), cell_p),
        ])
    story.append(styled_table(q_rows, col_widths=[10 * mm, 76 * mm, 96 * mm], font_size=7.4))
    story.append(Spacer(1, 5))

    story.append(Paragraph("Promo Code Stacking Impact (Post-Launch Night vs. Day)", h2))
    promo_rows = [["Period", "Experiment Arm", "Promo Code", "Orders", "Arm Share %", "Avg Discount", "Avg Fee", "Var CM (Ex-Store)"]]
    for _, r in ue_promo.iterrows():
        promo_rows.append([
            r["period"], r["experiment_group"], r["promo_code"], f"{int(r['orders']):,}",
            f"{r['share_within_arm_pct']:.1f}%", f"Rs {r['avg_discount']:.2f}",
            f"Rs {r['avg_delivery_fee']:.2f}", f"Rs {r['cm_before_store_per_order']:.2f}",
        ])
    story.append(styled_table(promo_rows, col_widths=[16 * mm, 26 * mm, 22 * mm, 18 * mm, 22 * mm, 24 * mm, 22 * mm, 32 * mm], font_size=6.8))
    story.append(PageBreak())

    # ==================== PAGE 5: M4 EXPERIMENT READOUT & HONEST UNCERTAINTY ====================
    story.append(Paragraph("M4. Experiment Readout, Novelty Decay &amp; Honest Uncertainty", h1))
    rand = exp["randomization_and_balance"]
    story.append(Paragraph(
        f"<b>Randomization &amp; Pre-Launch Balance (Pass):</b> {rand['assigned_users']['free_delivery']:,} free_delivery vs. {rand['assigned_users']['control']:,} control users "
        f"(SRM chi2={rand['srm_chi2']}, p={rand['srm_p_value']}; city balance p={rand['city_balance_p_value']}; pre-launch orders/user 3.408 vs. 3.414, p={rand['pre_launch_orders_per_user']['p_value']:.3f}; pre-launch AOV p={rand['pre_launch_aov']['p_value']:.3f}).",
        body,
    ))
    exp_rows = [
        ["Metric (Post-Launch ITT)", "Free Delivery", "Control", "Lift / Diff", "95% CI", "p-value"],
        ["Night Orders / User (Q12)", "0.7467", "0.6501", "+14.86%", "[+9.99%, +19.72%]", "1.66e-10 (MW 0.016)"],
        ["Night Buyer Conversion (%)", "21.53%", "21.18%", "+0.35 pp", "[-0.43, +1.14 pp]", "0.377 (NS)"],
        ["Night Repeat 2+ (% of Users)", "18.97%", "17.63%", "+1.34 pp", "[+0.60, +2.08 pp]", "0.0004"],
        ["Night AOV (Rs)", "Rs 475.54", "Rs 474.54", "+0.21%", "[-0.88%, +1.30%]", "0.707 (NS)"],
        ["Night Var CM / User (Rs)", "Rs 27.82", "Rs 40.30", "-Rs 12.48 (-31.0%)", "[-Rs 14.16, -Rs 10.80]", "5.5e-48"],
        ["Night On-Time SLA %", "80.36%", "80.26%", "+0.10 pp", "[-0.81, +1.02 pp]", "0.822 (NS)"],
        ["Post Day Orders / User", "3.4539", "3.4213", "+0.95%", "[-0.77%, +2.67%]", "0.275 (NS)"],
    ]
    story.append(styled_table(exp_rows, col_widths=[44 * mm, 23 * mm, 21 * mm, 31 * mm, 34 * mm, 29 * mm], font_size=7.0))
    story.append(Spacer(1, 3))
    story.append(build_novelty_line_chart(novelty_df))

    story.append(Paragraph("City Heterogeneity (Night Orders / User &amp; Margin Impact)", h2))
    ch_rows = [["City", "Free Ord/User", "Ctrl Ord/User", "Lift %", "p-value", "Var CM Diff / User"]]
    for _, r in city_exp_df.iterrows():
        ch_rows.append([
            r["city"], f"{r['free_orders_per_user']:.4f}", f"{r['control_orders_per_user']:.4f}",
            f"{r['lift_pct']:+.2f}%", f"{r['p_value']:.4g}", f"Rs {r['var_cm_diff_per_user']:+.2f}",
        ])
    story.append(styled_table(ch_rows, col_widths=[30 * mm, 28 * mm, 28 * mm, 24 * mm, 34 * mm, 38 * mm], font_size=7.0))
    story.append(Spacer(1, 4))

    story.append(Paragraph("Honest Uncertainty &amp; Threats to Validity", h2))
    story.append(Paragraph(
        "<b>• Novelty decay &amp; Week 8 uncertainty:</b> Lift fell from +36.57% (Wk 1) to -0.03% (Wk 8, p=0.994), but the Week 8 95% CI is <b>[-7.5%, +7.4%]</b>—meaning a modest +/-7% long-run effect cannot be statistically ruled out without extending the test.<br/>"
        "<b>• SUTVA / shared rider interference:</b> Both arms share 240 riders across 16 stores. Night on-time % parity (80.36% vs. 80.26%, p=0.822) suggests minimal crowding, though subtle supply spillovers remain possible.<br/>"
        "<b>• Cannibalization vs. incrementality:</b> Post-launch total orders (Day+Night) rose +0.129/user (p=0.00012), ruling out pure day-to-night cannibalization, yet total variable CM/user still dropped -Rs 7.47/user (p=0.020).<br/>"
        "<b>• Selection bias in conditional metrics:</b> Repeat rate among night buyers (88.1% vs. 83.3%) conditions on post-treatment purchase; we therefore anchor on ITT repeat rate across all 42,000 users (+1.34 pp, p=0.0004).",
        body,
    ))
    story.append(PageBreak())

    # ==================== PAGE 6: BONUS ANALYSES & M7 AI JUDGMENT ====================
    story.append(Paragraph("Bonus Analyses: Daytime Halo, 4-Week Forecast &amp; Ask-the-Data", h1))
    halo = exp["bonus_halo_effect"]
    can = exp["cannibalization_and_total_effects"]
    story.append(Paragraph("Bonus 1: Do Night Users Order More During the Day Too? (Habit / Halo Test)", h2))
    halo_rows = [
        ["Method", "Comparison", "Difference", "95% CI", "p-value", "Conclusion"],
        [
            "Causal ITT (Post Day)",
            f"Free ({can['post_day_orders_per_user_itt']['free_delivery_mean']:.3f}) vs Ctrl ({can['post_day_orders_per_user_itt']['control_mean']:.3f})",
            f"{can['post_day_orders_per_user_itt']['abs_diff']:+.4f}",
            f"[{can['post_day_orders_per_user_itt']['abs_ci_95'][0]:+.4f}, {can['post_day_orders_per_user_itt']['abs_ci_95'][1]:+.4f}]",
            f"{can['post_day_orders_per_user_itt']['p_value']:.3f}",
            "No causal daytime lift",
        ],
        [
            "Causal ITT DiD (Post-Pre)",
            f"Free ({halo['causal_itt_did_day_orders']['free_delivery_mean']:+.4f}) vs Ctrl ({halo['causal_itt_did_day_orders']['control_mean']:+.4f})",
            f"{halo['causal_itt_did_day_orders']['abs_diff']:+.4f}",
            f"[{halo['causal_itt_did_day_orders']['abs_ci_95'][0]:+.4f}, {halo['causal_itt_did_day_orders']['abs_ci_95'][1]:+.4f}]",
            f"{halo['causal_itt_did_day_orders']['p_value']:.3f}",
            "No daytime habit halo",
        ],
        [
            "Observational DiD",
            f"Adopters ({halo['night_adopters_count']:,}) vs Non ({halo['non_adopters_count']:,})",
            f"{halo['observational_did_day_orders_night_vs_non']['abs_diff']:+.4f}",
            f"[{halo['observational_did_day_orders_night_vs_non']['abs_ci_95'][0]:+.4f}, {halo['observational_did_day_orders_night_vs_non']['abs_ci_95'][1]:+.4f}]",
            f"{halo['observational_did_day_orders_night_vs_non']['p_value']:.3f}",
            "No spillover after pre-baseline",
        ],
    ]
    story.append(styled_table(halo_rows, col_widths=[34 * mm, 44 * mm, 19 * mm, 33 * mm, 16 * mm, 36 * mm], font_size=6.8))
    story.append(Spacer(1, 4))

    story.append(Paragraph("Bonus 2: 4-Week Night Demand Forecast (Weeks 17–20: OLS Trend + Day-of-Week)", h2))
    fc_rows = [["City", "Last 8W Orders", "Combined 4W Fcst", "Organic Ctrl 4W Fcst", "Ctrl Daily Slope", "Wk8 Holdout MAPE"]]
    for r in exp["bonus_4w_forecast_summary"]:
        fc_rows.append([
            r["city"], f"{r['last_8w_total_orders']:,}",
            f"{int(r['next_4w_forecast_orders']):,}",
            f"{int(r['next_4w_organic_control_orders']):,}",
            f"{r['organic_control_daily_slope']:+.3f}/day",
            f"{r['week8_holdout_mape_pct']:.2f}%",
        ])
    story.append(styled_table(fc_rows, col_widths=[28 * mm, 28 * mm, 31 * mm, 34 * mm, 29 * mm, 32 * mm], font_size=7.0))
    story.append(Spacer(1, 4))

    story.append(Paragraph("Bonus 3: Live Multi-Page Dashboard &amp; 'Ask the Data' SQL Assistant", h2))
    story.append(Paragraph(
        "Deployed a 6-page Streamlit app (<b>https://zippto-night-owl-yen66ute5ktxgcyl2gkank.streamlit.app/</b>) powered by in-memory DuckDB tables and Parquet files. Includes dynamic city/hour/week/experiment filters, a CFO Policy Simulator, and a deterministic natural-language-to-DuckDB-SQL <b>Ask the Data</b> page supporting city, store, promo-code, week, repeat-rate, and margin queries.",
        body,
    ))
    story.append(Spacer(1, 4))

    story.append(Paragraph("M7. AI Judgment: How AI Helped, Verification &amp; Concrete Failures Caught", h1))
    story.append(Paragraph(
        "<b>Where AI helped:</b> Automated raw profiling across 340,249 rows, generated parameterized DuckDB SQL for all 12 questions, built Welch/delta-method CI tests and OLS+DOW forecasts, and scaffolded the 6-page Streamlit dashboard + PDF pipeline.<br/>"
        "<b>How we verified it:</b> Audited every cleaning step with exact row accounting (340,249 -&gt; 336,547 -&gt; 335,647 -&gt; 316,981), verified zero pre-launch 00:00–04:00 orders after +05:30 IST shifting, cross-checked DuckDB SQL against pandas/scipy, and built an automated 8-test pytest suite (including Streamlit AppTest across all 6 pages).<br/>"
        "<b>Two concrete places AI got it wrong (caught &amp; fixed):</b> (1) In our initial pass, AI assumed refund IDs used '_R' instead of '-R' (returning 0 matches) and missed the ~6-hour refund timestamp lag that pushed 35 pre-launch Sep 27 orders into post-launch and flipped 4,374 orders across Day/Night. (2) Fitting the 4-week forecast on combined users produced negative slopes (-0.50/day in BLR) due to promo novelty decay; isolating the Control arm revealed organic demand is actually growing (+0.018 to +0.234/day).",
        body,
    ))
    story.append(PageBreak())

    # ==================== PAGES 7+: APPENDIX — FULL UNTRUNCATED SQL ====================
    story.append(Paragraph("Appendix: Complete DuckDB SQL Queries (Q1–Q12)", h1))
    story.append(Paragraph("Exact untruncated queries executed from sql/12_questions.sql against data/zippto.duckdb.", sub))
    for idx, (q_name, stmt) in enumerate(full_queries, start=1):
        q_title = str(answers_df.loc[answers_df["question_num"] == idx, "question"].iloc[0])
        story.append(Paragraph(f"<b>{q_title}</b> <font color='#52525B'>({q_name})</font>", cell_p))
        story.append(Spacer(1, 3))
        escaped_sql = stmt.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")
        story.append(Paragraph(escaped_sql, sql_style))

    doc.build(story)
    print(f"PDF generated at {pdf_path}")
    return pdf_path


if __name__ == "__main__":
    build_pdf()
