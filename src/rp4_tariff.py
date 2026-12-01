"""RP4 domestic tariff engine (Peninsular Malaysia, 1 Jul 2025 - 31 Dec 2027).

Rates: TNB Domestic General Tariff (mytnb.com.my/tariff).
Validated against TNB's official bill calculator (VERIFICATION below, Aug 2026).

`relief_kwh` is the consumption at or below which AFA, the retail charge and
SST are waived: 600 kWh under the statutory RP4 tariff; 800 kWh under the
temporary relief for Sep-Dec 2026.
"""

EEI_BANDS = [(200, 25.0), (250, 24.5), (300, 22.5), (350, 21.0), (400, 17.0),
             (450, 14.5), (500, 12.0), (550, 10.5), (600, 9.0), (650, 7.5),
             (700, 5.5), (750, 4.5), (800, 4.0), (850, 2.5), (900, 1.0),
             (1000, 0.5)]

GEN_LOW, GEN_HIGH = 0.2703, 0.3703      # RM/kWh; HIGH applies to ALL kWh when > 1500
CAPACITY, NETWORK = 0.0455, 0.1285
RETAIL, KWTBB_RATE, SST_RATE = 10.00, 0.016, 0.08
STATUTORY_RELIEF = 600
KWTBB_FREE = 300
MIN_CHARGE = 3.00


def _r2(x):
    """Component-level rounding, matching TNB's calculator."""
    return round(x + 1e-9, 2)


def eei_rate(kwh):
    """Energy Efficiency Incentive in sen/kWh, applied to the ENTIRE month."""
    for upper, rate in EEI_BANDS:
        if kwh <= upper:
            return rate
    return 0.0


def bill(kwh, afa_sen=0.0, relief_kwh=STATUTORY_RELIEF):
    """Monthly domestic bill in RM and a component breakdown."""
    gen = GEN_HIGH if kwh > 1500 else GEN_LOW
    charged = kwh > relief_kwh                 # AFA, retail and SST apply only above relief
    taxable = max(kwh - relief_kwh, 0) if charged else 0
    eei_r = eei_rate(kwh) / 100

    energy = _r2(kwh * gen)
    afa = _r2(kwh * afa_sen / 100) if charged else 0.0
    cap = _r2(kwh * CAPACITY)
    net = _r2(kwh * NETWORK)
    retail = RETAIL if charged else 0.0
    eei = _r2(kwh * eei_r)
    usage = energy + afa + cap + net + retail - eei

    st = 0.0
    if taxable:                                # ST base: taxable kWh incl. AFA, plus full retail
        st_base = (_r2(taxable * gen) + _r2(taxable * afa_sen / 100)
                   + _r2(taxable * CAPACITY) + _r2(taxable * NETWORK)
                   + retail - _r2(taxable * eei_r))
        st = _r2(SST_RATE * st_base)

    kwtbb = _r2(KWTBB_RATE * (energy + cap + net - eei)) if kwh > KWTBB_FREE else 0.0
    total = max(MIN_CHARGE, usage + st + kwtbb)
    return total, {"energy": energy, "afa": afa, "capacity": cap, "network": net,
                   "retail": retail, "eei": -eei, "st": st, "kwtbb": kwtbb}


def saving_value(base_kwh, saved_kwh_month, afa_sen=0.0, relief_kwh=STATUTORY_RELIEF):
    """RM/month saved by cutting `saved_kwh_month` from `base_kwh`, and sen per kWh saved."""
    before = bill(base_kwh, afa_sen, relief_kwh)[0]
    after = bill(max(base_kwh - saved_kwh_month, 0), afa_sen, relief_kwh)[0]
    rm = before - after
    return rm, (rm / saved_kwh_month * 100 if saved_kwh_month else float("nan"))


VERIFICATION = [   # TNB official calculator (kWh, AFA sen/kWh, RM), Aug 2026, statutory relief
    (200, 0.00, 38.86), (300, 0.00, 65.79), (301, 3.80, 71.66),
    (350, 0.00, 83.31), (351, 0.00, 97.82), (600, 0.00, 215.98),
    (601, 3.80, 259.18), (1000, 3.80, 510.40),
    (1500, 3.80, 779.64), (1501, 3.80, 939.88),
]


def verify(tol=0.02):
    rows = []
    for kwh, afa, expected in VERIFICATION:
        got = bill(kwh, afa)[0]
        rows.append((kwh, afa, expected, round(got, 2), round(got - expected, 2),
                     abs(got - expected) <= tol + 1e-9))
    return rows


if __name__ == "__main__":
    for r in verify():
        print(f"{r[0]:>5} kWh  AFA {r[1]:.2f}  expected RM{r[2]:>8.2f}  got RM{r[3]:>8.2f}  "
              f"diff {r[4]:+.2f}  {'PASS' if r[5] else 'CHECK'}")
