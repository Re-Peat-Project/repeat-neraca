#!/usr/bin/env python3
"""National default canal levels from the 2 m LiDAR sites: three members (dangkal, tengah, dalam) per canal class and zone.

  python scripts/canal_levels_table.py [--with 14.10.03]

Reads docs/reports/lidar_canal_levels_all.csv (scripts/summarise_lidar_canal_levels.py). Per class and zone (inside or outside the
managed licences) the site medians are pooled: dangkal = the shallowest site, tengah = the median of the sites, dalam = the deepest.
A zone with no site (licence canals where no site has them) takes the outside-licence members. Pulau Tebing Tinggi is left out by default:
its canals come out 1.5-2.3 m deep, which reads as a dry-canal flight while its flight date is unknown (--with 14.10.03 adds it).
Leave-one-site-out: each site predicted by the tengah member of the others, and whether it falls within their dangkal-dalam range.

Writes docs/reports/canal_levels_national.csv (with --drawdown / --drawdown-managed strings for repeat-neraca-model and the per-class
dict for repeat-pump's balance_drawdown_m) and docs/reports/canal_levels_loso.csv.
"""
import argparse
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[1]
REP = HERE / "docs" / "reports"
LEFT_OUT = {"14.10.03"}
EN = {"primer": "primary", "sekunder": "secondary", "tersier": "tertiary"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--with", dest="also", nargs="*", default=[], help="KHG codes left out by default to add back")
    a = ap.parse_args(argv)
    t = pd.read_csv(REP / "lidar_canal_levels_all.csv", dtype={"khg": str})
    t = t[~t.khg.isin(LEFT_OUT - set(a.also))]
    rows, loso = [], []
    for c in EN:
        for z in ("luar izin", "dalam izin"):
            m = t[(t.cls == c) & (t.zone == z)].set_index("site").median_m
            src = z
            if m.empty:
                m, src = t[(t.cls == c) & (t.zone == "luar izin")].set_index("site").median_m, "luar izin (tidak ada data)"
            rows.append({"cls": c, "zone": z, "from": src, "sites": len(m), "site_list": "; ".join(m.index),
                         "dangkal": m.min(), "tengah": m.median(), "dalam": m.max()})
            if src != z:
                continue
            for s in m.index:
                o = m.drop(s)
                if len(o):
                    loso.append({"cls": c, "zone": z, "site": s, "observed_m": m[s], "predicted_m": o.median(),
                                 "error_m": o.median() - m[s], "within_others_range": bool(o.min() <= m[s] <= o.max())})
    T, L = pd.DataFrame(rows), pd.DataFrame(loso)
    for mem in ("dangkal", "tengah", "dalam"):
        for z, col in (("luar izin", "drawdown"), ("dalam izin", "drawdown_managed")):
            s = T[T.zone == z].set_index("cls")[mem]
            T.loc[T.zone == z, f"{col}_{mem}"] = ",".join(f"{EN[c]}={s[c]:.2f}" for c in EN)
    T.to_csv(REP / "canal_levels_national.csv", index=False, float_format="%.3f")
    L.to_csv(REP / "canal_levels_loso.csv", index=False, float_format="%.3f")
    print(T[["cls", "zone", "from", "sites", "dangkal", "tengah", "dalam"]].round(2).to_string(index=False))
    print(L.round(2).to_string(index=False))
    print(f"leave-one-site-out: mean absolute error {L.error_m.abs().mean():.2f} m, largest {L.error_m.abs().max():.2f} m, "
          f"within the others' range {L.within_others_range.mean():.0%} of {len(L)}")


if __name__ == "__main__":
    main()
