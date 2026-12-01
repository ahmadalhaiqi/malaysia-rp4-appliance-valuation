# RP4 tariff runs: results summary

Engine: `src/rp4_tariff.py` reproduces TNB's official bill calculator at all 10 test points within RM0.02 (eight exactly).

All portal counts are deduplicated (see METHOD.md).

## Scenarios

| Scenario | AFA (sen/kWh) | AFA / retail / SST waived up to |
|---|---|---|
| **RP4 statutory (base case)** | 0 | 600 kWh |
| RP4 statutory, August 2026 surcharge | +3.80 | 600 kWh |
| RP4 statutory, deepest rebate observed (November 2025) | −8.91 | 600 kWh |
| Temporary relief, Sep–Dec 2026 | +3.80 | 800 kWh |

Households: 300, 550, 770 and 1,200 kWh/month. 770 is the U4E survey mean; the others sit on either side of the 600 kWh and 1,000 kWh thresholds.

## A1. A saved kWh has no single value

What a 20 kWh/month saving is worth, per kWh, in the base case:

| Household | RP4 value | vs portal flat rate (39.45 sen) |
|---|---|---|
| 300 kWh/month | 21.95 sen | 0.56× |
| 550 kWh/month | 34.50 sen | 0.87× |
| 770 kWh/month | 63.65 sen | 1.61× |
| 1,200 kWh/month | 48.70 sen | 1.23× |

- **Full range.** Away from the 600/800 and 1,500 kWh cliffs, the value runs from 14.2 to 113.9 sen.
- **At the cliffs.** A saving that takes a household below the 600 kWh threshold removes the retail charge, AFA and SST all at once, worth up to 858 sen per kWh saved.
- **During rebate months it can go negative.** With AFA at −8.91, crossing below 600 kWh *raises* the bill: the household loses an AFA rebate larger than the charges it escapes.
- **Why 770 kWh is so high.** A 20 kWh cut moves this household from the 751–800 rebate band into the 701–750 band. The higher rebate rate then applies to the whole month, not just the saved kWh.

**Figure 1.** *Bill reduction per kWh saved for a 20 kWh/month saving, by household consumption, under three RP4 scenarios. Dashed lines: the flat rates used by the e-DIK portal (39.45 sen) and U4E (42.15 sen). Spikes at the 600/800 kWh and 1,500 kWh thresholds are truncated. Below 600 kWh the three curves coincide.*

## A2. Upgrade values depend on the household, not the appliance

We valued 12 upgrades (2→5 star and 3→5 star for six appliance classes) and compared each with the portal's flat-rate valuation. The RP4 / portal ratio is nearly identical across appliances:

| Household | RP4 / portal ratio |
|---|---|
| 300 kWh/month | 0.55–0.57 |
| 550 kWh/month | 0.88–0.90 |
| 770 kWh/month | 1.12–1.15 |
| 1,200 kWh/month | 1.23–1.24 |

**Example:** a 2→5 star fridge-freezer saves 209.8 kWh/yr. The portal's flat rate values that at RM82.77. Under RP4 it's worth RM46.20 to a 300 kWh household and RM102.36 to a 1,200 kWh household.

## A3. U4E air-conditioner payback recomputed

Early replacement of a CSPF 3.34 unit with a 6.09 unit (RM2,189), household at 770 kWh/month, 12-year service life:

| Valuation | Saving / yr | Payback |
|---|---|---|
| U4E flat rate, 42.15 sen | RM158.91 | 13.8 yr (exceeds life) |
| RP4, AFA 0 | RM212.76 | **10.3 yr** |
| RP4, AFA +3.80 | RM228.24 | **9.6 yr** |
| RP4, AFA −8.91 | RM176.52 | 12.4 yr (exceeds life) |
| Relief (800 kWh), AFA +3.80 | RM199.92 | **10.9 yr** |

**Break-even:** payback falls within the 12-year life whenever AFA is above **−7.46 sen/kWh**. Of the 17 published monthly AFA rates (July 2025 – November 2026), only November 2025 (−8.91) was below that.

The headline therefore holds under the statutory tariff, the August 2026 surcharge and the 2026 relief. It fails only under the deepest rebate on record.

**Figure 2.** *Simple payback for early replacement of a 1.5 HP air-conditioner (CSPF 3.34 → 6.09) at 770 kWh/month: U4E's flat-rate valuation and four RP4 scenarios. Dashed line: 12-year service life.*

## A4. The portal's yearly-cost figure

We take each of the 498 certified models with AEC and compare the portal's figure (AEC × 39.45 sen) with that appliance's share of an RP4 bill. Median ratio, RP4 / portal:

| Household | Median ratio |
|---|---|
| 300 kWh/month | 0.56 |
| 550 kWh/month | 0.88 |
| 770 kWh/month | 1.13 |
| 1,200 kWh/month | 1.23 |

Air-conditioners (1.49) and refrigerators (1.44) deviate more at 770 kWh, because their larger AEC takes the household across a rebate band boundary.

**Note:** a flat rate is defensible for *comparing products* on a label. It misstates what a *particular household* pays or saves by a factor of roughly 0.6 to 1.6. The portal doesn't publish the basis for 39.45 sen.
