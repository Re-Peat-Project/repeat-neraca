"""How many of the cells the emulator pilot scores were also training cells? `fit.score` and `fit.score_blocks` do not drop the training
sample, so this rebuilds it (as `fit.sample`: seed 0, random cells plus cells near block-raised canals) and the scored sets (seeds 1 and 2),
and reports the overlap per distance band of the block-effect table.

  python scripts/check_emulator_score_overlap.py --runs <model dir> --year-run y2019_p90_free_mtengah --cells 4000 --focus 4000
      # <model dir>: _khg/<code>_<name>/03_neraca/deltadtm/runs/model; reads <year-run>_base and <year-run>_blk

Pilot setting (docs/reports/emulator_pilot_v3): 4,000 random + 4,000 focus cells.
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd
from scipy import ndimage

from repeat_neraca.emulator import fit as E
from repeat_neraca.emulator.data import load_run, model_cells


def training_cells(base, blk, cells: int, focus: int, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    near = E.focus_cells([base, blk])[base.khg] if focus else None
    ok = model_cells(base)
    idx = rng.choice(np.flatnonzero(ok), min(cells, int(ok.sum())), replace=False)
    if focus:
        f = np.setdiff1d(np.flatnonzero(ok & near), idx)
        idx = np.r_[idx, rng.choice(f, min(focus, f.size), replace=False)]
    out = np.zeros(len(base.cells), bool)
    out[idx] = True
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--runs", required=True)
    p.add_argument("--year-run", required=True)
    p.add_argument("--cells", type=int, default=4000)
    p.add_argument("--focus", type=int, default=4000)
    a = p.parse_args()
    base, blk = load_run(f"{a.runs}/{a.year_run}_base"), load_run(f"{a.runs}/{a.year_run}_blk")
    train = training_cells(base, blk, a.cells, a.focus)

    # the cells score_blocks uses (same selection, seed 2)
    rng = np.random.default_rng(2)
    sel = np.flatnonzero(model_cells(base) & model_cells(blk))
    changed = np.isfinite(base.cells.canal_depth_m.values) & (np.abs(np.nan_to_num(blk.cells.canal_depth_m.values) -
                                                                      np.nan_to_num(base.cells.canal_depth_m.values)) > 1e-3)
    g = np.zeros(base.shape, bool)
    g[base.cells.rows.values[changed], base.cells.cols.values[changed]] = True
    dist = (ndimage.distance_transform_edt(~g) * base.dx)[base.cells.rows.values, base.cells.cols.values]
    near = sel[dist[sel] <= 3000]
    if near.size > 30000:
        near = np.sort(rng.choice(near, 30000, replace=False))
    t = pd.DataFrame({"band": pd.cut(dist[near], [0, 100, 200, 500, 1000, 2000, 3000], include_lowest=True), "train": train[near]})
    by = t.groupby("band", observed=True).train.agg(cells="size", share_training="mean").round(3)
    print("block-effect cells (score_blocks):\n" + by.to_string())

    # the cells score uses (random 20,000, seed 1)
    rng = np.random.default_rng(1)
    s = np.flatnonzero(model_cells(base))
    if s.size > 20000:
        s = rng.choice(s, 20000, replace=False)
    print(f"score cells that were training cells: {train[s].mean():.3f} of {s.size}")


if __name__ == "__main__":
    main()
