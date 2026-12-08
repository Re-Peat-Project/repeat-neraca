# Emulator: run log

What was done, in order, with the commands, outputs and decisions, so the work can be followed and repeated. Method and results for
the paper: `docs/emulator-method.md`. Code guide: `src/repeat_neraca/emulator/README.md`. Update this log at every step; numbers
come from the files named, never from memory.

Environment (git-bash, from `repeat-neraca/`):

```
export REPEAT_KHG=D:/Github/_repeat-project/_khg REPEAT_DATA=D:/Github/_repeat-project/_data REPEAT_HUB=D:/Github/_repeat-project/re-peat \
       REPEAT_WORK=D:/Github/_repeat-project/re-peat/reports SITMAT_PROCESSED=D:/Github/_repeat-project/repeat-sitmat/sitmat_out/processed \
       EE_PROJECT=ee-danylaksono
PY="env -u PYTHONPATH ../.venv/Scripts/python.exe -W ignore -u"
```

All work runs on the project owner's laptop (16 GB); the DTI server is not expected soon (owner, 2026-12-03). Long jobs run in the
background with logs in the Hermes scratch folder (`C:/Users/danyl/AppData/Local/hermes/cache/scratch/`); nothing is committed.

---

## 2026-12-03

### 1. Daily output from the model

- `repeat-neraca-model --save-daily` writes `model_daily.npz` per run (`model.py: save_daily`, `simulate.run(daily=True)`); also
  `scripts/run_model_years.py --save-daily`. Test: `tests/test_model.py::test_daily_output_matches_the_run_and_changes_nothing_else`.

### 2. Pilot v1–v3 (Mendahara, 2019 → 2017)

- Runs: `run_model_years.py --canal-member tengah --save-daily --job 15.05-07-10.01:2019=p90,2017=median` (4 runs, 5–69 min).
- `python -m repeat_neraca.emulator pilot ...` → `docs/reports/emulator_pilot{,_v2,_v3}/`.
- v1: water table good, block effect too weak. v2: block-raise predictors + extra cells near raised canals. v3: block predictors cut
  at 1 km (spurious far effect).

### 3. Training runs for three KHG × four MCWD years

- `run_model_years.py --workers 2 --canal-member tengah --save-daily --force --job 16.02.01:2015=terburuk,2019=p90,2008=median,2016=basah
  --job 14.10.01:2005=terburuk,2019=p90,2013=median,2022=basah --job 15.05-07-10.01:2015=terburuk,2009=basah --season 14.10.01:02-01,09-30`
  (20 runs, 3–13 min).

### 4. E4 (El Niño) and E5 (unseen KHG), v3

- `experiment` command → `docs/reports/emulator_elnino_v3/`, `emulator_unseen_khg_v3/`.

### 5. External review → v4

- Review note: `research_notes/emulator_prior_work.md` (prior work, six gaps); overlap check `scripts/check_emulator_score_overlap.py`
  (4.1% of water-table and 14–15% of near-block score cells were training cells).
- v4 changes: training cells excluded from scores; separate effect learner; monotone constraints (Huber loss, since LightGBM refuses
  monotone with L1); `layout.py` (new layouts without a model run, reproduces the model's canal levels exactly at 3 KHG); weather must
  start 1 November; linear and climatology references; per-cell NSE.
- Half layouts (E6): `scripts/emulator_half_layout.py --khg 16.02.01 15.05-07-10.01 14.10.01` → `<KHG>/03_neraca/inputs/emulator/
  sekat_reach_half50.gpkg`; runs `run_model_years.py ... --job <k>:2019=p90 --layout-tag half50 --blocks-layout <k>:<gpkg>`.
- Bug found: `model.source` split `D:/...gpkg:layer` at the drive colon; fixed (rpartition when the path does not exist). The first
  attempt was killed; it had already failed safely and restored the forcing.
- All checks: `bash scripts/emulator_checks_v4.sh` → `docs/reports/emulator_{pilot,elnino,unseen_khg,unseen_layout}_v4/`.
- First v4 run (`*_v4a`, superseded): the effect learner used every near-block cell at Sugihan and Pulau Padang, so none were left to
  score. Fix: at most half of each KHG's near-block cells are used for training (effect and extra depth cells). Rerun → `*_v4`.

### 6. Figures of emulator against model

- `scripts/emulator_maps.py --emulator docs/reports/emulator_unseen_layout_v4/emulator --base <2019 base run> --layout-run <2019 half50
  run>` → `docs/figures/emulator_maps_15.05-07-10.01_half50.png` (predictions cached next to it, `.pred.npz`).

### 7. Sampling more training KHG (laptop-only plan)

- `scripts/emulator_khg_sample.py describe` → `docs/reports/emulator_khg/khg_features.csv`: 93 local KHG can run the model (corrected
  DeltaDTM, boundary, canals, repeat-pump `sekat_reach`); 35 more local folders lack a block layout. About an hour (licence overlay).
- `scripts/emulator_khg_sample.py pick --n 8` (coverage method, ≥ 50 km², ≥ 10 blocks, ≤ 250,000 cells) → `khg_pick.csv`. A first
  try with farthest-point picks chose 16–21 km² KHG with 2–6 blocks; dropped.
- `scripts/emulator_khg_figures.py` → `docs/figures/emulator_khg_map.png`, `emulator_khg_coverage.png` (Esri grey basemap; CartoDB
  now needs a key).
- Runs, 8 KHG × calendar years `2015=elnino,2019=kering,2017=sedang,2010=basah` × base/blk: `run_model_years.py --workers 2
  --canal-member tengah --save-daily --job 61.09.02:$Y ... --job 62.01.01:$Y` (64 runs, 0.3–0.9 min each).
- E5b, 10 training KHG, Pulau Padang held out: `bash scripts/emulator_check_unseen_khg11.sh` →
  `docs/reports/emulator_unseen_khg_v4_11khg/`; chart `scripts/emulator_compare_unseen.py` → `docs/figures/emulator_unseen_khg_2_vs_10.png`.
  Small gain; Pulau Padang is 4.32 feature units from its nearest training KHG.

### 8. Three Riau–Jambi KHG near Pulau Padang, and leave-one-KHG-out (done 2026-12-04 07:25)

- Picked as Pulau Padang's nearest eligible KHG: 14.02-04.01 Gaung–Batangtuaka (1.57), 15-16.01 Air Hitam Laut–Buntu Kecil (2.27),
  14.10.03 Pulau Tebing Tinggi (2.31).
- Runs: `run_model_years.py --workers 2 --canal-member tengah --save-daily --job 14.02-04.01:$Y --job 14.10.03:$Y --job 15-16.01:$Y`
  (24 runs, 1.9–6.8 min, all done; forcing restored).
- E5c: `bash scripts/emulator_check_lokho.sh` → `docs/reports/emulator_lokho_v4/<test KHG>/`. Each of 14.10.01 Pulau Padang (1.57 from
  the other 13), 62.02.02 Mentaya (1.72), 62.03.02 Kapuas–Murui (2.83), 91.16.10 Alekikosi (4.36) is predicted by an emulator trained
  on the other 13 KHG; 1,500 random + 1,500 near-block cells per KHG, 4,000 effect cells, every third day (smaller than E5b's
  2,000/2,000/6,000, to fit ~100 runs in memory). Started 2026-12-03 evening; logs `lokho_<KHG>.log`.
- Then: `$PY scripts/emulator_flag_chart.py` → `docs/figures/emulator_flag_distance.png`, `docs/reports/emulator_lokho_v4/summary.csv`
  (error against distance to the nearest training KHG, for E5, E5b, E5c), and write the results into the method record (7.5).
- Results (method record 7.6): the four tests took 25–42 min each (training 744–804 s on 104 runs). Pulau Padang improved with the
  similar KHG (MAE 4.3 cm, block effect ratio 1.10). The block effect transfers to every unseen KHG (ratio 1.01–1.11). The water table
  fails on the two high, sparsely canalled domes, Kapuas–Murui (9.0 cm, R² 0.36) and Alekikosi (7.1 cm, 0.59); unweighted feature
  distance does not predict this.
- Next options: a feature-weighted out-of-range flag (area of applicability); training KHG with high relief and few canals; more
  held-out KHG.

### 9. High, sparsely canalled domes; area-of-applicability flag (done 2026-12-04 09:12)

- Why: E5c failed on the two high domes with few canals (Kapuas–Murui, Alekikosi). Only 9 of the 93 eligible KHG have relief ≥ 15 m
  and ≤ 8 m/ha of canal; three of them were added: 62.03.01 Kapuas–Mangkutup (776 km², 25 blocks), 61-62.01 Jelai–Bila (315 km², 22),
  61.11.03 Siduk–Rantaupanjang (285 km², 14).
- Runs: `run_model_years.py --workers 2 --canal-member tengah --save-daily --job 62.03.01:$Y --job 61-62.01:$Y --job 61.11.03:$Y`
  (24 runs; log `runs_dome3.log`).
- Flag: `src/repeat_neraca/emulator/aoa.py` (area of applicability, Meyer & Pebesma 2021, cell level: importance-weighted distance of a
  cell's static predictors to the nearest training cell over the mean training distance; threshold = upper whisker of the training
  cells' leave-one-KHG-out values; plus a weather-range check). Check: `$PY scripts/emulator_aoa_check.py` →
  `docs/reports/emulator_lokho_v4/aoa_check.csv`, `docs/figures/emulator_aoa_check.png`.
  - Within the 13-KHG emulators (E5c) the share of cells outside the AOA ranks the error correctly: Mentaya 0.3% (5.4 cm), Pulau Padang
    0.7% (4.3), Alekikosi 20% (7.1), Kapuas–Murui 38% (9.0). The two failures also have weather 1.2 training sd outside the range.
  - Across training sets it is not comparable (thresholds differ: Pulau Padang with 10 KHG had 61% outside but 4.7 cm error).
- Next: E5d, the two failed domes again with 16 training KHG (the 14 + the three domes):
  `ALL="<14 KHG> 62.03.01 61-62.01 61.11.03" TESTS="62.03.02 91.16.10" OUT=docs/reports/emulator_lokho16_v4 bash scripts/emulator_check_lokho.sh`
  (`scripts/emulator_check_lokho.sh` now takes ALL, TESTS, OUT; defaults reproduce E5c), then rerun `emulator_aoa_check.py`.
- Done: 24 dome runs (no failures); E5d 08:15–09:12 (training 858–893 s on 128 runs). Kapuas–Murui 9.0 → 7.1 cm (AOA outside 38% →
  1.6%); Alekikosi 7.1 → 7.0 cm (11% outside). Block effect within ~10% at both. Method record 7.7.
- Open: the AOA misses part of the error (weather 1.05–1.2 sd outside the training range at both domes; fallback peat depth); combine
  AOA share and weather range into one flag; an inputs-only step so the emulator can run on a KHG with no model run (owner's question,
  2026-12-04).

### 10. A KHG with no model run (2026-12-04)

- Question (owner): can the emulator serve a KHG that was never modelled? Before this step `predict` needed a finished model run for the
  per-cell inputs.
- `repeat-neraca-model --inputs-only` (`model.py: save_inputs`, shared `cell_inputs` with `save_daily`): builds the grid, boundary,
  canal levels (D29/D30), managed land as a run would, writes `model_inputs.npz` and stops; no weather, nothing solved. Check: at
  Mendahara, Sugihan and Pulau Padang the 16 per-cell arrays are identical to those in `y2019_p90_free_mtengah_base/model_daily.npz`
  (test folders `zz_inputs_check` removed). `emulator/data.py: load_run` reads either file.
- `emulator weather --khg <code> --year <y> --out <csv>`: CHIRPS/MOD16 from 1 November before <y>; fetches from Earth Engine only if the
  KHG has no forcing files (never overwrites). Ngirawan–Sembilang 2019: 334 days, 2,507 mm rain, 1,386 mm ET, 53 s.
- `emulator predict --layout pump` uses the KHG's repeat-pump layout.
- `scripts/emulator_new_khg.py --khg <code> --year <y> --emulator <dir>`: the three steps in one go → `docs/reports/emulator_new_khg/<code>/`.
- Final emulator for use: all 17 KHG (139 runs), `emulator train ... --cells 1500 --focus 1500 --effect-cells 4000 --day-step 3 --out
  docs/reports/emulator_final_v4_17khg/emulator` (log `train_final.log`).
- Demonstration and check: 16.06-07.02 Ngirawan–Sembilang (734 km², 46 blocks, never modelled), 2019; afterwards one real model run
  pair for the same year to score the no-run prediction.
- Result (`docs/reports/emulator_new_khg/16.06-07.02/`, `y2019_summary.json`, `score/`): inputs 10 s, weather 4 s (53 s on the first
  fetch), prediction 208 s without and 410 s with blocks. Scored against the model run afterwards (`run_model_years.py --job
  16.06-07.02:2019=kering`, 1.8 + 1.7 min; forcing restored): daily MAE 4.5 cm, R² 0.92, per-cell NSE 0.94, bias +1.1 cm; days deeper
  than 40 cm 53.8 against 50.7 (per-cell error 8.6); linear reference 11.6 cm. Block effect: days saved 0.45 against 0.46 KHG-wide,
  per-cell r 0.93; 0–100 m 14.3 against 15.9 days, 100–200 m 3.1 against 2.9.
- Speed problem: here the model itself (1.8 min) is faster than the emulator (3.5–7 min). Prediction builds the predictors for all
  70,807 cells × 122 days in pandas and the block run predicts the baseline again. To do: vectorise the feature step, reuse the baseline
  prediction for the block scenario, allow predicting a subset of days.

### 11. Speed-up and a seasonal outlook (2026-12-05)

- Profiling (`scratch/prof_predict.py`, Ngirawan–Sembilang, 70,807 cells × 20 days): loading the emulator 7.9 s, predictors 0.4 s,
  trees 38 s. The earlier guess that predictor building was slow was wrong; the trees are the cost.
- Changes: prediction uses all cores (`fit.PREDICT_THREADS`, env `EMULATOR_THREADS`; 4 → 16 threads: 19.1 → 6.2 s); `predict_layout(...,
  base_pred=)` reuses the baseline prediction; `predict --layout` writes both scenarios and `_days_saved.tif` in one call;
  `train --fast` (`fit.FAST_PARAMS`: 150 rounds, learning rate 0.2, 63 leaves). lleaves (compiled trees) was tried and removed: it
  needs an older llvmlite than numba's.
- Ngirawan–Sembilang 2019, both scenarios, 122 days × 70,807 cells: 618 s before; 83 s default model; 13 s fast model
  (`docs/reports/emulator_final_v4_17khg_fast/emulator`, trained on the same 139 runs). Fast model against the model run: MAE 4.7 cm
  (default 4.5), R² 0.92, n40 54.4 against 50.7 (default 53.8), days saved 0.51 against 0.46 (default 0.45), per-cell r 0.92.
- Seasonal outlook: `scripts/emulator_seasonal.py --khg 16.06-07.02 --season 2027 --emulator <fast>` → `docs/reports/emulator_seasonal/
  16.06-07.02/` (`monthly_scaling.csv`, `traces.csv.gz`, `summary.json`, `outlook.png`). Weather: ERA5 (Open-Meteo archive) 1 Nov 2026
  to yesterday, since CHIRPS/MOD16 for November 2026 are not yet in Earth Engine (checked: zero coverage); ECMWF seasonal 51 members
  (Open-Meteo, max 217 days, to 10 July 2027); after that each year 2008–2025 of CHIRPS/MOD16 (`scratch/seasonal/hist`, 645 dekads
  each, fetched to scratch so the KHG's shared forcing files stay untouched): 918 traces. Monthly scaling ERA5→CHIRPS 0.83–1.42,
  ET0→MOD16 1.02–1.14. Dekad means as in training. 2,000 random cells, 1 March–30 September, ~1.2 s per trace.
- Result (made 2026-12-06, 1,110 s): June–September mean share of the KHG deeper than 40 cm p10/p50/p90 7.7% / 13.1% / 35.4%; days
  with more than half the KHG deeper than 40 cm p50 0, p90 42; chance of more than 30 such days 16%. The spread comes almost entirely
  from the historical tail: forecast part (to 10 July) 7.1–9.3%, tail part 7.5–48%; by tail year, August–September from 6% (2022) to
  70% (2015). Blocks change the KHG-wide share by 0.07 points (46 blocks on 734 km²): the outlook should report cells near blocks.
- Reading: in December the forecast only says the KHG enters the dry season wet; the dry-season outcome depends on July–September
  weather beyond the forecast. Useful forecasts start in May–July (they then cover the whole dry season). Possible refinement: weight
  the historical years by the ENSO forecast (the SEAS5 Niño 3.4 outlook).
- `--replot` redraws `outlook.png` from the saved traces.

---

## Training-run inventory (`model_daily.npz`, set-up DeltaDTM, `tropical-large`, D30 member `tengah`, no managed hold)

139 runs (about 1.8 GB), under `<KHG>/03_neraca/deltadtm/runs/model/<run>/`:

| KHG | years (label) | runs | note |
|---|---|---|---|
| 16.02.01 Sugihan–Lumpur | 2016 basah, 2008 median, 2019 p90, 2015 terburuk | 8 + 1 half50 | 200 m grid |
| 15.05-07-10.01 Mendahara–Batanghari | 2009 basah, 2017 median, 2019 p90, 2015 terburuk | 8 + 1 half50 | |
| 14.10.01 Pulau Padang | 2022 basah, 2013 median, 2019 p90, 2005 terburuk | 8 + 1 half50 | season 02-01,09-30 |
| 61.09.02, 62.03.02, 62.02.02, 91.16.10, 61.05.10, 61.04.15, 61.01.08, 62.01.01 | 2010 basah, 2017 sedang, 2019 kering, 2015 elnino | 8 each | sampled (step 7) |
| 14.02-04.01, 14.10.03, 15-16.01 | same calendar years | 8 each | near Pulau Padang (step 8) |
| 62.03.01, 61-62.01, 61.11.03 | same calendar years | 8 each | high, sparsely canalled domes (step 9) |

Run names: `y<year>_<label>_free_mtengah_{base,blk,blkhalf50}`. Globs for training must end in `_base` / `_blk` so the half layouts
stay out unless wanted.

## Pitfalls met

- Killing `run_model_years.py` can skip its restore of the shared forcing: look for `<KHG>/03_neraca/inputs/_model_forcing_kept` and
  restore from it. While a KHG is running the folder exists normally.
- Background jobs that pipe through `tail` show nothing until the end; send output to a log file.
- `write_file` refuses to overwrite a file read with pagination; move the old file aside and write anew.
- Pyright warnings about missing numpy/pandas/matplotlib imports are an editor setting (it does not use the project `.venv`), not
  errors.
