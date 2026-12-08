"""python -m repeat_neraca.emulator <command>

  train      --runs <run dir or code:glob>... --out <dir>         depth learner on baselines, effect learner on block pairs
  score      --emulator <dir> --runs <run dir or code:glob>...   emulator against the model, dry season (layout runs from their baseline)
  predict    --emulator <dir> --like <baseline run dir> --forcing <csv date,P_mm,ET_mm> --from YYYY-MM-DD --to YYYY-MM-DD
             --out <prefix> [--layout <gpkg with sekat_reach lines, depth_m>]
                                                                 mean depth and days deeper than 40 cm over the period (GeoTIFF)
  weather    --khg <code> --year <y> --out <csv>               daily rain and ET from 1 November before <y> (for predict)
  pilot      --khg <code> --train-year <y> --train-label <l> --test-year <y> --test-label <l> [--member tengah] --out <dir>
                                                                 E1-E3 of docs/emulator-method.md on one KHG
  experiment --train <runs or code:glob>... --test <runs or code:glob>... --out <dir>
                                                                 E4 (El Nino), E5 (unseen KHG), E6 (unseen layout)
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import fit as E
from .data import Run, load_run, model_cells


def _run_dir(code: str, name: str, dem: str = "deltadtm") -> Path:
    root = Path(os.environ["REPEAT_KHG"])
    k = next(p for p in root.iterdir() if p.is_dir() and p.name.split("_")[0] == code)
    return k / "03_neraca" / dem / "runs" / "model" / name


def _expand(specs: list[str]) -> list[Path]:
    """Run folders from 'code:run_name' or 'code:glob' (e.g. 16.02.01:y2015_*_free_mtengah_*) or plain paths."""
    out = []
    for sp in specs:
        if ":" in sp and not Path(sp).exists():
            code, pat = sp.split(":", 1)
            base = _run_dir(code, "x").parent
            hits = sorted(p for p in base.glob(pat) if (p / "model_daily.npz").exists())
            if not hits:
                raise SystemExit(f"no runs with model_daily.npz for {sp}")
            out += hits
        else:
            out.append(Path(sp))
    return out


def _write_tif(path: Path, run: Run, cell_idx, values):
    import rasterio
    from affine import Affine
    g = np.full(run.shape, -9999.0, np.float32)
    g[run.cells.rows.values[cell_idx], run.cells.cols.values[cell_idx]] = values
    with rasterio.open(path, "w", driver="GTiff", height=run.shape[0], width=run.shape[1], count=1, dtype="float32", crs=run.crs,
                       transform=Affine(*run.transform), nodata=-9999.0, compress="deflate") as d:
        d.write(g, 1)


def with_forcing(run: Run, forcing: pd.DataFrame) -> Run:
    """The run's grid and canals with another weather record (date, P_mm, ET_mm, daily): the target is dropped. The record must start
    on 1 November, like the training runs, which start saturated on that day: the weather predictors (rain minus ET since the start,
    the 180-day weighted sum) are measured from the start of the record."""
    f = forcing.sort_values("date")
    d = pd.DatetimeIndex(f.date)
    if (d[0].month, d[0].day) != (11, 1):
        raise SystemExit(f"the weather record starts on {d[0].date()}: start it on 1 November before the period, as the training runs do")
    if len(d) > 1 and (np.diff(d.values).astype("timedelta64[D]").astype(int) != 1).any():
        raise SystemExit("the weather record must be daily without gaps")
    return Run(run.name + "+forcing", run.khg, d, f.P_mm.values.astype(float), f.ET_mm.values.astype(float),
               np.full((len(d), len(run.cells)), -32768, np.int16), run.cells, run.shape, run.dx, run.transform, run.crs, run.config)


def cmd_predict(a):
    from .layout import apply_layout
    em = E.Emulator.load(a.emulator)
    base = with_forcing(load_run(a.like), pd.read_csv(a.forcing, parse_dates=["date"]))
    days = np.flatnonzero((base.dates >= pd.Timestamp(a.start)) & (base.dates <= pd.Timestamp(a.end)))
    if days.size == 0 or days[0] < E.SPINUP_DAYS:
        raise SystemExit(f"--from must be at least {E.SPINUP_DAYS} days after the start of the weather record (1 November)")
    idx = np.flatnonzero(model_cells(base))
    if a.layout == "pump":                                       # the KHG's repeat-pump layout, as the model's --blocks pump
        from repeat_neraca.model import pump_gpkg
        kf = next(q for q in Path(os.environ["REPEAT_KHG"]).iterdir() if q.is_dir() and q.name.split("_")[0] == base.khg)
        a.layout = str(pump_gpkg(kf, base.config.get("dem", "deltadtm"), "sekat_reach")[0])
    t0 = time.time()
    p0 = em.predict_run(base, days, idx)
    res = [("", p0)]
    if a.layout:                                                 # the layout reuses the baseline prediction
        lay = apply_layout(base, a.layout)
        p1 = em.predict_layout(base, lay, days, idx, base_pred=p0)
        res.append(("_blocks", p1))
        _write_tif(Path(f"{a.out}_days_saved.tif"), base, idx, (p0 > E.THRESHOLD_CM).sum(0) - (p1 > E.THRESHOLD_CM).sum(0))
    for suf, p in res:
        _write_tif(Path(f"{a.out}{suf}_mean_depth_cm.tif"), base, idx, p.mean(0))
        _write_tif(Path(f"{a.out}{suf}_days_deeper_40cm.tif"), base, idx, (p > E.THRESHOLD_CM).sum(0))
        print(f"{'with layout ' + a.layout if suf else 'without blocks'}: {days.size} days, {idx.size} cells, mean depth {p.mean():.1f} cm, "
              f"days deeper than 40 cm {(p > E.THRESHOLD_CM).sum(0).mean():.1f}")
    print(f"{time.time() - t0:.0f} s")


def cmd_weather(a):
    """Daily KHG-mean rain and ET (CHIRPS, MOD16, as in the training runs) for 1 November of the year before --year to 30 September,
    from the KHG's shared forcing files; fetched from Earth Engine only when the KHG has none (an existing file is never overwritten)."""
    from repeat_neraca.model import forcing
    root = Path(os.environ["REPEAT_KHG"])
    kf = next(p for p in root.iterdir() if p.is_dir() and p.name.split("_")[0] == a.khg)
    start, end = f"{a.year - 1}-11-01", f"{a.year}-10-01"
    inp = kf / "03_neraca" / "inputs" / "model"
    have = list(inp.glob("balance_*_dekad.csv")) if inp.exists() else []
    try:
        f = forcing(kf, start, end, "chirps", "mod16", False)
    except SystemExit as e:
        if have:
            raise SystemExit(f"{kf.name} has forcing files that do not cover {start}..{end} ({e}); extend them with "
                             f"scripts/run_model_years.py, which keeps the shared files safe") from e
        f = forcing(kf, start, end, "chirps", "mod16", True)
    out = pd.DataFrame({"date": f.index.date, "P_mm": f.P_mm.values, "ET_mm": f.ET_mm.values})
    out.to_csv(a.out, index=False, float_format="%.4f")
    print(f"{a.out}: {len(out)} days, rain {out.P_mm.sum():.0f} mm, ET {out.ET_mm.sum():.0f} mm")


def _stem(r: Run) -> str:
    return r.name.rpartition("_")[0]


def _scen(r: Run) -> str:
    return r.name.rpartition("_")[2]


def _evaluate(em: E.Emulator, tests: list[Run], pool: list[Run], train: list[Run], out: Path | None, tag_check=None):
    """Score every test run (a layout run from its baseline found in `pool`), the block effect of every (baseline, layout) pair whose
    layout run is a test run, with the linear and climatology baselines (training runs of the same KHG and scenario kind)."""
    by_stem = {}
    for r in pool:
        by_stem.setdefault(_stem(r), {})[_scen(r)] = r
    rows, blocks = [], []
    for r in tests:
        base = None if _scen(r) == "base" else by_stem.get(_stem(r), {}).get("base")
        kind = "base" if _scen(r) == "base" else "blk"
        clim = [t for t in train if t.khg == r.khg and (_scen(t) == "base") == (kind == "base") and t.name != r.name]
        s = E.score(em, r, base=base, clim_runs=clim or None)
        if tag_check:
            s["check"] = tag_check(r)
        rows.append(s)
        print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in s.items()}, flush=True)
        if base is not None:
            sb, by = E.score_blocks(em, base, r)
            if tag_check:
                sb["check"] = tag_check(r)
            blocks.append(sb)
            by.insert(0, "pair", r.name)
            if out is not None:
                by.to_csv(out / f"block_effect_{r.name.replace('/', '_')}.csv", index=False)
            print(sb, "\n", by.to_string(index=False), flush=True)
    if out is not None:
        pd.DataFrame(rows).to_csv(out / "scores.csv", index=False, float_format="%.3f")
        pd.DataFrame(blocks).to_csv(out / "block_scores.csv", index=False, float_format="%.3f")
    return rows, blocks


def cmd_experiment(a):
    """Train on one set of runs, score on another. A test layout run is predicted from its baseline (which may be a training run: its
    cells used for training are left out of the score). For E4 (unseen extreme year), E5 (unseen KHG), E6 (unseen layout)."""
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    train_dirs, test_dirs = _expand(a.train), _expand(a.test)
    overlap = {str(p) for p in train_dirs} & {str(p) for p in test_dirs}
    if overlap:
        raise SystemExit(f"runs in both sets: {sorted(overlap)}")
    train = [load_run(p) for p in train_dirs]
    em = E.train(train, cells_per_run=a.cells, focus_per_run=a.focus, effect_cells=a.effect_cells, day_step=a.day_step,
                 monotone=not a.no_monotone)
    em.save(out / "emulator")
    print("trained on", len(train), "runs:", em.meta["rows_depth"], "depth rows,", em.meta["rows_effect"], "effect rows,",
          em.meta["seconds"], "s", flush=True)
    tests = [load_run(p) for p in test_dirs]
    _evaluate(em, tests, train + tests, train, out)
    (out / "experiment.json").write_text(json.dumps({"train": [str(p) for p in train_dirs], "test": [str(p) for p in test_dirs],
                                                     "emulator": {k: em.meta[k] for k in ("rows_depth", "rows_effect", "seconds",
                                                                                          "importance", "monotone")}},
                                                    indent=1, default=str), encoding="utf-8")


def cmd_pilot(a):
    """E1-E3 on one KHG: train on one year (baseline + blocks), score on other cells of that year, on another year, and on sub-KHG left
    out of training."""
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    m = f"_m{a.member}" if a.member else ""
    runs = {}
    for y, lab in ((a.train_year, a.train_label), (a.test_year, a.test_label)):
        for s in ("base", "blk"):
            runs[(y, s)] = load_run(_run_dir(a.khg, f"y{y}_{lab}_free{m}_{s}"))
            print("loaded", runs[(y, s)].name, runs[(y, s)].depth_cm.shape, flush=True)
    tr, te = a.train_year, a.test_year
    train = [runs[(tr, "base")], runs[(tr, "blk")]]
    em = E.train(train, cells_per_run=a.cells, focus_per_run=a.focus, monotone=not a.no_monotone)
    em.save(out / f"emulator_{a.khg}_{tr}")
    print("trained", em.meta["rows_depth"], "+", em.meta["rows_effect"], "rows in", em.meta["seconds"], "s", flush=True)
    check = lambda r: "same year (other cells)" if str(tr) in r.name.split("/")[1][:6] else "other year"
    rows, blocks = _evaluate(em, list(runs.values()), list(runs.values()), train, out, check)

    units = np.array(sorted(set(runs[(tr, "base")].cells.unit.unique()) - {-1}))
    held = set(np.random.default_rng(3).choice(units, max(1, units.size // 2), replace=False).tolist())
    em2 = E.train(train, cells_per_run=a.cells, focus_per_run=a.focus, monotone=not a.no_monotone, exclude_units=held)
    for key in ((tr, "base"), (te, "base")):
        r = runs[key]
        cells = np.flatnonzero(model_cells(r) & r.cells.unit.isin(held).values)
        s = E.score(em2, r, cells=cells, clim_runs=[runs[(tr, "base")]] if key[0] != tr else None)
        s["check"] = "unseen sub-KHG, " + ("same year" if key[0] == tr else "other year")
        rows.append(s)
        print(s, flush=True)
    pd.DataFrame(rows).to_csv(out / "scores.csv", index=False, float_format="%.3f")
    (out / "pilot.json").write_text(json.dumps({"khg": a.khg, "member": a.member, "train_year": tr, "test_year": te,
                                                "held_out_units": sorted(int(u) for u in held), "blocks": blocks,
                                                "emulator": {k: em.meta[k] for k in ("rows_depth", "rows_effect", "seconds", "importance",
                                                                                     "importance_effect")}},
                                               indent=1, default=str), encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--cells", type=int, default=4000, help="random cells per KHG (depth learner)")
        p.add_argument("--focus", type=int, default=4000, help="extra cells near block-raised canals per KHG (depth learner)")
        p.add_argument("--no-monotone", action="store_true", help="without the monotone constraints of the canal predictors")

    t = sub.add_parser("train")
    t.add_argument("--runs", nargs="+", required=True)
    t.add_argument("--out", required=True)
    t.add_argument("--effect-cells", type=int, default=6000)
    t.add_argument("--day-step", type=int, default=1)
    t.add_argument("--backend", default="lightgbm", choices=sorted(E.BACKENDS))
    t.add_argument("--fast", action="store_true", help="a smaller model for quick prediction: 150 rounds, learning rate 0.2, 63 leaves "
                   "(default 600, 0.05, 127); about 6x fewer tree nodes to evaluate")
    common(t)
    s = sub.add_parser("score")
    s.add_argument("--emulator", required=True)
    s.add_argument("--runs", nargs="+", required=True)
    s.add_argument("--out", default=None)
    p = sub.add_parser("predict")
    p.add_argument("--emulator", required=True)
    p.add_argument("--like", required=True, help="a run folder whose grid, canals and inputs to use: a model run (model_daily.npz) or an inputs-only folder "
                   "(model_inputs.npz, repeat-neraca-model --inputs-only), so a KHG needs no model run")
    p.add_argument("--layout", default=None, help="a block layout: GeoPackage with layer sekat_reach (lines, depth_m), or 'pump' for the KHG's repeat-pump layout")
    p.add_argument("--forcing", required=True)
    p.add_argument("--from", dest="start", required=True)
    p.add_argument("--to", dest="end", required=True)
    p.add_argument("--out", required=True)
    w = sub.add_parser("weather")
    w.add_argument("--khg", required=True)
    w.add_argument("--year", type=int, required=True, help="the dry season's year; the record starts on 1 November before it")
    w.add_argument("--out", required=True)
    q = sub.add_parser("pilot")
    q.add_argument("--khg", required=True)
    q.add_argument("--train-year", type=int, required=True)
    q.add_argument("--train-label", required=True)
    q.add_argument("--test-year", type=int, required=True)
    q.add_argument("--test-label", required=True)
    q.add_argument("--member", default="tengah")
    q.add_argument("--out", required=True)
    common(q)
    x = sub.add_parser("experiment")
    x.add_argument("--train", nargs="+", required=True, help="run folders or code:glob, e.g. 16.02.01:'y20*_free_mtengah_*'")
    x.add_argument("--test", nargs="+", required=True)
    x.add_argument("--effect-cells", type=int, default=6000)
    x.add_argument("--day-step", type=int, default=1, help="learn every n-th day (memory)")
    x.add_argument("--out", required=True)
    common(x)
    a = ap.parse_args(argv)
    if a.cmd == "train":
        em = E.train([load_run(r) for r in _expand(a.runs)], a.backend, a.cells, focus_per_run=a.focus, effect_cells=a.effect_cells,
                     day_step=a.day_step, monotone=not a.no_monotone, params=E.FAST_PARAMS if a.fast else None)
        em.save(a.out)
        print(json.dumps({k: em.meta[k] for k in ("rows_depth", "rows_effect", "seconds", "importance")}, indent=1))
    elif a.cmd == "score":
        em = E.Emulator.load(a.emulator)
        runs = [load_run(r) for r in _expand(a.runs)]
        out = Path(a.out) if a.out else None
        if out:
            out.mkdir(parents=True, exist_ok=True)
        rows, _ = _evaluate(em, runs, runs, [], out)
        print(pd.DataFrame(rows).to_string(index=False))
    elif a.cmd == "predict":
        cmd_predict(a)
    elif a.cmd == "experiment":
        cmd_experiment(a)
    elif a.cmd == "weather":
        cmd_weather(a)
    else:
        cmd_pilot(a)


if __name__ == "__main__":
    main()
