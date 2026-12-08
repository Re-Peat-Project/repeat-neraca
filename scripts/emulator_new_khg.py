#!/usr/bin/env python3
"""The emulator on a KHG with no model run: inputs only (seconds), weather (Earth Engine when the KHG has none), prediction.

  python scripts/emulator_new_khg.py --khg 16.06-07.02 --year 2019 --emulator docs/reports/emulator_final_v4_17khg/emulator \
      [--from 2019-06-01 --to 2019-09-30] [--member tengah] [--out docs/reports/emulator_new_khg]

Steps:
1. `repeat-neraca-model --inputs-only` with the set-up of the training runs (scripts/run_model_years.py: same peat table, D30 canal
   member, no managed hold, same grid size rule) -> `<KHG>/03_neraca/<dem>/runs/model/inputs_m<member>/model_inputs.npz`.
   Nothing is solved; the per-cell inputs are identical to a model run's (checked at three KHG).
2. Daily rain and ET from 1 November before --year (`emulator weather`).
3. `emulator predict --layout pump`: without blocks and with the KHG's repeat-pump layout -> mean depth, days deeper than 40 cm and
   days saved by the blocks (GeoTIFF).
Needs: corrected DeltaDTM, boundary, canals, the repeat-pump layout (for the block scenario), Earth Engine for weather.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_model_years as Y  # noqa: E402

HERE = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--khg", required=True)
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--emulator", required=True)
    ap.add_argument("--from", dest="start", default=None, help="default: 1 June of --year")
    ap.add_argument("--to", dest="end", default=None, help="default: 30 September of --year")
    ap.add_argument("--member", default="tengah", choices=["dangkal", "tengah", "dalam"])
    ap.add_argument("--dem", default="deltadtm")
    ap.add_argument("--out", default=str(HERE / "docs" / "reports" / "emulator_new_khg"))
    a = ap.parse_args()
    start, end = a.start or f"{a.year}-06-01", a.end or f"{a.year}-09-30"
    folder = Path(Y.B.K.folder(a.khg))
    area = Y.B.area_ha(a.khg)
    res = 100 if area is not None and area <= Y.B.AREA_100M_MAX else 200
    run = f"inputs_m{a.member}"
    setup = Y._member(Y._free(Y.SETUP), a.member)
    setup = [x for x in setup if x != "--fetch"]
    t0 = time.time()
    cmd = [*Y.B.exe(), "--khg", a.khg, "--dem", a.dem, "--start", f"{a.year - 1}-11-01", "--end", f"{a.year}-10-01", "--res", str(res),
           "--run", run, *setup, "--inputs-only"]
    r = subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if r.returncode:
        raise SystemExit(r.stdout[-1500:] + r.stderr[-1500:])
    t_in = time.time() - t0
    rd = folder / "03_neraca" / a.dem / "runs" / "model" / run
    out = Path(a.out) / a.khg
    out.mkdir(parents=True, exist_ok=True)
    em = [sys.executable, "-W", "ignore", "-m", "repeat_neraca.emulator"]
    wf = out / f"weather_{a.year}.csv"
    t0 = time.time()
    r = subprocess.run([*em, "weather", "--khg", a.khg, "--year", str(a.year), "--out", str(wf)], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stdout[-1500:] + r.stderr[-1500:])
    t_w = time.time() - t0
    t0 = time.time()
    r = subprocess.run([*em, "predict", "--emulator", a.emulator, "--like", str(rd), "--forcing", str(wf), "--from", start, "--to", end,
                        "--out", str(out / f"y{a.year}"), "--layout", "pump"], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stdout[-1500:] + r.stderr[-1500:])
    msgs, t_p = r.stdout.strip().splitlines(), {"predict": time.time() - t0}
    s = {"khg": folder.name, "year": a.year, "from": start, "to": end, "res_m": res, "inputs": str(rd), "weather": str(wf),
         "seconds": {"inputs": round(t_in, 1), "weather": round(t_w, 1), **{f"predict_{k}": round(v, 1) for k, v in t_p.items()}},
         "predict": msgs}
    (out / f"y{a.year}_summary.json").write_text(json.dumps(s, indent=1), encoding="utf-8")
    print(json.dumps(s, indent=1))


if __name__ == "__main__":
    main()
