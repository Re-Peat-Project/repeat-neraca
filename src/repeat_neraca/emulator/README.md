# repeat_neraca.emulator

A fast stand-in (emulator) for the groundwater model, trained on the model's own daily output. It gives the water-table depth of any
cell on any date, or the mean depth / days deeper than 40 cm over a dry spell, with or without a block layout, in seconds instead of
the 5–70 minutes of a full model run.

Background, design reasons, pilot results and the improvement list: `repeat-neraca/docs/emulator.md`. Read it first.
Run log (every step, command and decision, in order; training-run inventory; pitfalls): `repeat-neraca/docs/emulator-runlog.md`.
**Add an entry for every step you take.**
Method record for the paper (equations, predictors, sampling, experiments, metrics, results, references): 
`repeat-neraca/docs/emulator-method.md`. **Update it with every version and experiment** (sections 4–7 and the change log), with
numbers taken from the output files, never from memory.
How this fits the dashboards: `repeat-dashboard/docs/ecosystem.md`.

## Ground rules

- It copies the groundwater model, nothing more. The model is not validated against field data (D27), so the emulator is not either.
  Never present its numbers as measured or as more certain than the model.
- An emulator answers only for the set-up it was trained on (DEM, peat table, canal member, managed hold or not). Record the set-up in
  the output folder name and keep runs of different set-ups apart.
- Do not overwrite the shared KHG forcing (`<KHG>/03_neraca/inputs/model/*`); `scripts/run_model_years.py` copies it aside and
  restores it, so run model years through that script.
- Large runs go to the DTI server when available; on the laptop keep to about 4 model runs at a time, run in the background.
- Do not commit unless the project owner asks.

## Files

| file | what it does |
|---|---|
| `data.py` | `load_run(run_dir)` reads `model_daily.npz` (+ `run_config.json`) into a `Run`; `model_cells(run)` = cells learned and scored (free, not edge, not held) |
| `features.py` | predictors. `STATIC` per cell, `DYNAMIC` per day, `FEATURES = STATIC + DYNAMIC`; `EFFECT_FEATURES` for the effect learner; `MONOTONE`, `EFFECT_MONOTONE`; `FEATURE_VERSION`. `unblocked_depth` = canal level without blocks |
| `fit.py` | `train` (depth learner on baselines + effect learner on block pairs + linear reference), `Emulator` (save / load / `predict_run` / `predict_effect` / `predict_layout`), `score`, `score_blocks` (both drop training cells), `BACKENDS` |
| `layout.py` | `apply_layout(base_run, gpkg)`: canal levels of a new `sekat_reach` layout without a model run (D29 rule; reproduces the model exactly) |
| `cli.py` | `python -m repeat_neraca.emulator train | score | predict | pilot` |
| `tests/test_emulator.py` | toy-KHG tests: features, learn-save-reload, version refusal |

## Workflow

Environment (git-bash, from `repeat-neraca/`):

```
export REPEAT_KHG=D:/Github/_repeat-project/_khg REPEAT_DATA=D:/Github/_repeat-project/_data REPEAT_HUB=D:/Github/_repeat-project/re-peat \
       REPEAT_WORK=D:/Github/_repeat-project/re-peat/reports EE_PROJECT=ee-danylaksono
PY="env -u PYTHONPATH ../.venv/Scripts/python.exe -W ignore -u"       # lightgbm is in the root .venv (extra: emulator)
```

1. **Make training runs** (writes `model_daily.npz`, ~40 MB per run at Mendahara; other outputs unchanged):
   ```
   $PY scripts/run_model_years.py --dem deltadtm --workers 1 --canal-member tengah --save-daily \
       --job 15.05-07-10.01:2019=p90,2017=median
   ```
   Runs land in `<KHG>/03_neraca/deltadtm/runs/model/y<year>_<label>_free_m<member>_{base,blk}/`. Add `--force` to add the daily file to
   runs already done. Years per KHG come from `docs/musim-kemarau.md` (wet / median / 1-in-10 / worst).
2. **Check it** on one KHG (same-year, other-year, unseen sub-KHG, block effect):
   ```
   $PY -m repeat_neraca.emulator pilot --khg 15.05-07-10.01 --train-year 2019 --train-label p90 \
       --test-year 2017 --test-label median --member tengah --out docs/reports/emulator_pilot_<tag>
   ```
   Writes `scores.csv`, `pilot.json`, `block_effect_by_distance_<year>.csv` and the saved emulator. Takes ~25 min (scoring dominates).
   Send stdout to a log file; do not pipe it through `tail` in a background job (nothing shows until the end).
3. **Train on more runs** (any KHG, any years of the same set-up):
   ```
   $PY -m repeat_neraca.emulator train --runs <run dir> <run dir> ... --out <emulator dir>
   $PY -m repeat_neraca.emulator score --emulator <emulator dir> --runs <run dir> ...
   ```
4. **Experiment**: train on one set of runs and score on another (`code:glob` picks runs with a daily file). Block pairs
   (`…_base` / `…_blk`) among the test runs are scored for the block effect.
   ```
   # unseen KHG
   $PY -m repeat_neraca.emulator experiment --train "16.02.01:y20*_free_mtengah_*" "15.05-07-10.01:y20*_free_mtengah_*" \
       --test "14.10.01:y20*_free_mtengah_*" --out docs/reports/emulator_unseen_khg_<tag>
   # extreme year (El Nino): train without the worst years, test on them
   $PY -m repeat_neraca.emulator experiment --train "16.02.01:y20*_[bmp]*_free_mtengah_*" ... \
       --test "16.02.01:y2015_terburuk_free_mtengah_*" "15.05-07-10.01:y2015_terburuk_free_mtengah_*" \
       "14.10.01:y2005_terburuk_free_mtengah_*" --out docs/reports/emulator_elnino_<tag>
   ```
   The command refuses a run that is in both sets.
5. **Predict** a period from a weather record (CSV `date,P_mm,ET_mm`, daily, starting at least 90 days before `--from`):
   ```
   $PY -m repeat_neraca.emulator predict --emulator <dir> --like <base run dir> [--blocks <blk run dir>] \
       --forcing weather.csv --from 2026-07-01 --to 2026-09-30 --out <prefix>
   ```
   Gives `<prefix>_mean_depth_cm.tif` and `<prefix>_days_deeper_40cm.tif`. A new block layout = a run (or `Run`) whose
   `canal_depth_m` carries the block levels.

## Changing it

- **New predictor**: add it in `features.py` (`static_features` or `dynamic_features`), list it in `STATIC` / `DYNAMIC`, bump
  `FEATURE_VERSION` with a one-line comment. Saved emulators of older versions then refuse to load; retrain them.
- **New learner**: a class with `fit(x, y)`, `predict(x)`, `save(dir)`, classmethod `load(dir)` (optional `importance()`), registered
  in `fit.BACKENDS`. Compare it with the pilot command on the same runs and report both.
- **New model output needed**: add it to `save_daily` in `repeat_neraca/model.py` (keep the `--save-daily` off-by-default rule and the
  test `test_daily_output_matches_the_run_and_changes_nothing_else`), then read it in `data.load_run`.
- After any change: `env -u PYTHONPATH ../.venv/Scripts/python.exe -m pytest -q -p no:anyio` (all tests), then rerun the pilot into a
  new `docs/reports/emulator_pilot_<tag>/` and add a row to the results in `docs/emulator.md`. Keep earlier pilot folders for comparison.

## Known state (2026-12-03)

- v1 (`docs/reports/emulator_pilot/`, Mendahara, trained on 2019): daily error ~3 cm, R² 0.90–0.95, also for an unseen year and unseen
  sub-KHG; block effect right in shape but 20–25% short at 0–100 m and mostly missed at 100–200 m.
- v2 (`FEATURE_VERSION = 2`, `docs/reports/emulator_pilot_v2/`): adds canal raise above the unblocked level, distance to a raised
  canal, mean raise within 500 m; 4,000 extra training cells near raised canals; base and block runs share training cells.
  Result: daily error 2.7–3.8 cm (R² 0.90–0.95); days saved by blocks within ~10% at 0–100 m and ~75% at 100–200 m, also in the
  unseen year (correlation 0.91–0.94); a spurious 0.1–0.2 days at 0.5–2 km.
- v3 (`FEATURE_VERSION = 3`): block predictors cut off beyond `BLOCK_REACH_M` = 1 km; dry season taken from the run's `season`
  (02-01,09-30 at Pulau Padang). Training runs for all three KHG × wet / median / 1-in-10 / worst year started 2026-12-03.
- Next: unseen-KHG and El Nino (worst-year) experiments; uncertainty and an out-of-range flag. (Sugihan 16.02.01, Pulau Padang 14.10.01), a whole KHG held out, uncertainty and an out-of-range flag.
- v4 (`FEATURE_VERSION = 4`, after an external review, `research_notes/emulator_prior_work.md`):
  - training cells are recorded (`meta.json: train_cells`) and never scored; v1–v3 scores of E1–E4 included some and are superseded;
  - two learners: depth (baselines) and effect (depth saved by a layout, trained on the simulated difference, clipped at 0, zero
    beyond 1 km); monotone constraints on the canal predictors; Huber loss (δ 5 cm) because LightGBM refuses monotone with L1;
  - `predict --layout <gpkg>` scores a new layout with no model run; weather records must start on 1 November;
  - linear and per-cell climatology references and per-cell NSE in every score;
  - all checks in one script: `bash scripts/emulator_checks_v4.sh` (pilot, El Niño, unseen KHG, unseen layout);
  - half layouts for E6: `scripts/emulator_half_layout.py`, then `run_model_years.py --blocks-layout <code>:<gpkg> --layout-tag half50`.
- Pitfalls: killing `run_model_years.py` can skip its restore of the shared forcing; check for `<KHG>/03_neraca/inputs/_model_forcing_kept`
  afterwards and restore from it. Pass layout GeoPackages as `path:sekat_reach`; drive letters are handled (`model.source`).
- v4 results (`docs/reports/emulator_*_v4/`, method section 7.4): known KHG, water table MAE 3–5 cm and the block effect reproduced
  at every distance, also in unseen El Niño years and for an unseen half layout (per-cell r 0.87–0.98); unseen KHG (Pulau Padang)
  weak: MAE up to 6.3 cm and the block effect over-predicted 1.2–1.4×. Per-cell NSE is low in wet/median years. `*_v4a` folders are
  the first v4 run, superseded (no near-block cells left to score at two KHG).
- Next: more and more varied training KHG (server); uncertainty band and out-of-range flag; ensemble over model set-ups.
- More training KHG on the laptop (run log steps 7–8): `scripts/emulator_khg_sample.py describe|pick` (93 eligible KHG, coverage
  picks), `scripts/emulator_khg_figures.py`; 8 sampled + 3 Riau–Jambi KHG run for 2010/2015/2017/2019 (14 KHG, 115 daily runs in
  total). Tests: `scripts/emulator_check_unseen_khg11.sh` (E5b), `scripts/emulator_check_lokho.sh` (E5c leave-one-KHG-out),
  charts `scripts/emulator_compare_unseen.py`, `scripts/emulator_flag_chart.py`.
- **A KHG with no model run** (run log step 10): `repeat-neraca-model ... --inputs-only` writes `model_inputs.npz` (the per-cell inputs,
  identical to a run's; seconds), `emulator weather` gives the weather, `emulator predict --like <inputs folder> --layout pump` predicts.
  `scripts/emulator_new_khg.py` does all three. Still needs the corrected DTM, canals, boundary and (for blocks) the repeat-pump layout;
  report the area-of-applicability share (`aoa.py`) with every prediction.

