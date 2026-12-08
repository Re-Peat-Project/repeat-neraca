# Emulator of the groundwater model

Status: pilot (2026-12-03). Detailed method for the paper: `docs/emulator-method.md`. Code: `src/repeat_neraca/emulator/`; tests: `tests/test_emulator.py`; results: `docs/reports/emulator_pilot/`.

## What it is

A fast statistical stand-in for the groundwater model (`repeat-neraca-model`), trained on the model's own daily output. It answers "what
is the water table of this cell on this date" or "what is the mean depth, or the number of days deeper than 40 cm, over this dry spell"
in seconds for a whole KHG, with or without a block layout. The aim is to serve those answers to repeat-dashboard and the LH-KHG web app
(`repeat-dashboard/docs/ecosystem.md`), where the full model (6–35 minutes per KHG run) is too slow.

It is not a model learned from field data. It reproduces the groundwater model, so it is at best as good as that model, which is not
validated (no trusted field water-table data since D27). Field checks of the model remain the real test.

## How it works

1. **Training data.** `repeat-neraca-model --save-daily` (or `scripts/run_model_years.py --save-daily`) writes `model_daily.npz` next to
   the run's other outputs: the depth of every domain cell on every day (int16 cm, positive down), the daily KHG rain and ET, and the
   per-cell inputs (surface, peat depth, managed land, the level of the leaky canal in the cell with blocks included, canal length and
   class, sub-KHG). Asking for it changes no other output (`tests/test_model.py::test_daily_output_matches_the_run_and_changes_nothing_else`).
2. **Predictors** (`features.py`, versioned by `FEATURE_VERSION`):
   - per cell: distance to the nearest canal, its water level below the land and class, the cell's height above that water, canal
     density within 1 km, canal length in the cell, peat depth, managed land, distance to the KHG edge, height above the KHG's 5th
     percentile and above the 2 km neighbourhood mean (position on the dome);
   - per day: exponentially weighted sums of rain minus ET with time constants of 3, 10, 30, 90 and 180 days, rain over 7/30/90 days,
     mean ET over 30 days, rain minus ET since the start, day of year. The weighted sums are the basis functions of a linear groundwater
     response (Pastas, Collenteur et al. 2019, doi:10.1111/gwat.12925); the learner combines them per cell.
   Blocks enter only through the canal level of the cells on their reach, as in the model (D29), so the emulator needs no block
   positions.
3. **Learner** (`fit.py`): gradient-boosted trees (LightGBM, absolute-error loss) on a random sample of cells × every day after a 90-day
   spin-up. Backends are pluggable (`BACKENDS`).
4. **Saved emulator**: a folder with the learner and `meta.json` (backend, feature version and names, training runs, sample, feature
   importance). Loading refuses an emulator built with other predictors.

## Commands

```
python -m repeat_neraca.emulator pilot --khg 15.05-07-10.01 --train-year 2019 --train-label p90 --test-year 2017 --test-label median \
    --member tengah --out docs/reports/emulator_pilot
python -m repeat_neraca.emulator train --runs <run dir>... --out <dir>
python -m repeat_neraca.emulator score --emulator <dir> --runs <run dir>...
python -m repeat_neraca.emulator predict --emulator <dir> --like <run dir> [--blocks <blk run dir>] --forcing <csv: date,P_mm,ET_mm> \
    --from 2026-07-01 --to 2026-09-30 --out <prefix>      # <prefix>_mean_depth_cm.tif, <prefix>_days_deeper_40cm.tif
```

## Checks (the pilot)

Each is scored on the dry season (June–September), emulator against the model, on cells not used for training:

1. **Same year, other cells**: does it reproduce the run it learned from?
2. **Other year**: trained on one year, scored on another (a different weather record).
3. **Unseen sub-KHG**: trained on half of the sub-KHG, scored on the other half (a step towards KHG it has never seen).
4. **Block effect**: days deeper than 40 cm saved by the blocks per cell, model against emulator, by distance to the raised canals.

Reported: daily MAE, RMSE, bias and R²; per-cell days deeper than 40 cm; the KHG-wide daily share deeper than 40 cm.

## Limits

- Weather is the KHG mean per day (the model spreads dekad totals evenly over their days), so spatial differences come only from the
  per-cell inputs.
- Same set-up only: an emulator trained on D30 `tengah` runs answers for that set-up. Other canal members, peat tables or DEMs are
  either predictors (canal level already is) or need their own training runs.
- No mass balance: check against full runs on a sample whenever the emulator is used for a new KHG or set-up.
- Cells far outside the training range (canal levels, peat depth, height above the canal) should be flagged, not answered silently
  (not built yet).

## How to improve it (in order)

1. More training runs: the three model-set KHG (Sugihan 16.02.01, Mendahara, Pulau Padang) × four model years × base and blocks × the
   three canal members (about 72 runs, 20–30 hours on the laptop; on the DTI server for the national set).
2. Score on a KHG left out entirely (train on two, test on the third).
3. Weather per place instead of the KHG mean, if the model gets it.
4. A response-function backend (one impulse response per cell class) next to the trees, compared on the same checks.
5. An out-of-range flag and an uncertainty band (quantile loss, or the spread of the three canal members).
6. Serve it: a small API or precomputed tiles for the dashboard and LH-KHG.

## Pilot results

Mendahara–Batanghari (15.05-07-10.01), D30 `tengah` canal levels, no managed hold, 100 m grid. Trained on 2019 (the 1-in-10 dry
year) with and without blocks: 4,000 cells per run × 244 days = 1.95 million rows, 91 s. Scored on 20,000 other cells, June–September
(`docs/reports/emulator_pilot/`: `scores.csv`, `pilot.json`, `block_effect_by_distance_<year>.csv`, the saved emulator).

| check | daily MAE (cm) | daily RMSE (cm) | bias (cm) | R² | days > 40 cm per cell: error / model mean / emulator mean | KHG share > 40 cm, worst day error |
|---|---|---|---|---|---|---|
| 2019, other cells | 3.1 | 5.1 | −0.2 | 0.95 | 5.6 / 60.3 / 61.6 | 3.4 points |
| 2017 (unseen year, median) | 2.8 | 4.4 | −1.0 | 0.94 | 3.8 / 17.9 / 17.0 | 2.9 points |
| unseen sub-KHG (14 of 28 held out), 2019 | 3.9 | 7.4 | −0.4 | 0.90 | 6.7 / 66.0 / 67.2 | 2.9 points |
| unseen sub-KHG, 2017 | 3.3 | 5.7 | −1.0 | 0.90 | 4.4 / 21.2 / 20.3 | 3.5 points |

Block effect (days deeper than 40 cm saved per cell, by distance to the 622 canal cells the blocks raised):

| distance | 2019 model | 2019 emulator | 2017 model | 2017 emulator |
|---|---|---|---|---|
| 0–100 m | 32.0 | 24.5 | 22.8 | 18.8 |
| 100–200 m | 5.2 | 1.5 | 2.5 | 0.0 |
| 200–500 m | 0.9 | 0.3 | 0.4 | 0.0 |
| > 500 m | 0 | 0 | 0 | 0 |

Correlation of per-cell days saved, model against emulator: 0.88 in both years.

Reading: the emulator reproduces the model's water table to about 3 cm a day on average, also in a year and in sub-KHG it did not see,
and the KHG-wide share deeper than 40 cm to within 3.5 percentage points on any day. The block effect has the right shape but is too
small: about 20–25% short next to the canal and most of it missed at 100–200 m. Blocks change the canal level of 622 cells, a small
share of the training rows. Next fixes, in order: weight training rows near raised canals (or sample them more); add the canal rise
relative to the unblocked level as a predictor; train on block-minus-base differences as a second target.

### v2 (`FEATURE_VERSION = 2`, `docs/reports/emulator_pilot_v2/`)

Changes: three predictors for blocks (raise of the nearest canal above its unblocked level, distance to a raised canal, mean raise
within 500 m); 4,000 extra training cells per run within 500 m of raised canals; base and block runs share their training cells.
3.9 million rows, 153 s.

| check | daily MAE (cm) v1 → v2 | R² v2 | days > 40 cm: model / emulator v2 |
|---|---|---|---|
| 2019, other cells | 3.1 → 3.0 | 0.95 | 60.3 / 61.6 |
| 2017 (unseen year) | 2.8 → 2.7 | 0.94 | 17.9 / 17.2 |
| unseen sub-KHG, 2019 | 3.9 → 3.8 | 0.90 | 66.0 / 67.2 |
| unseen sub-KHG, 2017 | 3.3 → 3.2 | 0.90 | 21.2 / 20.2 |

Days deeper than 40 cm saved by the blocks, model / v2 (v1):

| distance | 2019 | 2017 (unseen year) |
|---|---|---|
| 0–100 m | 32.0 / 29.2 (24.5) | 22.8 / 21.2 (18.8) |
| 100–200 m | 5.2 / 3.8 (1.5) | 2.5 / 1.8 (0.0) |
| 200–500 m | 0.9 / 0.5 (0.3) | 0.4 / 0.5 (0.0) |
| 500–1,000 m | 0.0 / 0.2 (0.0) | 0.0 / 0.2 (0.0) |
| 1–2 km | 0.0 / 0.1 (0.0) | 0.0 / 0.1 (0.0) |

Per-cell correlation of days saved: 0.88 → 0.94 (2019), 0.88 → 0.91 (2017). Mean days saved within 3 km: 2019 model 1.88, v2 1.72
(v1 1.31); 2017 model 1.28, v2 1.23 (v1 0.94).

Reading: the block effect is now within about 10% next to the canal and about three-quarters right at 100–200 m, also in the unseen
year. A small spurious effect (0.1–0.2 days) appears 0.5–2 km away, where the model has none. Next: cap the raise predictors' reach
(e.g. zero beyond 1 km) or constrain the block effect to fall with distance; then more KHG and years.

### v3 (`FEATURE_VERSION = 3`, `docs/reports/emulator_pilot_v3/`)

Change: the block predictors stop at `BLOCK_REACH_M` = 1 km (nearest-canal raise set to 0 for cells more than 1 km from a canal,
distance to a raised canal capped at 1 km). Water table as v2 (daily MAE 3.0 / 2.7 / 3.8 / 3.3 cm; R² 0.90–0.95).

| distance | 2019 model / v3 (v2) | 2017 model / v3 (v2) |
|---|---|---|
| 0–100 m | 32.0 / 29.3 (29.2) | 22.8 / 20.4 (21.2) |
| 100–200 m | 5.2 / 3.6 (3.8) | 2.5 / 1.1 (1.8) |
| 200–500 m | 0.9 / 0.5 (0.5) | 0.4 / 0.4 (0.5) |
| 500–1,000 m | 0.0 / 0.1 (0.2) | 0.0 / 0.1 (0.2) |
| > 1 km | 0 / 0.0 (0.1) | 0 / 0.0 (0.1) |

Per-cell correlation of days saved 0.95 (2019), 0.91 (2017). The spurious far effect is gone beyond 1 km and halved at 0.5–1 km, at
the cost of some effect at 100–200 m in 2017. Kept as the current version.

