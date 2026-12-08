#!/usr/bin/env python3
"""Canal levels from ICESat-2 photons, version 2: the canal is located in the photon profile itself and in the LiDAR profile by the
same rule, the LiDAR gets its own uncertainty, and each crossing carries the quality flags to filter on.

  python scripts/icesat2_canal_trough.py measure  --khg 14.10.01 --dtm .../DTM_2mFloat.tif
  python scripts/icesat2_canal_trough.py evaluate                  # all sites measured -> docs/reports/icesat2_trough_eval.csv

Photons: the tile files of `icesat2_canal_levels.py fetch`. Per beam pass and mapped canal crossing, along the beam from -60 to +60 m:

  profile   2 m bins; photons: 20th percentile of the medium- and high-confidence photons (>= 2 per bin), the ground under any canopy;
            LiDAR: the DTM along the same line every 2 m. Each smoothed by a 3-bin running median.
  bank      median of the profile 25-60 m to either side, both sides present.
  trough    contiguous bins within 30 m of the crossing at least DROP (0.15 m) below the bank (one empty bin bridged), 2-24 m wide;
            the deepest such run. Found in each profile separately: the canal's position comes from the data, not the map line.
  level     bank - the run's lowest smoothed value (m below the land). The same rule on both instruments, so the comparison is like
            for like, and "no trough" (canal water within 0.15 m of the land, or not resolved) is a result for both.

Quality flags per crossing: strong beam (ATL03 spots 1, 3, 5), night (solar elevation < 0), photon density in the trough against the
bank (open water returns more), the trough's photon spread (interquartile range; flat water < 0.2 m), and whether the two troughs lie
within 8 m of each other. LiDAR uncertainty: the same measure at four profiles shifted 4 and 8 m along the canal either way; their
standard deviation is the scatter that comes from 2 m cells and interpolation across water within a few metres of canal, and the
trough width tells how many cells the canal spans.
"""
import argparse
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from shapely.geometry import LineString

sys.path.insert(0, str(Path(__file__).resolve().parent))
from icesat2_canal_levels import canals_in, data_dir  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
REP = HERE / "docs" / "reports"
DROP = 0.15
STEP = 2.0
OFFS = np.arange(-60, 60 + STEP / 2, STEP)
SITES = {"14.10.01": "Pulau Padang", "15.05-07-10.01": "Mendahara-Batanghari", "61.02-08.01": "Mempawah-Peniti", "14.10.03": "Pulau Tebing Tinggi"}


def smooth(z):
    return pd.Series(z).rolling(3, center=True, min_periods=2).median().to_numpy()


def trough(z):
    """(level m below the bank, centre m, width m, bank) of the deepest run DROP below the bank within 30 m, or None."""
    side = np.abs(OFFS) >= 25
    left, right = z[side & (OFFS < 0)], z[side & (OFFS > 0)]
    if np.isfinite(left).sum() < 3 or np.isfinite(right).sum() < 3:
        return None
    bank = float(np.nanmedian(z[side]))
    low = (z <= bank - DROP) & (np.abs(OFFS) <= 30)
    gap = ~np.isfinite(z) & (np.abs(OFFS) <= 30)
    lowb = low | (gap & np.r_[False, low[:-1]] & np.r_[low[1:], False])     # bridge one empty bin
    best = None
    i = 0
    while i < len(OFFS):
        if not lowb[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(OFFS) and lowb[j + 1]:
            j += 1
        w = (j - i + 1) * STEP
        if 2 <= w <= 24:
            lv = bank - float(np.nanmin(z[i:j + 1]))
            if best is None or lv > best[0]:
                best = (lv, float(OFFS[(i + j) // 2]), w, bank)
        i = j + 1
    return best


def low_layer(hv, share=0.15, width=0.2):
    """Median of the lowest dense layer: from the bottom, the first `width` m window holding >= `share` of the photons (>= 3).
    Canopy sits above it; scattered noise and after-pulses below it are too sparse to qualify."""
    hs = np.sort(hv)
    if len(hs) < 3:
        return np.nan
    need = max(3, int(np.ceil(share * len(hs))))
    cnt = np.searchsorted(hs, hs + width, side="right") - np.arange(len(hs))
    if not (cnt >= need).any():
        return np.nan
    k = int(np.argmax(cnt >= need))
    return float(np.median(hs[k:k + cnt[k]]))


def photon_profile(s, h, good):
    z = np.full(len(OFFS), np.nan)
    k = np.floor((s - OFFS[0] + STEP / 2) / STEP).astype(int)
    ok = good & (k >= 0) & (k < len(OFFS))
    for b in np.unique(k[ok]):
        v = h[ok & (k == b)]
        if len(v) >= 2:
            z[b] = np.percentile(v, 20)
    return smooth(z)


def lidar_level(r, x, y, u):
    z = np.array([v[0] for v in r.sample([(x + o * u[0], y + o * u[1]) for o in OFFS])], float)
    z[(z < -100) | (z == r.nodata)] = np.nan
    return trough(smooth(z))


def measure(a):
    can, crs, bnd = canals_in(a.khg, a.dtm)
    files = sorted(data_dir(a.khg).glob("*_2019-2025.parquet"))
    ph = gpd.GeoDataFrame(pd.concat([gpd.read_parquet(f) for f in files], ignore_index=True)).to_crs(crs)
    ph = ph[ph.geometry.within(bnd)]
    ph["day"] = pd.to_datetime(ph["time"]).dt.strftime("%Y-%m-%d")
    sidx = can.sindex
    r = rasterio.open(a.dtm)
    rows = []
    for (day, rgt, track, pair), g in ph.groupby(["day", "rgt", "track", "pair"]):
        if len(g) < 20:
            continue
        xy = np.c_[g.geometry.x, g.geometry.y]
        c0 = xy.mean(0)
        u = np.linalg.svd(xy - c0, full_matrices=False)[2][0]
        al = (xy - c0) @ u
        beam = LineString([c0 + al.min() * u, c0 + al.max() * u])
        h, cnf, cls = g["height"].to_numpy(), g["atl03_cnf"].to_numpy(), g["atl08_class"].to_numpy()
        spot, sun = int(g["spot"].iloc[0]), float(g["solar_elevation"].median())
        for j in sidx.query(beam, predicate="intersects"):
            line = can.geometry[j]
            hit = beam.intersection(line)
            for p in getattr(hit, "geoms", [hit]):
                if p.geom_type != "Point":
                    continue
                s = (xy - np.array([p.x, p.y])) @ u
                near = np.abs(s) <= 60
                good = cnf >= 3
                zi = photon_profile(s[near], h[near], good[near])
                ti = trough(zi)
                tl = lidar_level(r, p.x, p.y, u)
                # LiDAR at profiles shifted along the canal, for its own scatter
                m = line.project(p)
                alt = []
                for dm in (-8, -4, 4, 8):
                    q = line.interpolate(min(max(m + dm, 0), line.length))
                    t2 = lidar_level(r, q.x, q.y, u)
                    alt.append(t2[0] if t2 else np.nan)
                row = {"day": day, "rgt": rgt, "track": track, "pair": pair, "spot": spot, "strong": spot in (1, 3, 5),
                       "night": sun < 0, "canal": j, "class": can.KET_KANAL[j], "x": p.x, "y": p.y,
                       "is2_found": ti is not None, "lidar_found": tl is not None,
                       "is2_level_m": ti[0] if ti else np.nan, "is2_at_m": ti[1] if ti else np.nan, "is2_width_m": ti[2] if ti else np.nan,
                       "lidar_level_m": tl[0] if tl else np.nan, "lidar_at_m": tl[1] if tl else np.nan,
                       "lidar_width_m": tl[2] if tl else np.nan,
                       "is2_bank_h": ti[3] if ti else np.nan, "lidar_bank_h": tl[3] if tl else np.nan,   # ellipsoid / DTM datum
                       "lidar_shift_sd_m": float(np.nanstd([tl[0] if tl else np.nan, *alt])) if np.isfinite(alt).sum() >= 2 else np.nan,
                       "lidar_shift_found": int(np.isfinite(alt).sum())}
                if ti:
                    inn = near & good & (np.abs(s - ti[1]) <= ti[2] / 2)
                    bk = near & good & (np.abs(s) >= 25)
                    row["is2_trough_photons"] = int(inn.sum())
                    row["is2_density_ratio"] = (inn.sum() / ti[2]) / max(bk.sum() / 70.0, 1e-6)
                    row["is2_trough_iqr_m"] = float(np.subtract(*np.percentile(h[inn], [75, 25]))) if inn.sum() >= 4 else np.nan
                    if inn.sum() >= 4:
                        # the water surface as the median and as the densest 0.1 m layer of the trough's photons: ATL03 places
                        # after-pulse photons 0.3-0.6 m (and 2.3, 4.2 m) below bright flat surfaces such as water, which a low
                        # percentile picks up and reads as a deeper canal
                        hv = h[inn]
                        hist, edges = np.histogram(hv, bins=np.arange(hv.min(), hv.max() + 0.1, 0.1))
                        mode = float(edges[np.argmax(hist)] + 0.05)
                        row["is2_level_med_m"] = ti[3] - float(np.median(hv))
                        row["is2_level_mode_m"] = ti[3] - mode
                        row["is2_below_mode_share"] = float(((hv < mode - 0.25) & (hv > mode - 0.7)).mean())
                        # the lowest dense layer: from the bottom, the first 0.2 m window holding >= 15% of the photons (>= 3);
                        # canopy over the canal sits above it, scattered noise and after-pulses below it are too sparse
                        hs = np.sort(hv)
                        need = max(3, int(np.ceil(0.15 * len(hs))))
                        cnt = np.searchsorted(hs, hs + 0.2, side="right") - np.arange(len(hs))
                        k = np.argmax(cnt >= need) if (cnt >= need).any() else None
                        row["is2_level_low_m"] = ti[3] - float(np.median(hs[k:k + cnt[k]])) if k is not None else np.nan
                    for side, sm in (("L", (s >= ti[1] - 60) & (s <= ti[1] - 20)), ("R", (s >= ti[1] + 20) & (s <= ti[1] + 60))):
                        sg = sm & good
                        zs = zi[(OFFS - ti[1] <= -20) & (OFFS - ti[1] >= -60)] if side == "L" else zi[(OFFS - ti[1] >= 20) & (OFFS - ti[1] <= 60)]
                        row[f"bank_p20_{side}"] = float(np.nanmedian(zs)) if np.isfinite(zs).any() else np.nan
                        row[f"bank_atl08_{side}"] = float(np.median(h[sg & (cls == 1)])) if (sg & (cls == 1)).sum() >= 5 else np.nan
                        row[f"bank_low_{side}"] = low_layer(h[sg])
                    row["water_atl08_h"] = float(np.median(h[inn & (cls == 1)])) if (inn & (cls == 1)).sum() >= 3 else np.nan
                    row["water_low_h"] = low_layer(h[inn]) if inn.sum() >= 3 else np.nan
                    row["water_med_h"] = float(np.median(h[inn])) if inn.sum() >= 3 else np.nan
                    gr = inn & (cls == 1)
                    row["is2_level_atl08_m"] = ti[3] - float(np.median(h[gr])) if gr.sum() >= 3 else np.nan
                rows.append(row)
    t = pd.DataFrame(rows)
    t.to_csv(REP / f"icesat2_trough_{a.khg}.csv", index=False, float_format="%.3f")
    print(f"{a.khg}: {len(t)} crossings; trough found: ICESat-2 {t.is2_found.mean():.0%}, LiDAR {t.lidar_found.mean():.0%}")


LR_MAX = 0.3     # m: the two banks of a crossing (ATL08 ground photons 20-60 m from the trough) must agree this well


def is2_level(t):
    """The chosen estimator (Pulau Padang, against the LiDAR, see docs/canal-levels.md): bank = mean of the ATL08 ground photons'
    medians on either side, the two within LR_MAX; water = the lowest dense photon layer in the trough. NaN where not met."""
    bank = t[["bank_atl08_L", "bank_atl08_R"]].mean(axis=1)
    ok = (t.bank_atl08_L - t.bank_atl08_R).abs() <= LR_MAX
    return (bank - t.water_low_h).where(ok & t.is2_found)


def boot(v, n=500, seed=0):
    v = np.asarray(v.dropna())
    if len(v) < 5:
        return np.nan, np.nan
    rng = np.random.default_rng(seed)
    m = np.median(rng.choice(v, (n, len(v))), axis=1)
    return float(np.percentile(m, 5)), float(np.percentile(m, 95))


def evaluate(a):
    from scipy.stats import spearmanr
    T = pd.concat([pd.read_csv(f).assign(site=SITES[f.stem.split("_")[-1]]) for f in sorted(REP.glob("icesat2_trough_*.csv"))
                   if f.stem.split("_")[-1] in SITES])
    T["cls"] = T["class"].str.split().str[-1].str.lower()
    T["is2"] = is2_level(T)
    T["dry"] = pd.to_datetime(T.day).dt.month.between(6, 10)
    both = T[T.is2.notna() & T.lidar_found]
    e = both.is2 - both.lidar_level_m
    print(f"crossing by crossing: n {len(both)}, bias {e.median():+.2f} m, median absolute {e.abs().median():.2f} m, "
          f"90% within {e.abs().quantile(.9):.2f} m, Spearman {both[['is2', 'lidar_level_m']].corr('spearman').iloc[0, 1]:.2f}")
    rows = []
    for (site, c), g in T.groupby(["site", "cls"]):
        lo, hi = boot(g.is2)
        llo, lhi = boot(g.lidar_level_m)
        rows.append({"site": site, "cls": c, "crossings": len(g), "lidar_found": g.lidar_found.mean(), "is2_n": int(g.is2.notna().sum()),
                     "lidar_m": g.lidar_level_m.median(), "lidar_lo": llo, "lidar_hi": lhi,
                     "is2_m": g.is2.median(), "is2_lo": lo, "is2_hi": hi,
                     "is2_wet_m": g[~g.dry].is2.median(), "is2_dry_m": g[g.dry].is2.median(),
                     "lidar_shift_sd_m": g.lidar_shift_sd_m.median(), "lidar_width_m": g.lidar_width_m.median()})
    S = pd.DataFrame(rows)
    print(S.round(2).to_string(index=False))
    print(f"site x class medians: Spearman {spearmanr(S.is2_m, S.lidar_m)[0]:.2f}, median absolute difference "
          f"{(S.is2_m - S.lidar_m).abs().median():.2f} m; LiDAR median inside the ICESat-2 90% interval: "
          f"{((S.lidar_m >= S.is2_lo) & (S.lidar_m <= S.is2_hi)).sum()} of {len(S)}; intervals overlap: "
          f"{((S.lidar_lo <= S.is2_hi) & (S.is2_lo <= S.lidar_hi)).sum()} of {len(S)}")
    W = T[T.lidar_found].copy()
    W["width"] = pd.cut(W.lidar_width_m, [0, 4, 8, 12, 24], labels=["2-4 m", "6-8 m", "10-12 m", "14-24 m"])
    print("LiDAR: scatter between profiles 4-8 m apart along the canal, and level, by trough width:")
    print(W.groupby("width", observed=True).agg(n=("x", "size"), shift_sd_m=("lidar_shift_sd_m", "median"),
                                                 level_m=("lidar_level_m", "median")).round(2).to_string())
    S.to_csv(REP / "icesat2_trough_sites.csv", index=False, float_format="%.3f")
    T.to_csv(REP / "icesat2_trough_all.csv", index=False, float_format="%.3f")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    m = sp.add_parser("measure")
    m.add_argument("--khg", required=True)
    m.add_argument("--dtm", required=True)
    sp.add_parser("evaluate")
    a = ap.parse_args(argv)
    measure(a) if a.cmd == "measure" else evaluate(a)


if __name__ == "__main__":
    main()
