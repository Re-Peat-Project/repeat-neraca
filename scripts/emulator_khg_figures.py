#!/usr/bin/env python3
"""Figures of the training-KHG sample (scripts/emulator_khg_sample.py): a map, the feature coverage, and the gap to the nearest
training KHG before and after.

  python scripts/emulator_khg_figures.py       # -> docs/figures/emulator_khg_map.png, emulator_khg_coverage.png
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import emulator_khg_sample as S

FIG = Path(__file__).resolve().parents[1] / "docs" / "figures"
LAB = {"log_area": "area (km², log)", "canal_m_per_ha": "canal density (m/ha)", "primary_share": "primary canal share",
       "near_canal_share": "land within 300 m of a canal", "managed_share": "licence (PBPH, oil palm) share",
       "peat_depth_m": "peat depth, median (m)", "relief_m": "DTM relief p95−p5 (m)", "lat": "latitude", "lon": "longitude"}
C_ALL, C_CUR, C_NEW = "#b9c2c0", "#1f4e79", "#e07b24"


def main():
    t = pd.read_csv(S.OUT / "khg_features.csv", dtype={"code": str})
    p = pd.read_csv(S.OUT / "khg_pick.csv", dtype={"code": str})
    cur = t.code.isin(S.TRAINED)
    new = t.code.isin(p.code)
    short = lambda f: " ".join(f.split("_")[1:3]).title()

    # --- map ---
    fig, ax = plt.subplots(figsize=(13, 5.6), dpi=150)
    ax.scatter(t.lon, t.lat, s=np.clip(t.area_km2 / 15, 8, 250), color=C_ALL, edgecolor="white", lw=0.4, label="eligible KHG (93)")
    ax.scatter(t.lon[cur], t.lat[cur], s=np.clip(t.area_km2[cur] / 15, 30, 400), color=C_CUR, edgecolor="white", lw=0.8,
               marker="o", label="trained on now (3)")
    ax.scatter(t.lon[new], t.lat[new], s=np.clip(t.area_km2[new] / 15, 30, 400), color=C_NEW, edgecolor="white", lw=0.8,
               marker="o", label="proposed (8)")
    num = dict(zip(p.code, p.order))
    offs = [(5, 5), (5, -9), (-12, 5), (-12, -9)]
    for i, (_, r) in enumerate(t[cur | new].iterrows()):
        lab = short(r.folder) if r.code in S.TRAINED else str(num[r.code])
        ax.annotate(lab, (r.lon, r.lat), xytext=offs[i % 4] if r.code not in S.TRAINED else (6, 3), textcoords="offset points",
                    fontsize=8, fontweight="bold", color=C_CUR if r.code in S.TRAINED else C_NEW)
    key = "\n".join(f"{o}  {short(f)} ({c})" for o, f, c in zip(p.order, p.folder, p.code))
    ax.text(0.995, 0.98, "Proposed\n" + key, transform=ax.transAxes, ha="right", va="top", fontsize=7.5, color="#5a3410",
            bbox=dict(facecolor="white", alpha=0.85, edgecolor="#ddd"))
    try:
        import contextily as cx
        ax.set_xlim(94, 141)
        ax.set_ylim(-9.5, 6.5)
        cx.add_basemap(ax, crs="EPSG:4326", source=cx.providers.Esri.WorldGrayCanvas, attribution_size=5, zoom=5)
    except Exception as e:                                            # noqa: BLE001
        print("no basemap:", e)
    ax.set_xlabel("longitude")
    ax.set_ylabel("latitude")
    ax.legend(loc="lower left", fontsize=8.5, frameon=True)
    ax.set_title("KHG that can run the groundwater model on this laptop; dot size = area", fontsize=11, loc="left")
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / "emulator_khg_map.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)

    # --- coverage: strip per feature + PCA + gap histogram ---
    feats = S.FEATURES
    fig = plt.figure(figsize=(15, 10), dpi=150)
    gs = fig.add_gridspec(3, 4, hspace=0.55, wspace=0.35)
    rng = np.random.default_rng(0)
    for i, f in enumerate([x for x in feats if x not in ("lat", "lon")] + ["lat"]):
        ax = fig.add_subplot(gs[i // 4, i % 4])
        v = 10 ** t[f] if f == "log_area" else t[f]
        y = rng.uniform(-0.3, 0.3, len(t))
        ax.scatter(v[~cur & ~new], y[~cur & ~new], s=10, color=C_ALL)
        ax.scatter(v[new], y[new], s=40, color=C_NEW, edgecolor="white", lw=0.5, zorder=3)
        ax.scatter(v[cur], y[cur], s=55, color=C_CUR, edgecolor="white", lw=0.5, zorder=4)
        if f in ("log_area", "canal_m_per_ha"):
            ax.set_xscale("log")
        ax.set_yticks([])
        ax.set_ylim(-0.6, 0.6)
        ax.set_title(LAB[f], fontsize=9.5, loc="left")
        ax.spines[["top", "right", "left"]].set_visible(False)
    ax = fig.add_subplot(gs[2, 0])
    ax.axis("off")
    ax.text(0, 1, "Grey: the 93 KHG with a corrected DTM,\ncanals and a repeat-pump block layout.\nBlue: KHG the emulator is trained on now.\n"
            "Orange: proposed additions (numbers as\non the map), picked so that each one most\nreduces the average gap between any KHG\n"
            "and its nearest training KHG.\nPicks need at least 50 km², 10 blocks\nand at most 250,000 model cells.",
            va="top", fontsize=9, color="#333")
    z = S.standardised(t)
    zc = z - z.mean(0)
    u, sv, vt = np.linalg.svd(zc, full_matrices=False)
    pc = zc @ vt[:2].T
    ex = sv ** 2 / (sv ** 2).sum()
    ax = fig.add_subplot(gs[2, 1:3])
    ax.scatter(pc[~cur & ~new, 0], pc[~cur & ~new, 1], s=14, color=C_ALL, label="eligible")
    ax.scatter(pc[cur, 0], pc[cur, 1], s=70, color=C_CUR, edgecolor="white", label="trained on now", zorder=4)
    ax.scatter(pc[new, 0], pc[new, 1], s=55, color=C_NEW, edgecolor="white", label="proposed", zorder=3)
    num = dict(zip(p.code, p.order))
    for k in np.flatnonzero(cur | new):
        c = t.code.iloc[k]
        ax.annotate(short(t.folder.iloc[k]) if cur.iloc[k] else str(num[c]), pc[k], xytext=(4, 3), textcoords="offset points",
                    fontsize=8, fontweight="bold", color=C_CUR if cur.iloc[k] else C_NEW)
    load = pd.Series(vt[0], index=feats).abs().sort_values(ascending=False).index[:3]
    load2 = pd.Series(vt[1], index=feats).abs().sort_values(ascending=False).index[:3]
    ax.set_xlabel(f"PC1 ({ex[0]:.0%}): mostly {', '.join(LAB[x].split(' (')[0] for x in load)}", fontsize=8.5)
    ax.set_ylabel(f"PC2 ({ex[1]:.0%}): {', '.join(LAB[x].split(' (')[0] for x in load2)}", fontsize=8)
    ax.legend(fontsize=8, frameon=False)
    ax.set_title("All KHG in the space of the nine features (principal components)", fontsize=9.5, loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    ax = fig.add_subplot(gs[2, 3])
    dist = np.linalg.norm(z[:, None, :] - z[None, :, :], axis=2)
    d0 = dist[:, np.flatnonzero(cur)].min(1)
    d1 = dist[:, np.flatnonzero(cur | new)].min(1)
    bins = np.linspace(0, max(d0.max(), d1.max()), 18)
    ax.hist(d0, bins=bins, color=C_CUR, alpha=0.6, label=f"now: mean {d0.mean():.2f}")
    ax.hist(d1, bins=bins, color=C_NEW, alpha=0.6, label=f"with proposed: mean {d1.mean():.2f}")
    ax.set_xlabel("distance to the nearest training KHG\n(standardised feature units)", fontsize=8.5)
    ax.set_ylabel("KHG")
    ax.legend(fontsize=8, frameon=False)
    ax.set_title("How unlike the training set each KHG is", fontsize=9.5, loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle("Training KHG for the emulator: where the 93 eligible KHG lie on the inputs that drive the water table", fontsize=12,
                 x=0.02, ha="left")
    fig.savefig(FIG / "emulator_khg_coverage.png", bbox_inches="tight", facecolor="white")
    print(FIG / "emulator_khg_map.png", FIG / "emulator_khg_coverage.png")


if __name__ == "__main__":
    main()
