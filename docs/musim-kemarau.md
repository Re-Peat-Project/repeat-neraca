# Dry-season start and length per sub-KHG (BMKG dasarian rule)

Status (2026-11-30): trial on Mendahara–Batanghari (sub-KHG), then nine KHG at the whole-KHG level, with an El Niño and IOD test
and a proposed design dry year (Mendahara–Batanghari, 15.05-07-10.01). The module and its tests are in place. It is not yet a
step of the chain, and its results are not yet in the recap or the report.

Code: `repeat_neraca/musim.py` (`python -m repeat_neraca.musim`). Tests: `tests/test_musim.py`. Idea from the OSGeo Indonesia
tutorial *Climate analysis with PyGRASS*, chapter 7 (Istanto, 2026), which applies BMKG's rainy-season rule to AgERA5 rain in NTT.

## Why

The neraca air gives the average monthly balance and the number of deficit months per year. It does not say **when** the dry
season starts or **how long** it lasts in a given year. Those two dates matter for the canal-block plan:

- the dry-season start marks the start of the fire-risk period, and the end of the season when a block can stop the water table
  from dropping;
- the rainy-season start closes the dry-season construction window and the period of the dry-season deficit;
- the length of the dry season varies a lot from year to year (3 to 17 dasarian in Mendahara). A "bad year" scenario needs that
  spread, not the average.

BMKG publishes these dates per season zone (*zona musim*, ZOM) from station averages. A ZOM is much larger than a sub-KHG, and
many peat areas have no station. Applying the same rule to CHIRPS rain per sub-KHG gives dates on BMKG's definition at the
scale of our analysis.

## Rule

From BMKG's national dry-season outlook (Buku Prakiraan Musim Kemarau 2024, "Penentuan Awal Musim"; the same wording appears in
the provincial bulletins, e.g. Staklim Jawa Timur 2026 and Stamet Kotawaringin Timur 2026):

| Term | Definition |
|---|---|
| Dasarian | 10-day period: days 1–10 (I), 11–20 (II), 21 to the end of the month (III); 36 per year |
| Awal musim kemarau (AMK) | the first dasarian with **< 50 mm** whose total with the next two is **< 150 mm** |
| Awal musim hujan (AMH) | the first dasarian with **≥ 50 mm** whose total with the next two is **≥ 150 mm** |
| One season | at least three dasarian ("satu periode musim") |
| Normal | 1991–2020 |
| ZOM with one season | no onset date is given |

As formulas, with d0, d1 and d2 the rain of a dasarian and of the two after it:

    AMK:  d0 < 50 mm  and  d0 + d1 + d2 < 150 mm
    AMH:  d0 ≥ 50 mm  and  d0 + d1 + d2 ≥ 150 mm

Three dasarian below 50 mm each always total less than 150 mm. The total condition therefore includes BMKG's short form ("< 50 mm,
followed by two more such dasarian") and extends it.

## How the module applies it

1. **Rain per dasarian** for each sub-KHG, CHIRPS v2 daily summed per dasarian in Earth Engine:
   `repeat_common.fetch_gee_balance --products chirps --step dekad`. Its dekads follow the same calendar (1–10, 11–20, 21–end).
   The KHG mean weights each sub-KHG by its CHIRPS pixel count.
2. **Normal year:** the 1991–2020 mean of each of the 36 dasarian, read as a cycle (December runs into January). The normal AMK is
   the start of the longest dry period in that cycle, and the normal AMH is where it ends.
   - If no dasarian meets the dry rule, the unit has **one season** (wet all year), and the driest normal dasarian stands in as
     the centre of the search.
3. **AMK of year Y:** the first dasarian meeting the dry rule within 9 dasarian (3 months) either side of the normal AMK.
   - If none meets it, the year has **no dry season** ("tidak ada kemarau").
   - The search window stops a short wet spell in February or a dry week in December from being read as the dry season.
4. **AMH ending it:** the first dasarian meeting the wet rule, from the third dasarian after the AMK (a season lasts at least
   three), searched up to 24 dasarian ahead.
5. **Length** = AMH − AMK in dasarian. The **shift against the normal** uses BMKG's wording: *maju n* (n dasarian earlier),
   *sama*, *mundur n* (later).
6. **Record ends during a dry season:** reported as "kemarau, akhir belum terlihat" (dry, end not yet seen).

Outputs in `03_neraca/<dem>/runs/musim/`:

| File | Content |
|---|---|
| `musim_unit.csv` | per sub-KHG and the KHG mean (`unit_id` = KHG): season type, normal AMK and AMH, normal length, driest dasarian and its rain, annual rain, normal years without a dry season, median, earliest and latest AMK, median length |
| `musim_tahunan.csv` | per sub-KHG and year: status, AMK, AMH, length, rain during the dry season, shift against the normal |
| `musim.md`, `musim.json` | short report; rule, normal, input and date |
| `musim.png` | figure below |

## Mendahara–Batanghari (Jambi), 1991–2026

Run: CHIRPS 1991-01-01 to 2026-09-30 for the 29 DeltaDTM sub-KHG, fetched into
`03_neraca/deltadtm/inputs/musim_chirps_1991/` (about 9 minutes). The 2018–2026 part is identical to the neraca air input
(9,135 values, largest difference 0.000 mm).

```bash
python -m repeat_common.fetch_gee_balance --khg 15.05-07-10.01 --dem deltadtm --products chirps --start 1991-01-01 \
    --end 2026-10-01 --no-landcover --out <khg>/03_neraca/deltadtm/inputs/musim_chirps_1991 --cache <khg>/cache/gee_balance_musim
python -m repeat_neraca.musim --chirps <khg>/03_neraca/deltadtm/inputs/musim_chirps_1991/balance_chirps_dekad.csv \
    --out <khg>/03_neraca/deltadtm/runs/musim --units <khg>/02_delineation/deltadtm/subkhg_units.gpkg
```

![Dry season in Mendahara–Batanghari](figures/musim_mendahara.png)

*A: normal rain per dasarian of the KHG mean, gold below 50 mm. B: the dry season of each year from AMK to AMH; red where it
lasted 9 dasarian or more; hatched where the record ends during the dry season. C: normal AMK per sub-KHG.*

What it shows:

- **Short normal dry season.** The KHG mean has 2,578 mm of rain a year and two seasons. The normal dry season runs from Jun-III to
  Agu-III (6 dasarian, about two months), and the driest dasarian (Jun-III) gets 41.6 mm. Even the dry season averages close to
  the 50 mm line.
- **Varies widely from year to year.** In the 27 normal years with a dry season, the median length is 5 dasarian, and 10 of them
  lasted only the minimum 3. Three years (2010, 2016, 2017) had no dry season at all. AMK ranged from Apr-I (1998) to Sep-I (2014).
- **Long dry seasons are rare and severe.** Ten years lasted 9 dasarian (3 months) or more: 1991, 1994, 1997, 2003, 2008, 2011,
  2012, 2015, 2019 and 2023. The longest were 1997 and 2015 (17 dasarian), then 1991 (16) and 1994 (14), all El Niño years. 1997,
  2015, 2019 and 2023 are the known peat-fire years in Jambi and Sumatra. The link with El Niño and the IOD is tested in the next
  section.
- **2026.** The dry season began at Jul-I (1 dasarian later than normal) in the KHG mean and in all 29 sub-KHG. It had not ended
  when the record stops (30 September). The SiTMAT stations are not used to confirm this. Under D27
  (groundwater-model-report.md) SiTMAT is not a reference for any value, including the station-based deficit window.
- **Sub-KHG.** The normal AMK ranges from Jun-I to Jul-III. The southern sub-KHG enter the dry season first (Jun-I to Jun-II), and
  the north and east later (Jul-II to Jul-III). Three northern sub-KHG (S01–S03) have one season. Their driest normal dasarian
  gets 44.7–48 mm, but no three-dasarian total falls below 150 mm. They still had a dry season in most years; only 3 of the 30
  normal years had none, like the KHG mean. In 2015 every sub-KHG had a dry season of 16–17 dasarian.

## El Niño and the Indian Ocean Dipole (Mendahara–Batanghari, 1991–2025)

Code: `repeat_neraca/musim_enso.py` (`python -m repeat_neraca.musim_enso --musim <runs/musim> --chirps <csv>`). Tests:
`tests/test_musim_enso.py`. Outputs next to the season files: `enso_tahunan.csv` (one row per year with indices and measures),
`enso_uji.json` (every statistic below), `enso_sub_khg.csv`, `enso.png`. The two index files are kept in `_data/raw/enso/`.

### Test design (fixed before the results were seen)

- **Hypothesis**, one-sided: in El Niño years the dry season is longer, and June–October rain is lower.
- **Unit:** the year, KHG mean, 1991–2025 (35 years). 2026 is left out because its dry season had not ended and its indices are
  incomplete.
- **El Niño index:** NOAA CPC's Relative Oceanic Niño Index (RONI), the official ENSO index since 2026. An **El Niño year** is
  one where the July–September or August–October season falls inside an episode, using CPC's rule: at least 5 consecutive
  overlapping 3-month seasons at +0.5 °C or more. La Niña is the same at −0.5 °C or less. The year's index value is the mean of
  the seasons centred July to October.
- **Indian Ocean Dipole (IOD):** the Dipole Mode Index (DMI, HadISST, NOAA PSL), averaged over July–October.
  - Why include it: a positive IOD cools the sea west of Sumatra and also dries southern Sumatra in the dry season
    (Saji et al., 1999; Hendon, 2003). Positive IODs often come with El Niño. Testing El Niño alone could therefore credit
    it with the IOD's effect.
  - **Positive IOD year:** the mean is +0.4 °C or more.
- **Measures:**
  - the length of the BMKG dry season in dasarian (0 if none);
  - June–October rain, which does not depend on the 50 mm threshold;
  - rain per dasarian during the dry season. The total would grow with the length alone, so the rate is used.
  - the start date (AMK).
- **Tests:**
  - Mann–Whitney U and a permutation test (20,000 shuffles) comparing El Niño years with all other years;
  - Spearman rank correlation with each index;
  - least squares on both indices together, to separate their effects;
  - Fisher's exact test for long dry seasons (9 dasarian or more).

### Results

![El Niño, IOD and the dry season](figures/musim_enso_mendahara.png)

*A: June–October rain per year (bars, coloured by ENSO phase) and RONI (line). B: dry-season length by phase; the line is the
median. C: June–October rain against DMI, coloured by RONI; the dotted line is the positive-IOD threshold.*

Year classes: 9 El Niño years (1991, 1994, 1997, 2002, 2004, 2006, 2009, 2015, 2023), 13 La Niña years and 13 neutral years.
Positive IOD: 1994, 1997, 2012, 2019, 2023.

| Measure | El Niño years (median) | Other years (median) | One-sided p (Mann–Whitney / permutation) | Spearman ρ with RONI | with DMI |
|---|---|---|---|---|---|
| Dry-season length (dasarian) | 11 | 3 | 0.0014 / 0.0011 | +0.64 | +0.69 |
| June–October rain (mm) | 558 | 984 | 0.0001 / < 0.0001 | −0.80 | −0.68 |
| Rain per dasarian in the dry season (mm) | 28.5 | 35.6 | 0.015 / 0.018 | −0.54 | −0.57 |
| Start (AMK) | Mei-III | Jun-III | 0.019 (earlier) | | |

The correlations with the indices are all significant at p ≤ 0.02. The RONI and DMI series are themselves correlated (r = 0.50).

**El Niño and the IOD together** (least squares, both indices standardized; one standard deviation is 0.80 °C of RONI and
0.39 °C of DMI):

| Measure | R² | RONI, per standard deviation | DMI, per standard deviation |
|---|---|---|---|
| June–October rain | 0.81 | −176 mm (p < 0.001) | −117 mm (p < 0.001) |
| Dry-season length | 0.66 | +2.3 dasarian (p < 0.001) | +2.2 dasarian (p < 0.001) |

Both indices matter independently. Together they explain 81% of the year-to-year variation in June–October rain. Per degree,
the IOD has the larger effect: about −300 mm per °C of DMI, against about −220 mm per °C of RONI.

**The combinations** (medians):

| | Years | Length (dasarian) | June–October rain (mm) |
|---|---|---|---|
| Neither | 24 | 3 | 991 |
| Positive IOD only | 2 (2012, 2019) | 11.5 | 543 |
| El Niño only | 6 (1991, 2002, 2004, 2006, 2009, 2015) | 5.5 | 626 |
| Both | 3 (1994, 1997, 2023) | 14 | 314 |

**Long dry seasons** (9 dasarian or more):
- 5 of the 9 El Niño years had one, against 5 of the 26 other years (Fisher p = 0.053).
- All five El Niño years with a strong event (RONI ≥ 0.9 °C: 1991, 1997, 2015, 2023) or a positive IOD (1994) had one.
- The four weak El Niño years without a positive IOD (2002, 2004, 2006, 2009, RONI 0.45–0.90) had 3–6 dasarian. Their June–October
  rain was still below the median (625–923 mm).
- Three long seasons came in neutral or La Niña years with normal June–October rain: 2003, 2008 and 2011, at 9–10 dasarian with
  800–1,000 mm. These began early, in May, and the rain was spread thinly. Length by the BMKG rule picks these up; June–October
  rain does not.

**Every sub-KHG agrees.** For each of the 29 sub-KHG, the El Niño years have a longer dry season and less June–October rain at
p < 0.05. Spearman ρ with RONI ranges from +0.55 to +0.81 for length and from −0.82 to −0.76 for rain; ρ with DMI for rain ranges
from −0.73 to −0.65.

**2026.**
- RONI rose from +1.36 °C (June–August) to +1.97 °C (August–October), a strong El Niño comparable to 1997 (+1.91) and 2015
  (+1.66) in this record.
- The HadISST DMI ends in May 2026, so the IOD this year is not yet known.
- The dry season began at Jul-I and was still running on 30 September. In 1997 and 2015 the dry season lasted 17 dasarian, to
  November.

### What this means for the plan

- **Plan for El Niño years.** In Mendahara the year-to-year swing in the dry season is mostly ENSO and the IOD. A strong El Niño
  or a positive IOD roughly halves June–October rain (median 558 mm against 984 mm in other years) and stretches the dry season
  from about 1 month to 4–6 months. The deficit and the pump sizing should therefore be checked against an El Niño year (1997,
  2015 or 2023), not the average year.
- **Seasonal outlooks can give advance warning.** NOAA's RONI outlook and BoM's IOD outlook are published months ahead, so a
  long dry season can be expected before it starts. This supports scheduling block construction and fire preparedness.

### Limits of the test

- **One KHG, 35 years**, with 9 El Niño years and 5 positive-IOD years. The combination table has groups of 2 and 3 years, so its
  medians are illustrative, not estimates.
- **Same rain source.** CHIRPS in a wet equatorial area can smooth out extremes (see Limits above). The test checks the pattern,
  not the absolute millimetres.
- **The thresholds are conventions:** CPC's 0.5 °C for El Niño, and 0.4 °C on a 4-month DMI mean for the IOD (the Bureau of
  Meteorology uses 0.4 °C held for 8 weeks). The correlations do not depend on them and give the same answer.
- **Several tests on one dataset.** The two measures fixed in advance (length and June–October rain) have p ≤ 0.0014, which
  stays significant after a Bonferroni correction for the five tests.


## Nine KHG: El Niño, the IOD and the design dry year

Code: `repeat_neraca/musim_desain.py` (cumulative water deficit and design values), `scripts/musim_multi.py` (runs `musim`,
`musim_desain` and `musim_enso` per KHG and writes `docs/reports/musim_multi.csv`), `scripts/musim_multi_figure.py`. Tests:
`tests/test_musim_desain.py`.

**Data per KHG.** Whole-KHG means:
- CHIRPS rain 1991-01-01 to 2026-09-30;
- MOD16A2GF ET 2000–2025;
- fetched with `fetch_gee_balance --whole-khg` into `03_neraca/inputs/musim_khg/`, about 2 minutes per KHG;
- outputs in `03_neraca/runs/musim_khg/`.

The KHG cover each region: Jambi, Riau (two), South Sumatra, West, Central, South and North Kalimantan, and South Papua.
**SiTMAT is not used anywhere (D27).**

### The measure: maximum cumulative water deficit (MCWD)

The BMKG season length depends on the 50 mm threshold, and June–October is the wrong window where the dry season falls
elsewhere: Pulau Padang's main BMKG dry season starts at Feb-I. A pump needs a volume of water, not a date. Per KHG and year:

    CWD_t = min(0, CWD_t-1 + P_t − ET_t)        dasarian by dasarian
    MCWD  = −min(CWD) over the season (from 9 dasarian before to 27 after the normal dry-season start)

The deficit grows while ET exceeds rain and is cleared once rain refills it. MCWD is the largest amount the season took. It is
the measure of Aragão et al. (2007) for tropical forests, here with each dasarian's actual ET instead of a fixed 100 mm per
month. It assumes no water is released from peat storage. Like the climatic shortfall in `supply_rule.py`, it is therefore an
upper bound of the water managed land needs.

ET before 2000 and in 2026 is the 2000–2025 mean of that dasarian, flagged `et_sumber = klimatologi`. Year to year, ET varies far
less than rain.

**Design values** come from the 34–35 complete seasons of 1991–2025, by the Weibull plotting position:
- the median (1 year in 2) and the P80 (1 in 5);
- the **P90 (1 in 10)**, which is the proposed design value;
- the worst year.

`tahun_desain` is the year closest to P90, and `tahun_basah` the year closest to P10. These are the dry and wet years D27 asks
for in the groundwater model's ensemble.

![Nine KHG](figures/musim_multi.png)

*A: Spearman correlation of MCWD with RONI (El Niño) and DMI (IOD), 1991–2025; pale bars are not significant (p ≥ 0.05).
B: the spread of MCWD per year: median, P90, worst year, and 2026 up to September (ET from climatology, season not yet ended).*

### Results

| KHG | Annual rain (mm) | Normal BMKG dry season | MCWD median / P90 / worst (mm) | Worst year | ρ RONI–MCWD | ρ DMI–MCWD | MCWD El Niño / other years (median, mm) | 2026 to Sep (mm), above how many of 35 years |
|---|---|---|---|---|---|---|---|---|
| Kahayan–Sebangau (Kalteng) | 2,748 | Jun-III to Okt-I | 146 / 361 / 472 | 1997 | +0.89 | +0.56 | 349 / 89 | 351, 31 |
| Barito–Alalak (Kalsel) | 2,822 | Jun-II to Okt-II | 148 / 383 / 478 | 1997 | +0.87 | +0.53 | 338 / 75 | 365, 30 |
| Sugihan–Lumpur (Sumsel) | 2,743 | Jun-III to Okt-I | 134 / 381 / 463 | 1991 | +0.85 | +0.70 | 316 / 89 | 301, 28 |
| Kapuas–Ambawang (Kalbar) | 3,153 | one season | 52 / 152 / 184 | 2019 | +0.77 | +0.55 | 134 / 43 | 206, **35 of 35** |
| Alekikosi Digoel (Papua Selatan) | 3,854 | one season | 61 / 239 / 301 | 1997 | +0.77 | +0.26 (n.s.) | 132 / 38 | 228, 32 |
| Mendahara–Batanghari (Jambi) | 2,579 | Jun-III to Agu-III | 62 / 308 / 398 | 2015 | +0.58 | +0.68 | 194 / 46 | 223, 30 |
| Siak–Kampar (Riau) | 2,450 | Jun-II to Agu-II | 60 / 185 / 209 | 2005 | +0.29 (n.s.) | +0.07 (n.s.) | 102 / 56 | 45, 13 |
| Pulau Padang (Riau) | 2,446 | Feb-I to Mar-I | 77 / 170 / 237 | 2005 | +0.08 (n.s.) | −0.00 (n.s.) | 82 / 77 | 105, 25 |
| Sebuku–Sembakung (Kaltara) | 3,189 | one season | 35 / 217 / 351 | 1998 | +0.07 (n.s.) | −0.23 | 38 / 35 | 21, 9 |

The KHG-level MCWD of Mendahara differs slightly from the sub-KHG figures above, because it is a whole-KHG mean, not a
weighted mean of sub-KHG.

**What it shows**

1. **El Niño drives the dry-season deficit in six of the nine KHG:** southern Sumatra, Kalimantan south of the equator, West
   Kalimantan and South Papua. There, El Niño years take 3 to 4.5 times the water of other years (median MCWD 132–349 mm
   against 38–89 mm), and RONI with DMI explain 56–82% of the year-to-year spread (`r2_mcwd`).
2. **June–October rain falls in El Niño years at every KHG** (Spearman ρ −0.38 to −0.90, all p < 0.05). That includes the
   three where MCWD does not follow.
3. **The IOD adds most in southern Sumatra** (Sugihan–Lumpur ρ +0.70, Mendahara +0.68) and less in Kalimantan. It is not
   significant in South Papua, and it is slightly negative in North Kalimantan.
4. **Riau and North Kalimantan behave differently.** At Siak–Kampar, Pulau Padang and Sebuku–Sembakung, MCWD has no link to
   El Niño. Their worst years are 2005 and 1998.
   - Riau's coast has a second, often sharper dry spell in February–March, which El Niño does not drive. Pulau Padang's
     normal BMKG dry season is that one.
   - North Kalimantan, north of the equator, is wet all year, and its worst year (1998) came at the end of the 1997–98 El Niño,
     early in the year.
   - For these KHG an El Niño year is not the design year. Their own distribution is.
5. **The design years** (closest to P90) are:
   - 1991, 1994, 2002, 2006 and 2015 (twice) at the six El Niño-driven KHG;
   - 2014, 2019 and 2010 at Siak–Kampar, Pulau Padang and Sebuku–Sembakung.

   P90 is often well below the worst year: 308 against 398 mm at Mendahara, and 239 against 301 mm in South Papua. Sizing to
   the worst year would add 21–39% at eight KHG, and 62% at Sebuku–Sembakung. Sizing to P90 accepts a shortfall in about 1 year in 10.
6. **2026.** By September, 2026 was already above the 1-in-10 value at Kapuas–Ambawang (the highest of 35 years), and close
   to it at Kahayan–Sebangau, Barito–Alalak and Papua. The season had not ended, and ET is the climatology, so these are
   lower bounds for the year. At the two Riau KHG and in North Kalimantan, 2026 is an ordinary year so far.

### Design dry year for the deficit and the pump sizing (proposal)

- **Design deficit:** the KHG's own MCWD P90 (1 in 10 years) from 1991–2025, instead of the 2026 station deficit, which D27
  rules out. Under repeat-pump's deficit mode, `V = deficit_mm / 1000 × A_served`, so the same formula takes the P90 in mm.
- **The deficit is an upper bound** because it leaves out water released from storage. Where the groundwater model runs, its
  supply to managed land in the design year should replace it. The model gets the design year from `tahun_desain` and runs
  it on ERA5, which covers every year.
- **Ensemble years for the groundwater model:** `tahun_desain` (dry) and `tahun_basah` (wet) per KHG, instead of years picked
  from 2018–2025. That period holds no strong El Niño except 2023.
- **Report the spread, not one number:** median, P90 and worst year, so the 1-in-10 choice is visible and can be changed.
- **Where El Niño drives the deficit,** the NOAA and BoM outlooks give an early warning: a strong El Niño forecast means a
  design-year season is likely.

### Limits

- **Nine KHG, one rain product.** CHIRPS can smooth out extremes. An independent check against TerraClimate SPEI (a monthly
  index of rain minus evaporative demand, 1991–2020 baseline) is proposed, and it would also give a measure that is fair across
  KHG, since millimetres of MCWD mean different things in a 2,400 mm and a 3,900 mm climate.
- **ET before 2000 is the climatology.** Of the worst years, 1991, 1994, 1997 and 1998 use it. ET in a drought year is probably
  higher than its mean, so their MCWD is probably a little low.
- **MCWD ignores water from storage and from rivers and canals.** It is the climatic need, not the pumped volume.
- **The P90 from 35 years** is uncertain by roughly ±1 rank; the worst year is a single event.

## Limits

- **CHIRPS, not stations.**
  - CHIRPS blends satellite estimates with gauges at about 5 km resolution. It can miss local showers and smooth out extremes
    (Funk et al., 2015).
  - BMKG applies the rule to station averages per ZOM, so the dates here are an adaptation of BMKG's method, not BMKG's own
    dates. A cross-check against the BMKG ZOM normal for Jambi (Prakiraan Musim Kemarau, Staklim Jambi) is still to do.
- **The rule is sensitive at the threshold.** In a region where the dry season averages close to 50 mm, a few millimetres decide
  whether a dasarian counts as dry. This shows up as the many 3-dasarian seasons, the three years without a dry season, and the
  three "one-season" sub-KHG. The length and the rain during the dry season (`hujan_kemarau_mm`) say more than the onset date
  alone.
- **The ±3-month search window is a choice of this module, not BMKG's.** It keeps the search near the climatological dry season.
  An unusual dry spell outside it (e.g. in February) is not counted.
- **Not a water balance.** The rule uses rain only. Evapotranspiration, canal drainage and the water table are in the neraca air
  and the groundwater model. The deficit months of the neraca air (P − ET < 0) and the BMKG dry season are related but are not
  the same measure.

## Next steps (not done)

1. Run it for every KHG with a finished run (nine done, above; about 2 minutes per KHG at the whole-KHG level on Earth Engine).
   Add normal AMK, MCWD median and P90, the design year, and the El Niño link to the recap and the GeoPackage.
2. Check the results against TerraClimate SPEI, and add SPEI as a ranking that is fair across KHG.
3. Decide the design rule (P90 MCWD proposed above). Feed it to repeat-pump's deficit mode, and the dry and wet years to the
   groundwater model ensemble (D27).
4. Add it as a chain step after the neraca air, once (1) has been checked against BMKG's ZOM normals.

## References

- BMKG (2024). *Prakiraan Musim Kemarau 2024 di Indonesia*. Badan Meteorologi, Klimatologi, dan Geofisika, Jakarta.
  https://content.bmkg.go.id/wp-content/uploads/Buku-PMK2024-versi-cetak_sign_fix.pdf (section "Penentuan Awal Musim").
- Stasiun Klimatologi Jawa Timur (2026). *Buletin Prediksi Musim Kemarau Tahun 2026 di Provinsi Jawa Timur*. BMKG.
- Giarno, Dupe, Z. L. and Mustofa, M. A. (2012). Kajian awal musim hujan dan awal musim kemarau di Indonesia. *Jurnal
  Meteorologi dan Geofisika* 13(1). https://doi.org/10.31172/jmg.v13i1.113
- Funk, C. et al. (2015). The climate hazards infrared precipitation with stations — a new environmental record for monitoring
  extremes. *Scientific Data* 2, 150066. https://doi.org/10.1038/sdata.2015.66
- Aragão, L. E. O. C. et al. (2007). Spatial patterns and fire response of recent Amazonian droughts. *Geophysical Research
  Letters* 34, L07701. https://doi.org/10.1029/2006GL028946
- Malhi, Y. et al. (2009). Exploring the likelihood and mechanism of a climate-change-induced dieback of the Amazon
  rainforest. *PNAS* 106(49), 20610–20615. https://doi.org/10.1073/pnas.0804619106
- Saji, N. H., Goswami, B. N., Vinayachandran, P. N. and Yamagata, T. (1999). A dipole mode in the tropical Indian Ocean.
  *Nature* 401, 360–363. https://doi.org/10.1038/43854
- Hendon, H. H. (2003). Indonesian rainfall variability: impacts of ENSO and local air–sea interaction. *Journal of Climate*
  16, 1775–1790. https://doi.org/10.1175/1520-0442(2003)016<1775:IRVIOE>2.0.CO;2
- NOAA Climate Prediction Center. Relative Oceanic Niño Index (RONI). https://www.cpc.ncep.noaa.gov/data/indices/RONI.ascii.txt
  (downloaded 2026-11-30).
- NOAA Physical Sciences Laboratory. Dipole Mode Index from HadISST. https://psl.noaa.gov/gcos_wgsp/Timeseries/Data/dmi.had.long.data
  (downloaded 2026-11-30).
- Istanto, B. (2026). *Climate analysis with PyGRASS*, chapter 7 "When the rains start". OSGeo Indonesia.
  https://osgeo.id/pygrass-climate-analysis/en/07-rainy-season-onset.html
