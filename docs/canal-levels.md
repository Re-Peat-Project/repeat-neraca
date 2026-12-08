# Canal water levels from 2 m LiDAR, and a route to a national table

Status: trial, 2026-12-01; ICESat-2 work paused the same day. Decision D30 in [groundwater-model-report.md](groundwater-model-report.md). SiTMAT is not used anywhere here (D27).

## Why

The groundwater model and repeat-pump each need the dry-season water level of every canal, as a depth below the surrounding land.
Until now the model used one set for all KHG: primary 0.80 m, secondary 0.32 m, tertiary 0.24 m (D24). That set came from one LiDAR
survey (Pulau Padang, November 2016). repeat-pump assumed 1.0 m for every unblocked canal. The two disagreed, and the disagreement
hid the effect of blocks: a block whose crest sits 0.4 m below the land cannot raise a canal that already stands at 0.24 m.
The team now holds 2 m LiDAR terrain models for four KHG, so the levels can be checked across sites.

## Data

| KHG | site | DTM | flown |
|---|---|---|---|
| 14.10.01 | Pulau Padang | `_data/lidar_team/14.10.01_pulau_padang/unpacked/DTM_2mFloat.tif` | November 2016 |
| 14.10.03 | Pulau Tebing Tinggi | `.../14.10.03_pulau_tebing_tinggi/unpacked/tbt_2M.tif` | not known |
| 15.05-07-10.01 | Mendahara-Batanghari | `.../15.05-07-10.01_mendahara_batanghari/unpacked/bhi_2m.tif` | not known |
| 61.02-08.01 | Mempawah-Peniti | `.../61.02-08.01_mempawah_peniti/unpacked/mempawah_2mb.tif` | not known |

Canals: the KHG's `00_inputs/canals.gpkg` (national canal map, class in `KET_KANAL`). Managed licences: the 2025 PBPH and oil-palm
permits the model uses (`repeat_neraca.model.licences`); a canal is "inside" when the midpoint of its segment lies in one.
Mempawah-Peniti has no licence canals; Tebing Tinggi has no primary canals inside licences.

## Method

1. **Transects** (`scripts/check_lidar_canal_levels.py --by-licence`). Up to 600 canal segments per class and zone, four
   transects per segment (at 0.2, 0.4, 0.6, 0.8 of its length), perpendicular to the canal, -150 to +150 m at every DTM cell.
   The land level of a transect is its median height. The canal level is the lowest height within 10 m of the mapped line, minus
   the land level. Over water a LiDAR DTM holds a water-surface return or an interpolation from the banks, so the value is the
   canal water level on the flight date, or a shallower bound of it.
2. **Check that the canals are real** in the DTM. Two tests per class: the "control" (the same lowest-point measure 100 m to either
   side, where no canal is mapped) and how often the lowest point of the whole 300 m transect falls within 10 m of the line, against
   the 7% expected by chance.
3. **Profiles for inspection** (`scripts/lidar_canal_profiles.py`). 150 segments per class and zone, two transects each (0.3 and
   0.7). For the median profile each transect is shifted so its lowest point within 10 m of the line sits at 0, which removes the
   smearing by map offsets of a few metres; the example plots are not shifted.
4. **National table** (`scripts/canal_levels_table.py`). Per class and zone the site medians are pooled into three members:
   *dangkal* (shallow) = the shallowest site, *tengah* (middle) = the median of the sites, *dalam* (deep) = the deepest site.
   Pulau Tebing Tinggi is left out until its flight date is known (see Findings). Leave-one-site-out: each site is predicted by the
   *tengah* member of the others.
5. **Model test** (`scripts/run_model_years.py --canal-member`). The three members in the groundwater model at a KHG without LiDAR
   (Sugihan-Lumpur, 16.02.01), in the 1-in-10 dry year 2019 (MCWD, [musim-kemarau.md](musim-kemarau.md)), without and with the
   repeat-pump blocks. Canals inside licences get their own levels (`--drawdown-managed`, which now also works with
   `--canal-cells leak`; `simulate.Boundary.leak`, test `test_leaky_canals_in_managed_land_drain_at_their_own_level`).
6. **ICESat-2 feasibility** (`scripts/icesat2_canal_crossings.py`). From the cached ATL08 points (100 m segments, 2019-2025, cloud-free
   passes only) the beams' ground tracks are rebuilt per pass and crossed with the mapped canals inside each DTM's bounds.

## Findings

### The canals are visible in the 2 m DTMs

At every site and class the lowest point of the transect falls on the mapped line in 27-75% of transects, against 7% by chance, and
the control 100 m away sits 0.02-0.15 m below the land. The profiles (figure 1) show a narrow trough, 4-10 m wide, on flat land.
The width is 2-5 DTM cells, so narrow tertiary canals are likely drawn shallower than they are.

![Median canal cross-sections per site and class](figures/lidar_canal_profiles.png)

*Figure 1. Median canal cross-sections (line) and 25-75% range (band) from the 2 m LiDAR, outside (green) and inside (red)
licences; 0 = the transect's median land height. Dashed marks on the left: national table, member tengah; grey marks on the right:
the model's previous single set (D24); dotted line: block crest 0.4 m below the land. Examples per site:
`figures/lidar_canal_profiles_<khg>.png`.*

### Canal levels differ between sites more than between classes

Median canal level below the land (m), from the transects of step 1 (25th / median / 75th percentile in
`reports/lidar_canal_levels_all.csv`):

| site | primary out / in | secondary out / in | tertiary out / in |
|---|---|---|---|
| Pulau Padang (2016) | 0.63 / 1.20 | 0.31 / 0.48 | 0.18 / 0.41 |
| Mendahara-Batanghari | 0.44 / 0.46 | 0.42 / 0.57 | 0.42 / 0.70 |
| Mempawah-Peniti | 1.10 / - | 0.96 / - | 0.72 / - |
| Pulau Tebing Tinggi | 1.17 / - | 1.54 / 2.14 | 0.52 / 2.29 |

![Canal levels per site, class and zone](figures/lidar_canal_levels.png)

*Figure 2. Median and interquartile range of the canal level per site, class and zone.*

- The single set of D24 fits only where it came from, Pulau Padang outside the licences. At Mendahara-Batanghari and Mempawah-Peniti
  the secondary and tertiary canals stand 0.4-1.0 m below the land, so with D24 the model makes those KHG too wet.
- **Licence canals are deeper**, by 0.1-0.7 m at Pulau Padang and Mendahara-Batanghari, and their primary and secondary canals carry
  low banks (0.1-0.2 m) on either side, likely the spoil of their digging. The LiDAR levels inside licences, 0.4-0.7 m for secondary and
  tertiary canals, sit at the shallow end of the plantation water tables of 0.6-0.85 m (report section 6.10).
- **Blocks.** At Pulau Padang most tertiary and secondary canals already stand above the block crest (0.4 m), so a block cannot raise
  them; at Mempawah-Peniti it would raise them by 0.3-0.7 m. Where blocks pay off depends on the site's canal levels.
- **Pulau Tebing Tinggi** stands apart: 1.2-2.3 m, steep walls and flat bottoms, many troughs deeper than 2.5 m. That reads as the
  canal bed or a very low water level (a dry-season flight, or canals drained by the licence holders), not a usual dry-season level.
  It is left out of the table until the flight date is known.

### A table from four sites is a weak predictor

| class | zone | sites | dangkal | tengah | dalam |
|---|---|---|---|---|---|
| primary | outside | 3 | 0.44 | 0.63 | 1.10 |
| primary | inside | 2 | 0.46 | 0.83 | 1.20 |
| secondary | outside | 3 | 0.31 | 0.42 | 0.96 |
| secondary | inside | 2 | 0.48 | 0.52 | 0.57 |
| tertiary | outside | 3 | 0.18 | 0.42 | 0.72 |
| tertiary | inside | 2 | 0.41 | 0.55 | 0.70 |

Leave-one-site-out, the *tengah* of the other sites misses a site by 0.36 m on average (largest 0.74 m), and the site falls within
the others' range in 3 of 15 cases. With Tebing Tinggi included the error doubles (0.70 m, largest 1.73 m). The site, not the class,
sets most of the level; four sites in Riau, Jambi and West Kalimantan cannot say what a KHG in Central Kalimantan or Papua does. Until
there are more readings the table is used as a three-member ensemble, so model results carry the range, not one guess
(`reports/canal_levels_national.csv`, `reports/canal_levels_loso.csv`).

### Model test at a KHG without LiDAR

Sugihan-Lumpur (16.02.01, no LiDAR), 1-in-10 dry year 2019, dry season June-September (122 days), no hold (D28), D29 block code.
Licences cover 41% of the KHG. Block effect: within 1 km (257 km²) and 200 m of the repeat-pump block reaches, season mean depth
(cm, wetter) and days deeper than 40 cm saved (`reports/canal_members_16.02.01_2019.csv`, `scripts/canal_member_summary.py`).

| canal levels | outside licences: mean depth / days > 40 cm | inside licences | blocks, 1 km: cm / days | blocks, 200 m: cm / days |
|---|---|---|---|---|
| D24 single set (0.80 / 0.32 / 0.24) | 33 cm / 28% | 30 cm / 25% | 4.6 / 7.2 | 14.6 / 23.5 |
| dangkal | 28 cm / 23% | 38 cm / 54% | 3.9 / 10.8 | 13.8 / 38.9 |
| tengah | 39 cm / 58% | 43 cm / 62% | 5.5 / 11.3 | 19.5 / 41.0 |
| dalam | 55 cm / 67% | 48 cm / 65% | 6.6 / 11.5 | 23.8 / 42.0 |

- The canal level is the largest single control on how dry the model says a KHG gets. Across the three members the share of the dry
  season outside licences deeper than 40 cm runs from 23% to 67%; the year's climate (wet year against 1-in-10, at the same KHG with
  D24) moved it from 2% to 26%.
- Licensed land, now with its own deeper canals, is drier than open land in the shallow and middle members (54-62% of days deeper than
  40 cm), as plantation drainage would have it; with D24 it came out wetter.
- The block benefit near the blocks grows by half or more against D24 (38-42 against 24 days saved within 200 m) and changes little
  between members: once canals stand below the block crest, the block holds them at the crest whatever their unblocked level. The
  blocks are still those repeat-pump placed on a 1.0 m basis; recomputing them on the member levels is the next step for repeat-pump.
- For KHG without LiDAR the model should report the three members as a range, not the middle alone.

### ICESat-2 crosses the canals often enough to be worth testing

| site | passes 2019-2025 | primary crossings | secondary | tertiary | share in June-October |
|---|---|---|---|---|---|
| Pulau Padang | 53 | 699 | 804 | 5,078 | 54% |
| Pulau Tebing Tinggi | 103 | 1,207 | 4,744 | 5,824 | 41% |
| Mendahara-Batanghari | 108 | 2,545 | 2,936 | 4,219 | 49% |
| Mempawah-Peniti | 53 | 845 | 3,991 | 11,058 | 29% |

About 44,000 beam crossings over the four DTMs, 700-2,500 of them on primary canals per site, with dated wet- and dry-season
passes. These are upper bounds: a reading needs ATL03 photons from the water surface, which a canal narrower than the laser
footprint (about 11 m) seldom gives, so tertiary canals will mostly stay with the table. ICESat-2 would add what the LiDAR cannot:
the season of the level, at any KHG, independent of SiTMAT (`reports/icesat2_canal_crossings.csv`).

### ICESat-2 photons at the canal crossings: first test against the LiDAR

`scripts/icesat2_canal_levels.py` (fetch, measure), `icesat2_canal_examples.py`, `icesat2_canal_summary.py`. ATL03 photons
2019-2025 within 60 m of the mapped canals at the four LiDAR sites, from SlideRule with a canal mask sent with each request (438 tiles,
about 930 MB in `$REPEAT_DATA/icesat2/atl03_canals/`; SlideRule could not read 9 granules in full). Per beam crossing, medium- and
high-confidence photons only: water = the lowest flat photon cluster (4 m bins, at least 4 photons, interquartile range at most 0.15 m)
within 25 m of the mapped crossing and at least 0.15 m below the bank; bank = the 20th percentile per 5 m bin 25-60 m to either side,
median of the bins. The LiDAR is read along the same beam with the same windows. Readings over 3 m (sloped or noisy profiles) are
dropped.

Two earlier versions failed and are recorded because they show what goes wrong. With the ATL08 ground class as the bank, the bank
followed acacia canopy 1-2 m above the ground; with a 6 m window around the mapped line, the canal (often 10-25 m off the map) was
missed; without the 0.15 m drop, flat open land beside the canal was taken as water.

| site | crossings | primary: ICESat-2 / LiDAR at the same crossings | secondary | tertiary | LiDAR transect table (outside licences), primary / secondary / tertiary |
|---|---|---|---|---|---|
| Pulau Padang | 575 | 0.82 / 0.88 | 0.92 / 1.08 | 0.91 / 0.78 | 0.63 / 0.31 / 0.18 |
| Mendahara-Batanghari | 2,391 | 0.65 / 0.58 | 0.63 / 0.84 | 0.54 / 0.44 | 0.44 / 0.42 / 0.42 |
| Mempawah-Peniti | 3,120 | 0.59 / 0.81 | 0.61 / 0.80 | 0.72 / 0.54 | 1.10 / 0.96 / 0.72 |
| Pulau Tebing Tinggi | 823 | 0.82 / 1.19 | 1.24 / 1.79 | 1.08 / 1.99 | 1.17 / 1.54 / 0.52 |

![ICESat-2 against LiDAR per site and class](figures/icesat2_vs_lidar.png)

*Figure 3. Median canal level per site and class: ICESat-2 against the LiDAR at the same crossings (A) and against the LiDAR
transect table of all canals (B). Examples of single crossings: `figures/icesat2_canal_examples_14.10.01.png`.*

- **Single crossings do not agree**: median absolute difference 0.40-0.97 m, Spearman 0.17-0.25 per site; the ICESat-2 water and the
  LiDAR trough lie within 6 m of each other at 37-51% of crossings. In 12 random Pulau Padang crossings about 5 show a clear flat water
  layer inside the LiDAR trough; the others caught flat low ground beside the canal or a sloped profile. The LiDAR is also 3-9 years
  older than the passes (2016 at Pulau Padang), and canals are re-dug and peat subsides in between.
- **Per site and class the two agree at the same crossings** (Spearman 0.71 over 12 site-class medians, figure 3A); ICESat-2 is
  0.2-0.9 m shallower at Tebing Tinggi, whose LiDAR reads as a dry-canal flight.
- **But ICESat-2 does not reproduce the transect table** (Spearman 0.15, figure 3B). It reads only canals whose water lies at least
  0.15 m below the bank and whose surface returns a flat layer, so shallow canals drop out and every site comes out 0.55-1.2 m. It
  fails the test set beforehand: Mempawah-Peniti, the deepest site in the LiDAR table, comes out as shallow as Mendahara-Batanghari.
- **Season**: dry-season readings (June-October) are deeper than wet-season ones at 8 of 12 site-classes, by up to 0.2 m
  (Tebing Tinggi primary 0.92 against 0.72 m, Mempawah tertiary 0.82 against 0.64 m); three go the other way by up to 0.17 m and
  one is equal. The season signal is small next to the scatter.

Reading: as built, ICESat-2 gives a canal level only where it sees open water well below the bank, and cannot yet stand in for the
LiDAR table, nor separate sites. It is not used in the national table (D30 unchanged). What could make it usable: strong beams and
night passes only (less solar noise), the water layer required to be denser than the bank (specular return), and a direct
measure of the canal's position from the photons instead of the map line; and LiDAR flown in the same years as the passes.

### ICESat-2, version 2 (paused 2026-12-01, Pulau Padang only)

`scripts/icesat2_canal_trough.py` (measure, evaluate). Run on Pulau Padang only; the other three sites were stopped before they
finished (re-run `measure` for each, then `evaluate`). Outputs: `reports/icesat2_trough_14.10.01.csv` (one row per crossing with all
estimators and flags), `reports/icesat2_trough_sites.csv`, `reports/icesat2_trough_all.csv`.

What changed against version 1:

- **The canal is found in the data, by one rule for both instruments**: a run of 2 m bins within 30 m of the mapped crossing at least
  0.15 m below the bank (median 25-60 m either side), 2-24 m wide; photons as the 20th percentile per bin (medium and high
  confidence), the LiDAR as the DTM along the same beam line, both smoothed by a 3-bin running median. "No trough" is an outcome
  for both.
- **Flags per crossing**: strong beam (spots 1, 3, 5), night, photon density in the trough against the bank, photon spread in the
  trough, whether the two troughs lie within 8 m of each other.
- **Several water and bank estimators kept side by side** (trough minimum, median, densest layer, lowest dense layer, ATL08 ground;
  banks from the profile, ATL08 ground, lowest dense layer, each side separately), and the absolute heights of the banks, so bank
  and water errors can be told apart.
- **LiDAR uncertainty**: the same measure on four profiles shifted 4 and 8 m along the canal.

Findings (Pulau Padang, 4,215 crossings, 2019-2025):

1. **The 2 m LiDAR is precise along a canal but biased shallow for narrow canals.** Profiles 4-8 m apart along the same canal differ
   by 0.03-0.06 m (median standard deviation). By trough width: 2-4 m wide troughs read 0.24 m below the bank, 6-8 m 0.69 m,
   10-24 m 0.93-0.96 m (485 to 809 crossings per width class). A canal one or two cells wide mixes water and bank in its cells
   (and the DTM is interpolated across water where LiDAR returns are few), so narrow, mostly tertiary canals come out too shallow.
   The LiDAR finds a trough at 67% of crossings.
2. **ICESat-2 finds a trough at only 23% of crossings**, and only 224 pass the bank check below.
3. **The ICESat-2 ground level under plantation canopy is the main error.** On one crossing the two banks (ATL08 ground photons)
   differ by a median 0.43 m; against the LiDAR bank, after removing the datum offset (median 4.0 m, ellipsoid against DTM heights),
   the ICESat-2 bank scatters with an interquartile range of 0.8-0.9 m for every bank estimator. A quadratic surface across the site
   (geoid slope) removes almost none of it (0.87 to 0.84 m). Where the ICESat-2 bank agrees with the LiDAR bank within 0.2 m, the
   water levels agree better (ATL08 ground water: median absolute 0.35 m, Spearman 0.53, n = 60) - the water reading is better
   than the bank reading.
4. **The low photons over water read too deep.** With the 20th percentile in the trough, ICESat-2 levels came out 0.6 m deeper than the
   LiDAR at co-located crossings; with the median of the trough photons the bias is -0.01 m (Spearman 0.36, n = 190). Photons
   below the water surface (scattering, after-pulses) are not the cause in the count (1% of trough photons 0.25-0.7 m below the
   densest layer); canopy above and noise below both enter, so a robust centre works better than a low percentile.
5. **Same canal, different passes**: the ICESat-2 level of one canal varies by a median absolute deviation of 0.36-0.55 m between
   passes (estimator-dependent), against 0.16-0.27 m along the canal in the LiDAR. Some of it is the season, most of it noise.
6. **The bank offset to the 2016 LiDAR falls from about 3.5 m (2019) to 2.85 m (2025)**, consistent with peat subsidence since the
   flight but noisy year to year; a 3-9 year gap between the instruments limits any crossing-by-crossing check.
7. **Per class with the chosen estimator (ATL08 banks within 0.3 m of each other, lowest dense water layer) ICESat-2 reads
   0.34-0.38 m against the LiDAR's 0.74-0.83 m**, with non-overlapping 90% intervals in all three classes. This comparison is not
   like for like: the LiDAR level counts only troughs at least 0.15 m below its bank, while the ICESat-2 level is re-measured from
   the ATL08 bank, which sits lower and can give levels under 0.15 m. To be fixed before the next run: one bank and one water rule
   for both, applied after the trough is found.

Reading so far: ICESat-2 can see canal water at some crossings, but its ground level under plantation canopy is too noisy for a
single crossing, and the comparison with the LiDAR is limited by the LiDAR's own shallow bias for narrow canals and by the years
between them. Only averages over many crossings per class and site are within reach. Not used in the national table (D30 unchanged).

To resume: fix item 7 (common bank and water rule), run `measure` for 15.05-07-10.01, 61.02-08.01 and 14.10.03 (Mendahara takes
over 20 minutes), then `evaluate`; test whether the class and site medians fall within each other's 90% intervals and whether
ICESat-2 separates Mempawah-Peniti from Mendahara-Batanghari; restrict the LiDAR side to troughs at least 6 m wide (3 cells) to
leave out its narrow-canal bias.

### Two more team DTMs tried (2026-12-03): neither adds a site

- **Kahayan-Sebangau (62.11-14.02)**: `DTM_Sungai_Kahayan_Sungai_Sebangau.tif` is a 0.000111 degree (about 12 m) grid in EPSG:4326,
  file dated July 2019, valid over about half its extent. Reprojected to UTM 49S at 12 m (`DTM_KHSB_utm49s_12m.tif`) and run through
  `check_lidar_canal_levels.py --by-licence`. The surface is very smooth: the median step between neighbouring cells is 3 mm, against
  18 mm in the Pulau Padang 2 m DTM. Secondary and tertiary canals are not resolved (lowest point on the line in 2-5 % of transects,
  chance 8 %, median depth 0.00 m). Primary canals show only inside licences (84 transects, 98 % found, median 0.49 m); outside them
  35 % found and median 0.01 m. Too few usable classes for the table; kept out (report in
  `docs/reports/lidar_canal_levels_62.11-14.02_licence.md`, CSV not added to the national table).
- **Punggur Besar-Kapuas (61.12-71.01)**: the team folder holds only BWS contour lines (`Kontur_BWS`, 2022) and a CAD overview map,
  no DTM. Canal levels cannot be read from contours.

The D30 table stays on four sites (three in the model set). A 2 m DTM of either site, if the source agency has one, would be worth
asking for.

## Next

1. **ICESat-2**: version 1 not usable; version 2 paused after Pulau Padang (see "To resume" above). No national run before the site test passes.
2. **A predictive rule** for every canal: canal level against height of the land above the nearest river (DeltaDTM), distance to
   the outlet, tidal setting, licence, class and canal density, fitted on the LiDAR and ICESat-2 readings, tested leave-one-site-out.
3. **Flight dates** of Tebing Tinggi, Mendahara-Batanghari and Mempawah-Peniti, and an inventory of other LiDAR (KLHK/BRG 2016-2020;
   Saleh-Sugihan 2020 is in `_data/lidar_klhk`).
4. repeat-pump takes per-class levels (`balance_drawdown_m`, `canal_drawdown_m` as a dict; `blockopt.drawdown_nodes`), so block
   positions can be recomputed on the same levels as the model.

## Reproduce

```bash
cd repeat-neraca
L=$REPEAT_DATA/lidar_team
python scripts/check_lidar_canal_levels.py --khg 15.05-07-10.01 --dtm $L/15.05-07-10.01_mendahara_batanghari/unpacked/bhi_2m.tif \
  --flown unknown --by-licence --out docs/reports/lidar_canal_levels_15.05-07-10.01_licence.md \
  --csv docs/reports/lidar_canal_levels_15.05-07-10.01_licence.csv           # one per site
python scripts/summarise_lidar_canal_levels.py
python scripts/lidar_canal_profiles.py sample --khg 15.05-07-10.01 --dtm $L/.../bhi_2m.tif   # one per site
python scripts/canal_levels_table.py
python scripts/lidar_canal_profiles.py plot
python scripts/icesat2_canal_crossings.py --khg 15.05-07-10.01 --atl08 $REPEAT_DATA/icesat2/atl08_Mendahara_Batanghari_2019-2025.gpkg \
  --dtm $L/.../bhi_2m.tif
python scripts/run_model_years.py --workers 1 --canal-member tengah --job 16.02.01:2019=p90   # and dangkal, dalam
```
