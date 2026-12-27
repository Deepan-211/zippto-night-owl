# Zippto Night Owl — CFO Decision Memorandum (1 Page)

**To:** Chief Financial Officer & VP Growth  
**From:** Data Analytics  
**Date:** December 2026  
**Scope:** 16 weeks of operations (316,981 cleaned delivered orders; 42,000 experiment users)

---

## Executive Decision

**End the ₹25 free-delivery waiver immediately. Keep Night Owl live in Bengaluru and Mumbai at the standard ₹25 delivery fee, and pause Night Owl in Hyderabad and Gurugram** (unless restricted to 00:00–02:00 IST at flagship stores until density exceeds the **37.1 orders/store-night** break-even threshold).

Both Finance and Growth are half-right: blanket night operations with free delivery burn cash, but **Bengaluru (+₹10.67/order)** and **Mumbai (+₹4.52/order)** are already unit-margin positive at the ₹25 fee.

---

## Three Pieces of Evidence

1. **Nights lose ₹21.52/order overall (-₹6.32L in 8 weeks), but Control orders in Bengaluru and Mumbai are profitable.**
   - Every night-enabled store incurs **₹2,300/night** fixed cost (₹20.61L across 896 store-nights = ₹70.23/order).
   - Low-density cities cannot absorb fixed overhead: **Hyderabad** averages 22.6 orders/store-night (**-₹52.14/order**, worst city) and **Gurugram** averages 23.4 (**-₹50.65/order**).
   - High-density cities already clear fixed overhead when users pay the ₹25 fee: Control contribution margin is **+₹10.67/order in Bengaluru** and **+₹4.52/order in Mumbai**; free delivery pushed both negative (-₹12.79 and -₹20.95), worsened when stacked with `NIGHT15` promos (₹25.15 variable CM before store overhead).

2. **Free delivery drove a short-lived novelty spike that decayed to zero by Week 8, while destroying margin.**
   - Pooled across Weeks 9–16, free delivery lifted night orders/user by **+14.86%** (0.7467 vs. 0.6501, 95% CI `[+9.99%, +19.72%]`, *p* = 1.66e-10).
   - However, weekly lift fell monotonically from **+36.57% in Week 1** (*p* = 5.6e-17) to **-0.03% in Week 8** (0.0842 vs. 0.0843, *p* = 0.994), while organic Control demand actually grew (`+0.02` to `+0.23` orders/day across Bengaluru, Mumbai, and Gurugram).
   - It did not convert new night buyers (21.53% vs. 21.18%, *p* = 0.377) or expand AOV (₹475.54 vs. ₹474.54, *p* = 0.707), and cut variable margin by **₹12.48/assigned user** (-31.0%, *p* = 5.5e-48).

3. **Night orders do not build a daytime habit ("halo" fails both causally and observationally).**
   - **Causal ITT DiD** (free delivery vs. control daytime orders): `+0.039` orders/user (*p* = 0.125, not significant).
   - **Observational DiD** (8,968 night adopters vs. 33,032 non-adopters, post-day minus pre-orders): `-0.053` orders/user (*p* = 0.089).
   - Night orders also carry a **50% higher refund rate** (2.72% vs. 1.81% day) and lower AOV (₹475.08 vs. ₹575.30), despite higher on-time SLA (80.31% vs. 66.58% day).

---

## Key Risks & Mitigations

* **Retention dip after removing free delivery:** Low risk—by Week 8, Control orders (1,761/wk) virtually matched Free Delivery (1,777/wk). Offer free delivery only above a **₹499 basket threshold** to protect margin while incentivizing larger baskets.
* **Refund drag on true profitability:** Deducting 100% of refunded GMV shifts overall night CM from -₹21.52 to **-₹34.44/order** (Hyderabad -₹63.64). Audit night dark-store picking and cold-chain QC.
* **02:00–04:00 AM idle burn:** 71.8% of night orders occur between 00:00 and 02:00 IST. Trimming 02:00–04:00 hours or keeping only 1–2 central stores in Hyderabad/Gurugram preserves strategic availability while capping fixed losses.
