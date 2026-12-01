"""RP4 tariff runs for the SmartAudit paper.

A1  Value of a saved kWh across household consumption (four tariff scenarios)
    against the flat rates used by the e-DIK portal (39.45 sen) and U4E (42.15 sen).
A2  Annual ringgit value of star upgrades, per appliance class, at four households.
A3  U4E (IIEC 2024) air-conditioner payback recomputed under each scenario.
A4  The portal's 'Estimated cost per year' vs the RP4 cost of the same kWh, for every
    certified model that reports AEC (deduplicated, n reported in output).

Usage: python3 src/analysis.py <outputs_dir>
(reads classes.csv and the deduplicated portal scrape written there by build_db.py)
"""
import sys

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from rp4_tariff import bill, saving_value, verify  # noqa: E402

OUT = sys.argv[1]
PORTAL_RATE, U4E_RATE = 0.3945, 0.4215                  # RM/kWh
SCENARIOS = {                                            # name: (AFA sen/kWh, relief threshold kWh)
    "RP4 statutory, AFA 0": (0.0, 600),
    "RP4 statutory, AFA +3.80 (Aug 2026)": (3.80, 600),
    "RP4 statutory, AFA -8.91 (Nov 2025)": (-8.91, 600),
    "Relief Sep-Dec 2026 (800 kWh), AFA +3.80": (3.80, 800),
}
BASE = "RP4 statutory, AFA 0"
HOUSEHOLDS = [300, 550, 770, 1200]                       # kWh/month; 770 = U4E survey mean
STEP_KWH = 20                                            # monthly saving used in A1

# U4E/IIEC (2024) Table 6-3, 1.5 HP: annual kWh by CSPF, and prices (RM)
U4E_AEC = {3.34: 803, 3.43: 785, 3.70: 754, 6.09: 426}
U4E_PRICE = {3.43: 1549, 3.70: 1637, 6.09: 2189}
U4E_BASE_KWH, LIFE_YEARS = 770, 12

INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
S1, S2, S3 = "#257de0", "#f47230", "#00b894"            # validated categorical slots 1-3


def annual_value(base_kwh, saved_kwh_year, scen):
    afa, relief = SCENARIOS[scen]
    rm, _ = saving_value(base_kwh, saved_kwh_year / 12, afa, relief)
    return rm * 12


# ------------------------------------------------------------------ A1
def a1():
    rows = []
    for k in range(STEP_KWH + 10, 1601, 5):
        r = {"household_kwh_month": k}
        for s, (afa, rel) in SCENARIOS.items():
            r[s] = round(saving_value(k, STEP_KWH, afa, rel)[1], 2)
        rows.append(r)
    df = pd.DataFrame(rows)
    summary = []
    for s in SCENARIOS:
        v = df[s]
        rel = SCENARIOS[s][1]
        away = ~df.household_kwh_month.between(rel, rel + STEP_KWH) & ~df.household_kwh_month.between(1500, 1500 + STEP_KWH)
        summary.append(dict(scenario=s, min_sen_excl_cliffs=v[away].min(), max_sen_excl_cliffs=v[away].max(),
                            cliff_max_sen=v[~away].max(), cliff_min_sen=v[~away].min(),
                            **{f"sen_at_{h}kwh": float(df.loc[df.household_kwh_month == h, s].iloc[0]) for h in HOUSEHOLDS}))
    return df, pd.DataFrame(summary)


def fig1(df):
    fig, ax = plt.subplots(figsize=(7.2, 4.4), dpi=150)
    series = [(BASE, S1, "RP4, AFA 0"), ("RP4 statutory, AFA +3.80 (Aug 2026)", S2, "RP4, AFA +3.80"),
              ("Relief Sep-Dec 2026 (800 kWh), AFA +3.80", S3, "Relief (800 kWh), AFA +3.80")]
    x = df.household_kwh_month
    for col, colr, lbl in series:
        ax.plot(x, df[col], color=colr, lw=1.6, label=lbl, drawstyle="steps-post")
    for rate, lbl, va, dy in [(PORTAL_RATE * 100, "e-DIK portal flat rate, 39.45 sen", "top", -1.0),
                              (U4E_RATE * 100, "U4E (2024) flat rate, 42.15 sen", "bottom", 1.0)]:
        ax.axhline(rate, color=INK, lw=0.9, ls=(0, (4, 3)), zorder=3)
        ax.text(1590, rate + dy, lbl, ha="right", va=va, fontsize=7.5, color=INK, zorder=4,
                bbox=dict(facecolor="white", edgecolor="none", pad=0.6))

    ax.set_xlim(0, 1600)
    ax.set_ylim(0, 95)
    ax.set_xlabel("Household consumption before the saving (kWh/month)", color=INK, fontsize=9)
    ax.set_ylabel("Bill reduction per kWh saved (sen)", color=INK, fontsize=9)
    ax.set_title(f"Value of saving {STEP_KWH} kWh/month under RP4, by household consumption",
                 loc="left", fontsize=10, color=INK)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)
    for sp in ["left", "bottom"]:
        ax.spines[sp].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=8)
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=3)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(f"{OUT}/fig1_value_of_saved_kwh.{ext}", dpi=300)
    plt.close(fig)


# ------------------------------------------------------------------ A2
UPGRADES = [  # (label, category, subtype, size)
    ("Air-conditioner 1.5 HP (2026-29 stars, residential use)", "air-conditioner",
     "split, 2026-29 schedule, residential", "1.5 HP (12,000 BTU/h)"),
    ("Refrigerator-freezer, medium", "refrigerator", "refrigerator-freezer", "medium (250 L + 80 L freezer)"),
    ("Ceiling fan, 56-inch", "fan", "ceiling", "56-inch, 210 m3/min"),
    ("Television, 43-inch", "television", "all panel types", '43" (16:9)'),
    ("Washing machine, top-loading 8 kg", "washing machine", "top-loading", "8 kg"),
    ("Rice cooker, 600-800 W", "rice cooker", "conventional", "600-800 W class"),
]


def a2(classes):
    rows = []
    for lbl, cat, sub, size in UPGRADES:
        c = classes[(classes.category == cat) & (classes.subtype == sub) & (classes.size_assumption == size)]
        k = c.set_index("star").kwh_year_central
        for frm, to in [(2, 5), (3, 5)]:
            if frm not in k or to not in k:
                continue
            saved = k[frm] - k[to]
            r = dict(appliance=lbl, upgrade=f"{frm}-star to {to}-star", kwh_saved_year=round(saved, 1),
                     portal_flat_rm=round(saved * PORTAL_RATE, 2))
            for h in HOUSEHOLDS:
                v = annual_value(h, saved, BASE)
                r[f"rp4_rm_at_{h}kwh"] = round(v, 2)
                r[f"ratio_at_{h}kwh"] = round(v / (saved * PORTAL_RATE), 2)
            rows.append(r)
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ A3
def a3():
    rows = []
    cases = [("New purchase vs 3.43", 3.43, 3.70, U4E_PRICE[3.70] - U4E_PRICE[3.43]),
             ("New purchase vs 3.43", 3.43, 6.09, U4E_PRICE[6.09] - U4E_PRICE[3.43]),
             ("Early replacement of 3.34", 3.34, 3.43, U4E_PRICE[3.43]),
             ("Early replacement of 3.34", 3.34, 3.70, U4E_PRICE[3.70]),
             ("Early replacement of 3.34", 3.34, 6.09, U4E_PRICE[6.09])]
    for case, frm, to, cost in cases:
        saved = U4E_AEC[frm] - U4E_AEC[to]
        flat = saved * U4E_RATE
        r = dict(case=case, from_cspf=frm, to_cspf=to, cost_rm=cost, kwh_saved_year=saved,
                 u4e_saving_rm=round(flat, 2), u4e_payback_yr=round(cost / flat, 1))
        for s in SCENARIOS:
            v = annual_value(U4E_BASE_KWH, saved, s)
            r[f"{s} | saving_rm"] = round(v, 2)
            r[f"{s} | payback_yr"] = round(cost / v, 1)
            r[f"{s} | sen_per_kwh"] = round(v / saved * 100, 1)
        lo, hi = -30.0, 30.0                     # bisection: AFA at which payback = service life
        f = lambda afa: cost / (12 * saving_value(U4E_BASE_KWH, saved / 12, afa, 600)[0]) - LIFE_YEARS
        if f(lo) * f(hi) < 0:
            for _ in range(60):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if f(lo) * f(mid) > 0 else (lo, mid)
            r["breakeven_afa_sen_for_12yr_payback"] = round((lo + hi) / 2, 2)
        else:
            r["breakeven_afa_sen_for_12yr_payback"] = None
        rows.append(r)
    return pd.DataFrame(rows)


def fig2(t3):
    r = t3[(t3.case.str.startswith("Early")) & (t3.to_cspf == 6.09)].iloc[0]
    labels = ["U4E flat rate\n(42.15 sen)", "RP4\nAFA 0", "RP4\nAFA +3.80", "RP4\nAFA -8.91", "Relief 800 kWh\nAFA +3.80"]
    vals = [r.u4e_payback_yr] + [r[f"{s} | payback_yr"] for s in SCENARIOS]
    colors = [INK2] + [S1] * 4
    fig, ax = plt.subplots(figsize=(7.2, 3.6), dpi=150)
    bars = ax.bar(range(len(vals)), vals, color=colors, width=0.55, edgecolor="white", linewidth=2)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.25, f"{v:.1f} yr", ha="center", fontsize=8, color=INK)
    ax.axhline(LIFE_YEARS, color=INK, lw=1.0, ls=(0, (4, 3)))
    ax.text(len(vals) - 0.5, LIFE_YEARS + 0.3, f"Appliance service life, {LIFE_YEARS} yr",
            ha="right", va="bottom", fontsize=8, color=INK2)
    ax.set_xticks(range(len(vals)), labels, fontsize=8, color=INK)
    ax.set_ylim(0, 16)
    ax.set_ylabel("Simple payback (years)", fontsize=9, color=INK)
    ax.set_title("Early replacement of a 1.5 HP air-conditioner (CSPF 3.34 to 6.09), household at 770 kWh/month",
                 loc="left", fontsize=9.5, color=INK)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)
    for sp in ["left", "bottom"]:
        ax.spines[sp].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=8)
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(f"{OUT}/fig2_u4e_payback_scenarios.{ext}", dpi=300)
    plt.close(fig)


# ------------------------------------------------------------------ A4
def a4(portal):
    p = portal[portal.aec.notna() & portal.cost.notna() & (portal.category != "lamp")].copy()
    afa, rel = SCENARIOS[BASE]
    for h in HOUSEHOLDS:   # the appliance's share of the bill of a household consuming h kWh/month in total
        p[f"rp4_cost_in_{h}kwh"] = [(bill(h, afa, rel)[0] - bill(max(h - a / 12, 0), afa, rel)[0]) * 12 for a in p.aec]
        p[f"ratio_{h}"] = p[f"rp4_cost_in_{h}kwh"] / p.cost
    g = p.groupby("category").agg(models=("aec", "size"), median_aec=("aec", "median"),
                                  median_portal_cost=("cost", "median"),
                                  **{f"median_ratio_in_{h}": (f"ratio_{h}", "median") for h in HOUSEHOLDS})
    tot = pd.DataFrame([dict(category="all", models=len(p), median_aec=p.aec.median(),
                             median_portal_cost=p.cost.median(),
                             **{f"median_ratio_in_{h}": p[f"ratio_{h}"].median() for h in HOUSEHOLDS})])
    return pd.concat([g.reset_index(), tot], ignore_index=True).round(2), p


def main():
    classes = pd.read_csv(f"{OUT}/classes.csv")
    portal = pd.read_csv(f"{OUT}/portal_scrape_2026-11-29_dedup.csv")
    ver = pd.DataFrame(verify(), columns=["kwh", "afa_sen", "tnb_rm", "engine_rm", "diff_rm", "pass"])
    t1, s1 = a1()
    t2 = a2(classes)
    t3 = a3()
    t4, _ = a4(portal)
    fig1(t1)
    fig2(t3)
    scen = pd.DataFrame([dict(scenario=k, afa_sen=v[0], relief_threshold_kwh=v[1]) for k, v in SCENARIOS.items()])
    with pd.ExcelWriter(f"{OUT}/rp4_results.xlsx") as xw:
        for name, df in [("scenarios", scen), ("engine_verification", ver), ("A1_value_curve_summary", s1),
                         ("A1_value_curve", t1), ("A2_upgrade_values", t2), ("A3_u4e_payback", t3),
                         ("A4_portal_vs_rp4", t4)]:
            df.to_excel(xw, sheet_name=name, index=False)
    return ver, s1, t1, t2, t3, t4


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    ver, s1, t1, t2, t3, t4 = main()
    print("verification all pass:", bool(ver["pass"].all()))
    print("\nA1 summary\n", s1.to_string(index=False))
    print("\nA1 at selected households\n",
          t1[t1.household_kwh_month.isin([100, 200, 300, 400, 500, 600, 700, 770, 800, 900, 1000, 1200, 1500])].to_string(index=False))
    print("\nA2\n", t2.to_string(index=False))
    print("\nA3\n", t3.T.to_string())
    print("\nA4\n", t4.to_string(index=False))
