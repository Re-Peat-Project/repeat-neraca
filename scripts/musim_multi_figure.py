"""Summary figure of scripts/musim_multi.py: docs/figures/musim_multi.png (El Nino link and design MCWD per KHG)."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parents[1]
SHORT = {"15.05-07-10.01": "Mendahara-Batanghari (Jambi)", "14.10.01": "Pulau Padang (Riau)", "14.05-08.01": "Siak-Kampar (Riau)",
         "16.02.01": "Sugihan-Lumpur (Sumsel)", "61.71-12-03.01": "Kapuas-Ambawang (Kalbar)", "62.11-14.02": "Kahayan-Sebangau (Kalteng)",
         "63.03-05.01": "Barito-Alalak (Kalsel)", "65.03.01": "Sebuku-Sembakung (Kaltara)", "91.16.10": "Alekikosi Digoel (Papua Sel.)"}

s = pd.read_csv(HERE / "docs" / "reports" / "musim_multi.csv", dtype={"code": str}).sort_values("rho_roni_mcwd")
s["nama_pendek"] = s.code.map(SHORT)
ink, red, gold, blue, grey = "#0d2621", "#b8433a", "#c9a227", "#3b6ea8", "#999"
fig, (ax, bx) = plt.subplots(1, 2, figsize=(12, 4.6), sharey=True, gridspec_kw={"width_ratios": [1, 1.3], "wspace": .06})
y = np.arange(len(s))
ax.barh(y + .18, s.rho_roni_mcwd, height=.34, color=[red if p < .05 else grey for p in s.p_roni_mcwd], label="El Nino (RONI)")
ax.barh(y - .18, s.rho_dmi_mcwd, height=.34, color=[blue if p < .05 else "#ccc" for p in s.p_dmi_mcwd], label="IOD (DMI)")
ax.axvline(0, color=ink, lw=.6)
ax.set_yticks(y, s.nama_pendek, fontsize=8)
ax.set_xlabel("Korelasi peringkat (Spearman) dengan MCWD", fontsize=8.5)
ax.set_title("A  Kaitan defisit kemarau dengan El Nino dan IOD, 1991-2025", fontsize=9.5, loc="left")
from matplotlib.patches import Patch
ax.legend(handles=[Patch(color=red, label="El Nino (RONI)"), Patch(color=blue, label="IOD (DMI)"), Patch(color="#ccc", label="tidak nyata (p ≥ 0,05)")],
          fontsize=7.5, frameon=False, loc="upper center", bbox_to_anchor=(.45, -.13), ncol=2)
ax.tick_params(labelsize=7.5)
ax.spines[["top", "right"]].set_visible(False)
bx.hlines(y, s.mcwd_median, s.mcwd_terburuk, color="#ddd", lw=6)
bx.scatter(s.mcwd_median, y, color=ink, s=22, zorder=3, label="median (1 dalam 2 tahun)")
bx.scatter(s.mcwd_p90, y, color=red, marker="s", s=26, zorder=3, label="P90 (1 dalam 10 tahun)")
bx.scatter(s.mcwd_terburuk, y, color=red, marker="x", s=26, zorder=3, label="terburuk")
bx.scatter(s.mcwd_2026_sejauh_ini, y, facecolor="none", edgecolor=gold, s=60, lw=1.5, zorder=4, label="2026 sampai September")
for yy, (_, r) in zip(y, s.iterrows()):
    bx.text(max(r.mcwd_terburuk, r.mcwd_2026_sejauh_ini) + 10, yy, f"{int(r.tahun_terburuk)}", fontsize=7, va="center", color=red)
bx.set_xlabel("MCWD, defisit air kumulatif maksimum (mm)", fontsize=8.5)
bx.set_title("B  Sebaran defisit kemarau per tahun dan nilai desain", fontsize=9.5, loc="left")
bx.legend(fontsize=7.5, frameon=False, loc="upper center", bbox_to_anchor=(.55, -.13), ncol=2)
bx.tick_params(labelsize=7.5)
bx.spines[["top", "right"]].set_visible(False)
f = HERE / "docs" / "figures" / "musim_multi.png"
fig.savefig(f, dpi=200, bbox_inches="tight")
print(f)
