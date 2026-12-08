#!/usr/bin/env python3
"""Groundwater model in chosen years, without and with the repeat-pump blocks (docs/musim-kemarau.md, "Groundwater model in
the design years").

  python scripts/run_model_years.py --dem deltadtm --workers 2 \
      --job 15.05-07-10.01:2009=basah,2017=median,2019=p90,2015=terburuk --job 16.02.01:...

Set-up: as scripts/run_model_batch.py (D21, D24 canal classes), without the managed-land hold and its supply cap (D28: the
0.4 m hold rested on SiTMAT concession readings, which D27 rules out; --hold-managed restores it), with ET `mod16`
(gap-filled, 2000-2025) instead of `mod16nrt`, since the years go back to 2005. Window: 1 November of the year before to
1 October (exclusive), started saturated in the wet season. Season reported: June-September, or --season-<code> for a KHG
whose dry season falls elsewhere (e.g. 14.10.01:02-01,09-30). Each (KHG, year) runs the baseline and then `--blocks pump`
in one worker. `--fetch` writes the window's forcing into the KHG's shared <KHG>/03_neraca/inputs/model/balance_*_dekad.*,
which other runs (e.g. the 2026 ones) read, so the years of one KHG run one after another (parallel only across KHG), and
those files are copied aside before the first run and put back after the last. Runs: <KHG>/03_neraca/<dem>/runs/model/y<year>_<label>_{base,blk}/.
Resumable: a run with model_report.md is skipped (--force reruns).

Canal basis: with the D24 canal levels (0.80 / 0.32 / 0.24 m) the repeat-pump block levels (median 0.37-0.59 m below the land
at the KHG tried) are mostly deeper than the canal itself, and the model keeps the shallower level, so blocks change nothing.
--canal-basis 1.0 runs baseline and blocks with every canal at 1.0 m, the level repeat-pump computed its blocks on.

Canal member (D30): --canal-member dangkal|tengah|dalam takes the canal levels per class, and a deeper set for canals in managed
licences (--drawdown-managed), from docs/reports/canal_levels_national.csv (scripts/canal_levels_table.py, the 2 m LiDAR sites).
Runs get _m<member>. Without the hold only (not with --hold-managed or --canal-basis).
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_model_batch as B  # noqa: E402

SETUP = [x if x != "mod16nrt" else "mod16" for x in B.SETUP]


def _free(setup: list[str]) -> list[str]:
    """Without the managed-land hold (D28): no --managed-target and no --supply-cap; licensed land is ordinary land whose canals
    drain at the class levels like any other."""
    out, skip = [], 0
    for x in setup:
        if skip:
            skip -= 1
            continue
        if x in ("--managed-target", "--supply-cap"):
            skip = 1
            continue
        out.append(x)
    return out


def _member(setup: list[str], member: str) -> list[str]:
    """SETUP with the canal levels of one member of the national table (D30): --drawdown outside the licences, --drawdown-managed in."""
    import pandas as pd
    t = pd.read_csv(Path(__file__).resolve().parents[1] / "docs" / "reports" / "canal_levels_national.csv")
    s = list(setup)
    s[s.index("--drawdown") + 1] = t[f"drawdown_{member}"].dropna().iloc[0]
    return s + ["--drawdown-managed", t[f"drawdown_managed_{member}"].dropna().iloc[0]]


def one_year(job):
    code, year, label, dem, season, force, basis, nocap, hold, base_only, member, daily, layout = job
    setup = SETUP if basis is None else _basis(basis)
    tag = "" if basis is None else f"_c{basis:g}"
    if not hold:
        setup = _free(setup)
        tag += "_free"
    if member:
        setup = _member(setup, member)
        tag += f"_m{member}"
    if daily:                                   # emulator training data (docs/emulator.md); does not change the other outputs or the run name
        setup = setup + ["--save-daily"]
    if nocap and hold:                          # managed land held at its target all season, no cap on the supply (D22 off)
        i = setup.index("--supply-cap")
        setup = setup[:i] + setup[i + 2:]
        tag += "_nc"
    folder = Path(B.K.folder(code))
    a = B.area_ha(code)
    res = 100 if a is not None and a <= B.AREA_100M_MAX else 200
    out = []
    blk = (f"blk{layout[0]}", ["--blocks", f"{layout[1]}:sekat_reach"]) if layout else ("blk", ["--blocks", "pump"])
    for scen, extra in (("base", []),) if (nocap or base_only) else (("base", []), blk):
        run = f"y{year}_{label}{tag}_{scen}"
        rd = folder / "03_neraca" / dem / "runs" / "model" / run
        if (rd / "model_report.md").exists() and not force:
            out.append((code, run, "skipped (done)", 0.0))
            continue
        cmd = [*B.exe(), "--khg", code, "--dem", dem, "--start", f"{year - 1}-11-01", "--end", f"{year}-10-01", "--res", str(res),
               "--run", run, *setup, *extra] + (["--season", season] if season else [])
        log = folder / "logs" / f"model_{dem}_{run}.log"
        log.parent.mkdir(exist_ok=True)
        t0 = time.time()
        with open(log, "w", encoding="utf-8") as f:
            f.write(" ".join(cmd) + "\n")
            f.flush()
            rc = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, env={**os.environ, "PYTHONIOENCODING": "utf-8"}).returncode
        ok = rc == 0 and (rd / "model_report.md").exists()
        out.append((code, run, "done" if ok else f"failed (exit {rc}, {log.name})", (time.time() - t0) / 60))
        print(code, run, out[-1][2], f"{out[-1][3]:.1f} min", flush=True)
        if not ok:
            break
    return out


def _basis(depth: float) -> list[str]:
    """SETUP with every canal class at `depth` m: the level repeat-pump assumes for an unblocked canal (1.0 m), so that a block
    scenario and its baseline share the basis its block levels (sekat_reach.depth_m) were computed on (D27, open item)."""
    s = list(SETUP)
    s[s.index("--drawdown") + 1] = f"primary={depth:g},secondary={depth:g},tertiary={depth:g}"
    return s


def one_khg(jobs):
    """All years of one KHG, in turn, with the shared forcing files kept aside and restored."""
    folder = Path(B.K.folder(jobs[0][0]))
    inp = folder / "03_neraca" / "inputs" / "model"
    keep = folder / "03_neraca" / "inputs" / "_model_forcing_kept"
    keep.mkdir(parents=True, exist_ok=True)
    before = {f.name for f in inp.glob("balance_*_dekad.*")}
    for f in inp.glob("balance_*_dekad.*"):
        shutil.copy2(f, keep / f.name)
    try:
        return [r for j in jobs for r in one_year(j)]
    finally:
        for f in inp.glob("balance_*_dekad.*"):
            if f.name not in before:
                f.unlink()                    # written by these runs only
        for f in keep.glob("*"):
            shutil.copy2(f, inp / f.name)
        shutil.rmtree(keep)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dem", default="deltadtm")
    ap.add_argument("--job", action="append", required=True, help="<code>:<year>=<label>,<year>=<label>...")
    ap.add_argument("--season", action="append", default=[], help="<code>:<MM-DD>,<MM-DD> (default June-September)")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--base-only", action="store_true", help="baseline runs only, no --blocks pump run")
    ap.add_argument("--hold-managed", action="store_true",
                    help="hold licensed land at 0.4 m with the climate cap (D21/D22), as before D28; default: free (D28), runs get _free")
    ap.add_argument("--no-cap", action="store_true", help="without --supply-cap climate: the supply the model needs to hold the target; runs get _nc")
    ap.add_argument("--canal-basis", type=float, default=None,
                    help="every canal class at this depth (m) in both runs, e.g. 1.0 as repeat-pump assumes; runs get _c<depth>")
    ap.add_argument("--canal-member", choices=["dangkal", "tengah", "dalam"],
                    help="canal levels from the national LiDAR table (D30), with deeper levels in managed licences; runs get _m<member>")
    ap.add_argument("--save-daily", action="store_true", help="also write model_daily.npz per run (emulator training data); "
                    "with --force to add it to runs already done")
    ap.add_argument("--blocks-layout", action="append", default=[], help="<code>:<gpkg>: a block layout (layer sekat_reach, lines with "
                    "depth_m) instead of repeat-pump's; the block run is named _blk<--layout-tag>; the baseline is shared")
    ap.add_argument("--layout-tag", default=None)
    a = ap.parse_args()
    if a.canal_member and (a.hold_managed or a.canal_basis is not None):
        raise SystemExit("--canal-member goes without --hold-managed and --canal-basis")
    seasons = dict(s.split(":", 1) for s in a.season)
    layouts = dict(s.split(":", 1) for s in a.blocks_layout)
    if layouts and not a.layout_tag:
        raise SystemExit("--blocks-layout needs --layout-tag (run name suffix, e.g. half50)")
    jobs = []
    for j in a.job:
        code, ys = j.split(":", 1)
        for y in ys.split(","):
            year, label = y.split("=")
            jobs.append((code, int(year), label, a.dem, seasons.get(code), a.force, a.canal_basis, a.no_cap, a.hold_managed, a.base_only, a.canal_member, a.save_daily,
                         (a.layout_tag, layouts[code]) if code in layouts else None))
    by_khg = {}
    for j in jobs:
        by_khg.setdefault(j[0], []).append(j)
    with ThreadPoolExecutor(a.workers) as ex:
        res = [r for rr in ex.map(one_khg, by_khg.values()) for r in rr]
    for r in res:
        print(*r[:3], f"{r[3]:.1f} min")


if __name__ == "__main__":
    main()
