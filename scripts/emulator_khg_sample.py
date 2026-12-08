#!/usr/bin/env python3
"""Describe every KHG that can run the groundwater model on this machine by the inputs the emulator learns from, and pick new training
KHG that fill the gaps left by the current ones (docs/emulator-method.md, section "Training KHG").

  python scripts/emulator_khg_sample.py describe          # -> docs/reports/emulator_khg/khg_features.csv
  python scripts/emulator_khg_sample.py pick --n 8        # -> docs/reports/emulator_khg/khg_pick.csv + figures

A KHG is eligible when it has a corrected DeltaDTM (01_dem/.../deltadtm/dtm_smooth.tif), 00_inputs/khg.gpkg and canals.gpkg, and a
repeat-pump GeoPackage with sekat_reach (the block layout). Features, per KHG:
  area_km2, canal density (m/ha) per class and total, share of the KHG within 300 m of a canal, managed-licence share (PBPH, oil palm,
  2025 licences), peat depth (mean of 00_inputs/peat_depth.tif where present), DTM relief (p95 - p5, m) and mean height above the
  nearest canal... approximated by relief per km of half-width, centroid latitude/longitude, planned blocks per 10,000 ha, and the
  estimated grid cells of a model run (100 m up to 250,000 ha, else 200 m).
Picking (default 'coverage'): greedy k-median in the standardised feature space (canal density on a log scale), starting from the
KHG already trained on: each pick most reduces the mean distance of all eligible KHG to their nearest training KHG. KHG whose model
grid exceeds --max-cells (laptop run time), smaller than --min-area or with fewer than --min-blocks planned blocks are not picked.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(os.environ.get("REPEAT_KHG", "D:/Github/_repeat-project/_khg"))
DATA = Path(os.environ.get("REPEAT_DATA", "D:/Github/_repeat-project/_data"))
OUT = Path(__file__).resolve().parents[1] / "docs" / "reports" / "emulator_khg"
TRAINED = ["16.02.01", "15.05-07-10.01", "14.10.01"]
LICENCES = DATA / "landstatus" / "ALL_Updade__IZIN_USAHA__PBPH_Perkebunan_HTRKM_Tambang__2025.gpkg"
FEATURES = ["log_area", "canal_m_per_ha", "primary_share", "near_canal_share", "managed_share", "peat_depth_m", "relief_m", "lat", "lon"]


def dtm_file(kf: Path):
    for p in (kf / "01_dem" / "processed" / "deltadtm" / "dtm_smooth.tif", kf / "01_dem" / "benchmark" / "04_processed" / "deltadtm" / "dtm_smooth.tif"):
        if p.exists():
            return p
    return None


def pump_file(kf: Path):
    import pyogrio
    for f in sorted((kf / "05_pump" / "deltadtm").glob("*.gpkg")):
        if "sekat_reach" in [x[0] for x in pyogrio.list_layers(f)]:
            return f
    return None


def describe_one(kf: Path) -> dict | None:
    import geopandas as gpd
    import rasterio
    from rasterio.enums import Resampling
    dtm, pump = dtm_file(kf), pump_file(kf)
    if dtm is None or pump is None or not (kf / "00_inputs" / "khg.gpkg").exists() or not (kf / "00_inputs" / "canals.gpkg").exists():
        return None
    code = kf.name.split("_")[0]
    khg = gpd.read_file(kf / "00_inputs" / "khg.gpkg")
    eq = khg.to_crs(6933)
    area_ha = float(eq.area.sum() / 1e4)
    ctr = khg.to_crs(4326).union_all().centroid
    utm = khg.estimate_utm_crs()
    poly = khg.to_crs(utm).union_all()
    can = gpd.read_file(kf / "00_inputs" / "canals.gpkg").to_crs(utm)
    can = can[can.intersects(poly)]
    can["geometry"] = can.intersection(poly)
    cls_col = next((c for c in ("KET_KANAL", "ket_kanal", "class", "kelas") if c in can.columns), None)
    cls = can[cls_col].astype(str).str.lower() if cls_col else pd.Series("tersier", index=can.index)
    ln = can.length
    prim = float(ln[cls.str.contains("primer|primary")].sum())
    sec = float(ln[cls.str.contains("sekunder|secondary")].sum())
    tot = float(ln.sum())
    near = float(can.buffer(300).union_all().intersection(poly).area / poly.area) if len(can) else 0.0
    managed = 0.0
    try:
        lic = gpd.read_file(LICENCES, bbox=tuple(khg.to_crs(gpd.read_file(LICENCES, rows=1).crs).total_bounds))
        col = next(c for c in lic.columns if c.upper() == "IZIN_USAHA")
        lic = lic[lic[col].isin(["PBPH", "Perkebunan Kelapa Sawit"])].to_crs(utm)
        if len(lic):
            managed = float(lic.union_all().intersection(poly).area / poly.area)
    except Exception as e:                                            # noqa: BLE001
        print(f"{code}: licences not read ({e})")
    with rasterio.open(dtm) as r:
        f = max(1, int(round(100 / abs(r.res[0]))))
        a = r.read(1, out_shape=(max(1, r.height // f), max(1, r.width // f)), resampling=Resampling.average, masked=True).astype(float)
        v = a.compressed()
        v = v[np.isfinite(v) & (v > -50)]
    relief = float(np.percentile(v, 95) - np.percentile(v, 5)) if v.size > 10 else np.nan
    pd_ = np.nan
    if (kf / "00_inputs" / "peat_depth.tif").exists():
        with rasterio.open(kf / "00_inputs" / "peat_depth.tif") as r:
            f = max(1, int(round(200 / abs(r.res[0]))))
            p = r.read(1, out_shape=(max(1, r.height // f), max(1, r.width // f)), masked=True).astype(float).compressed()
            p = p[np.isfinite(p) & (p > 0) & (p < 2000)]
            if p.size:
                pd_ = float(np.median(p) / (100 if np.median(p) > 20 else 1))      # cm or m
    reach = gpd.read_file(pump, layer="sekat_reach")
    nblk = int(reach["sekat_pro_id"].nunique()) if "sekat_pro_id" in reach.columns else len(reach)
    dx = 100 if area_ha <= 250_000 else 200
    return {"code": code, "folder": kf.name, "area_km2": area_ha / 100, "log_area": np.log10(area_ha / 100),
            "canal_m_per_ha": tot / area_ha, "primary_share": prim / tot if tot else 0.0, "secondary_share": sec / tot if tot else 0.0,
            "near_canal_share": near, "managed_share": managed, "peat_depth_m": pd_, "relief_m": relief, "lat": ctr.y, "lon": ctr.x,
            "blocks": nblk, "blocks_per_10k_ha": nblk / area_ha * 1e4, "grid_m": dx, "cells": area_ha * 1e4 / dx ** 2}


def cmd_describe(a):
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    folders = [p for p in sorted(ROOT.iterdir()) if p.is_dir() and not p.name.startswith("_")]
    for i, kf in enumerate(folders):
        try:
            d = describe_one(kf)
        except Exception as e:                                        # noqa: BLE001
            print(f"{kf.name}: failed ({e})", flush=True)
            continue
        if d:
            rows.append(d)
            print(f"{i + 1}/{len(folders)} {d['code']:18s} {d['area_km2']:8.0f} km2 canal {d['canal_m_per_ha']:5.1f} m/ha "
                  f"managed {d['managed_share']:.2f} relief {d['relief_m']:.1f} m", flush=True)
    t = pd.DataFrame(rows)
    t.to_csv(OUT / "khg_features.csv", index=False, float_format="%.4f")
    print(len(t), "eligible KHG ->", OUT / "khg_features.csv")


def standardised(t: pd.DataFrame) -> np.ndarray:
    x = t[FEATURES].copy()
    x["peat_depth_m"] = x.peat_depth_m.fillna(x.peat_depth_m.median())
    x["canal_m_per_ha"] = np.log1p(x.canal_m_per_ha)                  # density is skewed (0.1 to 130 m/ha)
    return ((x - x.mean()) / x.std()).to_numpy()


def pick(t: pd.DataFrame, n: int, max_cells: float, trained=TRAINED, exclude=(), method="coverage", min_area=50.0, min_blocks=10):
    """Greedy picks. coverage: each pick minimises the mean distance of all eligible KHG to their nearest training KHG (a k-median
    step: representative KHG). farthest: each pick is the KHG farthest from the training set (extremes)."""
    z = standardised(t)
    chosen = [int(np.flatnonzero(t.code == c)[0]) for c in trained if (t.code == c).any()]
    ok = ((t.cells <= max_cells) & (t.area_km2 >= min_area) & (t.blocks >= min_blocks) & ~t.code.isin(list(exclude))).to_numpy()
    dist = np.linalg.norm(z[:, None, :] - z[None, :, :], axis=2)
    out = []
    for _ in range(n):
        cur = dist[:, chosen].min(1)
        if method == "farthest":
            score = np.where(ok, cur, -1.0)
            score[chosen] = -1
            j = int(np.argmax(score))
            val = float(cur[j])
        else:
            cand = np.flatnonzero(ok & ~np.isin(np.arange(len(t)), chosen))
            gain = np.array([np.minimum(cur, dist[:, j]).mean() for j in cand])
            j = int(cand[np.argmin(gain)])
            val = float(cur[j])
        out.append((j, val))
        chosen.append(j)
    return out, z


def cmd_pick(a):
    t = pd.read_csv(OUT / "khg_features.csv", dtype={"code": str})
    sel, z = pick(t, a.n, a.max_cells, exclude=a.exclude, method=a.method, min_area=a.min_area, min_blocks=a.min_blocks)
    p = t.iloc[[j for j, _ in sel]].copy()
    p["gap_distance"] = [d for _, d in sel]
    p["order"] = range(1, len(p) + 1)
    p.to_csv(OUT / "khg_pick.csv", index=False, float_format="%.4f")
    print(p[["order", "code", "folder", "area_km2", "canal_m_per_ha", "primary_share", "managed_share", "peat_depth_m", "relief_m", "lat",
             "blocks", "cells", "gap_distance"]].round(2).to_string(index=False))
    # coverage before / after: mean distance of every eligible KHG to its nearest training KHG
    tr = [int(np.flatnonzero(t.code == c)[0]) for c in TRAINED]
    new = tr + [j for j, _ in sel]
    for lab, s in (("current 3", tr), (f"with {a.n} new", new)):
        d = np.min(np.linalg.norm(z[:, None, :] - z[s][None, :, :], axis=2), axis=1)
        print(f"{lab}: distance to nearest training KHG (standardised) mean {d.mean():.2f}, median {np.median(d):.2f}, "
              f"90th pct {np.percentile(d, 90):.2f}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("describe")
    p = sub.add_parser("pick")
    p.add_argument("--n", type=int, default=8)
    p.add_argument("--max-cells", type=float, default=250_000)
    p.add_argument("--exclude", nargs="*", default=[])
    p.add_argument("--method", choices=["coverage", "farthest"], default="coverage")
    p.add_argument("--min-area", type=float, default=50.0, help="km2")
    p.add_argument("--min-blocks", type=int, default=10)
    a = ap.parse_args()
    cmd_describe(a) if a.cmd == "describe" else cmd_pick(a)


if __name__ == "__main__":
    main()
