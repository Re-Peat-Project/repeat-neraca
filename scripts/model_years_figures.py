#!/usr/bin/env python3
"""Figures and table of the groundwater model in the design years (scripts/run_model_years.py).

  python scripts/model_years_figures.py --khg 15.05-07-10.01 16.02.01 14.10.01 [--dem deltadtm] [--out docs/figures]

Per KHG: model_years_peta_<code>.png, maps of the season (rows = years from wet to worst, by MCWD):
  A days the open land was deeper than 40 cm (baseline), B season mean depth (baseline), C days saved by the repeat-pump
  blocks (baseline minus blocks), with the proposed blocks drawn; and model_years_seri_<code>.png, the KHG-mean depth of the
  open land through each run window, with the cumulative P - ET and the supply to managed land.
All KHG: model_years_mcwd.png, the model's season results against the year's climatic MCWD (repeat_neraca.musim_desain), and
docs/reports/model_years.csv (one row per KHG, year and scenario).
Open land: free cells not held by water management (model_units.csv); KHG values are weighted by open area.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio

import repeat_common.khg as K

HERE = Path(__file__).resolve().parents[1]
INK, TEAL, GOLD, RED, BLUE = "#0d2621", "#1f8a7a", "#c9a227", "#b8433a", "#3b6ea8"
NOISE_CM = 2.0          # block-effect maps: changes of the season mean depth below this are numerical (see maps())
NEAR_M = 1000.0         # the block effect is summarised within this distance of a block's reach
LABEL = {"basah": "tahun basah", "median": "tahun median", "p90": "1 dalam 10 tahun", "terburuk": "terburuk"}


def runs(code: str, dem: str, basis: float | None = None, free: bool = False):
    kf = Path(K.folder(code))
    base = kf / "03_neraca" / dem / "runs" / "model"
    des = pd.read_csv(kf / "03_neraca" / "runs" / "musim_khg" / "desain_tahunan.csv").set_index("tahun")
    out = []
    for d in sorted(base.glob("y*_base")):
        if "_nc" in d.name or ("_c" in d.name) != (basis is not None) or (basis is not None and f"_c{basis:g}_" not in d.name):
            continue
        if ("_free" in d.name) != free:
            continue
        y, lab = d.name.split("_")[0][1:], d.name.split("_")[1]
        blk = base / d.name.replace("_base", "_blk")
        if (d / "model_report.md").exists():
            out.append({"year": int(y), "label": lab, "base": d, "blk": blk if (blk / "model_report.md").exists() else None,
                        "mcwd": float(des.loc[int(y), "mcwd_mm"])})
    return kf, sorted(out, key=lambda r: r["mcwd"])


def wavg(v, w) -> float:
    ok = v.notna() & (w > 0)
    return float(np.average(v[ok], weights=w[ok])) if ok.any() else np.nan


def khg_row(rd: Path) -> dict:
    u = pd.read_csv(rd / "model_units.csv")
    w = u.open_km2
    m = u.managed_km2
    s = pd.read_csv(rd / "model_series.csv", parse_dates=["date"])
    return {"open_days_deeper_40cm": wavg(u.open_days_deeper_40cm, w),
            "open_mean_depth_cm": wavg(u.open_mean_depth_cm, w),
            "open_share_half_season": wavg(u.open_share_deeper_40cm_half_season, w),
            "managed_supply_mm": wavg(u.managed_supply_mm.fillna(0), m) if m.sum() > 0 else np.nan,
            "season_days": int(u.season_days.max()), "p_minus_et_mm": float((s.P_mm - s.ET_mm).sum())}


def near_effect(r: dict, kf: Path, dem: str) -> dict:
    """Block effect within NEAR_M (and 200 m) of the repeat-pump block reaches: area (km2), mean change of the season mean depth (cm,
    positive = wetter) and of the days deeper than 40 cm (positive = fewer days with blocks)."""
    import geopandas as gpd
    from rasterio import features
    from scipy import ndimage
    with rasterio.open(r["base"] / "model_season_mean_depth.tif") as src:
        shape, tr, crs, res = src.shape, src.transform, src.crs, src.res[0]
    gp = next((kf / "05_pump" / dem).glob("*.gpkg"))
    s = gpd.read_file(gp, layer="sekat_reach").to_crs(crs)
    s = s[s["depth_m"].notna()]
    reach = features.rasterize([(x, 1) for x in s.geometry], out_shape=shape, transform=tr, fill=0, all_touched=True) > 0
    dist = ndimage.distance_transform_edt(~reach) * res
    d0, _ = read(r["base"] / "model_season_mean_depth.tif")
    d1, _ = read(r["blk"] / "model_season_mean_depth.tif")
    y0, _ = read(r["base"] / "model_season_days_deeper_40cm.tif")
    y1, _ = read(r["blk"] / "model_season_days_deeper_40cm.tif")
    out = {}
    for key, lim in (("", NEAR_M), ("200", 200.0)):
        m = (dist <= lim) & np.isfinite(d0) & np.isfinite(d1)
        out["cm" + key], out["days" + key] = float(np.nanmean((d0 - d1)[m])), float(np.nanmean((y0 - y1)[m]))
        if not key:
            out["km2"] = float(m.sum() * res * res / 1e6)
    return out


def read(f: Path):
    with rasterio.open(f) as r:
        a = r.read(1, masked=True).astype(float).filled(np.nan)
        b = r.bounds
    return a, (b.left, b.right, b.bottom, b.top)


def maps(code: str, kf: Path, rr: list, dem: str, out: Path, basis=None) -> Path:
    import geopandas as gpd
    crs = rasterio.open(rr[0]["base"] / "model_season_mean_depth.tif").crs
    khg = gpd.read_file(kf / "00_inputs" / "khg.gpkg").to_crs(crs)
    sub = gpd.read_file(kf / "02_delineation" / dem / "subkhg_units.gpkg").to_crs(crs)
    gp = next((kf / "05_pump" / dem).glob("*.gpkg"), None)
    blocks = gpd.read_file(gp, layer="sekat_proposed").to_crs(crs) if gp else None
    n = len(rr)
    fig, axs = plt.subplots(n, 3, figsize=(11, 3.6 * n), squeeze=False, gridspec_kw={"hspace": .32})
    cm_days = plt.get_cmap("YlOrRd")
    cm_depth = plt.get_cmap("YlGnBu")
    for i, r in enumerate(rr):
        days, ext = read(r["base"] / "model_season_days_deeper_40cm.tif")
        depth, _ = read(r["base"] / "model_season_mean_depth.tif")
        mt = r["base"] / "model_managed_target.tif"
        if not mt.exists():                                   # free runs (D28): the licences from the held run of the same year
            mt = Path(str(r["base"]).replace("_free_base", "_base")) / "model_managed_target.tif"
        managed, _ = read(mt) if mt.exists() else (np.full_like(days, np.nan), None)
        held = "_free" not in r["base"].name
        season = khg_row(r["base"])["season_days"]
        im0 = axs[i, 0].imshow(days, extent=ext, cmap=cm_days, vmin=0, vmax=season, interpolation="nearest")
        im1 = axs[i, 1].imshow(depth, extent=ext, cmap=cm_depth, vmin=0, vmax=100, interpolation="nearest")
        for ax in axs[i, :2]:
            if held:
                ax.imshow(np.where(np.isfinite(managed), 1, np.nan), extent=ext, cmap="Greys", vmin=0, vmax=3, alpha=.6, interpolation="nearest")
            else:                                             # licences only outlined: they are not held
                ax.contour(np.isfinite(managed).astype(float)[::-1], levels=[.5], extent=ext, colors="#6a3d9a", linewidths=.5)
        if r["blk"] is not None:
            # the block effect as the change of the season mean depth (cm, positive = wetter with blocks). Changes under NOISE_CM
            # are left out: beyond 3 km of any block the runs differ by 0.2-0.6 cm on average, the Picard stopping tolerance
            # (1e-5 m a day) adding up over the season, which flips day counts of cells near 40 cm.
            dpb, _ = read(r["blk"] / "model_season_mean_depth.tif")
            wet = depth - dpb
            im2 = axs[i, 2].imshow(np.where(wet >= NOISE_CM, wet, np.nan), extent=ext, cmap="PuBuGn", vmin=0, vmax=20, interpolation="nearest")
            if blocks is not None and len(blocks):
                blocks.plot(ax=axs[i, 2], color=RED, markersize=.4, zorder=4)
        else:
            axs[i, 2].text(.5, .5, "run dengan sekat belum ada", transform=axs[i, 2].transAxes, ha="center")
            im2 = None
        for ax in axs[i]:
            sub.boundary.plot(ax=ax, color="#777", lw=.25)
            khg.boundary.plot(ax=ax, color=INK, lw=.6)
            ax.set_axis_off()
            ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3])
        k = khg_row(r["base"])
        axs[i, 0].set_title(f"{r['year']} ({LABEL.get(r['label'], r['label'])}), MCWD {r['mcwd']:.0f} mm\n"
                            f"lahan terbuka: rata-rata {k['open_days_deeper_40cm']:.0f} dari {season} hari > 40 cm", fontsize=8.5, loc="left")
        axs[i, 1].set_title(f"kedalaman rata-rata {k['open_mean_depth_cm']:.0f} cm", fontsize=8.5, loc="left")
        if r["blk"] is not None:
            e = near_effect(r, kf, dem)
            axs[i, 2].set_title(f"sekat, dalam 1 km ({e['km2']:.0f} km²): {e['cm']:+.1f} cm, {e['days']:.1f} hari\nlebih sedikit > 40 cm; "
                                f"0-200 m: {e['cm200']:+.1f} cm, {e['days200']:.0f} hari", fontsize=8, loc="left")
    for j, (im, lab) in enumerate(((im0, "hari lebih dalam dari 40 cm"), (im1, "kedalaman muka air rata-rata (cm)"), (im2, f"muka air lebih dangkal dengan sekat (cm; < {NOISE_CM:g} cm tidak digambar)"))):
        if im is not None:
            cb = fig.colorbar(im, ax=axs[:, j], orientation="horizontal", fraction=.025, pad=.02, aspect=30)
            cb.set_label(lab, fontsize=8)
            cb.ax.tick_params(labelsize=7)
    note = ("abu-abu = lahan dikelola (muka air dijaga 40 cm)" if "_free" not in rr[0]["base"].name
            else "garis ungu = batas izin konsesi (tidak dijaga, D28)")
    fig.suptitle(f"{K.lookup(code)['name']}{'' if basis is None else f', semua kanal {basis:g} m'}: model air tanah, musim kemarau "
                 f"{season} hari; {note}", fontsize=10, x=.02, ha="left", color=INK)
    f = out / f"model_years_peta_{code}{'' if basis is None else f'_c{basis:g}'}{'_free' if '_free' in str(rr[0]['base']) else ''}.png"
    fig.savefig(f, dpi=170, bbox_inches="tight")
    plt.close(fig)
    return f


def series(code: str, rr: list, out: Path, basis=None) -> Path:
    fig, axs = plt.subplots(3, 1, figsize=(9, 7.5), sharex=True, gridspec_kw={"hspace": .12})
    cols = [BLUE, TEAL, "#e08a2c", RED, "#6b1f1a"][:len(rr)]
    for c, r in zip(cols, rr):
        s = pd.read_csv(r["base"] / "model_series.csv", parse_dates=["date"])
        s["d"] = (s.date - s.date.iloc[0]).dt.days
        lab = f"{r['year']} ({LABEL.get(r['label'], r['label'])}, MCWD {r['mcwd']:.0f} mm)"
        axs[0].plot(s.d, (s.P_mm.fillna(0) - s.ET_mm.fillna(0)).cumsum(), color=c, lw=1.2, label=lab)
        axs[1].plot(s.d, s.unmanaged_mean_depth_cm, color=c, lw=1.2)
        axs[2].plot(s.d, s.managed_supply_mm.fillna(0).cumsum(), color=c, lw=1.2)
        if r["blk"] is not None:
            b = pd.read_csv(r["blk"] / "model_series.csv", parse_dates=["date"])
            axs[1].plot(s.d, b.unmanaged_mean_depth_cm, color=c, lw=.9, ls="--")
    axs[1].axhline(40, color=INK, lw=.7, ls=":")
    axs[1].invert_yaxis()
    axs[0].set_ylabel("hujan − ET kumulatif (mm)", fontsize=8.5)
    axs[1].set_ylabel("kedalaman muka air\nlahan terbuka (cm)", fontsize=8.5)
    axs[2].set_ylabel("pasokan kumulatif ke\nlahan dikelola (mm)", fontsize=8.5)
    if "_free" in rr[0]["base"].name:
        axs[2].text(.5, .5, "tidak ada pasokan: lahan konsesi tidak dijaga (D28)", transform=axs[2].transAxes, ha="center", fontsize=8, color="#777")
    ticks = pd.date_range("2001-11-01", "2002-10-01", freq="MS")
    axs[2].set_xticks((ticks - ticks[0]).days, [t.strftime("%b") for t in ticks], fontsize=8)
    axs[0].legend(fontsize=7, frameon=False, loc="lower left")
    axs[1].text(.01, .04, "garis putus: dengan sekat", transform=axs[1].transAxes, fontsize=7, color="#555")
    for ax in axs:
        ax.tick_params(labelsize=7.5)
        ax.spines[["top", "right"]].set_visible(False)
    axs[0].set_title(f"{K.lookup(code)['name']}{'' if basis is None else f', semua kanal {basis:g} m'}: November sampai September, "
                     "rata-rata KHG", fontsize=9.5, loc="left")
    f = out / f"model_years_seri_{code}{'' if basis is None else f'_c{basis:g}'}{'_free' if '_free' in str(rr[0]['base']) else ''}.png"
    fig.savefig(f, dpi=170, bbox_inches="tight")
    plt.close(fig)
    return f


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--khg", nargs="+", required=True)
    ap.add_argument("--dem", default="deltadtm")
    ap.add_argument("--out", default=str(HERE / "docs" / "figures"))
    ap.add_argument("--canal-basis", type=float, default=None, help="draw the _c<depth> runs of run_model_years.py --canal-basis")
    ap.add_argument("--free", action="store_true", help="draw the _free runs (no managed-land hold, D28)")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for code in a.khg:
        kf, rr = runs(code, a.dem, a.canal_basis, a.free)
        if not rr:
            print("no runs", code)
            continue
        print(maps(code, kf, rr, a.dem, out, a.canal_basis))
        print(series(code, rr, out, a.canal_basis))
        for r in rr:
            for scen in ("base", "blk"):
                if r[scen] is not None:
                    e = near_effect(r, kf, a.dem) if (scen == "base" and r["blk"] is not None) else {}
                    rows.append({"code": code, "year": r["year"], "label": r["label"], "scenario": scen, "mcwd_mm": r["mcwd"], **khg_row(r[scen]),
                                 **{f"near_{k_}": v for k_, v in e.items()}})
    t = pd.DataFrame(rows)
    sfx = ("" if a.canal_basis is None else f"_c{a.canal_basis:g}") + ("_free" if a.free else "")
    t.to_csv(HERE / "docs" / "reports" / f"model_years{sfx}.csv", index=False, float_format="%.2f")
    fig, axs = plt.subplots(1, 3, figsize=(12, 3.8), gridspec_kw={"wspace": .3})
    mk = dict(zip(a.khg, "osD^v"))
    for code, g in t.groupby("code"):
        b, k = g[g.scenario == "base"], g[g.scenario == "blk"]
        nm = K.lookup(code)["name"].replace("KHG ", "").replace("Sungai ", "")
        axs[0].plot(b.mcwd_mm, b.open_days_deeper_40cm / b.season_days * 100, mk[code], color=RED, ls="-", lw=.6, label=nm)
        if b.managed_supply_mm.notna().any():
            axs[1].plot(b.mcwd_mm, b.managed_supply_mm, mk[code], color=TEAL, ls="-", lw=.6, label=nm)
        else:
            axs[1].plot(b.mcwd_mm, b.open_mean_depth_cm, mk[code], color=TEAL, ls="-", lw=.6, label=nm)
        if "near_days" in g:
            axs[2].plot(b.mcwd_mm, b.near_days, mk[code], color=BLUE, ls="-", lw=.6, label=nm)
    axs[0].set_ylabel("% hari lahan terbuka > 40 cm", fontsize=8.5)
    free_b = t[t.scenario == "base"].managed_supply_mm.isna().all()
    axs[1].set_ylabel("kedalaman muka air rata-rata (cm)" if free_b else "pasokan ke lahan dikelola (mm)", fontsize=8.5)
    axs[2].set_ylabel(f"hari > 40 cm dihemat sekat, dalam {NEAR_M / 1000:g} km", fontsize=8.5)
    for ax, t_ in zip(axs, ["A  Lahan terbuka kering", "B  Kedalaman musim kemarau" if free_b else "B  Kebutuhan pasokan", "C  Manfaat sekat"]):
        ax.set_xlabel("MCWD tahun itu (mm)", fontsize=8.5)
        ax.set_title(t_, fontsize=9.5, loc="left")
        ax.tick_params(labelsize=7.5)
        ax.spines[["top", "right"]].set_visible(False)
    if not free_b:
        axs[1].plot([0, t.mcwd_mm.max()], [0, t.mcwd_mm.max()], color="#999", lw=.6, ls=":")
        axs[1].text(t.mcwd_mm.max() * .6, t.mcwd_mm.max() * .66, "pasokan = MCWD", fontsize=7, color="#777", rotation=30)
    axs[0].legend(fontsize=7, frameon=False)
    f = out / f"model_years_mcwd{sfx}.png"
    fig.savefig(f, dpi=200, bbox_inches="tight")
    print(f)


if __name__ == "__main__":
    main()
