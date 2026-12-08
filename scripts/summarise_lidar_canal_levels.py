#!/usr/bin/env python3
"""Canal levels in the 2 m LiDAR DTMs, inside and outside the managed licences, across KHG.

  python scripts/summarise_lidar_canal_levels.py      # reads docs/reports/lidar_canal_levels_*_licence.csv

Writes docs/reports/lidar_canal_levels_all.csv and docs/figures/lidar_canal_levels.png (median and interquartile range per class,
site and zone). The rows come from scripts/check_lidar_canal_levels.py --by-licence --csv.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

HERE = Path(__file__).resolve().parents[1]
NAME = {"14.10.01": "Pulau Padang", "14.10.03": "Pulau Tebing Tinggi", "15.05-07-10.01": "Mendahara-Batanghari", "61.02-08.01": "Mempawah-Peniti"}

t = pd.concat([pd.read_csv(f, dtype={"khg": str}) for f in sorted((HERE / "docs" / "reports").glob("lidar_canal_levels_*_licence.csv"))])
t["cls"] = t["class"].str.extract(r"Kanal (\w+)")[0].map({"Primer": "primer", "Sekunder": "sekunder", "Tersier": "tersier"})
t["zone"] = t["class"].str.contains("inside").map({True: "dalam izin", False: "luar izin"})
t["site"] = t.khg.map(NAME)
t.to_csv(HERE / "docs" / "reports" / "lidar_canal_levels_all.csv", index=False, float_format="%.3f")

fig, axs = plt.subplots(1, 3, figsize=(12.5, 4), sharey=True, gridspec_kw={"wspace": .16})
sites = list(NAME.values())
for ax, c in zip(axs, ["primer", "sekunder", "tersier"]):
    g = t[t.cls == c]
    for j, (z, col, dx) in enumerate((("luar izin", "#1f8a7a", -.12), ("dalam izin", "#b8433a", .12))):
        h = g[g.zone == z].set_index("site").reindex(sites)
        x = [i + dx for i in range(len(sites))]
        ax.errorbar(x, h.median_m, yerr=[h.median_m - h.q25_m, h.q75_m - h.median_m], fmt="o", color=col, ms=5, capsize=2, lw=1,
                    label=z if c == "primer" else None)
    for v, ls in ((0.4, ":"),):
        ax.axhline(v, color="#555", lw=.7, ls=ls)
    ax.set_xlim(-.5, len(sites) - .5)
    ax.set_xticks(range(len(sites)), [s.replace("-", "-\n").replace("Pulau ", "P. ").replace(" Tinggi", "\nTinggi") for s in sites], fontsize=7.5)
    ax.set_title(f"Kanal {c}", fontsize=9.5, loc="left")
    ax.invert_yaxis() if c == "primer" else None
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=7.5)
axs[0].set_ylabel("muka air kanal di bawah lahan (m)\nmedian dan kuartil, LiDAR 2 m", fontsize=8.5)
axs[2].text(len(sites) - .5, .36, "0,4 m: puncak sekat (dA)", fontsize=7, color="#555", ha="right", va="bottom")
axs[0].legend(fontsize=7.5, frameon=False, loc="lower left")
f = HERE / "docs" / "figures" / "lidar_canal_levels.png"
fig.savefig(f, dpi=200, bbox_inches="tight")
print(t[["site", "cls", "zone", "transects", "q25_m", "median_m", "q75_m", "found"]].round(2).to_string(index=False))
print(f)
