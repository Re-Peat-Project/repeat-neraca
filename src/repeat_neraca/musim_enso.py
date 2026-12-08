"""Does El Nino (and the Indian Ocean Dipole) lengthen the dry season? A test on the output of repeat_neraca.musim.

Unit: the season (one year), KHG mean, 1991 to the last complete year; sub-KHG checked separately for consistency.
Hypothesis, one-sided, fixed before the test: in El Nino years the BMKG dry season is longer and June-October rain is lower.

Indices (downloaded once into <cache>):
  RONI  NOAA CPC Relative Oceanic Nino Index, 3-month seasons (https://www.cpc.ncep.noaa.gov/data/indices/RONI.ascii.txt);
        an El Nino (La Nina) episode is >= 5 consecutive overlapping seasons at >= +0.5 (<= -0.5) C. Year value: mean of
        JJA, JAS, ASO, SON (seasons centred July-October, the dry season); El Nino year: JAS or ASO inside an episode.
  DMI   Dipole Mode Index, HadISST (NOAA PSL, https://psl.noaa.gov/gcos_wgsp/Timeseries/Data/dmi.had.long.data). Year value:
        mean of July-October; positive IOD year: >= +0.4 C (the Bureau of Meteorology's threshold, here on a 4-month mean).
Measures per year: dry-season length in dasarian (0 if no dry season), AMK (dasarian index; years without one left out),
rain in June-October (dasarian 15-29; does not depend on the 50 mm threshold), rain per dasarian of the dry season (the total
would grow with the length alone).
Tests: Mann-Whitney U (El Nino vs other years, one-sided) and a permutation test of the difference in means (20,000 draws);
Spearman rank correlation with RONI and DMI; least squares on both indices together (standardized), for the share each
explains; Fisher's exact test for long dry seasons (>= 9 dasarian) in El Nino years.

CLI: python -m repeat_neraca.musim_enso --musim <runs/musim> --chirps <balance_chirps_dekad.csv> [--cache <folder>]
Writes <musim>/enso_tahunan.csv, enso_uji.json, enso.md, enso.png
"""
from __future__ import annotations

import argparse
import json
import os
import urllib.request
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

RONI_URL = "https://www.cpc.ncep.noaa.gov/data/indices/RONI.ascii.txt"
DMI_URL = "https://psl.noaa.gov/gcos_wgsp/Timeseries/Data/dmi.had.long.data"
SEAS = ["DJF", "JFM", "FMA", "MAM", "AMJ", "MJJ", "JJA", "JAS", "ASO", "SON", "OND", "NDJ"]   # centre months 1..12
LONG = 9


def _get(url: str, f: Path) -> str:
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(url, headers={"User-Agent": "repeat-neraca"})
        f.write_bytes(urllib.request.urlopen(req, timeout=60).read())
    return f.read_text(encoding="utf-8", errors="ignore")


def roni(cache: Path) -> pd.DataFrame:
    """RONI per season with the episode flags (CPC: >= 5 consecutive overlapping seasons at +-0.5)."""
    rows = [l.split() for l in _get(RONI_URL, cache / "RONI.ascii.txt").splitlines()[1:] if l.strip()]
    r = pd.DataFrame(rows, columns=["seas", "yr", "anom"]).astype({"yr": int, "anom": float})
    r["m"] = r.seas.map({s: i + 1 for i, s in enumerate(SEAS)})
    r = r.sort_values(["yr", "m"]).reset_index(drop=True)
    for name, cond in (("el_nino", r.anom >= 0.5), ("la_nina", r.anom <= -0.5)):
        run = (cond != cond.shift()).cumsum()
        size = cond.groupby(run).transform("size")
        r[name] = cond & (size >= 5)
    return r


def dmi(cache: Path) -> pd.DataFrame:
    lines = _get(DMI_URL, cache / "dmi.had.long.data").splitlines()
    rows = []
    for l in lines[1:]:
        p = l.split()
        if len(p) == 13 and p[0].isdigit():
            rows += [(int(p[0]), m + 1, float(v)) for m, v in enumerate(p[1:])]
    d = pd.DataFrame(rows, columns=["yr", "m", "dmi"])
    return d[d.dmi > -99]


def yearly(musim: Path, chirps: Path, cache: Path, unit: str = "KHG") -> pd.DataFrame:
    Y = pd.read_csv(musim / "musim_tahunan.csv")
    y = Y[Y.unit_id == unit].copy()
    y["panjang"] = np.where(y.status == "tidak ada kemarau", 0, y.panjang_dasarian)
    y["hujan_per_dasarian_kemarau"] = y.hujan_kemarau_mm / y.panjang_dasarian       # a longer season adds up more rain: use the rate
    b = pd.read_csv(chirps, parse_dates=["start"])
    b = b[b.start.dt.day.isin([1, 11, 21])]
    b["i"] = (b.start.dt.month - 1) * 3 + b.start.dt.day // 10
    w = b.groupby("unit_id").n_px.max()
    if unit == "KHG":
        b["w"] = b.unit_id.map(w)
        g = b.assign(wm=b.mm * b.w).groupby(["start", "i"])[["wm", "w"]].sum()
        s = (g.wm / g.w).rename("mm").reset_index()
    else:
        s = b[b.unit_id == unit][["start", "i", "mm"]]
    s["yr"] = s.start.dt.year
    jo = s[s.i.between(15, 29)].groupby("yr").agg(hujan_jun_okt_mm=("mm", "sum"), n=("mm", "size"))
    y = y.merge(jo[jo.n == 15][["hujan_jun_okt_mm"]], left_on="tahun", right_index=True, how="left")
    r = roni(cache)
    rs = r[r.m.between(7, 10)].groupby("yr").agg(roni=("anom", "mean"), n=("anom", "size"))
    rs = rs[rs.n == 4]
    rs["el_nino"] = r[r.m.isin([8, 9])].groupby("yr").el_nino.any()
    rs["la_nina"] = r[r.m.isin([8, 9])].groupby("yr").la_nina.any()
    d = dmi(cache)
    ds = d[d.m.between(7, 10)].groupby("yr").agg(dmi=("dmi", "mean"), n=("dmi", "size"))
    ds = ds[ds.n == 4]
    y = y.merge(rs[["roni", "el_nino", "la_nina"]], left_on="tahun", right_index=True, how="left")
    y = y.merge(ds[["dmi"]], left_on="tahun", right_index=True, how="left")
    y["iod_positif"] = y.dmi >= 0.4
    y["fase"] = np.select([y.el_nino == True, y.la_nina == True], ["El Nino", "La Nina"], "Netral")  # noqa: E712
    return y


def perm_diff(a: np.ndarray, b: np.ndarray, n=20000, seed=1) -> float:
    """One-sided p that mean(a) - mean(b) is at least the observed by chance (labels shuffled)."""
    rng = np.random.default_rng(seed)
    x, k, obs = np.concatenate([a, b]), len(a), a.mean() - b.mean()
    hits = sum((p[:k].mean() - p[k:].mean()) >= obs for p in (rng.permutation(x) for _ in range(n)))
    return (hits + 1) / (n + 1)


def ols(y: np.ndarray, X: np.ndarray, names: list[str]) -> dict:
    """Least squares on standardized predictors: coefficient, t, two-sided p, and R2."""
    Z = (X - X.mean(0)) / X.std(0, ddof=1)
    A = np.column_stack([np.ones(len(y)), Z])
    beta, *_ = np.linalg.lstsq(A, y, rcond=None)
    res = y - A @ beta
    dof = len(y) - A.shape[1]
    s2 = res @ res / dof
    se = np.sqrt(np.diag(s2 * np.linalg.inv(A.T @ A)))
    t = beta / se
    p = 2 * stats.t.sf(np.abs(t), dof)
    r2 = 1 - (res @ res) / ((y - y.mean()) @ (y - y.mean()))
    return {"r2": round(float(r2), 3), "n": int(len(y)),
            **{n_: {"per_sd": round(float(beta[i + 1]), 2), "t": round(float(t[i + 1]), 2), "p": round(float(p[i + 1]), 4)}
               for i, n_ in enumerate(names)}}


def test(y: pd.DataFrame) -> dict:
    c = y.dropna(subset=["roni", "dmi", "hujan_jun_okt_mm", "panjang"])
    en, ot = c[c.el_nino == True], c[c.el_nino != True]  # noqa: E712
    out = {"tahun": [int(c.tahun.min()), int(c.tahun.max())], "n": len(c), "el_nino": en.tahun.tolist(),
           "iod_positif": c[c.iod_positif].tahun.tolist(), "la_nina": c[c.la_nina == True].tahun.tolist()}  # noqa: E712
    for m, sign in (("panjang", "greater"), ("hujan_jun_okt_mm", "less"), ("hujan_per_dasarian_kemarau", "less")):
        a, b = en[m].dropna().to_numpy(float), ot[m].dropna().to_numpy(float)
        u = stats.mannwhitneyu(a, b, alternative=sign)
        pp = perm_diff(a, b) if sign == "greater" else perm_diff(-a, -b)
        out[m] = {"median_el_nino": round(float(np.median(a)), 1), "median_lain": round(float(np.median(b)), 1),
                  "mean_el_nino": round(float(a.mean()), 1), "mean_lain": round(float(b.mean()), 1),
                  "mann_whitney_p": round(float(u.pvalue), 4), "permutasi_p": round(float(pp), 4),
                  "spearman_roni": [round(float(v), 3) for v in stats.spearmanr(c.roni, c[m], nan_policy="omit")],
                  "spearman_dmi": [round(float(v), 3) for v in stats.spearmanr(c.dmi, c[m], nan_policy="omit")]}
    a = c.dropna(subset=["amk"])
    out["amk"] = {"median_el_nino": float(a[a.el_nino == True].amk.median()), "median_lain": float(a[a.el_nino != True].amk.median()),  # noqa: E712
                  "mann_whitney_p_lebih_awal": round(float(stats.mannwhitneyu(a[a.el_nino == True].amk, a[a.el_nino != True].amk,  # noqa: E712
                                                                               alternative="less").pvalue), 4)}
    long_ = c.panjang >= LONG
    tab = [[int((long_ & (c.el_nino == True)).sum()), int((~long_ & (c.el_nino == True)).sum())],  # noqa: E712
           [int((long_ & (c.el_nino != True)).sum()), int((~long_ & (c.el_nino != True)).sum())]]  # noqa: E712
    out["kemarau_panjang"] = {"tabel_[[EN_panjang, EN_pendek], [lain_panjang, lain_pendek]]": tab,
                              "fisher_p": round(float(stats.fisher_exact(tab, alternative="greater").pvalue), 4)}
    X = c[["roni", "dmi"]].to_numpy(float)
    out["regresi_hujan_jun_okt"] = ols(c.hujan_jun_okt_mm.to_numpy(float), X, ["roni", "dmi"])
    out["regresi_panjang"] = ols(c.panjang.to_numpy(float), X, ["roni", "dmi"])
    out["korelasi_roni_dmi"] = round(float(stats.pearsonr(c.roni, c.dmi)[0]), 3)
    out["sd_indeks"] = {"roni": round(float(c.roni.std()), 3), "dmi": round(float(c.dmi.std()), 3)}
    grp = c.groupby([c.el_nino == True, c.iod_positif]).agg(n=("tahun", "size"), panjang_median=("panjang", "median"),  # noqa: E712
                                                           hujan_jun_okt=("hujan_jun_okt_mm", "median"), tahun=("tahun", list))
    out["el_nino_x_iod"] = [{"el_nino": bool(k[0]), "iod_positif": bool(k[1]), "n": int(r.n), "panjang_median": float(r.panjang_median),
                             "hujan_jun_okt_median": round(float(r.hujan_jun_okt), 0), "tahun": r.tahun} for k, r in grp.iterrows()]
    return out


def per_unit(musim: Path, chirps: Path, cache: Path) -> pd.DataFrame:
    units = [u for u in pd.read_csv(musim / "musim_unit.csv").unit_id if u != "KHG"]
    rows = []
    for u in units:
        c = yearly(musim, chirps, cache, u).dropna(subset=["roni", "dmi", "hujan_jun_okt_mm", "panjang"])
        en, ot = c[c.el_nino == True], c[c.el_nino != True]  # noqa: E712
        rows.append({"unit_id": u, "rho_roni_panjang": stats.spearmanr(c.roni, c.panjang)[0],
                     "rho_roni_hujan": stats.spearmanr(c.roni, c.hujan_jun_okt_mm)[0],
                     "rho_dmi_hujan": stats.spearmanr(c.dmi, c.hujan_jun_okt_mm)[0],
                     "p_panjang": stats.mannwhitneyu(en.panjang, ot.panjang, alternative="greater").pvalue,
                     "p_hujan": stats.mannwhitneyu(en.hujan_jun_okt_mm, ot.hujan_jun_okt_mm, alternative="less").pvalue})
    return pd.DataFrame(rows)


def figure(y: pd.DataFrame, out: Path, title: str = "") -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, teal, gold, red, blue = "#0d2621", "#1f8a7a", "#c9a227", "#b8433a", "#3b6ea8"
    c = y.dropna(subset=["roni"])
    col = np.select([c.el_nino == True, c.la_nina == True], [red, blue], "#999")  # noqa: E712
    fig, axs = plt.subplots(1, 3, figsize=(12, 4.2), gridspec_kw={"width_ratios": [1.6, 1, 1.1], "wspace": .5})
    ax = axs[0]
    ax.bar(c.tahun, c.hujan_jun_okt_mm, color=col, width=.75)
    ax.set_ylabel("Hujan Juni-Oktober (mm)", fontsize=8.5)
    ax2 = ax.twinx()
    ax2.plot(c.tahun, c.roni, color=ink, lw=1, marker="o", ms=2.5)
    ax2.axhline(0, color=ink, lw=.5)
    ax2.set_ylabel("RONI Jul-Okt (°C)", fontsize=8.5)
    ax.set_title("A  Hujan musim kemarau dan indeks El Nino per tahun", fontsize=9.5, loc="left")
    for a in (ax, ax2):
        a.tick_params(labelsize=7.5)
    ax.spines[["top"]].set_visible(False)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=red, label="El Nino"), Patch(color="#999", label="netral"), Patch(color=blue, label="La Nina"),
                       plt.Line2D([], [], color=ink, marker="o", ms=2.5, lw=1, label="RONI")],
              fontsize=7, frameon=False, loc="upper center", bbox_to_anchor=(.5, -.08), ncol=4)
    bx = axs[1]
    for f_, cc in (("La Nina", blue), ("Netral", "#999"), ("El Nino", red)):
        v = c[c.fase == f_].panjang
        x = {"La Nina": 0, "Netral": 1, "El Nino": 2}[f_]
        bx.scatter(np.full(len(v), x) + np.linspace(-.12, .12, len(v)), v, color=cc, s=18, zorder=3)
        bx.hlines(v.median(), x - .25, x + .25, color=ink, lw=1.5)
    for (f_, v), g_ in c[c.panjang >= LONG].groupby(["fase", "panjang"]):          # years sharing a value share one label
        x = {"La Nina": 0, "Netral": 1, "El Nino": 2}[f_]
        bx.text(x + .17, v, ", ".join(str(int(t)) for t in g_.tahun), fontsize=6.5, va="center")
    bx.set_xticks([0, 1, 2], ["La Nina", "Netral", "El Nino"], fontsize=8)
    bx.set_ylabel("Panjang musim kemarau (dasarian)", fontsize=8.5)
    bx.set_title("B  Panjang kemarau menurut fase ENSO", fontsize=9.5, loc="left")
    bx.tick_params(labelsize=7.5)
    bx.spines[["top", "right"]].set_visible(False)
    cx = axs[2]
    sc = cx.scatter(c.dmi, c.hujan_jun_okt_mm, c=c.roni, cmap="RdBu_r", vmin=-2, vmax=2, s=24, edgecolor=ink, lw=.3)
    for _, r in c[c.panjang >= LONG].iterrows():
        cx.text(r.dmi + .03, r.hujan_jun_okt_mm, str(int(r.tahun)), fontsize=6.5, va="center")
    cx.axvline(.4, color=ink, lw=.6, ls=":")
    cx.text(.42, c.hujan_jun_okt_mm.max(), "IOD positif", fontsize=6.5, va="top", color=ink)
    cx.set_xlabel("DMI Jul-Okt (°C)", fontsize=8.5)
    cx.set_ylabel("Hujan Juni-Oktober (mm)", fontsize=8.5)
    cx.set_title("C  Dipol Samudra Hindia (IOD)", fontsize=9.5, loc="left")
    cx.set_xlim(c.dmi.min() - .1, c.dmi.max() + .35)
    cb = fig.colorbar(sc, ax=cx, fraction=.05, pad=.04)
    cb.set_label("RONI", fontsize=7.5)
    cb.ax.tick_params(labelsize=7)
    cx.tick_params(labelsize=7.5)
    cx.spines[["top", "right"]].set_visible(False)
    if title:
        fig.suptitle(title, fontsize=10.5, x=.06, ha="left", y=1.02, color=ink)
    f = out / "enso.png"
    fig.savefig(f, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return f


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--musim", required=True, help="runs/musim folder of repeat_neraca.musim")
    ap.add_argument("--chirps", required=True)
    ap.add_argument("--cache", default=str(Path(os.environ.get("REPEAT_DATA", ".")) / "raw" / "enso"))
    ap.add_argument("--title", default="")
    a = ap.parse_args(argv)
    musim, cache = Path(a.musim), Path(a.cache)
    y = yearly(musim, Path(a.chirps), cache)
    y.drop(columns=["amk", "amh"]).to_csv(musim / "enso_tahunan.csv", index=False, float_format="%.3f")
    r = test(y)
    pu = per_unit(musim, Path(a.chirps), cache)
    r["sub_khg"] = {"n": len(pu), "rho_roni_panjang": [round(pu.rho_roni_panjang.min(), 2), round(pu.rho_roni_panjang.median(), 2), round(pu.rho_roni_panjang.max(), 2)],
                    "rho_roni_hujan": [round(pu.rho_roni_hujan.min(), 2), round(pu.rho_roni_hujan.median(), 2), round(pu.rho_roni_hujan.max(), 2)],
                    "rho_dmi_hujan": [round(pu.rho_dmi_hujan.min(), 2), round(pu.rho_dmi_hujan.median(), 2), round(pu.rho_dmi_hujan.max(), 2)],
                    "p_panjang_lt_0.05": int((pu.p_panjang < .05).sum()), "p_hujan_lt_0.05": int((pu.p_hujan < .05).sum())}
    pu.to_csv(musim / "enso_sub_khg.csv", index=False, float_format="%.4f")
    r["indeks"] = {"roni": RONI_URL, "dmi": DMI_URL, "diunduh": {f.name: date.fromtimestamp(f.stat().st_mtime).isoformat() for f in cache.glob("*")}}
    rr = roni(cache)
    last = rr[rr.yr == int(y.tahun.max())]
    r["roni_tahun_terakhir"] = {row.seas: row.anom for row in last[last.m >= 6].itertuples()}
    t26 = y[y.tahun == y.tahun.max()].iloc[0]
    r["tahun_terakhir"] = {k: (None if pd.isna(v) else (v if isinstance(v, (str, bool)) else float(v)))
                           for k, v in t26[["tahun", "status", "amk_label", "roni", "el_nino", "dmi"]].items()}
    (musim / "enso_uji.json").write_text(json.dumps(r, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)), encoding="utf-8")
    print(json.dumps(r, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    print("figure:", figure(y, musim, a.title))


if __name__ == "__main__":
    main()
