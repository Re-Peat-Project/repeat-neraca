#!/usr/bin/env python3
"""Photon profiles of ICESat-2 at canal crossings next to the 2 m LiDAR profile along the same beam, for looking at them.

  python scripts/icesat2_canal_examples.py --khg 14.10.01 --dtm .../DTM_2mFloat.tif [--n 12 --cls "Kanal Primer"]

Picks crossings from docs/reports/icesat2_canal_levels_<khg>.csv (at random, seed 0), reads the beam's photons from the tile files,
and plots height against distance along the beam from the crossing, -120 to +120 m, with heights relative to the bank (as icesat2_canal_levels.py: 20th
percentile per 5 m bin 25-60 m either side). The LiDAR profile is shifted by its own bank median, so both are on one axis.
Writes docs/figures/icesat2_canal_examples_<khg>.png.
"""
import argparse
import os
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio

from repeat_common import khg as K

HERE = Path(__file__).resolve().parents[1]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--khg", required=True)
    ap.add_argument("--dtm", required=True)
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--cls", default=None)
    a = ap.parse_args(argv)
    t = pd.read_csv(HERE / "docs" / "reports" / f"icesat2_canal_levels_{a.khg}.csv")
    if a.cls:
        t = t[t["class"] == a.cls]
    t = t.dropna(subset=["lidar_level_m"]).sample(min(a.n, len(t)), random_state=0)
    r = rasterio.open(a.dtm)
    can = gpd.read_file(K.folder(a.khg) / "00_inputs" / "canals.gpkg").to_crs(r.crs)
    from shapely.geometry import box
    can = can[can.intersects(box(*r.bounds))].reset_index(drop=True)
    d = Path(os.environ["REPEAT_DATA"]) / "icesat2" / "atl03_canals" / a.khg
    pt = gpd.points_from_xy(t.x, t.y, crs=r.crs).to_crs(4326)
    cols = 4
    fig, axs = plt.subplots(int(np.ceil(len(t) / cols)), cols, figsize=(13, 2.6 * np.ceil(len(t) / cols)), squeeze=False,
                            sharex=True, gridspec_kw={"hspace": .45, "wspace": .15})
    for ax, (_, c), p4 in zip(axs.flat, t.iterrows(), pt):
        f = d / f"t{np.floor(p4.x / .05) * .05:.2f}_{np.floor(p4.y / .05) * .05:.2f}_2019-2025.parquet"
        g = gpd.read_parquet(f)
        g = g[(pd.to_datetime(g.time).dt.strftime("%Y-%m-%d") == c.day) & (g.rgt == c.rgt) & (g.track == c.track) & (g.pair == c.pair)]
        g = g.to_crs(r.crs)
        xy = np.c_[g.geometry.x, g.geometry.y]
        u = np.linalg.svd(xy - xy.mean(0), full_matrices=False)[2][0]
        s = (xy - np.array([c.x, c.y])) @ u
        dist = np.asarray(g.geometry.distance(can.geometry[int(c.canal)]))
        near = np.abs(s) <= 120
        h = g.height.to_numpy()
        bank = h.min() + 0.0
        good = g.atl03_cnf.to_numpy() >= 3
        bb = [np.percentile(h[good & (s >= b0) & (s < b0 + 5)], 20) for b0 in (*np.arange(-60, -25, 5.0), *np.arange(25, 60, 5.0))
              if (good & (s >= b0) & (s < b0 + 5)).sum() >= 3]
        bank = float(np.median(bb))
        col = np.where(g.atl03_cnf.to_numpy() >= 3, "#1f4e79", "#bbbbbb")
        ax.scatter(s[near], h[near] - bank, s=2, c=col[near], lw=0)
        offs = np.arange(-120, 120.1, 2.0)
        z = np.array([v[0] for v in r.sample([(c.x + o * u[0], c.y + o * u[1]) for o in offs])], float)
        z[(z < -100) | (z == r.nodata)] = np.nan
        dd = np.asarray(gpd.GeoSeries(gpd.points_from_xy(c.x + offs * u[0], c.y + offs * u[1]), crs=r.crs).distance(can.geometry[int(c.canal)]))
        ax.plot(offs, z - np.nanmedian(z[np.abs(offs) >= 25][np.abs(offs[np.abs(offs) >= 25]) <= 60]), color="#b8433a", lw=1)
        ax.plot([c.water_at_m - 2, c.water_at_m + 2], [-c.is2_level_m] * 2, color="#c9a227", lw=3)          # the water cluster taken
        ax.axvspan(-25, 25, color="#eeeeee", zorder=0)
        ax.axvline(0, color="#999", lw=.5, ls="--")
        ax.set_ylim(-3, 3)
        ax.set_title(f"{c['class'].replace('Kanal ', '')}, {c.day}\nICESat-2 {c.is2_level_m:.2f} / LiDAR {c.lidar_level_m:.2f} m", fontsize=7.5, loc="left")
        ax.tick_params(labelsize=6.5)
    for ax in axs.flat[len(t):]:
        ax.axis("off")
    fig.suptitle(f"{a.khg}: foton ICESat-2 ATL03 (biru: keyakinan sedang-tinggi, abu: rendah) dan profil LiDAR 2 m (merah) "
                 "di perpotongan kanal;\n0 = tepi kanal; kuning = muka air yang terbaca; abu-abu = jendela pencarian 25 m", fontsize=9, x=.02, ha="left")
    out = HERE / "docs" / "figures" / f"icesat2_canal_examples_{a.khg}{'_' + a.cls.split()[-1].lower() if a.cls else ''}.png"
    fig.savefig(out, dpi=180, bbox_inches="tight")
    print(out)


if __name__ == "__main__":
    main()
