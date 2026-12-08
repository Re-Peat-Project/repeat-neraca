"""Design dry year for the deficit and the pump sizing: the spread of 1991-2025, not one year.

SiTMAT-free (D27). Per KHG, from rain (CHIRPS, 1991 onwards) and actual evapotranspiration (MOD16A2GF, 2000-2025) per dasarian:

  CWD   cumulative water deficit, dasarian by dasarian: CWD_t = min(0, CWD_t-1 + P_t - ET_t). It falls while ET exceeds rain and
        returns to 0 once the rain has refilled it (Aragao et al. 2007, with the dasarian's actual ET in place of a fixed
        100 mm per month, as Malhi et al. 2009 discuss).
  MCWD  the deepest CWD of a season (mm, reported positive): the water that would carry the land through that dry season with
        no water released from storage, so an upper bound of the supply, like supply_rule.py's climatic shortfall.
        Season of year Y: 9 dasarian before to 27 after the normal AMK of repeat_neraca.musim (the driest normal dasarian where
        the KHG has one season).
  ET before 2000 and in 2026: the 2000-2025 mean of that dasarian (ET varies far less from year to year than rain); flagged
        `et_sumber = klimatologi`.

Design values from the years with a complete season, by the Weibull plotting position (rank / (n + 1)):
  median (1 in 2 years), P80 (1 in 5), P90 (1 in 10), the worst year; `tahun_desain` is the year closest to P90 and
  `tahun_basah` the year closest to P10, the dry and wet years for the groundwater model's ensemble (D27).
Also per year: the BMKG dry-season length and the shortfall over it (sum of ET - P from AMK to AMH, floored at 0).

CLI: python -m repeat_neraca.musim_desain --folder <03_neraca/inputs/musim_khg> --out <runs/musim_khg> [--unit <id>]
Writes desain_tahunan.csv, desain.json, desain.png in --out (and runs repeat_neraca.musim there first).
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from . import musim as M

WIN_BEFORE, WIN_AFTER = 9, 27


def series(folder: Path, unit: str | None = None) -> pd.DataFrame:
    """Continuous dasarian table (year, i, p, et, et_sumber) of one unit (default: the pixel-weighted mean of all)."""
    def read(name):
        x = pd.read_csv(folder / f"balance_{name}_dekad.csv", parse_dates=["start"])
        x = x[x.start.dt.day.isin([1, 11, 21]) & (x.n_px > 0) & x.mm.notna()]
        if unit:
            x = x[x.unit_id == unit]
        return x.groupby("start").apply(lambda g: np.average(g.mm, weights=g.n_px), include_groups=False)
    p, e = read("chirps"), read("mod16")
    t = pd.DataFrame({"p": p}).join(e.rename("et"))
    t["year"], t["i"] = t.index.year, (t.index.month - 1) * 3 + t.index.day // 10
    clim = t.dropna(subset=["et"]).groupby("i").et.mean()
    t["et_sumber"] = np.where(t.et.notna(), "MOD16", "klimatologi")
    t["et"] = t.et.fillna(t.i.map(clim))
    return t


def cwd(t: pd.DataFrame) -> np.ndarray:
    out, c = np.empty(len(t)), 0.0
    for k, w in enumerate((t.p - t.et).to_numpy()):
        c = min(0.0, c + w)
        out[k] = c
    return out


def yearly(t: pd.DataFrame, musim_dir: Path, unit_id: str) -> pd.DataFrame:
    U = pd.read_csv(musim_dir / "musim_unit.csv").set_index("unit_id").loc[unit_id]
    Y = pd.read_csv(musim_dir / "musim_tahunan.csv")
    Y = Y[Y.unit_id == unit_id].set_index("tahun")
    lab = {M.label(i): i for i in range(36)}
    centre = lab[U.amk_normal] if isinstance(U.amk_normal, str) else lab[U.dasarian_terkering]
    t = t.copy()
    t["cwd"] = cwd(t)
    t["k"] = np.arange(len(t))
    first = t.year.min()
    rows = []
    for y in sorted(t.year.unique()):
        a = 36 * (y - first) + centre
        w = t[(t.k >= a - WIN_BEFORE) & (t.k < a + WIN_AFTER)]
        complete = len(w) == WIN_BEFORE + WIN_AFTER
        r = {"tahun": int(y), "musim_lengkap": complete, "mcwd_mm": round(float(-w.cwd.min()), 1) if len(w) else None,
             "et_sumber": "MOD16" if (w.et_sumber == "MOD16").all() else ("klimatologi" if (w.et_sumber == "klimatologi").all() else "campuran"),
             "hujan_musim_mm": round(float(w.p.sum()), 0), "et_musim_mm": round(float(w.et.sum()), 0)}
        if y in Y.index:
            s = Y.loc[y]
            r.update(status_bmkg=s.status, amk=s.amk_label, amh=s.amh_label,
                     panjang_dasarian=0 if s.status == "tidak ada kemarau" else s.panjang_dasarian)
            if pd.notna(s.amk) and pd.notna(s.amh):
                k0 = 36 * (y - first) + int(s.amk)
                k1 = 36 * (y - first) + int(s.amh)
                seg = t[(t.k >= k0) & (t.k < k1)]
                r["kekurangan_musim_bmkg_mm"] = round(max(0.0, float((seg.et - seg.p).sum())), 1)
            elif s.status == "tidak ada kemarau":
                r["kekurangan_musim_bmkg_mm"] = 0.0
        rows.append(r)
    return pd.DataFrame(rows)


def design(d: pd.DataFrame, col: str = "mcwd_mm", last_complete: int = 2025) -> dict:
    x = d[d.musim_lengkap & (d.tahun <= last_complete)].dropna(subset=[col])
    v = np.sort(x[col].to_numpy())
    n = len(v)

    def q(p):          # Weibull plotting position: value with non-exceedance p
        return float(np.interp(p * (n + 1), np.arange(1, n + 1), v))

    out = {"n_tahun": n, "periode": [int(x.tahun.min()), int(x.tahun.max())], "median": round(q(.5), 0), "p80": round(q(.8), 0),
           "p90": round(q(.9), 0), "terburuk": round(float(v[-1]), 0), "tahun_terburuk": int(x.loc[x[col].idxmax(), "tahun"]),
           "p10": round(q(.1), 0)}
    out["tahun_desain"] = int(x.loc[(x[col] - out["p90"]).abs().idxmin(), "tahun"])
    out["tahun_basah"] = int(x.loc[(x[col] - out["p10"]).abs().idxmin(), "tahun"])
    x = x.assign(peluang_lampaui=1 - x[col].rank(method="average") / (n + 1))
    out["peringkat"] = {int(r.tahun): round(float(r.peluang_lampaui), 3) for r in x.itertuples()}
    return out


def figure(d: pd.DataFrame, des: dict, out: Path, title: str = "") -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, gold, red, teal = "#0d2621", "#c9a227", "#b8433a", "#1f8a7a"
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(11, 3.9), gridspec_kw={"width_ratios": [1.7, 1], "wspace": .28})
    c = np.where(d.et_sumber == "MOD16", gold, "#d9cfa6")
    ax.bar(d.tahun, d.mcwd_mm, color=c, width=.75)
    inc = d[~d.musim_lengkap]
    ax.bar(inc.tahun, inc.mcwd_mm, color="white", edgecolor=red, hatch="////", width=.75)
    for k, ls in (("median", ":"), ("p90", "--")):
        ax.axhline(des[k], color=ink if k == "median" else red, lw=.9, ls=ls)
        ax.text(d.tahun.min() - .6, des[k], f"{'median' if k == 'median' else 'P90 (1 dalam 10 tahun)'} {des[k]:.0f} mm",
                fontsize=7, va="bottom", color=ink if k == "median" else red)
    for y in (des["tahun_desain"], des["tahun_terburuk"]):
        v = float(d.loc[d.tahun == y, "mcwd_mm"].iloc[0])
        ax.text(y, v + 4, str(y), ha="center", fontsize=7, color=red)
    ax.set_ylabel("Defisit air kumulatif maksimum, MCWD (mm)", fontsize=8.5)
    ax.set_title("A  Defisit musim kemarau per tahun (hujan CHIRPS − ET MOD16)", fontsize=9.5, loc="left")
    ax.tick_params(labelsize=7.5)
    ax.spines[["top", "right"]].set_visible(False)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=gold, label="ET MOD16"), Patch(color="#d9cfa6", label="ET klimatologi (sebelum 2000)"),
                       Patch(facecolor="white", edgecolor=red, hatch="////", label="musim belum selesai")],
              fontsize=7, frameon=False, loc="upper left", ncol=3)
    x = d[d.musim_lengkap & (d.tahun <= des["periode"][1])].sort_values("mcwd_mm")
    n = len(x)
    bx.plot(1 - np.arange(1, n + 1) / (n + 1), x.mcwd_mm, "o-", color=ink, ms=3, lw=.8)
    for p_, k in ((.5, "median"), (.2, "p80"), (.1, "p90")):
        bx.plot(p_, des[k], "s", color=red, ms=5)
        bx.text(p_ + .02, des[k], f"1 dalam {round(1 / p_)} th: {des[k]:.0f} mm", fontsize=7, va="center", color=red)
    bx.set_xscale("log")
    bx.invert_xaxis()
    bx.set_xlabel("Peluang terlampaui dalam satu tahun", fontsize=8.5)
    bx.set_ylabel("MCWD (mm)", fontsize=8.5)
    bx.set_title("B  Kurva peluang (posisi Weibull)", fontsize=9.5, loc="left")
    bx.tick_params(labelsize=7.5)
    bx.spines[["top", "right"]].set_visible(False)
    if title:
        fig.suptitle(title, fontsize=10.5, x=.06, ha="left", y=1.03, color=ink)
    f = out / "desain.png"
    fig.savefig(f, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return f


def run(folder: Path, out: Path, unit: str | None = None, title: str = "") -> dict:
    M.run(folder / "balance_chirps_dekad.csv", out)
    uid = unit or "KHG"
    t = series(folder, unit)
    d = yearly(t, out, uid)
    des = design(d)
    des_bmkg = design(d.dropna(subset=["kekurangan_musim_bmkg_mm"]), "kekurangan_musim_bmkg_mm")
    des_len = design(d.dropna(subset=["panjang_dasarian"]), "panjang_dasarian")
    last = d.iloc[-1]
    res = {"mcwd": des, "kekurangan_musim_bmkg": {k: v for k, v in des_bmkg.items() if k != "peringkat"},
           "panjang_dasarian": {k: v for k, v in des_len.items() if k != "peringkat"},
           "tahun_terakhir": {k: (v.item() if hasattr(v, "item") else v) for k, v in last.items() if pd.notna(v)},
           "sumber": {"hujan": "CHIRPS v2 daily (Earth Engine)", "et": "MOD16A2GF 2000-2025; climatology before 2000 and in 2026"},
           "written": str(date.today())}
    d.to_csv(out / "desain_tahunan.csv", index=False)
    (out / "desain.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    figure(d, des, out, title)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--folder", required=True, help="folder with balance_chirps_dekad.csv (1991-) and balance_mod16_dekad.csv (2000-2025)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--unit")
    ap.add_argument("--title", default="")
    a = ap.parse_args(argv)
    r = run(Path(a.folder), Path(a.out), a.unit, a.title)
    print(json.dumps({k: v for k, v in r["mcwd"].items() if k != "peringkat"}, indent=1))


if __name__ == "__main__":
    main()
