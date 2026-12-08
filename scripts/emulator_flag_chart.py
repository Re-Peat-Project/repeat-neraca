#!/usr/bin/env python3
"""Does "distance to the nearest training KHG" predict how wrong the emulator is on a KHG it never saw? (docs/emulator-method.md, E5c)

  python scripts/emulator_flag_chart.py     # -> docs/figures/emulator_flag_distance.png, docs/reports/emulator_lokho_v4/summary.csv

Points: every unseen-KHG test (E5 with 2 training KHG, E5b with 10, E5c leave-one-KHG-out with 13). x = standardised feature
distance from the test KHG to its nearest training KHG (scripts/emulator_khg_sample.py). y = mean over the test years of the
baseline-run scores, and the block effect (emulator / model mean days saved, per-cell r).
"""
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import emulator_khg_sample as S  # noqa: E402

R = Path(__file__).resolve().parents[1] / "docs" / "reports"
FIG = Path(__file__).resolve().parents[1] / "docs" / "figures"
ALL14 = ["16.02.01", "15.05-07-10.01", "14.10.01", "61.09.02", "62.03.02", "62.02.02", "91.16.10", "61.05.10", "61.04.15", "61.01.08",
         "62.01.01", "14.02-04.01", "14.10.03", "15-16.01"]
CASES = [("E5, 2 KHG", R / "emulator_unseen_khg_v4", "14.10.01", ["16.02.01", "15.05-07-10.01"]),
         ("E5b, 10 KHG", R / "emulator_unseen_khg_v4_11khg", "14.10.01",
          ["16.02.01", "15.05-07-10.01", "61.09.02", "62.03.02", "62.02.02", "91.16.10", "61.05.10", "61.04.15", "61.01.08", "62.01.01"])]
CASES += [("E5c, 13 KHG", R / "emulator_lokho_v4" / k, k, [c for c in ALL14 if c != k]) for k in ["14.10.01", "62.02.02", "62.03.02", "91.16.10"]]


def main():
    t = pd.read_csv(S.OUT / "khg_features.csv", dtype={"code": str})
    z = S.standardised(t)
    ix = lambda c: int(np.flatnonzero(t.code == c)[0])
    rows = []
    for lab, d, test, train in CASES:
        if not (d / "scores.csv").exists():
            print("missing", d)
            continue
        dist = float(np.linalg.norm(z[[ix(c) for c in train]] - z[ix(test)], axis=1).min())
        s = pd.read_csv(d / "scores.csv")
        s = s[s.run.str.endswith("_base")]
        b = pd.read_csv(d / "block_scores.csv")
        rows.append({"case": lab, "test": test, "name": t.folder[ix(test)], "n_train": len(train), "distance": dist,
                     "mae_cm": s.daily_mae_cm.mean(), "mae_dry_cm": s.daily_mae_cm.max(), "r2": s.daily_r2.mean(),
                     "n40_err": s.days40_mae.mean(), "linear_mae_cm": s.linear_daily_mae_cm.mean(),
                     "effect_ratio": b.saved_days_emulator_mean.sum() / max(b.saved_days_model_mean.sum(), 1e-9),
                     "effect_r": b.saved_days_corr.mean()})
    u = pd.DataFrame(rows)
    (R / "emulator_lokho_v4").mkdir(parents=True, exist_ok=True)
    u.to_csv(R / "emulator_lokho_v4" / "summary.csv", index=False, float_format="%.3f")
    print(u.round(2).to_string(index=False))
    mk = {"E5, 2 KHG": ("s", "#1f4e79"), "E5b, 10 KHG": ("D", "#7a5195"), "E5c, 13 KHG": ("o", "#e07b24")}
    fig, axs = plt.subplots(1, 4, figsize=(17, 4.4), dpi=150, gridspec_kw={"wspace": 0.32})
    for ax, (m, title) in zip(axs, [("mae_cm", "Daily water-table error (cm), mean of years"), ("n40_err", "Days > 40 cm, per-cell error"),
                                    ("effect_ratio", "Block effect: emulator / model (1 = right)"), ("effect_r", "Block effect: per-cell r")]):
        for case, g in u.groupby("case"):
            ax.scatter(g.distance, g[m], marker=mk[case][0], color=mk[case][1], s=60, label=case, zorder=3)
            for _, r in g.iterrows():
                ax.annotate(" ".join(r["name"].split("_")[1:3]).title(), (r.distance, r[m]), xytext=(4, 3), textcoords="offset points", fontsize=7)
        if m == "effect_ratio":
            ax.axhline(1, color="#999", lw=0.8)
        ax.set_xlabel("distance to nearest training KHG (standardised)")
        ax.set_title(title, fontsize=9.5, loc="left")
        ax.spines[["top", "right"]].set_visible(False)
    axs[0].legend(fontsize=8, frameon=False)
    fig.suptitle("Unseen KHG: is the emulator worse the less the KHG resembles its training set?", fontsize=12, x=0.02, ha="left")
    FIG.mkdir(parents=True, exist_ok=True)
    out = FIG / "emulator_flag_distance.png"
    fig.savefig(out, bbox_inches="tight", facecolor="white")
    print(out)


if __name__ == "__main__":
    main()
