#!/usr/bin/env python3
"""How often ICESat-2 crosses the mapped canals: a feasibility count before asking SlideRule for ATL03 photons (D30, next step).

  python scripts/icesat2_canal_crossings.py --khg 14.10.01 --atl08 .../atl08_PulauPadang_2019-2025.gpkg --dtm .../DTM_2mFloat.tif

The cached ATL08 points (100 m segments with ground found, so cloud-free passes) give the beams' ground tracks: per pass (time to the
day) the points are split into beams by their offset across the pass direction, sorted along it and joined where consecutive points
are under 300 m apart. Crossings with the KHG's canals inside the DTM bounds are counted per class and season (dry: June-October).
ATL03 photons at a crossing would give the canal water surface where the canal is wide enough for a few returns (footprint about
11 m, 0.7 m along the track): the count is an upper bound.
"""
import argparse
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from shapely.geometry import LineString, box

from repeat_common import khg as K

HERE = Path(__file__).resolve().parents[1]


def beams(g: gpd.GeoDataFrame) -> list:
    xy = np.c_[g.geometry.x, g.geometry.y]
    c = xy - xy.mean(0)
    u = np.linalg.svd(c, full_matrices=False)[2][0]                  # pass direction
    along, across = c @ u, c @ np.array([-u[1], u[0]])
    o = np.argsort(across)
    cut = np.r_[0, np.where(np.diff(across[o]) > 40)[0] + 1, len(o)]
    lines = []
    for s, e in zip(cut[:-1], cut[1:]):
        idx = o[s:e][np.argsort(along[o[s:e]])]
        brk = np.r_[0, np.where(np.diff(along[idx]) > 300)[0] + 1, len(idx)]
        lines += [LineString(xy[idx[a:b]]) for a, b in zip(brk[:-1], brk[1:]) if b - a >= 2]
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--khg", required=True)
    ap.add_argument("--atl08", required=True)
    ap.add_argument("--dtm", required=True)
    a = ap.parse_args(argv)
    with rasterio.open(a.dtm) as r:
        crs, bnd = r.crs, box(*r.bounds)
    pts = gpd.read_file(a.atl08).to_crs(crs)
    pts = pts[pts.intersects(bnd)]
    pts["day"] = pd.to_datetime(pts.time).dt.strftime("%Y-%m-%d")
    rows = []
    for day, g in pts.groupby("day"):
        for ln in beams(g):
            rows.append({"day": day, "geometry": ln})
    tr = gpd.GeoDataFrame(rows, crs=crs)
    can = gpd.read_file(K.folder(a.khg) / "00_inputs" / "canals.gpkg").to_crs(crs)
    can = can[can.intersects(bnd)]
    x = gpd.overlay(tr, can[["KET_KANAL", "geometry"]], how="intersection", keep_geom_type=False)
    x = x[x.geometry.geom_type.isin(["Point", "MultiPoint"])].explode(index_parts=False)
    x["dry"] = pd.to_datetime(x.day).dt.month.between(6, 10)
    out = x.groupby("KET_KANAL").agg(crossings=("day", "size"), passes=("day", "nunique"), dry=("dry", "sum")).reset_index()
    out.insert(0, "khg", a.khg)
    out["beam_km"] = tr.length.sum() / 1000
    print(f"{a.khg}: {pts.day.nunique()} passes, {len(tr)} beam lines, {tr.length.sum() / 1000:.0f} km over the DTM")
    print(out.to_string(index=False))
    f = HERE / "docs" / "reports" / "icesat2_canal_crossings.csv"
    old = pd.read_csv(f, dtype={"khg": str}) if f.exists() else pd.DataFrame()
    pd.concat([old[old.khg != a.khg] if len(old) else old, out]).to_csv(f, index=False, float_format="%.1f")


if __name__ == "__main__":
    main()
