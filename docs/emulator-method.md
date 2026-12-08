# Emulating a peatland groundwater model for rapid water-table estimates: method

Method record for the paper. Written alongside the work and updated with every version; numbers come from the files named in each
section. Operational notes and the running results log: `docs/emulator.md`; code guide: `src/repeat_neraca/emulator/README.md`.

Status: in development (December 2026). Versions: v1 (2026-12-03), v2, v3, v4 (current; separate effect learner, see 5.2).

**Correction (2026-12-03).** Up to v3, `score()` and `score_blocks()` did not drop the cells used for training, although Section 6
said they did. In the Mendahara pilot 4.1% of the water-table score cells and 14–15% of the block-effect cells within 500 m were
training cells (`scripts/check_emulator_score_overlap.py`, review note `research_notes/emulator_prior_work.md`). The v1–v3 results of
E1–E4 in Section 7 are therefore slightly optimistic and are kept only as a record; v4 drops training cells from every score. E5
(unseen KHG) was not affected.

---

## 1. Purpose and scope

The RE-PEAT groundwater model (`repeat-neraca-model`) simulates the daily water table of a peat hydrological unit (KHG) on a
100–200 m grid, with and without canal blocks. A one-year run takes 3–70 minutes per KHG on a laptop (`runs_emu.log`), too slow for
interactive dashboards, for re-scoring block layouts while operators edit them, or for estimates on arbitrary dates across 865 KHG.

The emulator is a statistical surrogate trained on the model's own output. Given a cell's fixed characteristics and the weather
before a date, it predicts the water-table depth on that date; aggregates over a period (mean depth, days deeper than 40 cm) follow
by predicting each day. It answers in seconds for a whole KHG.

What it is not: it is not trained on field observations, and it inherits the groundwater model's errors. The groundwater model
itself has no passed field validation: field tests at Pulau Tebing Tinggi (2015 survey) and Mendahara–Batanghari (SiTMAT stations,
2026) failed the pre-registered gate, and SiTMAT records were later ruled out as a reference (decision D27,
`docs/groundwater-model-report.md`). Emulator skill is therefore reported strictly as agreement with the model.

The use of statistical surrogates for expensive water models is well established (Razavi et al. 2012; Asher et al. 2015). The
design choice here is a "global" surrogate over space and time, conditioned on the inputs through which management acts (canal
levels), so that one emulator serves many cells, dates and block layouts.

## 2. The model being emulated

### 2.1 Governing equation

Two-dimensional nonlinear Boussinesq equation on a regular grid (`groundwater/solver.py`):

    S(ζ) ∂h/∂t = ∇·( T(ζ) ∇h ) + R

with h the head (m), ζ = h − surface (m, negative below ground), R the net recharge (rain minus ET, m/day). Implicit Euler in time,
Picard iteration for the nonlinearity, arithmetic-mean face transmissivity, ponded water removed each step. Scheme after Urzainki et
al. (2020).

Peat hydraulics, set `tropical-large` (Urzainki et al. 2023, Table 2, parameter scenario 2, Merang–Kepayang dome):

    Sy(ζ) = s1 exp(s2 ζ),           s1 = 0.6, s2 = 0.5 m⁻¹
    T(ζ, d) = t1 ( exp(t2 ζ) − exp(−t2 d) ),   t1 = 500 m²/day, t2 = 2.5 m⁻¹, d = peat depth (m)

S(ζ) is the storage derived from Sy. ET is withdrawn only while the water table is within the peat (D16, `--peat-base`).

### 2.2 Canals and blocks

- Canals narrower than a cell stay free cells that exchange water with the canal running through them (D18):
  `q = 12 (L/dx) max(1, L/dx) T(ζ) (h_canal − h)`, L the mapped canal length in the cell. The factor 12 follows from the mean head of
  a strip drained by a canal under uniform recharge (Hooghoudt parabola).
- Canal water level below the land per class and zone from 2 m airborne LiDAR at three sites, member `tengah` (D30,
  `docs/canal-levels.md`, `docs/reports/canal_levels_national.csv`): outside licences primary 0.63, secondary 0.42, tertiary
  0.42 m; inside managed licences 0.83, 0.52, 0.55 m (values in each run's `run_config.json`).
- Existing blocks (BRGM/PPEG points): canal cells within 200 m held no deeper than 0.4 m (D23).
- Planned blocks (repeat-pump `sekat_reach`): the canal level of each block's reach is raised to the shallower of the class level and
  the block level; cells stay free (D29).
- Managed (licensed) land is not held at a target (D28).

### 2.3 Forcing and run design

- Rain: CHIRPS; ET: MOD16 (gap-filled 2000–2025). KHG means per dekad, spread evenly over the dekad's days (`model.py`). Rain and ET
  therefore vary in time but not in space within a KHG.
- Each model year runs from 1 November of the previous year to 30 September, started saturated in the wet season.
- Dry season scored: June–September, or the KHG's own (Pulau Padang: 1 February–30 September, `--season`).
- Years per KHG chosen by the maximum cumulative water deficit, MCWD (Aragão et al. 2007, with dekad ET), over 1991–2025 by the
  Weibull plotting position (`docs/musim-kemarau.md`): the year closest to P10 ("basah", wet), the median, P90 (1-in-10 dry, the
  design year) and the worst year. MCWD (mm) of the years used:

| KHG | wet | median | 1-in-10 | worst (El Niño) |
|---|---|---|---|---|
| Sugihan–Lumpur 16.02.01 (Sumsel) | 2016: 36 | 2008: 96 | 2019: 365 | 2015: 455 |
| Mendahara–Batanghari 15.05-07-10.01 (Jambi) | 2009: 28 | 2017: 62 | 2019: 298 | 2015: 398 |
| Pulau Padang 14.10.01 (Riau) | 2022: 31 | 2013: 78 | 2019: 152 | 2005: 237 |

(`docs/reports/model_years_free.csv`, column `mcwd_mm`.)

### 2.4 Training runs

Set-up: DeltaDTM, `tropical-large`, D30 canal member `tengah`, no managed hold, existing blocks on. Each (KHG, year) is run as a
baseline and with the repeat-pump blocks (`--blocks pump`): 3 KHG × 4 years × 2 = 24 runs
(`scripts/run_model_years.py --canal-member tengah --save-daily`).

| KHG | grid | domain cells | share of cells with a canal | share in managed licences |
|---|---|---|---|---|
| Sugihan–Lumpur | 200 m | 158,689 | 0.40 | 0.77 |
| Mendahara–Batanghari | 100 m | 201,226 | 0.22 | 0.22 |
| Pulau Padang | 100 m | 111,395 | 0.11 | 0.50 |

## 3. Training data

`--save-daily` writes `model_daily.npz` per run (`model.py: save_daily`): the depth of every domain cell on every day (int16, cm,
positive down), the daily rain and ET, the grid geometry, and per cell: surface elevation, peat depth, flags (fixed, edge,
managed, held), the level of the canal it exchanges with (blocks included), mapped canal length and class, and sub-KHG. The flag
does not change any other model output (test `test_daily_output_matches_the_run_and_changes_nothing_else`). About 40 MB per run at
Mendahara.

Cells learned and scored ("model cells"): free cells inside the KHG, excluding the fixed edge ring and cells held by water
management. Canal cells that remain free are included.

Spin-up: the first 90 days of each run (November–January) are neither learned nor scored.

## 4. Predictors (`emulator/features.py`)

All predictors are computed from the run's own inputs, so a new block layout or a new weather record can be scored without running
the model. Versioned by `FEATURE_VERSION`; a saved emulator records the version and refuses data built differently.

### 4.1 Static, per cell

| name | definition |
|---|---|
| `dist_canal_m` | Euclidean distance to the nearest cell with a mapped canal |
| `near_canal_depth_m` | water level below the land of that canal (blocks included) |
| `near_canal_class` | its class (1 primary, 2 secondary, 3 tertiary) |
| `height_above_canal_water_m` | cell surface minus the canal water level (surface of the canal cell minus its depth) |
| `near_canal_raise_m` (v2) | rise of that canal above its unblocked level (class level of the run, or managed-zone level), i.e. the block effect on the canal; v3: 0 if the cell is more than 1 km from a canal |
| `dist_raised_canal_m` (v2) | distance to the nearest canal cell raised by more than 0.01 m; v3: capped at 1 km |
| `raise_mean_500m_m` (v2) | mean canal raise within a ~500 m window |
| `canal_m_per_ha_1km` | mapped canal length per ha within a ~1 km window |
| `canal_length_in_cell_m` | mapped canal length in the cell |
| `peat_depth_m` | peat depth |
| `managed` | inside a managed licence |
| `dist_edge_m` | distance to the KHG boundary |
| `surface_above_khg_p5_m` | surface minus the KHG's 5th-percentile surface |
| `surface_above_2km_mean_m` | surface minus the mean surface within ~2 km (position on the dome) |

Blocks enter only through the canal-level predictors, mirroring the model, where a block acts only by raising the canal level of its
reach (D29). No block coordinates are used.

### 4.1b Effect predictors (v4), per cell, for a layout run against its baseline

`EFFECT_STATIC` = all of 4.1 computed on the layout run, plus:

| name | definition |
|---|---|
| `d_near_canal_raise_m` | change of `near_canal_raise_m` between layout and baseline |
| `dist_new_raise_m` | distance to the nearest canal cell the layout raises over the baseline by more than 0.01 m, capped at 1 km |
| `near_new_raise_m` | that cell's new raise (m); 0 beyond 1 km |
| `new_raise_mean_500m_m` | mean new raise within ~500 m |

Plus the dynamic predictors of 4.2 (`EFFECT_FEATURES`).

**Canal levels of a new layout without a model run** (`emulator/layout.py`). The layout's `sekat_reach` lines are rasterised on the
run grid exactly as the model does (all_touched, shallower level wins where reaches overlap), and each leaky canal cell takes the
shallower of its baseline level and the block level (the D29 rule). Applied to the full repeat-pump layout, this reproduces the
model's own block-run canal levels in every cell at all three KHG (0 cells differ; 622, 496 and 130 raised canal cells).

### 4.2 Dynamic, per day (KHG-wide)

| name | definition |
|---|---|
| `net_ew{τ}_mm`, τ = 3, 10, 30, 90, 180 days | exponentially weighted sum of rain minus ET: s_t = e^(−1/τ) s_(t−1) + (P_t − ET_t), s_0 = 0 |
| `p_sum{w}_mm`, w = 7, 30, 90 days | rain over the previous w days |
| `et_mean30_mm` | mean ET over the previous 30 days |
| `net_cum_mm` | cumulative rain minus ET since the start of the run |
| `doy_sin`, `doy_cos` | day of year on the unit circle |

The weighted sums are a basis of exponential impulse responses; a linear groundwater response to recharge is a convolution of this
kind (Collenteur et al. 2019, Pastas). Instead of fitting one response per well, the learner combines the basis per cell as a
function of the static predictors.

## 5. Learner and sampling (`emulator/fit.py`)

### 5.1 Up to v3

One learner on baseline and block runs together; the block effect was the difference of two depth predictions.

### 5.2 v4: depth learner + effect learner

- **Depth learner**, trained on baseline runs only (existing blocks included, no planned blocks).
- **Effect learner**, trained on (baseline, layout) pairs; target = depth saved, baseline depth minus layout depth (cm), per
  (cell, day); rows only from cells within 1 km of a newly raised canal (up to 6,000 cells per pair). Predictions are clipped at 0
  and set to 0 beyond 1 km. A layout is predicted as depth learner(baseline) − effect learner(baseline, layout). Training directly on
  the simulated difference follows Schneider et al. (2022). Reason: the difference of two independently erring predictions was
  2–6× short at 100–500 m and negative at 0.5–1 km in v3 (E4).
- **Monotone constraints** (LightGBM `monotone_constraints`, method "advanced"), justified by D29 (a block can only raise a canal):
  depth learner: `near_canal_raise_m` −, `raise_mean_500m_m` −, `dist_raised_canal_m` +, `near_canal_depth_m` +; effect learner:
  `d_near_canal_raise_m` +, `near_new_raise_m` +, `new_raise_mean_500m_m` +, `dist_new_raise_m` −.
- **Loss**: LightGBM refuses monotone constraints with the L1 loss, so v4 uses the Huber loss with δ = 5 cm (quadratic for errors
  below 5 cm, linear above). Up to v3: L1.
- **Training cells** of both learners are recorded per KHG grid in `meta.json` (`train_cells`) and left out of every score.
- **Hold-out near blocks**: at most half of a KHG grid's cells within 1 km of a raised canal are used by the effect learner, and at
  most half of the cells within 500 m of a raised canal are drawn as extra depth-learner cells; the same cells serve every year of
  the grid. The first v4 run (`*_v4a` folders) drew up to 6,000 near-block cells, which at Sugihan–Lumpur (200 m grid) and Pulau
  Padang were all of them, so after excluding training cells nothing near the blocks was left to score there (empty block-effect
  tables in E4 and E6). v4 results are from the rerun with the cap.
- **Reference models** fitted on the same training rows / runs: a linear least-squares model on the same predictors (median-filled,
  standardised), and a per-cell climatology (mean depth on the same day of the run over the training runs of the same KHG and
  scenario; only where the test KHG is in the training set).

### 5.3 Settings common to all versions

- Gradient-boosted regression trees, LightGBM 4.7.0: objective L1 (absolute error), learning rate 0.05, 600 rounds, 127 leaves,
  min 200 rows per leaf, feature fraction 0.9, bagging fraction 0.8 every iteration, 4 threads. No tuning has been done; the values
  are fixed defaults recorded in each emulator's `meta.json`.
- Target: depth (cm, positive down) per (cell, day).
- Sampling (v1): 4,000 random model cells per run × every day after spin-up.
- Sampling (v2+): per KHG one set of cells shared by all its runs (so baseline and block runs are seen on the same cells), made of
  4,000 random model cells plus 4,000 cells within 500 m of a canal raised by blocks (in any run of the KHG) or whose canal level
  differs between runs. Rationale: blocks change few cells (622 canal cells at Mendahara), so under random sampling the block effect
  is a small share of the training rows and was learned too weakly (v1 result).
- Multi-KHG experiments: 2,000 + 2,000 cells per KHG and every third day (`--day-step 3`), predictors stored as float32, to fit 18–24
  runs into 16 GB memory.
- Pluggable backends (`BACKENDS`); only LightGBM is implemented.

## 6. Evaluation design

All scores compare the emulator with the groundwater model, over the dry season of the test run, on model cells not used for
training (a random 20,000 if more). This holds from v4 on (see the correction at the top).

### 6.1 Experiments

| id | train on | test on | question |
|---|---|---|---|
| E1 same year, other cells | one KHG, one year, base + blocks | other cells of the same runs | interpolation in space |
| E2 other year | one KHG, one year | another year of the same KHG | transfer in time (weather) |
| E3 unseen sub-KHG | half of the sub-KHG of one year (random, seed 3) | the other half, same and other year | transfer in space within a KHG |
| E4 El Niño | wet, median and 1-in-10 years of three KHG | the worst (El Niño) year of each KHG | extrapolation to drier conditions than seen |
| E5 unseen KHG | all years of two KHG | all years of the third | transfer to a KHG never seen |
| E5b / E5c (v4) | 10 KHG (E5b) / 13 of 14 KHG (E5c, leave-one-KHG-out) | Pulau Padang (E5b); each of Pulau Padang, Mentaya, Kapuas–Murui, Alekikosi (E5c) | does adding varied or similar KHG help, and does distance to the nearest training KHG predict the error |
| E6 unseen layout (v4) | all years of three KHG, baseline + full repeat-pump layout | 2019 with a random half of the blocks (whole blocks, seed 0: 20 of 39, 27 of 54, 12 of 24), predicted from the 2019 baseline without a model run | a block layout never seen, on known KHG |

E1–E3 form the single-KHG pilot (`python -m repeat_neraca.emulator pilot`); E4 and E5 use `experiment`. A run may not be in both
sets (the command refuses).

### 6.2 Metrics

Let o and p be model and emulator depth (cm) per (cell, day) over the dry season.

- Daily MAE = mean |p − o|; RMSE; bias = mean (p − o); R² = 1 − Σ(p − o)² / Σ(o − ō)².
- Days deeper than 40 cm per cell (PP 57/2016 limit): n40 = Σ_days [depth > 40]; reported as mean |n40_p − n40_o| and the means
  of each.
- KHG share deeper than 40 cm per day; reported as the largest absolute difference over the season.
- Per-cell NSE (v4): for each cell, 1 − Σ_t(p − o)² / Σ_t(o − ō_cell)² over the season; median over cells whose depth varies by more
  than 1 cm (sd). Unlike the pooled R², which is dominated by differences between cells, it measures how well each cell's course
  through the season is followed.
- The same metrics for the reference models (prefix `linear_`, `climatology_`).
- Block effect (`score_blocks`): per cell within 3 km of a block-raised canal cell, days deeper than 40 cm saved
  = n40(base) − n40(blocks), and the mean water-table rise; model and emulator, binned by distance to the nearest raised canal cell
  (0–100, 100–200, 200–500, 500–1,000, 1,000–2,000, 2,000–3,000 m); Pearson correlation of per-cell days saved; up to 30,000 cells.

## 7. Results

### 7.1 Single-KHG pilot, Mendahara–Batanghari (E1–E3)

Trained on 2019 (1-in-10), base + blocks; tested on 2019 (other cells / held-out sub-KHG) and 2017 (median).
(`docs/reports/emulator_pilot{,_v2,_v3}/scores.csv`, `block_effect_by_distance_<year>.csv`)

Water table, v3:

| experiment | daily MAE (cm) | RMSE (cm) | bias (cm) | R² | n40 model / emulator (days) |
|---|---|---|---|---|---|
| E1 2019 | 3.0 | 5.1 | −0.1 | 0.95 | 60.3 / 61.7 |
| E2 2017 | 2.7 | 4.3 | −1.0 | 0.94 | 17.9 / 17.3 |
| E3 2019 | 3.8 | 7.3 | −0.4 | 0.90 | 66.0 / 67.1 |
| E3 2017 | 3.3 | 5.7 | −1.3 | 0.90 | 21.2 / 20.1 |

v1 and v2 differ from v3 by at most 0.15 cm in daily MAE (v1: 3.13 / 2.78 / 3.90 / 3.26 cm).

Block effect, days deeper than 40 cm saved (model / emulator):

| distance | 2019 v1 | 2019 v2 | 2019 v3 | 2017 v1 | 2017 v2 | 2017 v3 | model 2019 | model 2017 |
|---|---|---|---|---|---|---|---|---|
| 0–100 m | 24.5 | 29.2 | 29.3 | 18.8 | 21.2 | 20.4 | 32.0 | 22.8 |
| 100–200 m | 1.5 | 3.8 | 3.6 | 0.0 | 1.8 | 1.1 | 5.2 | 2.5 |
| 200–500 m | 0.3 | 0.5 | 0.5 | 0.0 | 0.5 | 0.4 | 0.9 | 0.4 |
| 500–1,000 m | 0.0 | 0.2 | 0.1 | 0.0 | 0.2 | 0.1 | 0.0 | 0.0 |
| 1–2 km | 0.0 | 0.1 | 0.0 | 0.0 | 0.1 | 0.0 | 0.0 | 0.0 |
| correlation | 0.88 | 0.94 | 0.95 | 0.88 | 0.91 | 0.91 | | |

Feature importance (v1, gain share): distance to canal 0.29, net_ew30 0.13, surface above 2 km mean 0.11, net_ew10 0.11.

### 7.2 El Niño years (E4)

Trained on the wet, median and 1-in-10 years of all three KHG with and without blocks (18 runs; 2,000 random + 2,000 focus cells per
KHG, every third day; 5.9 million rows, 295 s). Tested on each KHG's worst year, drier than any training year (MCWD 455, 398 and 237
mm against at most 365, 298 and 152 mm). (`docs/reports/emulator_elnino_v3/scores.csv`, `block_scores.csv`,
`block_effect_<khg>_<run>.csv`)

Water table (baseline runs; block runs within 0.1 cm):

| KHG, year | daily MAE (cm) | bias (cm) | R² | n40 model / emulator (days) | n40 per-cell error (days) | worst-day error in KHG share > 40 cm |
|---|---|---|---|---|---|---|
| Sugihan–Lumpur 2015 | 5.3 | −3.2 | 0.88 | 88.1 / 88.2 | 5.0 | 5 points |
| Mendahara–Batanghari 2015 | 4.8 | 0.0 | 0.88 | 78.8 / 81.9 | 8.4 | 9 points |
| Pulau Padang 2005 (season Feb–Sep) | 4.7 | −1.9 | 0.88 | 57.2 / 51.9 | 14.0 | 20 points |

For comparison, ordinary years in the single-KHG pilot: MAE 2.7–3.8 cm, R² 0.90–0.95.

Block effect, days deeper than 40 cm saved (model / emulator):

| distance | Sugihan 2015 | Mendahara 2015 | Pulau Padang 2005 |
|---|---|---|---|
| 0–100 m | 96.4 / 98.6 | 38.6 / 27.7 | 39.9 / 39.2 |
| 100–200 m | 23.7 / 10.4 | 7.8 / 4.3 | 12.7 / 11.8 |
| 200–500 m | 4.2 / 0.7 | 1.3 / 0.5 | 3.1 / 1.9 |
| 500–1,000 m | 0.3 / 0.1 | 0.1 / −0.3 | 0.2 / −0.4 |
| > 1 km | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.1 |
| mean within 3 km | 4.46 / 3.57 | 2.35 / 1.55 | 1.32 / 1.19 |
| per-cell correlation | 0.95 | 0.88 | 0.89 |

Reading. In years drier than any it was trained on, the daily error rises by about half (to 4.7–5.3 cm) and R² falls to 0.88. The
season count of days deeper than 40 cm stays close at Sugihan and Mendahara (within 0.2 and 3 days of 79–88) but is 5 days short at
Pulau Padang, where on the worst day the emulator puts 20 percentage points less of the KHG deeper than 40 cm. Next to blocked
canals the effect is reproduced at Sugihan and Pulau Padang but is 28% short at Mendahara; at 100–500 m it is under-predicted by up to
a factor of 2 to 6 at Sugihan, where the model's effect reaches furthest (rise 16 cm at 100–200 m). Small negative values at
0.5–1 km are an artefact (blocks cannot dry land in the model). Consistent with Limitation 4: tree ensembles do not extrapolate
beyond the training range, so extreme years must be in the training set.

### 7.3 Unseen KHG (E5)

Trained on all four years of Sugihan–Lumpur and Mendahara–Batanghari with and without blocks (16 runs; 2,000 random + 2,000 focus
cells per KHG, every third day; 5.2 million rows, 291 s). Tested on all eight Pulau Padang runs, a KHG never seen (season
1 February–30 September). No test cell was a training cell. (`docs/reports/emulator_unseen_khg_v3/`)

| Pulau Padang year | daily MAE (cm) | bias (cm) | R² | n40 model / emulator (days) | n40 per-cell error (days) | worst-day error in KHG share > 40 cm |
|---|---|---|---|---|---|---|
| 2022 wet | 2.8 | −0.3 | 0.90 | 18.7 / 15.6 | 4.4 | 2 points |
| 2013 median | 4.8 | +0.7 | 0.83 | 32.5 / 28.8 | 11.1 | 5 points |
| 2019 1-in-10 | 6.7 | +2.1 | 0.78 | 68.3 / 74.7 | 25.8 | 16 points |
| 2005 worst | 6.5 | +1.1 | 0.81 | 57.2 / 62.2 | 21.8 | 34 points |

(Block runs within 0.02 cm of the baselines.)

Block effect, days deeper than 40 cm saved (model / emulator):

| distance | 2022 | 2013 | 2019 | 2005 |
|---|---|---|---|---|
| 0–100 m | 29.2 / 30.7 | 41.9 / 50.6 | 42.9 / 45.0 | 39.9 / 44.0 |
| 100–200 m | 0.9 / 2.2 | 8.6 / 16.4 | 19.0 / 23.2 | 12.7 / 12.4 |
| 200–500 m | 0.4 / 0.4 | 1.6 / 1.0 | 5.2 / 2.1 | 3.1 / 1.1 |
| mean within 3 km | 0.70 / 0.76 | 1.18 / 1.49 | 1.67 / 1.55 | 1.32 / 1.31 |
| per-cell correlation | 0.80 | 0.74 | 0.78 | 0.77 |

Reading. On a KHG it has never seen, the emulator is good in the wet year (MAE 2.8 cm, R² 0.90) and degrades as the year gets drier
(MAE 6.5–6.7 cm, R² 0.78–0.81, the season count of days deeper than 40 cm off by 22–26 days per cell, the KHG share off by up to 34
points on the worst day). Pulau Padang differs from the training KHG in canal density (11% of cells against 22–40%) and in its
dry season (February–September). The KHG-mean block effect is close (within 0.3 days), but per cell it is weaker (correlation
0.74–0.80) and over-predicted at 0–200 m in the median year. This test mixes an unseen KHG with an unseen block layout and cannot
separate the two (review note, `research_notes/emulator_prior_work.md`). Two training KHG are too few for transfer to a third.

### 7.4 v4 results (all experiments; training cells excluded; `docs/reports/emulator_*_v4/`)

Water table (dry season; emulator / linear reference / per-cell climatology where available; per-cell NSE median in brackets):

| experiment | test | daily MAE (cm) | R² | per-cell NSE | linear MAE (NSE) | climatology MAE (NSE) | n40 model / emulator | n40 per-cell error |
|---|---|---|---|---|---|---|---|---|
| E1 | Mendahara 2019 | 3.2 | 0.95 | 0.96 | 9.8 (0.73) | – | 59.6 / 61.4 | 6.0 |
| E2 | Mendahara 2017 | 3.3 | 0.93 | 0.27 | 9.5 (−6.1) | 17.9 (−27.8) | 17.8 / 19.3 | 4.5 |
| E3 | Mendahara 2019, unseen sub-KHG | 4.0 | 0.90 | 0.95 | 10.3 (0.73) | – | 66.0 / 68.0 | 7.1 |
| E3 | Mendahara 2017, unseen sub-KHG | 3.8 | 0.89 | 0.33 | 10.1 (−5.9) | 18.1 (−23.7) | 21.2 / 23.2 | 6.0 |
| E4 | Sugihan 2015 | 5.4 | 0.88 | 0.84 | 14.9 (0.24) | 19.9 (−1.1) | 87.7 / 88.8 | 5.0 |
| E4 | Mendahara 2015 | 4.8 | 0.87 | 0.88 | 13.5 (0.01) | 19.4 (−1.4) | 78.3 / 82.0 | 8.6 |
| E4 | Pulau Padang 2005 | 4.6 | 0.89 | 0.84 | 9.5 (0.54) | 12.2 (−0.2) | 55.3 / 53.4 | 12.7 |
| E5 | Pulau Padang 2022 (wet) | 3.0 | 0.88 | −0.51 | 11.3 (−10.5) | – | 18.7 / 16.5 | 4.6 |
| E5 | Pulau Padang 2013 (median) | 4.7 | 0.83 | −0.26 | 14.1 (−11.0) | – | 32.5 / 30.2 | 11.2 |
| E5 | Pulau Padang 2019 (1-in-10) | 6.3 | 0.78 | 0.55 | 14.0 (−1.3) | – | 68.3 / 71.2 | 24.0 |
| E5 | Pulau Padang 2005 (worst) | 6.3 | 0.80 | 0.78 | 13.0 (0.05) | – | 57.2 / 60.8 | 21.3 |
| E6 | Sugihan 2019, half layout | 3.1 | 0.96 | 0.96 | 10.7 (0.57) | 7.8 (0.51) | 73.2 / 74.8 | 5.6 |
| E6 | Mendahara 2019, half layout | 3.6 | 0.94 | 0.95 | 10.3 (0.69) | 8.6 (0.57) | 59.8 / 60.6 | 6.5 |
| E6 | Pulau Padang 2019, half layout | 4.0 | 0.90 | 0.87 | 10.3 (−0.19) | 8.8 (−0.57) | 65.0 / 65.9 | 15.6 |

(Block runs of E1–E5 are within 0.02 cm of their baselines and are not listed. E6 climatology: mean over the other training years
of the same KHG with the full layout.)

Block effect, days deeper than 40 cm saved (model / emulator), effect learner:

| experiment | test | 0–100 m | 100–200 m | 200–500 m | 0.5–1 km | mean ≤ 3 km | per-cell r (days) | r (rise) |
|---|---|---|---|---|---|---|---|---|
| E1 | Mendahara 2019 | 32.2 / 33.8 | 5.5 / 6.1 | 0.9 / 0.8 | 0.03 / 0.05 | 1.14 / 1.20 | 0.97 | 0.99 |
| E2 | Mendahara 2017 | 23.7 / 25.5 | 2.9 / 3.7 | 0.5 / 0.7 | 0.01 / 0.03 | 0.80 / 0.89 | 0.91 | 0.99 |
| E4 | Sugihan 2015 | 95.8 / 101.6 | 23.9 / 30.3 | 4.2 / 5.3 | 0.28 / 0.37 | 2.54 / 2.89 | 0.96 | 0.99 |
| E4 | Mendahara 2015 | 40.0 / 39.0 | 7.3 / 8.4 | 1.4 / 1.3 | 0.04 / 0.15 | 1.49 / 1.48 | 0.95 | 0.99 |
| E4 | Pulau Padang 2005 | 38.7 / 36.0 | 11.9 / 11.3 | 2.9 / 2.8 | 0.16 / 0.27 | 0.76 / 0.73 | 0.89 | 0.99 |
| E5 | Pulau Padang 2022 | 29.2 / 35.8 | 0.9 / 1.2 | 0.4 / 0.4 | 0.01 / 0.10 | 0.70 / 0.86 | 0.78 | 0.96 |
| E5 | Pulau Padang 2013 | 41.9 / 51.8 | 8.6 / 15.2 | 1.6 / 2.7 | 0.05 / 0.34 | 1.18 / 1.62 | 0.76 | 0.96 |
| E5 | Pulau Padang 2019 | 42.9 / 58.5 | 19.0 / 39.6 | 5.2 / 5.7 | 0.41 / 0.68 | 1.67 / 2.40 | 0.80 | 0.95 |
| E5 | Pulau Padang 2005 | 39.9 / 54.0 | 12.7 / 18.9 | 3.1 / 2.8 | 0.18 / 0.50 | 1.32 / 1.76 | 0.78 | 0.96 |
| E6 | Sugihan 2019, half layout | 84.8 / 89.0 | 16.0 / 16.0 | 2.8 / 3.1 | 0.21 / 0.31 | 1.62 / 1.69 | 0.98 | 0.99 |
| E6 | Mendahara 2019, half layout | 33.0 / 32.8 | 3.4 / 4.9 | 0.5 / 0.7 | 0.02 / 0.08 | 0.71 / 0.74 | 0.97 | 0.99 |
| E6 | Pulau Padang 2019, half layout | 25.1 / 26.9 | 14.7 / 20.1 | 3.3 / 4.3 | 0.20 / 0.22 | 0.48 / 0.57 | 0.87 | 0.99 |

Reading.
1. **Water table.** The emulator beats both references everywhere (MAE 3.0–6.3 cm against 9.5–14.9 cm linear and 7.8–19.9 cm
   climatology). In wet and median years the per-cell NSE is low or negative (0.27–0.33 at Mendahara 2017; −0.51 and −0.26 on unseen
   Pulau Padang) although MAE is small: where a cell barely moves in a season, a few centimetres of error exceed its own variance.
   NSE is 0.84–0.96 in dry years on known KHG, which is when the 40 cm limit matters.
2. **Block effect, known KHG** (E1, E2, E4, E6): with the effect learner the effect is reproduced at every distance, including in
   El Niño years not seen in training (E4: per-cell r 0.89–0.96, rise r 0.99) and for a half layout never seen (E6: r 0.87–0.98, KHG
   mean within 0.1 day). v3 was 2–6× short at 100–500 m in E4. Remaining bias: 10–35% too much at 100–200 m in several tests, and a
   few tenths of a day at 0.5–1 km where the model has almost none.
3. **Unseen KHG** (E5) is the weak case: the water table degrades in dry years (MAE 6.3 cm, n40 off by 21–24 days per cell) and the
   block effect is over-predicted (KHG mean 1.2–1.4× the model, up to 2× at 100–200 m in 2019; r 0.76–0.80). Pulau Padang has far
   fewer canals than the two training KHG (11% of cells against 22–40%). More, and more varied, training KHG are needed before use on
   KHG that are not in the training set.

### 7.5 More training KHG on the laptop (E5b)

**Sampling** (`scripts/emulator_khg_sample.py`, `docs/reports/emulator_khg/`, figures `docs/figures/emulator_khg_map.png`,
`emulator_khg_coverage.png`). 93 local KHG can run the model (corrected DeltaDTM, boundary, canals, a repeat-pump block layout). Each is
described by nine features: log area, canal density (log), primary-canal share, share of land within 300 m of a canal, managed-licence
share (PBPH, oil palm, 2025), median peat depth, DTM relief (p95−p5), latitude, longitude; standardised. New training KHG were picked
greedily, each minimising the mean distance of all 93 KHG to their nearest training KHG (k-median step), with at least 50 km², 10
planned blocks and at most 250,000 model cells. A first try with farthest-point picks chose 16–21 km² KHG with 2–6 blocks and was
dropped. The 8 picks: 61.09.02 Kapuas–Ayak, 62.03.02 Kapuas–Murui, 62.02.02 Mentaya–Seranau, 91.16.10 Alekikosi Yang–Digoel,
61.05.10 Kapuas–Baiangtuk, 61.04.15 Mading–Jelai, 61.01.08 Sambas Kecil–Sambas Besar, 62.01.01 Rasaw–Lamandau (74–681 km²). Mean
distance to the nearest training KHG: 3.09 with the first three, 1.86 with the 8 added (90th percentile 4.50 → 2.74).

**Runs.** Each new KHG, calendar years 2015 (El Niño), 2019 (dry), 2017 (middling), 2010 (La Niña, wet), baseline and repeat-pump
layout: 64 runs, 0.3–0.9 min each. (The first three KHG use their MCWD design years.)

**Test.** Trained on 10 KHG (80 runs: 8.5 million depth rows, 7.1 million effect rows, 677 s), tested on Pulau Padang
(`docs/reports/emulator_unseen_khg_v4_11khg/`; chart `docs/figures/emulator_unseen_khg_2_vs_10.png`):

| Pulau Padang year | daily MAE, 2 → 10 KHG (cm) | R² | per-cell NSE | n40 per-cell error (days) | days saved, KHG mean: model / 2 KHG / 10 KHG | per-cell r, 2 → 10 |
|---|---|---|---|---|---|---|
| 2022 wet | 3.0 → 2.8 | 0.88 → 0.91 | −0.51 → −0.16 | 4.6 → 3.7 | 0.70 / 0.86 / 0.64 | 0.78 → 0.83 |
| 2013 median | 4.7 → 4.3 | 0.83 → 0.86 | −0.26 → −0.12 | 11.2 → 10.3 | 1.18 / 1.62 / 1.47 | 0.76 → 0.77 |
| 2019 1-in-10 | 6.3 → 6.3 | 0.78 → 0.80 | 0.55 → 0.54 | 24.0 → 22.7 | 1.67 / 2.40 / 2.38 | 0.80 → 0.81 |
| 2005 worst | 6.3 → 5.4 | 0.80 → 0.85 | 0.78 → 0.83 | 21.3 → 18.9 | 1.32 / 1.76 / 1.44 | 0.78 → 0.81 |

Reading. The 8 KHG help a little in every year except 2019 (MAE −0.2 to −0.9 cm; block-effect over-prediction in 2005 down from
33% to 9%), but Pulau Padang stays the hard case. In feature space it is 4.32 units from its nearest training KHG, farther than the
90th percentile of the 93 KHG after sampling (2.74): the coverage criterion improves the typical KHG, not this outlier. Its nearest
eligible KHG are the Riau–Jambi coastal domes (14.02-04.01 Gaung–Batangtuaka 1.57, 15-16.01 Air Hitam Laut 2.27, 14.10.03 Pulau
Tebing Tinggi 2.31, 14.03-07-12.01 Rokan–Siak Kecil 2.58, 14.05-08.01 Siak–Kampar 2.71). The distance to the nearest training KHG is
a candidate out-of-range flag; testing it needs several held-out KHG at different distances.

### 7.6 Similar KHG and leave-one-KHG-out (E5c)

Three eligible KHG nearest to Pulau Padang in feature space were added: 14.02-04.01 Gaung–Batangtuaka (1.57), 15-16.01 Air Hitam
Laut–Buntu Kecil (2.27), 14.10.03 Pulau Tebing Tinggi (2.31); same calendar years as 7.5 (24 runs, 1.9–6.8 min). With them, 14 KHG
have training runs (115 daily runs). Leave-one-KHG-out: Pulau Padang (1.57 from the other 13), 62.02.02 Mentaya (1.72), 62.03.02
Kapuas–Murui (2.83) and 91.16.10 Alekikosi (4.36), each predicted by an emulator trained on the other 13 KHG (1,500 + 1,500 depth
cells and 4,000 effect cells per KHG, every third day; smaller samples than E5b for memory). Results: `docs/reports/emulator_lokho_v4/`,
`docs/figures/emulator_flag_distance.png`.

Results (means over the four test years, baseline runs; `docs/reports/emulator_lokho_v4/summary.csv`):

| test KHG (training set) | distance | daily MAE (cm) | driest-year MAE | R² | n40 per-cell error | linear MAE | block effect emulator / model | per-cell r |
|---|---|---|---|---|---|---|---|---|
| Pulau Padang (E5, 2 KHG) | 4.32 | 5.1 | 6.3 | 0.82 | 15.3 | 13.1 | 1.36 | 0.78 |
| Pulau Padang (E5b, 10 KHG) | 4.32 | 4.7 | 6.3 | 0.85 | 13.9 | 15.0 | 1.22 | 0.80 |
| Pulau Padang (E5c, 13 KHG) | 1.57 | 4.3 | 5.4 | 0.87 | 12.7 | 11.8 | 1.10 | 0.82 |
| Mentaya–Seranau (E5c) | 1.72 | 5.4 | 7.1 | 0.85 | 6.7 | 12.2 | 1.07 | 0.87 |
| Kapuas–Murui (E5c) | 2.83 | 9.0 | 12.8 | 0.36 | 11.0 | 15.3 | 1.11 | 0.76 |
| Alekikosi Yang–Digoel (E5c) | 4.36 | 7.1 | 10.7 | 0.59 | 8.1 | 14.1 | 1.01 | 0.89 |

Reading.
1. **Similar KHG help most.** Adding the three Riau–Jambi domes brought Pulau Padang from 4.32 to 1.57 units from its nearest training
   KHG and lowered its error more than the 8 varied KHG did (MAE 4.7 → 4.3 cm, driest year 6.3 → 5.4; block over-prediction 22% →
   10%). With them it now runs slightly wet in dry years (n40 49.5 against 57.2 days in 2005).
2. **The block effect transfers.** On every unseen KHG the KHG-mean effect is within 1–11% of the model (E5c) with per-cell r
   0.76–0.89, including Alekikosi, the most unusual KHG (ratio 1.01, r 0.89).
3. **The water table does not always transfer, and distance alone does not predict when.** The two worst cases are the two high,
   sparsely canalled domes: Kapuas–Murui (relief 25 m, 1.6 m/ha of canal; MAE 9.0 cm, R² 0.36) and Alekikosi (25 m, 3.0 m/ha; 7.1
   cm, 0.59). Kapuas–Murui is only 2.83 units from the training set, nearer than Pulau Padang was at 4.32 with 4.7 cm error. Their low
   R² partly reflects small variance (3–6 days deeper than 40 cm in wet years), but MAE is also highest there. An unweighted distance
   over nine features is therefore not a reliable flag; candidates are a distance weighted by feature importance (the area of
   applicability of Meyer & Pebesma 2021) or plain range checks on relief and canal density. Six test points from four KHG are too
   few to settle it.
4. Everywhere the emulator stays far better than the linear reference (MAE 4.3–9.0 against 11.8–15.3 cm).

### 7.7 High, sparsely canalled domes added (E5d) and the area-of-applicability flag

Only 9 of the 93 eligible KHG have relief ≥ 15 m and ≤ 8 m/ha of canal. Three were added (62.03.01 Kapuas–Mangkutup, 61-62.01
Jelai–Bila, 61.11.03 Siduk–Rantaupanjang; calendar years as 7.5, 24 runs), giving 17 training KHG and 139 daily runs. The two failed
domes were predicted again by emulators trained on the other 16 KHG (`docs/reports/emulator_lokho16_v4/`; same sampling as E5c).

| test KHG | daily MAE, 13 → 16 KHG (cm) | R² | driest-year MAE | n40 2015, model / 13 / 16 KHG | block effect emulator / model, 16 KHG | per-cell r |
|---|---|---|---|---|---|---|
| Kapuas–Murui | 9.0 → 7.1 | 0.36 → 0.51 | 12.8 → 10.4 | 26.3 / 32.4 / 27.6 | 0.99–1.12 | 0.64–0.92 |
| Alekikosi | 7.1 → 7.0 | 0.59 → 0.59 | 10.7 → 10.5 | 27.3 / 23.8 / 25.1 | 0.94–1.10 | 0.84–0.90 |

**Area of applicability** (`emulator/aoa.py`, Meyer & Pebesma 2021; check `scripts/emulator_aoa_check.py`, `aoa_check.csv`,
`docs/figures/emulator_aoa_check.png`). Cell-level DI = importance-weighted, standardised distance of the static predictors to the
nearest training cell over the mean distance between training cells; threshold = upper whisker of the training cells' DI computed
leave-one-KHG-out. Share of the test KHG's cells outside the AOA: E5c Mentaya 0.3% (MAE 5.4 cm), Pulau Padang 0.7% (4.3), Alekikosi
20% (7.1), Kapuas–Murui 38% (9.0); E5d Kapuas–Murui 1.6% (7.1), Alekikosi 11% (7.0); E5 / E5b Pulau Padang 30% (5.1) / 61% (4.7).

Reading.
1. Similar KHG help where the gap was in the static inputs: Kapuas–Murui went from 38% to 1.6% of cells outside the AOA and its error
   fell by a fifth; Alekikosi, for which no similar KHG was added (no other Papua dome), barely changed.
2. The AOA ranks KHG correctly within one emulator (E5c) but is not comparable across emulators (thresholds differ), and it misses part
   of the error: Kapuas–Murui is now almost entirely inside the AOA yet still at 7.1 cm. Remaining causes not covered by the static
   predictors: the weather lies 1.05–1.2 training sd outside the training range at both domes (Central Kalimantan and Papua, against
   0.55 for the typical KHG), and peat depth there is a fallback (no peat-depth raster for Alekikosi). A practical flag should combine
   the AOA share with the weather-range check.
3. High, sparsely canalled domes remain the weakest KHG type (7 cm daily error, 10 cm in dry years, against 4–5 cm for typical KHG);
   the block effect transfers to them well (KHG mean within about 10%).

### 7.8 A KHG with no model run (E7)

`repeat-neraca-model --inputs-only` writes the per-cell inputs of a run without solving (identical to a run's at three KHG), so the
emulator can predict a KHG never modelled. Test: 16.06-07.02 Ngirawan–Sembilang (734 km², 46 repeat-pump blocks), not used in
training, 2019 (dry), final emulator on 17 KHG (139 runs); scored afterwards against one model run pair (20,000 cells, June–September):

| quantity | model | emulator (no model run) |
|---|---|---|
| daily water table: MAE / R² / per-cell NSE | | 4.5 cm / 0.92 / 0.94 (linear reference 11.6 cm, 0.66) |
| days deeper than 40 cm, KHG mean (per-cell error) | 50.7 | 53.8 (8.6) |
| days saved by the blocks, KHG mean (per-cell r) | 0.46 | 0.45 (0.93) |
| days saved within 100 m / 100–200 m | 15.9 / 2.9 | 14.3 / 3.1 |

Ngirawan–Sembilang is a typical lowland KHG (relief 9.5 m, 15 m/ha of canal), and the result is in line with E5c for typical KHG.
At this KHG size the emulator is not yet faster than the model (3.5–7 min against 1.8 min); see run log step 10.

### 7.9 Speed and a seasonal outlook

Prediction time is in the trees (Ngirawan–Sembilang: predictors 0.4 s, trees 38 s for 1.4 M cell-days). With all 16 cores, the
baseline prediction reused for the block scenario, and a smaller model (150 rounds, learning rate 0.2, 63 leaves), both scenarios for
70,807 cells × 122 days take 13 s (618 s before; the model itself 1.8 min). The smaller model scores MAE 4.7 cm against 4.5 cm for
the default and over-predicts the KHG-mean block effect by 12% (0.51 against 0.46 days).

Seasonal outlook (`scripts/emulator_seasonal.py`): ERA5 to the forecast date, the 51-member ECMWF seasonal forecast (via Open-Meteo,
217 days), then each historical year 2008–2025 (ensemble streamflow prediction, Day 1985, doi:10.1061/(ASCE)0733-9496(1985)111:2(157)), scaled per month to the KHG's CHIRPS and
MOD16 climate and averaged per dekad; 918 traces in 18.5 minutes for 2,000 cells. For Ngirawan–Sembilang 2027 (made 2026-12-06), the
June–September share deeper than 40 cm is 13% (median; 8–35% for 10–90%), with a 16% chance of more than 30 days on which over half
the KHG is deeper than 40 cm. Nearly all of the spread comes from the historical years after the forecast ends (10 July), so a
December outlook mainly reports the starting state; forecasts issued in May–July cover the dry season.

## 8. Limitations

1. Skill is agreement with an unvalidated model (Section 1).
2. One model set-up (canal member `tengah`, `tropical-large`, DeltaDTM). Canal level is a predictor, but peat parameters and DEM
   are not; other set-ups need their own training runs or added predictors.
3. Weather is a KHG mean, spread evenly within dekads; within-KHG weather variation is not represented in the model either.
4. Trees do not extrapolate: predictions outside the range of the training predictors (e.g. drier than any training year) saturate
   at the edge of that range. E4 measures this.
5. No mass conservation; predictions are pointwise.
6. Three KHG in Sumatra; Kalimantan and Papua domes are not represented yet.
7. Hyperparameters are untuned defaults; no uncertainty band (quantile loss is a candidate) and no out-of-range flag (area of
   applicability, Meyer & Pebesma 2021, is a candidate) yet.
8. A prediction must use a weather record starting on 1 November, as the training runs do (enforced from v4): rain minus ET since the
   start and the 180-day weighted sum are measured from the record's start, and the runs start saturated on that day.
9. One model set-up only: no spread over peat parameters, DEM or canal member, so no ensemble band as D27 asks. The review note reports
   block effects differing about two-fold between the low and high conductivity sets of Urzainki et al. (2023) (to be checked in the
   full text).

## 9. Reproducibility

- Code: `repeat-neraca`, package `repeat_neraca.emulator` (uncommitted as of 2026-12-03; last commit `6bb731e`). Tests:
  `tests/test_emulator.py`, `tests/test_model.py::test_daily_output_matches_the_run_and_changes_nothing_else`.
- Environment: Python 3.13.15, LightGBM 4.7.0, NumPy 2.5.4, SciPy 1.18.1, pandas 3.0.6 (root `.venv` of `_repeat-project`).
- Training runs: `scripts/run_model_years.py --dem deltadtm --canal-member tengah --save-daily` with the jobs of Section 2.3
  (Pulau Padang with `--season 14.10.01:02-01,09-30`).
- Experiments: commands in `src/repeat_neraca/emulator/README.md`; each output folder holds `scores.csv`, block-effect tables, the
  saved emulator (`lightgbm.txt`, `meta.json` with predictors, version, training runs, sample and importance) and a JSON summary.
- Seeds: cell sampling seed 0; scoring seeds 1 (cells) and 2 (block cells); sub-KHG split seed 3.

## 10. References (DOIs checked against Crossref, 2026-12-03)

### 10.1 Prior work (from the review note `research_notes/emulator_prior_work.md`; abstracts read, DOIs re-checked)

No published emulator of a peat groundwater model with canal blocks was found (forward citations of Urzainki 2020 and 2023 in
OpenAlex, 48 works, screened). Write "we found no published emulator of …", not "the first". Closest pieces:

- Fernandes, C. et al. (2024). Machine learning for faster estimates of groundwater response to artificial aquifer recharge.
  *Journal of Hydrology*. doi:10.1016/j.jhydrol.2024.131418 — surrogate conditioned on an intervention (recharge sites).
- Hikouei, I. S. et al. (2023). Using machine learning algorithms to predict groundwater levels in Indonesian tropical peatlands.
  *Science of the Total Environment* 857, 159701. doi:10.1016/j.scitotenv.2022.159701 — learns from dipwells, not a model.
- Koch, J. et al. (2021). High resolution water table modeling of the shallow groundwater using a knowledge-guided gradient boosting
  decision tree model. *Frontiers in Water*. doi:10.3389/frwa.2021.701726
- Martínez-Santos, P. et al. (2025). A surrogate approach to model groundwater level in time and space based on tree regressors.
  *Applied Water Science*. doi:10.1007/s13201-025-02572-5 — tree surrogate of a numerical groundwater model with static and lagged
  weather predictors, the closest design.
- Meyer, H. & Pebesma, E. (2021). Predicting into unknown space? Estimating the area of applicability of spatial prediction models.
  *Methods in Ecology and Evolution*. doi:10.1111/2041-210X.13650
- Schneider, R. et al. (2022). Machine-learning-based downscaling of modelled climate change impacts on groundwater table depth.
  *Hydrology and Earth System Sciences* 26, 5859–. doi:10.5194/hess-26-5859-2022 — training on a simulated difference.

### 10.2 Method references

- Aragão, L. E. O. C. et al. (2007). Spatial patterns and fire response of recent Amazonian droughts. *Geophysical Research
  Letters*. doi:10.1029/2006GL028946
- Asher, M. J. et al. (2015). A review of surrogate models and their application to groundwater modeling. *Water Resources
  Research*. doi:10.1002/2015WR016967
- Collenteur, R. A. et al. (2019). Pastas: open source software for the analysis of groundwater time series. *Groundwater*.
  doi:10.1111/gwat.12925
- Ke, G. et al. (2017). LightGBM: a highly efficient gradient boosting decision tree. *Advances in Neural Information Processing
  Systems 30* (NeurIPS 2017).
- Razavi, S., Tolson, B. A. & Burn, D. H. (2012). Review of surrogate modeling in water resources. *Water Resources Research*.
  doi:10.1029/2011WR011527
- Urzainki, I. et al. (2020). Canal blocking optimization in restoration of drained peatlands. *Biogeosciences* 17, 4769–4784.
  doi:10.5194/bg-17-4769-2020
- Urzainki, I. et al. (2023). A process-based model for quantifying the effects of canal blocking on water table and CO₂ emissions
  in tropical peatlands. *Biogeosciences* 20, 2099–2116. doi:10.5194/bg-20-2099-2023
- Regulation: Peraturan Pemerintah 57/2016 (water table no deeper than 0.4 m below the peat surface).

## 11. Change log

| date | version | change |
|---|---|---|
| 2026-12-03 | v1 | daily output from the model; static + dynamic predictors; LightGBM; pilot E1–E3 at Mendahara |
| 2026-12-03 | v2 | canal-raise predictors; focus sampling near raised canals; shared cells for base and block runs |
| 2026-12-03 | v3 | block predictors cut off beyond 1 km; dry season from the run's own season; `experiment` command, day step, float32 |
| 2026-12-03 | v4 | after an external review: training cells excluded from scores; separate effect learner; monotone constraints; Huber loss; layout canal levels without a model run (`layout.py`); prediction weather must start on 1 November; linear and climatology references; per-cell NSE; E6 |
| 2026-12-03 | v4, data | training KHG sampled by feature coverage (8) and by similarity to Pulau Padang (3): 14 KHG, 115 daily runs; E5b, E5c |
| 2026-12-04 | v4, data | three high sparsely canalled domes (17 KHG, 139 daily runs); E5d; area-of-applicability flag (`aoa.py`) |
| 2026-12-04 | v4, use | `--inputs-only`, `emulator weather`, `predict --layout pump`, `scripts/emulator_new_khg.py`; E7 Ngirawan–Sembilang |
| 2026-12-05 | v4, use | 16-thread prediction, reused baseline, `train --fast`; seasonal outlook (E8) |
