#!/usr/bin/env python3
"""Cross-section profiles of the mapped canals in a 2 m LiDAR DTM, for looking at them: inside and outside the managed licences.

  python scripts/lidar_canal_profiles.py sample --khg 15.05-07-10.01 --dtm .../bhi_2m.tif     # writes docs/reports/lidar_profiles_<khg>.npz
  python scripts/lidar_canal_profiles.py plot                                                  # all cached sites -> docs/figures/

Transects as in check_lidar_canal_levels.py (perpendicular to the canal at 0.3 and 0.7 of a segment, -150 to +150 m every DTM cell),
height relative to the transect's land (its median). For the median profile each transect is centred on its lowest point within
+-10 m of the mapped line (mapping offsets of a few metres would otherwise smear the canal); the examples are not shifted.
"""
import argparse
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
REP, FIG = HERE / "docs" / "reports", HERE / "docs" / "figures"
NAME = {"14.10.01": "Pulau Padang", "14.10.03": "Pulau Tebing Tinggi", "15.05-07-10.01": "Mendahara-Batanghari", "61.02-08.01": "Mempawah-Peniti"}
CLS = {"Kanal Primer": "primer", "Kanal Sekunder": "sekunder", "Kanal Tersier": "tersier"}


def sample(a):
    import geopandas as gpd
    import rasterio
    from shapely.geometry import box
    from repeat_common import khg as K
    r = rasterio.open(a.dtm)
    step = abs(r.res[0])
    offs = np.arange(-150, 150 + step / 2, step)
    canals = gpd.read_file(K.folder(a.khg) / "00_inputs" / "canals.gpkg").to_crs(r.crs)
    canals = canals[canals.intersects(box(*r.bounds)) & (canals.length >= 60)]
    from repeat_neraca.model import MANAGED_LICENCES, licences
    lic = licences(K.folder(a.khg))
    kind = next(c for c in lic.columns if lic[c].astype(str).isin(MANAGED_LICENCES).any())
    lic = lic[lic[kind].astype(str).isin(MANAGED_LICENCES)].to_crs(r.crs)
    mid = gpd.GeoDataFrame(geometry=canals.geometry.interpolate(.5, normalized=True), crs=r.crs)
    inside = gpd.sjoin(mid, lic[["geometry"]], how="left", predicate="within").index_right.notna().groupby(level=0).any()
    canals["zone"] = np.where(inside.reindex(canals.index).to_numpy(), "dalam", "luar")
    out = {"offs": offs}
    for (cls, zone), grp in canals.groupby(["KET_KANAL", "zone"]):
        if cls not in CLS or len(grp) < 20:
            continue
        Z, XY = [], []
        for g in grp.sample(min(a.per_class, len(grp)), random_state=1).geometry:
            for f in (0.3, 0.7):
                p, q = g.interpolate(f, normalized=True), g.interpolate(f + 0.01, normalized=True)
                dx, dy = q.x - p.x, q.y - p.y
                n = np.hypot(dx, dy)
                if n == 0:
                    continue
                z = np.array([v[0] for v in r.sample([(p.x - o * dy / n, p.y + o * dx / n) for o in offs])], float)
                z[(z < -100) | (z == r.nodata)] = np.nan
                if np.isfinite(z).mean() > 0.9:
                    Z.append(z)
                    XY.append((p.x, p.y))
        out[f"{CLS[cls]}|{zone}"] = np.array(Z)
        out[f"{CLS[cls]}|{zone}|xy"] = np.array(XY)
        print(cls, zone, len(Z), flush=True)
    np.savez_compressed(REP / f"lidar_profiles_{a.khg}.npz", **out)


def rel(Z):
    return Z - np.nanmedian(Z, axis=1, keepdims=True)


def centred(Z, offs, win=10.0):
    """Each transect shifted so its lowest point within +-win m of the line sits at 0."""
    R = rel(Z)
    near = np.where(np.abs(offs) <= win)[0]
    out = np.full_like(R, np.nan)
    for i, z in enumerate(R):
        if not np.isfinite(z[near]).any():
            continue
        k = near[np.nanargmin(z[near])] - len(offs) // 2
        out[i] = np.roll(z, -k)
        if k > 0:
            out[i, -k:] = np.nan
        elif k < 0:
            out[i, :-k] = np.nan
    return out


def plot(a):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    D24 = {"primer": .80, "sekunder": .32, "tersier": .24}
    nt = REP / "canal_levels_national.csv"
    NAT = {}
    if nt.exists():
        import pandas as pd
        t = pd.read_csv(nt)
        NAT = {(r["cls"], "luar" if r["zone"] == "luar izin" else "dalam"): r["tengah"] for _, r in t.iterrows() if r["from"] == r["zone"]}
    files = sorted(REP.glob("lidar_profiles_*.npz"), key=lambda f: list(NAME).index(f.stem.split("_")[-1]) if f.stem.split("_")[-1] in NAME else 9)
    sites = [(f.stem.split("_")[-1], np.load(f)) for f in files]
    col = {"luar": "#1f8a7a", "dalam": "#b8433a"}
    lab = {"luar": "di luar izin", "dalam": "di dalam izin (PBPH, sawit)"}

    # 1. median profile and interquartile band, per site (row) and class (column)
    fig, axs = plt.subplots(len(sites), 3, figsize=(12, 2.4 * len(sites)), sharex=True, sharey=True, squeeze=False,
                            gridspec_kw={"hspace": .35, "wspace": .08})
    for i, (code, d) in enumerate(sites):
        offs = d["offs"]
        for j, c in enumerate(CLS.values()):
            ax = axs[i, j]
            for z in ("luar", "dalam"):
                k = f"{c}|{z}"
                if k not in d.files:
                    continue
                C = centred(d[k], offs)
                q = np.nanpercentile(C, [25, 50, 75], axis=0)
                ax.fill_between(offs, q[0], q[2], color=col[z], alpha=.18, lw=0)
                ax.plot(offs, q[1], color=col[z], lw=1.3, label=f"{lab[z]} (n={len(C)})")
            ax.axhline(0, color="#999", lw=.5)
            ax.axhline(-.4, color="#555", lw=.6, ls=":")
            ax.plot([40, 60], [-D24[c]] * 2, color="#777", lw=1.6, solid_capstyle="butt")            # the model's old level (D24)
            for z in ("luar", "dalam"):                                                             # national member tengah (D30)
                v = NAT.get((c, z))
                if v is not None:
                    ax.plot([-60, -40], [-v] * 2, color=col[z], lw=1.6, ls="--")
            ax.set_xlim(-60, 60)
            ax.set_ylim(-2.6, .6)
            ax.legend(fontsize=6.5, frameon=False, loc="lower left")
            ax.spines[["top", "right"]].set_visible(False)
            ax.tick_params(labelsize=7)
            ax.set_title(f"{NAME.get(code, code)}: kanal {c}", fontsize=8.5, loc="left")
            if j == 0:
                ax.set_ylabel("tinggi thd. lahan (m)", fontsize=7.5)
    for ax in axs[-1]:
        ax.set_xlabel("jarak dari titik terendah dekat garis kanal (m)", fontsize=7.5)
    axs[0, 2].text(38, -.44, "-0,4 m: puncak sekat", fontsize=6.5, color="#555", ha="right", va="top")
    fig.suptitle("Penampang melintang kanal dari LiDAR 2 m: median dan kuartil 25-75%; 0 = median tinggi lahan transek. "
                 "Garis putus di kiri: tabel nasional, anggota tengah (D30);\nabu-abu di kanan: tingkat lama model (D24); titik-titik: puncak sekat 0,4 m. "
                 "Tebing Tinggi tidak masuk tabel (tanggal terbang belum diketahui).", fontsize=9, x=.02, ha="left")
    fig.savefig(FIG / "lidar_canal_profiles.png", dpi=200, bbox_inches="tight")
    plt.close(fig)

    # 2. examples: 8 transects per site, class and zone, not shifted (the dashed line is the mapped canal)
    rng = np.random.default_rng(3)
    for code, d in sites:
        offs = d["offs"]
        keys = [(c, z) for c in CLS.values() for z in ("luar", "dalam") if f"{c}|{z}" in d.files]
        fig, axs = plt.subplots(2, 3, figsize=(12, 5), sharex=True, sharey=True, squeeze=False, gridspec_kw={"hspace": .3, "wspace": .08})
        for j, c in enumerate(CLS.values()):
            for i, z in enumerate(("luar", "dalam")):
                ax = axs[i, j]
                k = f"{c}|{z}"
                ax.axvline(0, color="#999", lw=.6, ls="--")
                ax.axhline(-.4, color="#555", lw=.6, ls=":")
                if k not in d.files:
                    ax.text(.5, .5, "tidak ada kanal", transform=ax.transAxes, ha="center", fontsize=8, color="#777")
                else:
                    R = rel(d[k])
                    for t in R[rng.choice(len(R), min(8, len(R)), replace=False)]:
                        ax.plot(offs, t, color=col[z], lw=.7, alpha=.75)
                ax.set_xlim(-80, 80)
                ax.set_ylim(-3, 1)
                ax.set_title(f"kanal {c}, {lab[z]}", fontsize=8.5, loc="left")
                ax.spines[["top", "right"]].set_visible(False)
                ax.tick_params(labelsize=7)
        for ax in axs[:, 0]:
            ax.set_ylabel("tinggi thd. lahan (m)", fontsize=7.5)
        for ax in axs[-1]:
            ax.set_xlabel("jarak dari garis kanal di peta (m)", fontsize=7.5)
        fig.suptitle(f"{NAME.get(code, code)}: contoh 8 transek acak per kelas, LiDAR 2 m (garis putus = kanal di peta)",
                     fontsize=10, x=.02, ha="left")
        fig.savefig(FIG / f"lidar_canal_profiles_{code}.png", dpi=200, bbox_inches="tight")
        plt.close(fig)
    print("written", FIG / "lidar_canal_profiles.png")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("sample")
    s.add_argument("--khg", required=True)
    s.add_argument("--dtm", required=True)
    s.add_argument("--per-class", type=int, default=150, help="segments per class and zone (2 transects each)")
    sp.add_parser("plot")
    a = ap.parse_args(argv)
    sample(a) if a.cmd == "sample" else plot(a)


if __name__ == "__main__":
    sys.exit(main())
