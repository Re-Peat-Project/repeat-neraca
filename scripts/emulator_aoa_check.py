#!/usr/bin/env python3
"""Check the area-of-applicability flag (emulator/aoa.py) against the unseen-KHG results (E5, E5b, E5c): does the share of a test
KHG's cells outside the AOA, or its median dissimilarity, predict the emulator's error there?

  python scripts/emulator_aoa_check.py     # -> docs/reports/emulator_lokho_v4/aoa_check.csv, docs/figures/emulator_aoa_check.png
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from repeat_neraca.emulator import fit as E
from repeat_neraca.emulator.aoa import AOA, weather_range
from repeat_neraca.emulator.data import load_run

ROOT = Path(os.environ["REPEAT_KHG"])
R = Path(__file__).resolve().parents[1] / "docs" / "reports"
FIG = Path(__file__).resolve().parents[1] / "docs" / "figures"
CASES = [("E5, 2 KHG", R / "emulator_unseen_khg_v4"), ("E5b, 10 KHG", R / "emulator_unseen_khg_v4_11khg")] + \
        [("E5c, 13 KHG", R / "emulator_lokho_v4" / k) for k in ["14.10.01", "62.02.02", "62.03.02", "91.16.10"]]
CASES += [(f"E5d, 16 KHG", d) for d in sorted((R / "emulator_lokho16_v4").glob("*")) if (d / "scores.csv").exists()] \
    if (R / "emulator_lokho16_v4").exists() else []


def run_dir(name: str) -> Path:
    code, run = name.split("/")
    k = next(p for p in ROOT.iterdir() if p.is_dir() and p.name.split("_")[0] == code)
    return k / "03_neraca" / "deltadtm" / "runs" / "model" / run


def main():
    rows = []
    for lab, d in CASES:
        if not (d / "emulator" / "meta.json").exists():
            continue
        em = E.Emulator.load(d / "emulator")
        meta = json.loads((d / "emulator" / "meta.json").read_text(encoding="utf-8"))
        base_names = {}
        for n in meta["baseline_runs"]:
            base_names.setdefault(n.split("/")[0], n)                  # one baseline per training KHG
        tr = [load_run(run_dir(n)) for n in base_names.values()]
        s = pd.read_csv(d / "scores.csv")
        s = s[s.run.str.endswith("_base")]
        test = load_run(run_dir(s.run.iloc[0]))
        a = AOA(em, tr)
        out = {"case": lab, "test": test.khg, **a.summary(test), "mae_cm": s.daily_mae_cm.mean(), "r2": s.daily_r2.mean(),
               "n40_err": s.days40_mae.mean()}
        ws = [weather_range(tr, load_run(run_dir(n))) for n in s.run]
        out["weather_max_exceed_sd"] = max(w["weather_max_exceed_sd"] for w in ws)
        rows.append(out)
        print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in out.items()}, flush=True)
    u = pd.DataFrame(rows)
    u.to_csv(R / "emulator_lokho_v4" / "aoa_check.csv", index=False, float_format="%.3f")
    fig, axs = plt.subplots(1, 2, figsize=(11, 4.2), dpi=150, gridspec_kw={"wspace": 0.3})
    for ax, x, xl in ((axs[0], "share_outside_aoa", "share of the KHG's cells outside the AOA"), (axs[1], "di_median", "median dissimilarity index")):
        ax.scatter(u[x], u.mae_cm, s=60, color="#e07b24", zorder=3)
        for _, r in u.iterrows():
            ax.annotate(f"{r.test} ({r.case.split(',')[0]})", (r[x], r.mae_cm), xytext=(4, 3), textcoords="offset points", fontsize=7)
        rho = pd.Series(u[x]).corr(u.mae_cm, method="spearman")
        ax.set_xlabel(xl)
        ax.set_ylabel("daily water-table error (cm), mean of years")
        ax.set_title(f"Spearman ρ = {rho:.2f} (n = {len(u)})", fontsize=9.5, loc="left")
        ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle("Area of applicability (Meyer & Pebesma 2021) against the error on unseen KHG", fontsize=11, x=0.02, ha="left")
    fig.savefig(FIG / "emulator_aoa_check.png", bbox_inches="tight", facecolor="white")
    print(FIG / "emulator_aoa_check.png")


if __name__ == "__main__":
    main()
