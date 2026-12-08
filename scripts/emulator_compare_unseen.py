#!/usr/bin/env python3
"""Before / after chart for the unseen-KHG test (Pulau Padang): trained on 2 KHG (v4, E5) against 10 KHG (E5b).

  python scripts/emulator_compare_unseen.py     # -> docs/figures/emulator_unseen_khg_2_vs_10.png
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

R = Path(__file__).resolve().parents[1] / "docs" / "reports"
FIG = Path(__file__).resolve().parents[1] / "docs" / "figures"
RUNS = {"2 KHG": R / "emulator_unseen_khg_v4", "10 KHG": R / "emulator_unseen_khg_v4_11khg"}
COL = {"2 KHG": "#1f4e79", "10 KHG": "#e07b24"}
YEARS = [("y2022_basah", "2022 wet"), ("y2013_median", "2013 median"), ("y2019_p90", "2019 1-in-10"), ("y2005_terburuk", "2005 worst")]


def load(d):
    s = pd.read_csv(d / "scores.csv")
    s = s[s.run.str.endswith("_base")].copy()
    s["year"] = s.run.str.split("/").str[1].str.replace("_free_mtengah_base", "")
    return s.set_index("year")


def main():
    S = {k: load(v) for k, v in RUNS.items()}
    fig, axs = plt.subplots(2, 3, figsize=(15, 8.5), dpi=150, gridspec_kw={"hspace": 0.45, "wspace": 0.28})
    x = np.arange(len(YEARS))
    w = 0.38
    panels = [("daily_mae_cm", "Daily error of the water table (cm)", None),
              ("days40_mae", "Error in days deeper than 40 cm, per cell", None),
              ("percell_nse_median", "Per-cell NSE (1 = perfect, 0 = no better than the cell's mean)", (-0.8, 1))]
    for ax, (m, title, lim) in zip(axs[0], panels):
        for i, (k, s) in enumerate(S.items()):
            v = [s.loc[y, m] for y, _ in YEARS]
            ax.bar(x + (i - 0.5) * w, v, w, color=COL[k], label=f"trained on {k}")
            for xi, vi in zip(x + (i - 0.5) * w, v):
                ax.text(xi, vi, f"{vi:.1f}" if m != "percell_nse_median" else f"{vi:.2f}", ha="center",
                        va="bottom" if vi >= 0 else "top", fontsize=7.5)
        if m == "daily_mae_cm":
            lin = [S["10 KHG"].loc[y, "linear_daily_mae_cm"] for y, _ in YEARS]
            ax.plot(x, lin, "k_", ms=22, mew=1.5, label="straight-line fit (10 KHG)")
        ax.set_xticks(x, [l for _, l in YEARS], fontsize=8.5)
        ax.set_title(title, fontsize=9.5, loc="left")
        ax.axhline(0, color="#999", lw=0.6)
        if lim:
            ax.set_ylim(*lim)
        ax.spines[["top", "right"]].set_visible(False)
    axs[0, 0].legend(fontsize=8, frameon=False)
    for ax, (y, lab) in zip(axs[1], YEARS[1:]):
        bands, vals = None, {}
        for k, d in RUNS.items():
            t = pd.read_csv(d / f"block_effect_14.10.01_{y}_free_mtengah_blk.csv")
            t = t[t.band.str.split(",").str[1].str.strip(" ]").astype(float) <= 1000]
            bands = t.band.str.split(",").str[1].str.strip(" ]").astype(float).astype(int).map(lambda b: f"≤{b} m").tolist()
            vals["model"] = t.saved_model.values
            vals[k] = t.saved_emulator.values
        xb = np.arange(len(bands))
        ax.plot(xb, vals["model"], "o-", color="#333", lw=2, label="model")
        for k in RUNS:
            ax.plot(xb, vals[k], "s--", color=COL[k], lw=1.4, label=f"emulator, {k}")
        ax.set_xticks(xb, bands, fontsize=8)
        ax.set_yscale("symlog", linthresh=1)
        ax.set_ylim(0, None)
        ax.set_ylabel("days saved by the blocks")
        ax.set_title(f"Block effect by distance, {lab}", fontsize=9.5, loc="left")
        ax.spines[["top", "right"]].set_visible(False)
    axs[1, 0].legend(fontsize=8, frameon=False)
    fig.suptitle("Pulau Padang, a KHG the emulator never saw: trained on 2 KHG (Sugihan, Mendahara) vs 10 KHG (+8 sampled)", fontsize=12,
                 x=0.02, ha="left")
    FIG.mkdir(parents=True, exist_ok=True)
    out = FIG / "emulator_unseen_khg_2_vs_10.png"
    fig.savefig(out, bbox_inches="tight", facecolor="white")
    print(out)
    for k, s in S.items():
        print(k, s[["daily_mae_cm", "daily_r2", "percell_nse_median", "days40_mae", "days40_model_mean", "days40_mean", "share40_max_abs_err"]]
              .round(2).to_string())
    for k, d in RUNS.items():
        b = pd.read_csv(d / "block_scores.csv")
        print(k, b[["pair", "saved_days_model_mean", "saved_days_emulator_mean", "saved_days_corr"]].round(2).to_string(index=False))


if __name__ == "__main__":
    main()
