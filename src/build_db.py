"""SmartAudit appliance database builder (v2: hybrid, validated).

Inputs
  meps_dir : the eight ST MEPS registry Excel exports (15 Aug 2026). Primary dataset.
  scrape   : the e-DIK portal web-table scrape (29 Nov 2026). Validation/calibration only.

Deduplication (one rule, both datasets)
  A model is identified by (category, BRAND upper-cased, MODEL upper-cased with all
  whitespace removed). August: first occurrence kept. November: the record with the
  latest certificate expiry kept. All counts reported anywhere use these deduplicated
  figures.

Method
  1. A star fixes an efficiency band (ST, Guidelines on Energy-Using Products, 2026).
  2. ST's label formula at a stated typical size turns the band into kWh/year.
  3. Central value = band midpoint for bounded bands. For the open-ended 5-star band it is
     the median rated efficiency ("EE Value") of 5-star models in the November scrape
     when at least MIN_N such models exist; otherwise the threshold (an upper bound).
  4. Rice cooker: the useful energy per cook is calibrated from November AEC rows
     (median of AEC/730 x efficiency) instead of an assumed test load.
  5. Air-conditioners: residential basis (U4E survey) plus a 12 h/day label basis.

Usage: python3 src/build_db.py <meps_dir> <scrape.xlsx> <out_dir>
"""
import glob
import math
import re
import sys

import numpy as np
import pandas as pd

MIN_N = 10                                   # min models for an empirical 5-star centre

# ---------------------------------------------------------------- ASSUMPTIONS
U4E_AEC = {3.34: 803, 3.43: 785, 3.70: 754, 6.09: 426}   # U4E/IIEC (2024) Table 6-3, 1.5 HP
AC_K_15HP = sum(k * v for k, v in U4E_AEC.items()) / len(U4E_AEC)
U4E_HOURS, LABEL_HOURS = 5.4, 12.0           # U4E residential vs ST label operating hours/day
AC_SIZES = {"1.0 HP (9,000 BTU/h)": 9000, "1.5 HP (12,000 BTU/h)": 12000,
            "2.0 HP (18,000 BTU/h)": 18000, "2.5 HP (24,000 BTU/h)": 24000}
BTU_TO_KW = 0.000293071
FRIDGE_SIZES = {"small (150 L + 50 L freezer)": (150, 50),
                "medium (250 L + 80 L freezer)": (250, 80),
                "large (370 L + 130 L freezer)": (370, 130)}
FREEZER_SIZES = {"100 L": 100, "200 L": 200, "300 L": 300}
KC_FRESH, KC_FROZEN = 1.00, 1.79
FAN_AIRFLOW = {"ceiling": ("56-inch, 210 m3/min", 210), "non-ceiling": ("16-inch, 60 m3/min", 60)}
TV_SIZES = [32, 43, 55, 65]
WASHER_KG = 8.0
MICROWAVE_USEFUL_J = 4186.8 * 1.0 * 10
OVEN_SIZES = {"built-in": 70, "portable": 30}
RICE_POWER_BAND = (600, 800)

# ---------------------------------------------------------------- ST STAR TABLES
AC_BANDS = {
    ("2025", "<4.5kW"):     {5: (5.30, None), 4: (4.60, 5.30), 3: (3.30, 4.60), 2: (3.10, 3.30)},
    ("2025", ">=4.5kW"):    {5: (5.10, None), 4: (4.00, 5.10), 3: (3.10, 4.00), 2: (2.90, 3.10)},
    ("2026-29", "<4.5kW"):  {5: (6.09, None), 4: (5.40, 6.09), 3: (4.80, 5.40), 2: (4.10, 4.80)},
    ("2026-29", ">=4.5kW"): {5: (5.60, None), 4: (5.00, 5.60), 3: (4.40, 5.00), 2: (4.00, 4.40)},
}
FRIDGE_SI = {5: (25, None), 4: (10, 25), 3: (-10, 10), 2: (-25, -10)}
FREEZER_SI = {5: (35, None), 4: (15, 35), 3: (-20, 15), 2: (-37, -20)}
FAN_COP = {"ceiling": {5: (3.00, None), 4: (2.74, 3.00), 3: (2.66, 2.74), 2: (2.58, 2.66)},
           "non-ceiling": {5: (1.20, None), 4: (1.12, 1.20), 3: (1.08, 1.12), 2: (1.01, 1.08)}}
TV_SI = {5: (70, None), 4: (25, 70), 3: (-22, 25), 2: (-55, -22)}
WASHER_EER = {"top-loading": {5: (None, 6.0), 4: (6.0, 10.0), 3: (10.0, 17.0), 2: (17.0, 22.5)},
              "front-loading": {5: (None, 70.0), 4: (70.0, 90.0), 3: (90.0, 140.0), 2: (140.0, 220.0)}}
MICROWAVE_ETA = {5: (65, None), 4: (58, 65), 3: (53, 58), 2: (45, 53)}
OVEN_EEI = {"built-in": {5: (None, 82), 4: (82, 92), 3: (92, 115), 2: (115, 140)},
            "portable": {5: (None, 85), 4: (85, 95), 3: (95, 110), 2: (110, 120)}}
RICE_ETA = {5: (89, None), 4: (82, 89), 3: (77, 82), 2: (72, 77)}
ST_SRC = "ST Guidelines on Energy-Using Products (2026)"

FILES = {"AIR-CONDITIONER": "air-conditioner", "REFRIGERATOR": "refrigerator", "FAN": "fan",
         "LAMP": "lamp", "TV": "television", "WASHING_MACHINE": "washing machine",
         "TOASTER_OVEN": "oven/microwave", "RICE_COOKER": "rice cooker"}
PORTAL_CAT = {"AIR": "air-conditioner", "FAN": "fan", "LAMP": "lamp", "REFRI": "refrigerator",
              "RICE": "rice cooker", "TOAST": "oven/microwave", "VIDEO": "television",
              "WASH": "washing machine"}


def norm(s):
    return s.astype(str).str.upper().str.replace(r"\s+", "", regex=True)


def num(s):
    out = pd.to_numeric(s.astype(str).str.strip().replace({"-": np.nan, "": np.nan}), errors="coerce")
    return out


# ---------------------------------------------------------------- subtype rules
def subtype(cat, t):
    if cat == "air-conditioner":
        return "split"
    if cat == "refrigerator":
        return "chest freezer" if "FREEZER" in t and "CHEST" in t else "refrigerator-freezer"
    if cat == "fan":
        if "CEILING" in t or "DECORATIVE" in t:
            return "ceiling"
        if re.search(r"WALL|TABLE|DESK|STAND|PEDESTAL|FLOOR|AUTO|ORBIT|CIRCULATION|POWER", t):
            return "non-ceiling"
        return "unspecified"
    if cat == "washing machine":
        if "FRONT" in t or "DRUM" in t:
            return "front-loading"
        if "TOP" in t or "IMPELLER" in t:
            return "top-loading"
        return "unspecified"
    if cat == "oven/microwave":
        if "MICROWAVE" in t:
            return "microwave"
        if re.search(r"BUILT|BUILDING|STATIONARY", t):
            return "electric oven, built-in"
        return "electric oven, portable"
    if cat == "television":
        return "all panel types"
    if cat == "rice cooker":
        return "conventional"
    if "FLUORESCENT" in t or "ENERGY SAVING" in t:
        return "fluorescent"
    if re.search(r"TUBE|T8|DOUBLE|DOUPBLE|BATTEN|RETROFIT LINEAR", t):
        return "LED tube/linear"
    return "LED lamp/bulb"


# ---------------------------------------------------------------- loaders
def load_august(meps_dir):
    frames = []
    for key, cat in FILES.items():
        f = glob.glob(f"{meps_dir}/*MEPSAppliance_{key}.xlsx")[0]
        x = pd.read_excel(f)
        x.columns = ["brand", "model", "type_label", "rating"]
        x["category"] = cat
        frames.append(x)
    m = pd.concat(frames, ignore_index=True)
    raw_rows = len(m)
    m["type_label"] = (m["type_label"].astype(str).str.upper().str.strip()
                       .str.replace(r"\s+", " ", regex=True))
    m["key"] = norm(m["brand"]) + "|" + norm(m["model"])
    m = m.drop_duplicates(["category", "key"], keep="first").reset_index(drop=True)
    m["brand"] = m["brand"].astype(str).str.strip().str.upper()
    m["model"] = m["model"].astype(str).str.strip()
    lamp = m["category"] == "lamp"
    m["star"] = pd.array([pd.NA] * len(m), dtype="Int64")
    m.loc[~lamp, "star"] = m.loc[~lamp, "rating"].astype(str).str.count("★").astype("Int64")
    m["efficacy_lm_per_w"] = num(m["rating"].where(lamp))
    m["subtype"] = [subtype(c, t) for c, t in zip(m["category"], m["type_label"])]
    return m.drop(columns="rating"), raw_rows


def load_november(path):
    v = pd.read_excel(path)
    v.columns = ["portal_category", "page", "no", "brand", "model", "equipment", "portal_sub",
                 "rating", "aec", "ee", "power", "capacity", "saving_pct", "expiry", "cost"]
    raw_rows = len(v)
    exact_dups = int(v.duplicated([c for c in v.columns if c not in ("page", "no")]).sum())
    v["category"] = v["portal_category"].map(
        lambda c: next(val for k, val in PORTAL_CAT.items() if str(c).startswith(k)))
    for c in ["rating", "aec", "ee", "capacity", "saving_pct", "cost"]:
        v[c] = num(v[c])
    v["aec"] = v["aec"].where(v["aec"] > 0)
    v["cost"] = v["cost"].where(v["cost"] > 0)
    v["power_w"] = num(v["power"].astype(str).str.extract(r"([\d.]+)")[0])
    v["expiry"] = pd.to_datetime(v["expiry"].astype(str).str.strip(), format="%d/%b/%Y", errors="coerce")
    v["key"] = norm(v["brand"]) + "|" + norm(v["model"])
    conflicting = int((v.groupby(["category", "key"])["rating"].nunique() > 1).sum())
    v = (v.sort_values("expiry").drop_duplicates(["category", "key"], keep="last")
         .reset_index(drop=True))
    label = (v["portal_sub"].astype(str) + " " + v["equipment"].astype(str)).str.upper()
    v["subtype"] = [subtype(c, t) for c, t in zip(v["category"], label)]
    # portal sub-category is more explicit for fans, freezers and washer drying units
    ps = v["portal_sub"].astype(str).str.upper()
    v.loc[(v.category == "fan") & ps.str.contains("CEILING|DECORATIVE"), "subtype"] = "ceiling"
    v.loc[(v.category == "fan") & ps.str.contains("PEDESTAL|TABLE|WALL|AUTO|STAND"), "subtype"] = "non-ceiling"
    v.loc[(v.category == "refrigerator") & ps.str.contains("FREEZER") & ~ps.str.contains("REFRIGERATOR"),
          "subtype"] = "chest freezer"
    v.loc[(v.category == "oven/microwave") & ps.str.contains("STATIONARY"), "subtype"] = "electric oven, built-in"
    v.loc[(v.category == "oven/microwave") & ps.str.contains("PORTABLE"), "subtype"] = "electric oven, portable"
    v.loc[(v.category == "oven/microwave") & ps.str.contains("MICROWAVE"), "subtype"] = "microwave"
    # washers: the portal does not say top/front; EER values separate them for rated units
    w = v.category == "washing machine"
    v.loc[w & (v.ee < 22.5), "subtype"] = "top-loading"
    v.loc[w & (v.ee >= 22.5), "subtype"] = "front-loading"
    v["ac_capacity"] = np.where(ps.str.contains("MORE OR EQUAL"), ">=4.5kW",
                                np.where(ps.str.contains("LESS THAN"), "<4.5kW", "unstated"))
    stats = dict(raw_rows=raw_rows, exact_duplicate_rows=exact_dups, distinct_models=len(v),
                 models_with_conflicting_ratings=conflicting)
    return v, stats


# ---------------------------------------------------------------- empirical 5-star centres
def empirical_5star(nov):
    """Median rated efficiency of 5-star models per class, from the November scrape."""
    out, n5 = {}, {}

    def put(key, s):
        s = s.dropna()
        n5[key] = len(s)
        if len(s) >= MIN_N:
            out[key] = float(s.median())

    five = nov[nov.rating == 5]
    ac = five[five.category == "air-conditioner"]
    for (sched, cap), bands in AC_BANDS.items():
        thr = bands[5][0]
        # capacity is stated only on recent EUP rows; unstated units are counted as <4.5 kW
        pool = ac[ac.ac_capacity.isin([cap, "unstated"])] if cap == "<4.5kW" else ac[ac.ac_capacity == cap]
        put(("air-conditioner", sched, cap), pool.ee[(pool.ee >= thr) & (pool.ee < 20)])
    rf = five[five.category == "refrigerator"]
    put(("refrigerator", "refrigerator-freezer"), rf.ee[(rf.subtype == "refrigerator-freezer") & (rf.ee >= 25) & (rf.ee < 150)])
    put(("refrigerator", "chest freezer"), rf.ee[(rf.subtype == "chest freezer") & (rf.ee >= 35) & (rf.ee < 150)])
    fn = five[five.category == "fan"]
    put(("fan", "ceiling"), fn.ee[(fn.subtype == "ceiling") & (fn.ee >= 3.0) & (fn.ee < 10)])
    put(("fan", "non-ceiling"), fn.ee[(fn.subtype == "non-ceiling") & (fn.ee >= 1.2) & (fn.ee < 5)])
    tv = five[five.category == "television"]
    put(("television",), tv.ee[(tv.ee >= 70) & (tv.ee < 300)])
    wm = five[five.category == "washing machine"]
    put(("washing machine", "top-loading"), wm.ee[(wm.ee > 0) & (wm.ee < 6)])
    put(("washing machine", "front-loading"), wm.ee[(wm.ee >= 6) & (wm.ee < 70)])
    ov = five[five.category == "oven/microwave"]
    put(("oven/microwave", "microwave"), ov.ee[(ov.subtype == "microwave") & (ov.ee >= 65) & (ov.ee <= 100)])
    put(("oven/microwave", "electric oven, built-in"), ov.ee[(ov.subtype == "electric oven, built-in") & (ov.ee > 0) & (ov.ee < 82)])
    put(("oven/microwave", "electric oven, portable"), ov.ee[(ov.subtype == "electric oven, portable") & (ov.ee > 0) & (ov.ee < 85)])
    rc = five[(five.category == "rice cooker") & five.power_w.between(*RICE_POWER_BAND)]
    put(("rice cooker",), rc.ee[(rc.ee >= 89) & (rc.ee <= 100)])
    return out, n5


def rice_useful_wh(nov):
    """Useful energy per cook implied by portal AEC rows: (AEC / 730 cooks) x efficiency."""
    r = nov[(nov.category == "rice cooker") & nov.aec.notna() & nov.ee.between(60, 100)
            & nov.power_w.between(*RICE_POWER_BAND)]
    useful = r.aec * 1000 / 730 * r.ee / 100
    return float(useful.median()), len(r)


# ---------------------------------------------------------------- classes
def band_points(lo, hi, higher_is_better, emp=None):
    if lo is not None and hi is not None:
        return (lo + hi) / 2, (hi if higher_is_better else lo), (lo if higher_is_better else hi), "band midpoint"
    thr = lo if lo is not None else hi
    if emp is not None:
        return emp, None, thr, "median of certified 5-star models (Nov 2026)"
    return thr, None, thr, "5-star threshold (upper bound on kWh)"


def row(cat, sub, size, star, metric, lo, hi, fn, basis, src, higher=True, emp=None, note=""):
    c, best, worst, rule = band_points(lo, hi, higher, emp if star == 5 else None)
    k_c, k_w = fn(c), fn(worst)
    k_b = fn(best) if best is not None else math.nan
    return dict(category=cat, subtype=sub, size_assumption=size, star=star, rated_metric=metric,
                metric_lower=lo, metric_upper=hi, metric_central=round(c, 3), central_rule=rule,
                kwh_year_central=round(k_c, 1),
                kwh_year_low=round(min(k_b, k_w), 1) if best is not None else math.nan,
                kwh_year_high=round(max(k_b, k_w), 1) if best is not None else round(k_w, 1),
                usage_basis=basis, source=src, note=note)


def build_classes(emp, rice_useful):
    out = []
    for (sched, cap), bands in AC_BANDS.items():
        for size, btu in AC_SIZES.items():
            if (btu * BTU_TO_KW < 4.5) != (cap == "<4.5kW"):
                continue
            k_res = AC_K_15HP * btu / 12000
            for basis, k, lbl in [("residential", k_res, "residential use (U4E/IIEC 2024 survey, ~5.4 h/day)"),
                                  ("label", k_res * LABEL_HOURS / U4E_HOURS, "ST label basis, 12 h/day")]:
                for s, (lo, hi) in bands.items():
                    out.append(row("air-conditioner", f"split, {sched} schedule, {basis}", size, s,
                                   "CSPF (Wh/Wh)", lo, hi, lambda x, k=k: k / x, lbl,
                                   ST_SRC + "; U4E/IIEC (2024)", emp=emp.get(("air-conditioner", sched, cap)),
                                   note="4-star upper bound read as 5.60 (printed 5.10)"
                                   if (sched == "2026-29" and cap == ">=4.5kW" and s == 4) else ""))
    for size, (vf, vz) in FRIDGE_SIZES.items():
        vadj = vf * KC_FRESH + vz * KC_FROZEN
        e = 0.6402 * vadj + 64.45
        for s, (lo, hi) in FRIDGE_SI.items():
            out.append(row("refrigerator", "refrigerator-freezer", size, s, "star index (%)", lo, hi,
                           lambda si, v=vadj, e=e: v * 365 / (e * (1 + si / 100)),
                           "ST label basis (continuous)", ST_SRC, emp=emp.get(("refrigerator", "refrigerator-freezer"))))
    for size, vz in FREEZER_SIZES.items():
        vadj = vz * KC_FROZEN
        e = 0.386 * vadj + 147.5
        for s, (lo, hi) in FREEZER_SI.items():
            out.append(row("refrigerator", "chest freezer", size, s, "star index (%)", lo, hi,
                           lambda si, v=vadj, e=e: v * 365 / (e * (1 + si / 100)),
                           "ST label basis (continuous)", ST_SRC, emp=emp.get(("refrigerator", "chest freezer"))))
    for sub, (size, flow) in FAN_AIRFLOW.items():
        for s, (lo, hi) in FAN_COP[sub].items():
            out.append(row("fan", sub, size, s, "COP (m3/min/W)", lo, hi,
                           lambda cop, f=flow: 365 * 8 * (f / cop) / 1000, "ST label basis, 8 h/day",
                           ST_SRC, emp=emp.get(("fan", sub))))
    for inch in TV_SIZES:
        area = (inch * 2.54) ** 2 * (16 * 9) / (16 ** 2 + 9 ** 2)
        e = 0.0045 * area + 27.355
        for s, (lo, hi) in TV_SI.items():
            out.append(row("television", "all panel types", f'{inch}" (16:9)', s, "star index (%)", lo, hi,
                           lambda si, a=area, e=e: a / (e * (1 + si / 100)), "ST label basis, 5 h/day on-mode",
                           ST_SRC, emp=emp.get(("television",))))
    for sub, bands in WASHER_EER.items():
        for s, (lo, hi) in bands.items():
            out.append(row("washing machine", sub, f"{WASHER_KG:g} kg", s, "EER (Wh/kg)", lo, hi,
                           lambda eer: 365 * eer * WASHER_KG / 1000, "ST label basis, 1 cycle/day",
                           ST_SRC, higher=False, emp=emp.get(("washing machine", sub))))
    for s, (lo, hi) in MICROWAVE_ETA.items():
        out.append(row("oven/microwave", "microwave", "<=32 L", s, "efficiency (%)", lo, hi,
                       lambda eta: 0.365 * 3 * (MICROWAVE_USEFUL_J / (eta / 100)) / 3600,
                       "ST label basis, 3 uses/day", ST_SRC, emp=emp.get(("oven/microwave", "microwave")),
                       note="useful energy per use assumed 1 kg water, 10 K"))
    for sub, vol in OVEN_SIZES.items():
        sec = (0.0105 * vol + 0.1436) if sub == "built-in" else (0.0126 * vol + 0.3439)
        for s, (lo, hi) in OVEN_EEI[sub].items():
            out.append(row("oven/microwave", f"electric oven, {sub}", f"{vol} L", s, "EEI (%)", lo, hi,
                           lambda eei, sec=sec: eei / 100 * sec * 365, "ST label basis, 1 cycle/day",
                           ST_SRC, higher=False, emp=emp.get(("oven/microwave", f"electric oven, {sub}"))))
    for s, (lo, hi) in RICE_ETA.items():
        out.append(row("rice cooker", "conventional", "600-800 W class", s, "efficiency (%)", lo, hi,
                       lambda eta: 365 * 2 * (rice_useful / (eta / 100)) / 1000,
                       "ST label basis, 2 cooks/day", ST_SRC, emp=emp.get(("rice cooker",)),
                       note=f"useful energy per cook {rice_useful:.0f} Wh, calibrated on Nov 2026 AEC rows"))
    return pd.DataFrame(out)


# ---------------------------------------------------------------- validation
REF = {  # which class row each portal subtype is compared with
    ("refrigerator", "refrigerator-freezer"): ("refrigerator-freezer", "medium (250 L + 80 L freezer)"),
    ("refrigerator", "chest freezer"): ("chest freezer", "200 L"),
    ("fan", "ceiling"): ("ceiling", "56-inch, 210 m3/min"),
    ("fan", "non-ceiling"): ("non-ceiling", "16-inch, 60 m3/min"),
    ("television", "all panel types"): ("all panel types", '43" (16:9)'),
    ("washing machine", "top-loading"): ("top-loading", "8 kg"),
    ("washing machine", "front-loading"): ("front-loading", "8 kg"),
    ("oven/microwave", "microwave"): ("microwave", "<=32 L"),
    ("oven/microwave", "electric oven, built-in"): ("electric oven, built-in", "70 L"),
    ("oven/microwave", "electric oven, portable"): ("electric oven, portable", "30 L"),
    ("rice cooker", "conventional"): ("conventional", "600-800 W class"),
}


def validate_aec(classes, nov):
    rows = []
    a = nov[nov.aec.notna()]
    for (cat, sub), (csub, size) in REF.items():
        d = a[(a.category == cat) & (a.subtype == sub)]
        if cat == "rice cooker":
            d = d[d.power_w.between(*RICE_POWER_BAND)]
        for star, g in d.groupby("rating"):
            c = classes[(classes.category == cat) & (classes.subtype == csub) &
                        (classes.size_assumption == size) & (classes.star == star)]
            ours = float(c.kwh_year_central.iloc[0]) if len(c) else math.nan
            rows.append(dict(category=cat, subtype=sub, star=int(star), our_reference_size=size,
                             portal_models=len(g), portal_median_kwh=round(g.aec.median(), 1),
                             portal_p10=round(g.aec.quantile(.1), 1), portal_p90=round(g.aec.quantile(.9), 1),
                             our_central_kwh=ours,
                             ratio_ours_to_portal=round(ours / g.aec.median(), 2) if ours == ours else math.nan))
    return pd.DataFrame(rows)


def validate_midpoints(nov):
    """Does the band-midpoint rule sit near where certified models actually are?"""
    tables = {"refrigerator-freezer": FRIDGE_SI, "chest freezer": FREEZER_SI,
              "ceiling": FAN_COP["ceiling"], "non-ceiling": FAN_COP["non-ceiling"],
              "all panel types": TV_SI, "top-loading": WASHER_EER["top-loading"],
              "front-loading": WASHER_EER["front-loading"], "microwave": MICROWAVE_ETA,
              "electric oven, built-in": OVEN_EEI["built-in"], "electric oven, portable": OVEN_EEI["portable"]}
    rows = []
    for sub, bands in tables.items():
        for star, (lo, hi) in bands.items():
            if lo is None or hi is None:
                continue
            d = nov[(nov.subtype == sub) & (nov.rating == star)].ee.dropna()
            d = d[(d >= lo) & (d < hi)] if len(d) else d
            n_all = int(((nov.subtype == sub) & (nov.rating == star) & nov.ee.notna()).sum())
            if n_all == 0:
                continue
            rows.append(dict(subtype=sub, star=star, band=f"{lo}-{hi}", midpoint=(lo + hi) / 2,
                             models_rated=n_all, models_inside_band=len(d),
                             share_inside_band=round(len(d) / n_all, 3),
                             median_inside_band=round(d.median(), 2) if len(d) else math.nan))
    return pd.DataFrame(rows)


def ac_schedule_check(nov):
    ac = nov[(nov.category == "air-conditioner") & nov.ee.between(1, 20) & nov.rating.between(2, 5)].copy()

    def star(cspf, sched, cap):
        for s, (lo, hi) in AC_BANDS[(sched, cap)].items():
            if cspf >= lo and (hi is None or cspf < hi):
                return s
        return 1
    cap = ac.ac_capacity.where(ac.ac_capacity != "unstated", "<4.5kW")
    f25 = [star(c, "2025", k) == r for c, k, r in zip(ac.ee, cap, ac.rating)]
    f26 = [star(c, "2026-29", k) == r for c, k, r in zip(ac.ee, cap, ac.rating)]
    ac["consistent_with"] = np.select([np.array(f25) & np.array(f26), f25, f26],
                                      ["both schedules", "2025 only", "2026-29 only"], "neither")
    return ac


def ac_label_check(nov):
    """Portal AEC x CSPF clusters by size; compare with our label-basis constants."""
    a = nov[(nov.category == "air-conditioner") & nov.aec.notna() & nov.ee.between(1, 20)].copy()
    a["k"] = a.aec * a.ee
    edges = [0, 5200, 7300, 10400, 20000]          # between our predicted label constants
    labels = list(AC_SIZES)
    a["size_cluster"] = pd.cut(a.k, edges, labels=labels)
    out = a.groupby("size_cluster", observed=False).k.agg(["size", "median"]).reset_index()
    out["our_label_constant"] = [AC_K_15HP * btu / 12000 * LABEL_HOURS / U4E_HOURS for btu in AC_SIZES.values()]
    out["ratio_ours_to_portal"] = (out.our_label_constant / out["median"]).round(2)
    out.columns = ["size_cluster", "portal_models", "portal_median_AECxCSPF", "our_label_constant",
                   "ratio_ours_to_portal"]
    return out.round(1)


def compare_snapshots(aug, nov):
    rows = []
    for c in sorted(aug.category.unique()):
        a, b = set(aug[aug.category == c].key), set(nov[nov.category == c].key)
        rows.append(dict(category=c, aug_models=len(a), nov_models=len(b), in_both=len(a & b),
                         aug_only=len(a - b), nov_only=len(b - a)))
    j = (aug[aug.category != "lamp"].set_index("key")[["category", "star"]]
         .join(nov[nov.category != "lamp"].drop_duplicates("key").set_index("key")[["rating"]], how="inner"))
    j = j[j.rating.notna()]
    ch = j[j.star.astype(float) != j.rating]
    stars = (ch.groupby("category").apply(lambda d: pd.Series(
        dict(changed=len(d), down=int((d.rating < d.star.astype(float)).sum()),
             up=int((d.rating > d.star.astype(float)).sum()))), include_groups=False).reset_index())
    return pd.DataFrame(rows), stars, len(j)


# ---------------------------------------------------------------- main
def main(meps_dir, scrape, out_dir):
    aug, aug_raw = load_august(meps_dir)
    nov, nov_stats = load_november(scrape)
    emp, n5 = empirical_5star(nov)
    rice_useful, rice_n = rice_useful_wh(nov)
    classes = build_classes(emp, rice_useful)

    val_aec = validate_aec(classes, nov)
    val_mid = validate_midpoints(nov)
    ac = ac_schedule_check(nov)
    ac_sched = ac.consistent_with.value_counts().rename_axis("consistent_with").reset_index(name="models")
    ac_sched["share"] = (ac_sched.models / ac_sched.models.sum()).round(3)
    ac_label = ac_label_check(nov)
    snap, star_changes, n_both = compare_snapshots(aug, nov)

    rate = (nov.cost / nov.aec * 100).dropna()
    flat = pd.DataFrame([dict(models_with_AEC_and_cost=len(rate),
                              min_sen_per_kwh=round(rate.min(), 4), max_sen_per_kwh=round(rate.max(), 4))])
    aec_cov = (nov[nov.category != "lamp"].groupby("category")
               .agg(models=("key", "size"), models_with_AEC=("aec", "count")).reset_index())
    aec_cov["share_with_AEC"] = (aec_cov.models_with_AEC / aec_cov.models).round(3)

    rated = aug[aug.category != "lamp"]
    market = rated.groupby(["category", "star"]).size().unstack(fill_value=0).rename(columns=lambda s: f"{s}-star")
    market["models"] = market.sum(axis=1)
    for col in [c for c in market.columns if c.endswith("-star")]:
        market[col + " %"] = (100 * market[col] / market["models"]).round(1)
    lamps = aug[aug.category == "lamp"].copy()
    lamps["watts_per_1000_lm"] = (1000 / lamps["efficacy_lm_per_w"]).round(2)
    lamp_mkt = (lamps.groupby("subtype")["efficacy_lm_per_w"].describe()[["count", "min", "50%", "max"]]
                .round(1).rename(columns={"50%": "median"}))

    counts = pd.DataFrame([
        ("August 2026 export", "rows", aug_raw), ("August 2026 export", "distinct models", len(aug)),
        ("November 2026 scrape", "rows", nov_stats["raw_rows"]),
        ("November 2026 scrape", "exact duplicate rows", nov_stats["exact_duplicate_rows"]),
        ("November 2026 scrape", "distinct models", nov_stats["distinct_models"]),
        ("November 2026 scrape", "models listed with conflicting star ratings",
         nov_stats["models_with_conflicting_ratings"]),
        ("November 2026 scrape", "distinct models with AEC", int(nov.aec.notna().sum())),
        ("November 2026 scrape", "distinct models with AEC and cost", len(rate)),
        ("Both", "non-lamp models present in both snapshots", n_both),
    ], columns=["dataset", "measure", "value"])

    emp_tbl = pd.DataFrame([dict(class_key=" / ".join(k), five_star_models=n5[k],
                                 empirical_centre=round(emp[k], 3) if k in emp else math.nan,
                                 used="empirical median" if k in emp else f"threshold (n<{MIN_N})")
                            for k in n5])

    assumptions = pd.DataFrame([
        ("All", "Deduplication", "category + BRAND + MODEL (upper case, whitespace removed); Nov keeps latest expiry", "Our rule"),
        ("All", "Star -> efficiency band", "ST star tables", "Official"),
        ("All", "Central value", f"band midpoint; 5-star = median of certified 5-star models (Nov 2026) if n>={MIN_N}, else threshold", "Our rule, validated"),
        ("Air-conditioner", "Residential constant, 1.5 HP", f"{AC_K_15HP:.1f} (kWh/yr x CSPF), mean of 4 U4E points", "Derived (U4E/IIEC 2024)"),
        ("Air-conditioner", "Label basis", f"residential x {LABEL_HOURS:g}/{U4E_HOURS:g} h/day", "Derived; checked vs portal AEC"),
        ("Air-conditioner", "Other sizes", "scaled by BTU/h relative to 12,000", "Our assumption"),
        ("Air-conditioner", "5-star centre pool", "portal units with no stated capacity counted as <4.5 kW", "Our assumption"),
        ("Refrigerator", "Typical sizes", "; ".join(FRIDGE_SIZES), "Our assumption"),
        ("Chest freezer", "Typical sizes", "; ".join(FREEZER_SIZES), "Our assumption"),
        ("Fan", "Airflow", "ceiling 210 m3/min (56-inch); non-ceiling 60 m3/min (16-inch)", "Our assumption"),
        ("Television", "Sizes", ", ".join(f'{i}"' for i in TV_SIZES), "Our assumption"),
        ("Washing machine", "Load", f"{WASHER_KG:g} kg", "Our assumption"),
        ("Microwave", "Useful energy per use", "1 kg water raised 10 K", "Our assumption"),
        ("Electric oven", "Cavity", "built-in 70 L; portable 30 L", "Our assumption"),
        ("Rice cooker", "Useful energy per cook", f"{rice_useful:.1f} Wh (median of {rice_n} certified 600-800 W models)", "Calibrated (Nov 2026)"),
        ("Lamp", "Usage", "per model W per 1,000 lm; no hours assumed", "Our rule"),
    ], columns=["category", "item", "value", "status"])

    sheets = {"assumptions": assumptions, "counts": counts, "classes": classes,
              "validation_aec": val_aec, "validation_midpoints": val_mid,
              "validation_ac_label": ac_label, "ac_schedule_consistency": ac_sched,
              "five_star_centres": emp_tbl, "snapshot_comparison": snap,
              "star_changes_aug_to_nov": star_changes, "portal_flat_rate": flat,
              "portal_aec_coverage": aec_cov, "market_summary": market.reset_index(),
              "lamp_efficacy": lamp_mkt.reset_index(),
              "models": aug.drop(columns="key"),
              "lamps": lamps[["brand", "model", "type_label", "subtype", "efficacy_lm_per_w", "watts_per_1000_lm"]]}
    with pd.ExcelWriter(f"{out_dir}/smartaudit_appliance_db.xlsx") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name[:31], index=False)
    for name in ["classes", "models", "lamps", "validation_aec", "validation_midpoints", "counts"]:
        sheets[name].to_csv(f"{out_dir}/{name}.csv", index=False)
    nov.drop(columns=["page", "no"]).to_csv(f"{out_dir}/portal_scrape_2026-11-29_dedup.csv", index=False)
    return sheets


if __name__ == "__main__":
    s = main(sys.argv[1], sys.argv[2], sys.argv[3])
    pd.set_option("display.width", 220)
    for k in ["counts", "five_star_centres", "validation_aec", "validation_midpoints",
              "validation_ac_label", "ac_schedule_consistency", "snapshot_comparison",
              "star_changes_aug_to_nov", "portal_flat_rate", "portal_aec_coverage", "assumptions"]:
        print(f"\n## {k}\n{s[k].to_string(index=False)}")
