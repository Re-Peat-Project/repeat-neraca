#!/usr/bin/env python3
"""ICESat-2 canal levels against the LiDAR, per site and canal class: docs/figures/icesat2_vs_lidar.png.

  python scripts/icesat2_canal_summary.py

Reads docs/reports/icesat2_canal_levels_<khg>.csv (scripts/icesat2_canal_levels.py measure) and lidar_canal_levels_all.csv. Readings
over 3 m are dropped (sloped or noisy profiles). Left: medians at the same crossings (LiDAR read along the beam). Right: the ICESat-2
median against the LiDAR transect table (all canals, outside licences). Writes docs/reports/icesat2_canal_levels_summary.csv.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from scipy.stats import spearmanr

HERE = Path(__file__).resolve().parents[1]
REP = HERE / "docs" / "reports"
SITES = {"14.10.01": "Pulau Padang", "15.05-07-10.01": "Mendahara-Batanghari", "61.02-08.01": "Mempawah-Peniti", "14.10.03": "Pulau Tebing Tinggi"}
COL = {"Pulau Padang": "#1f8a7a", "Mendahara-Batanghari": "#c9a227", "Mempawah-Peniti": "#3b6ea8", "Pulau Tebing Tinggi": "#b8433a"}
MK = {"primer": "o", "sekunder": "s", "tersier": "^"}

rows = []
for k, n in SITES.items():
    t = pd.read_csv(REP / f"icesat2_canal_levels_{k}.csv")
    t = t[t.is2_level_m <= 3]
    t["dry"] = pd.to_datetime(t.day).dt.month.between(6, 10)
    for c, g in t.groupby("class"):
        p = g.dropna(subset=["lidar_level_m"])
        rows.append({"site": n, "cls": c.split()[-1].lower(), "crossings": len(g), "is2_m": g.is2_level_m.median(),
                     "is2_wet_m": g[~g.dry].is2_level_m.median(), "is2_dry_m": g[g.dry].is2_level_m.median(),
                     "paired": len(p), "is2_paired_m": p.is2_level_m.median(), "lidar_paired_m": p.lidar_level_m.median()})
T = pd.DataFrame(rows)
L = pd.read_csv(REP / "lidar_canal_levels_all.csv")
L = L[L.zone == "luar izin"][["site", "cls", "median_m"]].rename(columns={"median_m": "lidar_table_m"})
T = T.merge(L, on=["site", "cls"], how="left")
T.to_csv(REP / "icesat2_canal_levels_summary.csv", index=False, float_format="%.3f")

fig, axs = plt.subplots(1, 2, figsize=(10, 4.6), sharey=True, gridspec_kw={"wspace": .1})
for ax, x, ttl in ((axs[0], "lidar_paired_m", "A  LiDAR di perpotongan yang sama"), (axs[1], "lidar_table_m", "B  tabel LiDAR (semua kanal, transek)")):
    for _, r in T.iterrows():
        ax.scatter(r[x], r.is2_m if x == "lidar_table_m" else r.is2_paired_m, color=COL[r.site], marker=MK[r.cls], s=45,
                   edgecolor="white", lw=.5)
    ax.plot([0, 2.2], [0, 2.2], color="#999", lw=.7, ls=":")
    rho = spearmanr(T[x], T.is2_m if x == "lidar_table_m" else T.is2_paired_m)[0]
    ax.set_title(f"{ttl}; Spearman {rho:.2f}", fontsize=9, loc="left")
    ax.set_xlabel("muka air kanal di bawah lahan, LiDAR (m)", fontsize=8.5)
    ax.set_xlim(0, 2.2); ax.set_ylim(0, 2.2)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=7.5)
axs[0].set_ylabel("muka air kanal di bawah lahan, ICESat-2 (m)", fontsize=8.5)
for s, c in COL.items():
    axs[1].scatter([], [], color=c, label=s, s=30)
for k, m in MK.items():
    axs[1].scatter([], [], color="#777", marker=m, label=f"kanal {k}", s=30)
axs[1].legend(fontsize=7, frameon=False, loc="upper left")
fig.suptitle("ICESat-2 ATL03 2019-2025 terhadap LiDAR 2 m: median per lokasi dan kelas kanal", fontsize=10, x=.02, ha="left")
fig.savefig(HERE / "docs" / "figures" / "icesat2_vs_lidar.png", dpi=200, bbox_inches="tight")
print(T.round(2).to_string(index=False))
