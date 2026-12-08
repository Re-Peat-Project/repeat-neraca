#!/usr/bin/env python3
"""Canal water levels from ICESat-2 ATL03 photons where the beams cross the mapped canals, against the 2 m LiDAR (D30, next step).

  python scripts/icesat2_canal_levels.py fetch   --khg 14.10.01 --dtm .../DTM_2mFloat.tif [--t0 2019-01-01 --t1 2025-12-31]
  python scripts/icesat2_canal_levels.py measure --khg 14.10.01 --dtm .../DTM_2mFloat.tif

fetch: ATL03 photons (signal confidence low and above, any surface type, with their ATL08 class) from SlideRule, only within 60 m of
the KHG's mapped canals inside the DTM bounds (a raster mask sent with each request, so the server drops the rest), in 0.05-degree
tiles, written one GeoParquet per tile under $REPEAT_DATA/icesat2/atl03_canals/<khg>/ (resumable: a tile written is skipped).
Needs SLIDERULE_GITHUB_TOKEN in the environment (a GitHub token; `gh auth token` works), read at run time, never stored.

measure: per beam pass (rgt, day, ground track) and canal crossing (the beam's photons fitted as a line and crossed with the canal),
along the beam from the crossing, medium- and high-confidence photons only:
  water     the lowest flat photon cluster within 25 m (4 m bins with >= 4 photons and an interquartile range <= 0.15 m): open water
            returns a dense flat layer; it must lie DROP (0.15 m) below the bank, as flat open land is
            flat too; a crossing without one is skipped (counted: the detection rate). 25 m allows for map offsets of the canal line;
  bank      per 5 m bin 25-60 m to either side the 20th percentile (the ground under plantation canopy), median of the bins (>= 3);
            the ATL08 ground class was tried first and followed the canopy of acacia stands too often;
  level     bank - water, m below the land.
The LiDAR is read along the same beam line (2 m steps): trough = the lowest 3-cell running median within 25 m, bank = the median
25-60 m either side. Ellipsoid and geoid heights cancel in each difference. Writes docs/reports/icesat2_canal_levels_<khg>.csv.
Over water ATL03 returns the water surface; over a dry or vegetated canal it returns the bed or the vegetation, as the LiDAR does.
"""
import argparse
import os
import sys
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from shapely.geometry import LineString, box

from repeat_common import khg as K

HERE = Path(__file__).resolve().parents[1]
TILE = 0.05
BUF = 60.0
DROP = 0.15            # m: a flat photon cluster counts as canal water only this far below the bank
CLASSES = ["atl08_noise", "atl08_ground", "atl08_canopy", "atl08_top_of_canopy", "atl08_unclassified"]


def data_dir(khg: str) -> Path:
    d = Path(os.environ["REPEAT_DATA"]) / "icesat2" / "atl03_canals" / khg
    d.mkdir(parents=True, exist_ok=True)
    return d


def canals_in(khg: str, dtm: str):
    with rasterio.open(dtm) as r:
        crs, bnd = r.crs, box(*r.bounds)
    c = gpd.read_file(K.folder(khg) / "00_inputs" / "canals.gpkg").to_crs(crs)
    return c[c.intersects(bnd)][["KET_KANAL", "geometry"]].reset_index(drop=True), crs, bnd


def login():
    from sliderule import sliderule
    if not os.environ.get("SLIDERULE_GITHUB_TOKEN"):
        sys.exit("set SLIDERULE_GITHUB_TOKEN (e.g. from `gh auth token`)")
    s = sliderule.create_session(verbose=False)
    s.authenticate()
    if not s.ps_access_token:
        sys.exit("SlideRule login failed")
    setattr(sys.modules["sliderule.sliderule"], "slideruleSession", s)
    if not sliderule.check_version(session=s):
        sys.exit("SlideRule initialisation failed")
    s.throw_exceptions = True
    return sliderule


def fetch(a):
    from sliderule import icesat2
    sr = login()
    can, crs, bnd = canals_in(a.khg, a.dtm)
    zone = gpd.GeoSeries([can.buffer(BUF).union_all()], crs=crs).to_crs(4326).iloc[0]
    x0, y0, x1, y1 = zone.bounds
    out = data_dir(a.khg)
    tiles = [(x, y) for x in np.arange(np.floor(x0 / TILE) * TILE, x1, TILE) for y in np.arange(np.floor(y0 / TILE) * TILE, y1, TILE)]
    print(f"{a.khg}: {len(tiles)} tiles", flush=True)
    for i, (x, y) in enumerate(tiles):
        f = out / f"t{x:.2f}_{y:.2f}_{a.t0[:4]}-{a.t1[:4]}.parquet"
        if f.exists():
            continue
        part = zone.intersection(box(x, y, x + TILE, y + TILE))
        if part.is_empty or part.area < 1e-9:
            continue
        reg = sr.toregion(gpd.GeoDataFrame(geometry=[part], crs=4326), cellsize=0.0002)
        parms = {"poly": sr.toregion(gpd.GeoDataFrame(geometry=[box(*part.bounds)], crs=4326))["poly"], "raster": reg["raster"],
                 "t0": f"{a.t0}T00:00:00Z", "t1": f"{a.t1}T23:59:59Z", "cnf": 1, "srt": -1, "atl08_class": CLASSES}
        t = time.time()
        for k in range(3):
            try:
                g = icesat2.atl03sp(parms)
                break
            except Exception as e:
                print(f"  tile {x:.2f},{y:.2f} try {k + 1}: {str(e)[:160]}", flush=True)
                time.sleep(20)
        else:
            continue
        keep = [c for c in ("rgt", "cycle", "track", "pair", "spot", "height", "atl08_class", "atl03_cnf", "quality_ph", "x_atc",
                            "solar_elevation", "geometry") if c in g.columns]
        g = g[keep].reset_index()
        g.to_parquet(f)
        print(f"  [{i + 1}/{len(tiles)}] {x:.2f},{y:.2f}: {len(g):,} photons, {time.time() - t:.0f} s", flush=True)


def lidar_profile(r, pts):
    z = np.array([v[0] for v in r.sample(pts)], float)
    z[(z < -100) | (z == r.nodata)] = np.nan
    return z


def measure(a):
    can, crs, bnd = canals_in(a.khg, a.dtm)
    files = sorted(data_dir(a.khg).glob("*.parquet"))
    ph = gpd.GeoDataFrame(pd.concat([gpd.read_parquet(f) for f in files], ignore_index=True)).to_crs(crs)
    ph = ph[ph.geometry.within(bnd)]
    ph["day"] = pd.to_datetime(ph["time"]).dt.strftime("%Y-%m-%d")
    sidx = can.sindex
    rows = []
    r = rasterio.open(a.dtm)
    for (day, rgt, track, pair), g in ph.groupby(["day", "rgt", "track", "pair"]):
        if len(g) < 20:
            continue
        xy = np.c_[g.geometry.x, g.geometry.y]
        c0 = xy.mean(0)
        u = np.linalg.svd(xy - c0, full_matrices=False)[2][0]
        al = (xy - c0) @ u
        beam = LineString([c0 + al.min() * u, c0 + al.max() * u])
        h = g["height"].to_numpy()
        cls = g["atl08_class"].to_numpy()
        cnf = g["atl03_cnf"].to_numpy()
        for j in sidx.query(beam, predicate="intersects"):
            hit = beam.intersection(can.geometry[j])
            for p in getattr(hit, "geoms", [hit]):
                if p.geom_type != "Point":
                    continue
                s = (xy - np.array([p.x, p.y])) @ u                                              # along the beam from the crossing
                good = cnf >= 3                                                                  # medium and high confidence
                # water: the lowest flat photon cluster within 25 m of the crossing (4 m bins, >= 4 photons, IQR <= 0.15 m)
                wb = []
                for b0 in np.arange(-25, 25, 4.0):
                    m = good & (s >= b0) & (s < b0 + 4)
                    if m.sum() >= 4:
                        q1, q2, q3 = np.percentile(h[m], [25, 50, 75])
                        if q3 - q1 <= 0.15:
                            wb.append((q2, b0 + 2, int(m.sum())))
                # bank: per 5 m bin 25-60 m either side, the 20th percentile (the ground under canopy), median of the bins
                bb = [np.percentile(h[good & (s >= b0) & (s < b0 + 5)], 20) for b0 in (*np.arange(-60, -25, 5.0), *np.arange(25, 60, 5.0))
                      if (good & (s >= b0) & (s < b0 + 5)).sum() >= 3]
                if len(bb) < 3:
                    continue
                bank = float(np.median(bb))
                wb = [w for w in wb if w[0] <= bank - DROP]          # flat land is flat too: water must lie below the bank
                if not wb:
                    continue
                wl, ws, wn = min(wb)
                # LiDAR along the beam, 2 m steps, the same windows: trough = lowest 3-cell running median within 25 m
                offs = np.arange(-60, 60.1, 2.0)
                z = lidar_profile(r, [(p.x + o * u[0], p.y + o * u[1]) for o in offs])
                zs = pd.Series(z).rolling(3, center=True, min_periods=2).median().to_numpy()
                inner, outer = np.abs(offs) <= 25, np.abs(offs) >= 25
                ok = np.isfinite(zs[inner]).any() and np.isfinite(z[outer]).sum() >= 10
                k = np.nanargmin(np.where(inner, zs, np.nan)) if ok else 0
                rows.append({"day": day, "rgt": rgt, "track": track, "pair": pair, "canal": j, "class": can.KET_KANAL[j],
                             "x": p.x, "y": p.y, "water_bins": len(wb), "water_photons": wn, "water_at_m": ws,
                             "is2_level_m": bank - wl,
                             "lidar_level_m": float(np.nanmedian(z[outer]) - zs[k]) if ok else np.nan,
                             "lidar_trough_at_m": float(offs[k]) if ok else np.nan})
    t = pd.DataFrame(rows)
    t.to_csv(HERE / "docs" / "reports" / f"icesat2_canal_levels_{a.khg}.csv", index=False, float_format="%.3f")
    if t.empty:
        print("no crossings measured")
        return
    t["dry"] = pd.to_datetime(t.day).dt.month.between(6, 10)
    print(f"{len(t)} crossings measured")
    print(t.groupby(["class", "dry"]).agg(n=("day", "size"), icesat2=("is2_level_m", "median"),
                                          lidar=("lidar_level_m", "median")).round(2).to_string())
    ok = t.dropna(subset=["lidar_level_m"])
    e = ok.is2_level_m - ok.lidar_level_m
    print(f"ICESat-2 - LiDAR: median {e.median():+.2f} m, median absolute {e.abs().median():.2f} m, "
          f"Spearman {ok[['is2_level_m', 'lidar_level_m']].corr('spearman').iloc[0, 1]:.2f} (n={len(ok)}); "
          f"water and trough within 6 m of each other: {(abs(ok.water_at_m - ok.lidar_trough_at_m) <= 6).mean():.0%}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for n in ("fetch", "measure"):
        p = sp.add_parser(n)
        p.add_argument("--khg", required=True)
        p.add_argument("--dtm", required=True)
        p.add_argument("--t0", default="2019-01-01")
        p.add_argument("--t1", default="2025-12-31")
    a = ap.parse_args(argv)
    fetch(a) if a.cmd == "fetch" else measure(a)


if __name__ == "__main__":
    main()
