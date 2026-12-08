#!/usr/bin/env python3
"""A held-out block layout for the emulator test (docs/emulator-method.md, E6): a random half of repeat-pump's block reaches per KHG.

  python scripts/emulator_half_layout.py --khg 16.02.01 15.05-07-10.01 14.10.01 [--share 0.5] [--seed 0]

Writes <KHG>/03_neraca/inputs/emulator/sekat_reach_half<share*100>.gpkg (layer sekat_reach). Blocks are drawn whole: every reach row
of a chosen block is kept. The model is then run with that layout (scripts/run_model_years.py --blocks-layout) to give the truth the
emulator is scored against.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

import geopandas as gpd
import numpy as np

from repeat_neraca.model import pump_gpkg

ID_FIELDS = ("sekat_pro_id", "sekat_id", "block_id", "id_sekat", "fid_sekat", "sekat_fid")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--khg", nargs="+", required=True)
    ap.add_argument("--dem", default="deltadtm")
    ap.add_argument("--share", type=float, default=0.5)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    root = Path(os.environ["REPEAT_KHG"])
    for code in a.khg:
        kf = next(p for p in root.iterdir() if p.is_dir() and p.name.split("_")[0] == code)
        f, rel = pump_gpkg(kf, a.dem, "sekat_reach")
        g = gpd.read_file(f, layer="sekat_reach")
        idf = next((c for c in ID_FIELDS if c in g.columns), None)
        ids = g[idf].values if idf else np.arange(len(g))
        u = np.unique(ids)
        rng = np.random.default_rng(a.seed)
        keep = set(rng.choice(u, int(round(a.share * u.size)), replace=False).tolist())
        h = g[np.isin(ids, list(keep))]
        out = kf / "03_neraca" / "inputs" / "emulator" / f"sekat_reach_half{int(round(a.share * 100))}.gpkg"
        out.parent.mkdir(parents=True, exist_ok=True)
        h.to_file(out, layer="sekat_reach", driver="GPKG")
        print(f"{code}: {rel} {len(g)} reach rows, {u.size} blocks ({idf or 'row'}); kept {len(keep)} blocks, {len(h)} rows -> {out}")


if __name__ == "__main__":
    main()
