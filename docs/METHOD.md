# SmartAudit appliance database: method note

All counts below are **deduplicated**. A model is one (category, brand, model) combination, with the brand and model upper-cased and whitespace removed. The same rule is applied to both data snapshots, the database, the results workbook and the manuscript.

## Data

| Snapshot | Role | Rows | Distinct models |
|---|---|---|---|
| ST MEPS registry Excel export, 15 Aug 2026 | Primary dataset (frozen) | 6,758 | **6,158** |
| e-DIK portal web tables, scraped 29 Nov 2026 | Validation and calibration only | 11,183 (4,244 exact duplicates) | **6,186** |

- **November duplicates.** Where a November model appears more than once, the record with the latest certificate expiry is kept. 93 models appear with two different star ratings.
- **Valid certificates only.** The portal lists only certificates that are currently valid (every expiry date is 30 Nov 2026 or later). That is why it drops 235 of the 637 air-conditioners in the August export.
- **AEC coverage.** Annual energy consumption (AEC) is reported for **498 of 3,685 non-lamp models (13.5%)**. 99% of those certificates expire on or after 1 Oct 2027. Among certificates expiring from then on, 69.0% carry AEC; among earlier ones, 0.2%. So the field is being populated as certificates are issued or renewed, not filled in backwards.
- **Flat rate.** For all 498 models, "Estimated cost per year" ÷ AEC = **39.45 sen/kWh exactly**. The portal does not publish the basis for this rate.

## From a star rating to kWh

1. **Star → efficiency band.** Each star level covers a range of the rated quantity (CSPF, star index, COP, EER, efficiency η, EEI). Source: ST, *Guidelines on Energy-Using Products* (2026).
2. **Band → kWh.** ST's label formula is applied at a stated typical size (`assumptions` sheet).
3. **Central value.**
   - **Bounded bands:** the midpoint of the band.
   - **Open-ended 5-star band:** the median rated efficiency of certified 5-star models in the November scrape, when at least 10 exist. Otherwise the threshold is used, which is an upper bound on kWh; this happens for TVs, microwaves and rice cookers.
4. **Rice cooker calibration.** The useful energy per cook is taken from certified models rather than assumed: 202.2 Wh, the median of 23 certified 600–800 W models.
5. **Air-conditioners, two bases.**
   - *Residential use:* the U4E/IIEC (2024) survey constant, 2,689.7 kWh·CSPF/yr for 1.5 HP, scaled by BTU/h for other sizes.
   - *Label basis:* the residential figure × 12/5.4 h/day.
6. **Both air-conditioner star schedules** (2025 and 2026–29) are kept, because the registry doesn't record which schedule each model was rated under.

## Validation against certified test data (November scrape)

| Check | Result |
|---|---|
| Rated efficiency of certified models lies inside the band its star implies | 1,300 of 1,314 models (98.9%) across 29 bounded bands |
| Band midpoint vs median of certified models | e.g. fridge-freezer 4-star: 17.5 vs 16.0; microwave 3-star: 55.5 vs 55.4; built-in oven 3-star: 103.5 vs 102.2 |
| Our central kWh vs portal AEC median (30 class/star cells, 324 models; rice cookers excluded because they were calibrated on these data) | 25 of 30 cells, covering 290 of 324 models (89.5%), within ±20% |
| Air-conditioner label basis vs portal AEC × CSPF (4 size clusters, 117 models) | Ratio 0.94–1.05 across the four clusters |

**Cells outside ±20%**, all with small samples:
- chest freezer 3-star and 5-star (n = 4 and 3);
- non-ceiling fan 2-star (n = 7);
- microwave 2-star (n = 3);
- TV 3-star (n = 17; the portal pools all screen sizes, while our reference is 43").

## Known limitations

1. **No size in the registry.** kWh is computed for typical sizes, not per model.
2. **Air-conditioner star schedule.** Of 484 certified air-conditioners with a valid CSPF:
   - 36.4% fit only the 2026–29 table;
   - 30.4% fit only the 2025 table;
   - 22.9% fit both;
   - 10.3% fit neither.

   55 models present in both snapshots changed star rating between August and November, **all downwards**.
3. **Printed table inconsistency.** In the 2026–29 table for units of 4.5 kW and above, the printed 4-star upper bound (5.10) leaves a gap below the 5-star threshold (5.60); we read it as 5.60.
4. **Unclassifiable labels.** 244 of 358 washing machines and 231 of 1,046 fans have generic labels and are kept as *unspecified*.
5. **One-door fridges** can't be separated by label; all non-chest units use the 2-door formula.
6. **Lamps.** 89 of 2,222 have no efficacy value. One "fluorescent" entry at 224 lm/W is implausible and should not be relied on.
7. **Our own assumptions** (sizes, fan airflow, microwave test load) are listed in `assumptions` and each can be changed in one place in `build_db.py`.

## Market snapshot (August, deduplicated)

Share of registered models that are 5-star:

| Category | 5-star share |
|---|---|
| Fans | 92.4% |
| Washing machines | 57.5% |
| Air-conditioners | 48.7% |
| Refrigerators | 42.0% |
| Ovens/microwaves | 24.6% |
| Rice cookers | 2.7% |
| TVs | 0.5% |

## Sources

- Suruhanjaya Tenaga, *Guidelines on Energy-Using Products* (2026); *List of Regulated Electrical Equipment to be Tested According to MEPS* (2024); *Guide on MEPS for Rice Cooker* (2020)
- IIEC for United for Efficiency (2024), Malaysia air-conditioner market assessment, Table 6-3
- ST MEPS registry export (15 Aug 2026); ST e-DIK portal (retrieved 29 Nov 2026)
