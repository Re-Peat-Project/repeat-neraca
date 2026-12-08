"""Start and length of the dry season per sub-KHG, by BMKG's dasarian rule.

BMKG (Buku Prakiraan Musim Kemarau 2024, "Penentuan Awal Musim"; the same wording in the provincial bulletins):
  dasarian      days 1-10, 11-20 and 21 to the end of each month (36 per year)
  awal musim kemarau (AMK)  the first dasarian with < 50 mm whose total with the next two is < 150 mm
  awal musim hujan  (AMH)   the first dasarian with >= 50 mm whose total with the next two is >= 150 mm
  normal        1991-2020; an area whose normal year has no dry period has one season and gets no onset date
BMKG applies the rule to station averages per season zone (ZOM). Here it is applied per sub-KHG and to the KHG mean, on
CHIRPS dasarian totals (repeat_common.fetch_gee_balance --products chirps --step dekad, which uses the same calendar).

Per year:
  1. the normal: the 1991-2020 mean of each of the 36 dasarian, read as a cycle; its AMK and AMH by the same rule;
  2. AMK of year Y: the first dasarian meeting the dry rule within 9 dasarian (3 months) either side of the normal AMK;
     none: no dry season that year ("tidak ada kemarau");
  3. AMH ending it: the first dasarian meeting the wet rule after AMK (searched up to 24 dasarian, 8 months);
  4. length = AMH - AMK in dasarian; the shift against the normal as BMKG reports it: maju (earlier), sama, mundur (later).
Where the normal has no dry period (one season), step 2 searches around the driest normal dasarian instead and says so.

Input  <neraca>/inputs/.../balance_chirps_dekad.csv (unit_id, start, end, days, mm, n_px)
Output <out>/musim_unit.csv      one row per unit: normal AMK, AMH, length, season type, median and spread of the years
       <out>/musim_tahunan.csv   one row per unit and year: AMK, AMH, length, shift
       <out>/musim.md            short report
       <out>/musim.png           figure (normal rain, every year's dry season, map of the normal AMK; --units for the map)
CLI    python -m repeat_neraca.musim --chirps <csv> --out <folder> [--normal 1991 2020]
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

DRY, WET = 50.0, 150.0          # mm per dasarian, mm per three dasarian
WINDOW = 9                      # dasarian either side of the normal AMK
MAX_DRY = 24                    # dasarian searched for the AMH after an AMK
BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def label(i: int) -> str:
    """Dasarian index in the year (0 = 1-10 January) to BMKG's label, e.g. 'Jun-II'."""
    i = int(i) % 36
    return f"{BULAN[i // 3]}-{'I' * (i % 3 + 1)}"


def dry_at(x: np.ndarray) -> np.ndarray:
    """True where a dasarian starts a dry period: < 50 mm and with the next two < 150 mm. x is 1-D, the last two are False."""
    s3 = x[:-2] + x[1:-1] + x[2:]
    out = np.zeros(len(x), bool)
    out[:-2] = (x[:-2] < DRY) & (s3 < WET)
    return out


def wet_at(x: np.ndarray) -> np.ndarray:
    s3 = x[:-2] + x[1:-1] + x[2:]
    out = np.zeros(len(x), bool)
    out[:-2] = (x[:-2] >= DRY) & (s3 >= WET)
    return out


def normal_onsets(clim: np.ndarray) -> dict:
    """AMK and AMH of the normal year (36 values, read as a cycle). Two-season area: the dry period that follows the wettest
    stretch; one-season area (no dasarian < 50 mm, or no three-dasarian total < 150 mm): amk None and the driest dasarian."""
    cyc = np.concatenate([clim, clim, clim[:2]])          # two years and the two dasarian the rule looks ahead
    dry, wet = dry_at(cyc)[:72], wet_at(cyc)[:72]
    driest = int(np.argmin(clim))
    if not dry[:36].any():
        return {"tipe": "satu musim (hujan sepanjang tahun)", "amk": None, "amh": None, "panjang": 0, "terkering": driest}
    if not wet[:36].any():
        return {"tipe": "satu musim (kering sepanjang tahun)", "amk": None, "amh": None, "panjang": 36, "terkering": driest}
    # a dry onset is a dasarian meeting the dry rule right after a wet one (the season changes there); the main dry season is
    # the longest such period
    best = None
    for i in range(36, 72):
        if dry[i] and not dry[i - 1]:
            j = next((k for k in range(i + 1, i + 36) if wet[k]), None)
            n = (j - i) if j is not None else 36
            if best is None or n > best[2]:
                best = (i % 36, None if j is None else j % 36, n)
    return {"tipe": "dua musim", "amk": best[0], "amh": best[1], "panjang": best[2], "terkering": driest}


def year_onsets(series: np.ndarray, years: list[int], centre: int) -> list[dict]:
    """series: continuous dasarian totals from 1 January of years[0]; AMK of each year within WINDOW of `centre`."""
    dry, wet = dry_at(series), wet_at(series)
    out = []
    for y, Y in enumerate(years):
        c = 36 * y + centre
        lo, hi = max(c - WINDOW, 0), c + WINDOW + 1
        end = len(series) - 2                                  # the rule looks two dasarian ahead
        k = next((i for i in range(lo, min(hi, end)) if dry[i]), None)
        if k is None:
            out.append({"tahun": Y, "amk": None, "status": "data belum lengkap" if hi > end else "tidak ada kemarau"})
            continue
        # a season lasts at least three dasarian (BMKG, "satu periode musim"), so the AMH is searched from the third after the AMK
        j = next((i for i in range(k + 3, min(k + MAX_DRY + 1, end)) if wet[i]), None)
        rec = {"tahun": Y, "amk": k - 36 * y, "amk_label": label(k), "status": "kemarau"}
        if j is None:
            rec.update(amh=None, amh_label=None, panjang_dasarian=None,
                       status="kemarau, akhir belum terlihat" if k + MAX_DRY >= end else f"kemarau > {MAX_DRY} dasarian")
        else:
            rec.update(amh=j - 36 * y, amh_label=label(j), panjang_dasarian=j - k)
        rec["hujan_kemarau_mm"] = round(float(series[k:j].sum()), 1) if j is not None else None
        out.append(rec)
    return out


def shift(d: int | None, n: int | None) -> str | None:
    """BMKG wording for a year's onset against the normal: maju (earlier), sama, mundur (later), with the dasarian count."""
    if d is None or n is None:
        return None
    s = int(d) - int(n)
    return "sama" if s == 0 else (f"maju {-s}" if s < 0 else f"mundur {s}")


def run(chirps: Path, out: Path, normal=(1991, 2020)) -> tuple[pd.DataFrame, pd.DataFrame]:
    b = pd.read_csv(chirps, parse_dates=["start"])
    b = b[b.start.dt.day.isin([1, 11, 21])]
    b["i"] = (b.start.dt.month - 1) * 3 + (b.start.dt.day // 10)
    b["year"] = b.start.dt.year
    # the KHG mean: units weighted by their CHIRPS pixel count (a proxy for area)
    w = b.groupby("unit_id").n_px.max()
    k = b.assign(w=b.unit_id.map(w)).assign(wm=lambda t: t.mm * t.w).groupby(["start", "year", "i"], as_index=False)[["wm", "w"]].sum()
    k["mm"], k["unit_id"] = k.wm / k.w, "KHG"
    b = pd.concat([b[["unit_id", "start", "year", "i", "mm"]], k[["unit_id", "start", "year", "i", "mm"]]])
    years = sorted(b.year.unique())
    rows, yrows = [], []
    for u, g in b.groupby("unit_id", sort=False):
        g = g.sort_values("start")
        full = pd.Series(np.nan, index=pd.MultiIndex.from_product([years, range(36)]))
        full.loc[list(zip(g.year, g.i))] = g.mm.to_numpy()
        series = full.to_numpy()
        last = int(np.where(~np.isnan(series))[0].max())
        series = series[: last + 1]
        clim = full.loc[normal[0]:normal[1]].groupby(level=1).mean().to_numpy()
        n = normal_onsets(clim)
        centre = n["amk"] if n["amk"] is not None else n["terkering"]
        ys = year_onsets(np.nan_to_num(series, nan=0.0), years, centre)
        for r in ys:
            r.update(unit_id=u, geser_terhadap_normal=shift(r.get("amk"), n["amk"]))
        yrows += ys
        done = pd.DataFrame([r for r in ys if r["status"] == "kemarau" and r.get("amh") is not None and normal[0] <= r["tahun"] <= normal[1]])
        none = sum(r["status"] == "tidak ada kemarau" and normal[0] <= r["tahun"] <= normal[1] for r in ys)
        rows.append({"unit_id": u, "tipe_musim": n["tipe"],
                     "amk_normal": None if n["amk"] is None else label(n["amk"]), "amh_normal": None if n["amh"] is None else label(n["amh"]),
                     "panjang_normal_dasarian": n["panjang"], "dasarian_terkering": label(n["terkering"]),
                     "hujan_terkering_mm": round(float(clim.min()), 1), "hujan_tahunan_mm": round(float(clim.sum()), 0),
                     "tahun_tanpa_kemarau": int(none),
                     "amk_median": None if done.empty else label(int(round(done.amk.median()))),
                     "amk_paling_awal": None if done.empty else label(int(done.amk.min())),
                     "amk_paling_akhir": None if done.empty else label(int(done.amk.max())),
                     "panjang_median_dasarian": None if done.empty else float(done.panjang_dasarian.median())})
    U, Y = pd.DataFrame(rows), pd.DataFrame(yrows)
    Y = Y[["unit_id", "tahun", "status", "amk_label", "amh_label", "panjang_dasarian", "hujan_kemarau_mm", "geser_terhadap_normal", "amk", "amh"]]
    out.mkdir(parents=True, exist_ok=True)
    U.to_csv(out / "musim_unit.csv", index=False)
    Y.to_csv(out / "musim_tahunan.csv", index=False, float_format="%.1f")
    (out / "musim.json").write_text(json.dumps({"input": str(chirps), "normal": list(normal), "rule": "BMKG PMK 2024: AMK d0<50 and d0+d1+d2<150; "
                                                "AMH d0>=50 and d0+d1+d2>=150", "window_dasarian": WINDOW, "written": str(date.today())}, indent=1),
                                     encoding="utf-8")
    report(U, Y, out, normal)
    return U, Y


def report(U: pd.DataFrame, Y: pd.DataFrame, out: Path, normal) -> None:
    k = U[U.unit_id == "KHG"].iloc[0]
    ky = Y[Y.unit_id == "KHG"]
    sub = U[U.unit_id != "KHG"]
    lines = [f"# Musim kemarau per sub-KHG (aturan dasarian BMKG)", "",
             f"Normal {normal[0]}-{normal[1]}, CHIRPS. KHG mean: {k.tipe_musim}; normal AMK {k.amk_normal}, AMH {k.amh_normal}, "
             f"{k.panjang_normal_dasarian} dasarian; driest dasarian {k.dasarian_terkering} ({k.hujan_terkering_mm} mm); "
             f"{k.tahun_tanpa_kemarau} of {normal[1] - normal[0] + 1} normal years without a dry season.", "",
             f"Sub-KHG: {len(sub)}; types {sub.tipe_musim.value_counts().to_dict()}; normal AMK {sub.amk_normal.value_counts().to_dict()}.", "",
             "| Year | Status | AMK | AMH | Length (dasarian) | Rain in the dry season (mm) | Against normal |", "|---|---|---|---|---|---|---|"]
    for _, r in ky.iterrows():
        f = lambda v: "" if v is None or (isinstance(v, float) and np.isnan(v)) else v
        lines.append(f"| {r.tahun} | {r.status} | {f(r.amk_label)} | {f(r.amh_label)} | {f(r.panjang_dasarian)} | {f(r.hujan_kemarau_mm)} | {f(r.geser_terhadap_normal)} |")
    (out / "musim.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def figure(chirps: Path, out: Path, units: Path | None = None, normal=(1991, 2020), title: str = "") -> Path:
    """musim.png: A the normal dasarian rain of the KHG mean with the 50 mm line and the normal dry season; B the dry season of
    every year (AMK to AMH); C the normal AMK per sub-KHG on a map (needs `units`, the subkhg_units.gpkg)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    U = pd.read_csv(out / "musim_unit.csv")
    Y = pd.read_csv(out / "musim_tahunan.csv")
    b = pd.read_csv(chirps, parse_dates=["start"])
    b = b[b.start.dt.day.isin([1, 11, 21]) & b.start.dt.year.between(*normal)]
    b["i"] = (b.start.dt.month - 1) * 3 + b.start.dt.day // 10
    w = b.groupby("unit_id").n_px.max()
    b["w"] = b.unit_id.map(w)
    clim = (b.assign(wm=b.mm * b.w).groupby(["start", "i"])[["wm", "w"]].sum().assign(mm=lambda t: t.wm / t.w)
            .groupby(level="i").mm.mean().reindex(range(36)))
    k = U[U.unit_id == "KHG"].iloc[0]
    lab = {label(i): i for i in range(36)}
    ink, teal, gold, red = "#0d2621", "#1f8a7a", "#c9a227", "#b8433a"
    has_map = units is not None and Path(units).exists()
    fig = plt.figure(figsize=(11, 7.2))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.55, 1], height_ratios=[1, 1.35], hspace=.38, wspace=.18)
    ax = fig.add_subplot(gs[0, 0])
    x = np.arange(36)
    dry = np.zeros(36, bool)
    if isinstance(k.amk_normal, str) and isinstance(k.amh_normal, str):
        a0, a1 = lab[k.amk_normal], lab[k.amh_normal]
        dry[[i % 36 for i in range(a0, a0 + (a1 - a0) % 36)]] = True
        ax.axvspan(a0 - .5, a0 + (a1 - a0) % 36 - .5, color=gold, alpha=.18, lw=0)
        ax.text(a0 - .3, clim.max() * .97, f"kemarau normal\n{k.amk_normal} s.d. {k.amh_normal}", fontsize=7.5, color=ink, va="top")
    ax.bar(x, clim.to_numpy(), color=np.where(clim.to_numpy() < DRY, gold, teal), width=.8)
    ax.axhline(DRY, color=red, lw=1, ls="--")
    ax.text(35.8, DRY, "50 mm", color=red, fontsize=7.5, ha="left", va="center", clip_on=False)
    ax.set_xticks(range(1, 36, 3), BULAN, fontsize=8)
    ax.set_xlim(-.6, 35.6)
    ax.set_ylabel("mm per dasarian", fontsize=8.5)
    ax.set_title(f"A  Hujan normal per dasarian ({normal[0]}-{normal[1]}), rata-rata KHG", fontsize=9.5, loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=8)
    # B: every year
    bx = fig.add_subplot(gs[1, 0])
    ky = Y[Y.unit_id == "KHG"].sort_values("tahun")
    for _, r in ky.iterrows():
        if pd.notna(r.amk) and pd.isna(r.amh):            # still dry when the record ends: an open bar to the last dasarian
            end_i = (int(pd.read_csv(chirps, usecols=["start"]).start.max()[5:7]) - 1) * 3 + 3
            bx.barh(r.tahun, end_i - r.amk, left=r.amk, height=.7, color="white", edgecolor=red, hatch="////", lw=.8)
            bx.text(end_i + .3, r.tahun, "masih kemarau di akhir data", fontsize=6.5, va="center", color=red)
            continue
        if pd.notna(r.amk):
            e = r.amh
            long_ = pd.notna(r.panjang_dasarian) and r.panjang_dasarian >= 9
            bx.barh(r.tahun, e - r.amk, left=r.amk, height=.7, color=red if long_ else gold)
            if long_:
                bx.text(e + .3, r.tahun, f"{int(r.panjang_dasarian)} dasarian", fontsize=6.5, va="center", color=red)
        else:
            bx.text(9.5, r.tahun, r.status, fontsize=6.5, va="center", color="#777")
    if isinstance(k.amk_normal, str):
        bx.axvline(lab[k.amk_normal], color=ink, lw=.8, ls=":")
    bx.set_xticks(range(10, 36, 3), BULAN[3:], fontsize=8)
    bx.set_xlim(9, 36)
    bx.invert_yaxis()
    bx.set_yticks(ky.tahun[::2])
    bx.tick_params(labelsize=7.5)
    bx.spines[["top", "right"]].set_visible(False)
    bx.set_title("B  Musim kemarau tiap tahun: awal (AMK) sampai awal musim hujan (AMH)", fontsize=9.5, loc="left")
    bx.text(1, -.13, "merah: 9 dasarian (3 bulan) atau lebih; garis titik: AMK normal", transform=bx.transAxes, ha="right", fontsize=7, color="#555")
    # C: map
    cx = fig.add_subplot(gs[:, 1])
    if has_map:
        import geopandas as gpd
        g = gpd.read_file(units).merge(U, on="unit_id", how="left")
        g["amk_i"] = g.amk_normal.map(lab)
        vals = sorted(g.amk_i.dropna().unique())
        cmap = plt.get_cmap("YlOrBr_r", max(len(vals), 2))
        for n_, v in enumerate(vals):
            g[g.amk_i == v].plot(ax=cx, color=cmap(n_), edgecolor="white", lw=.4, label=label(int(v)))
        g[g.amk_i.isna()].plot(ax=cx, color="#ddd", edgecolor="white", lw=.4)
        from matplotlib.patches import Patch
        hs = [Patch(facecolor=cmap(n_), edgecolor="#999", lw=.4, label=label(int(v))) for n_, v in enumerate(vals)]
        if g.amk_i.isna().any():
            hs.append(Patch(color="#ddd", label="satu musim (tanpa kemarau normal)"))
        cx.legend(handles=hs, title="AMK normal (lebih gelap = lebih awal)", fontsize=7.5, title_fontsize=8, frameon=False,
                  loc="upper center", bbox_to_anchor=(.5, -.02), ncol=2)
        cx.set_axis_off()
        cx.set_title("C  Awal musim kemarau normal per sub-KHG", fontsize=9.5, loc="left")
    else:
        cx.set_axis_off()
    if title:
        fig.suptitle(title, fontsize=11, x=.06, ha="left", color=ink)
    f = out / "musim.png"
    fig.savefig(f, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return f


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--chirps", required=True, help="balance_chirps_dekad.csv")
    ap.add_argument("--out", required=True)
    ap.add_argument("--normal", nargs=2, type=int, default=[1991, 2020])
    ap.add_argument("--units", help="subkhg_units.gpkg: draws musim.png with a map of the normal AMK")
    ap.add_argument("--title", default="")
    a = ap.parse_args(argv)
    U, Y = run(Path(a.chirps), Path(a.out), tuple(a.normal))
    print("figure:", figure(Path(a.chirps), Path(a.out), Path(a.units) if a.units else None, tuple(a.normal), a.title))
    print(U[U.unit_id == "KHG"].T.to_string())


if __name__ == "__main__":
    main()
