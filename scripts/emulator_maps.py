#!/usr/bin/env python3
"""Maps and a time series of emulator against model for one baseline / layout pair (docs/emulator-method.md, figures).

  python scripts/emulator_maps.py --emulator docs/reports/emulator_unseen_layout_v4/emulator \
      --base <run dir> --layout-run <run dir> --title "..." --out docs/figures/emulator_maps_<khg>.png

Panels: days deeper than 40 cm in the dry season with the layout (model, emulator, difference); days saved by the layout (model,
emulator); the KHG share of land deeper than 40 cm per day (model and emulator, baseline and layout). Cells used for training are
drawn but greyed in the difference panel's statistics are computed on the other cells only.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from repeat_neraca.emulator import fit as E
from repeat_neraca.emulator.data import load_run, model_cells


def grid(run, idx, v):
    g = np.full(run.shape, np.nan)
    g[run.cells.rows.values[idx], run.cells.cols.values[idx]] = v
    return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--emulator", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--layout-run", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    em = E.Emulator.load(a.emulator)
    base, lay = load_run(a.base), load_run(a.layout_run)
    days = E.season_days(base)
    idx = np.flatnonzero(model_cells(base) & model_cells(lay))
    ob = base.depth_cm[np.ix_(days, idx)].astype(float)
    ol = lay.depth_cm[np.ix_(days, idx)].astype(float)
    cache = Path(a.out).with_suffix(".pred.npz")
    if cache.exists():
        z = np.load(cache)
        pb, pl = z["pb"], z["pl"]
    else:
        pb = em.predict_run(base, days, idx)
        pl = pb - em.predict_effect(base, lay, days, idx)
        np.savez_compressed(cache, pb=pb.astype("float32"), pl=pl.astype("float32"))
    T = E.THRESHOLD_CM
    n_m, n_e = (ol > T).sum(0), (pl > T).sum(0)
    s_m, s_e = (ob > T).sum(0) - n_m, (pb > T).sum(0) - n_e
    train = np.isin(idx, np.union1d(em.train_cells(base), em.train_cells(lay)))
    test = ~train

    # zoom on the block cluster with the largest effect: a 5 km window around the cell saving the most days
    from scipy import ndimage
    ch = np.flatnonzero(np.nan_to_num(base.cells.canal_depth_m.values - lay.cells.canal_depth_m.values) > 1e-3)
    r, c = base.cells.rows.values[ch], base.cells.cols.values[ch]
    k = idx[int(np.argmax(s_m))]
    r0, c0 = base.cells.rows.values[k], base.cells.cols.values[k]
    h = int(round(2500 / base.dx))
    win = (slice(max(r0 - h, 0), r0 + h), slice(max(c0 - h, 0), c0 + h))
    gdist = np.zeros(base.shape, bool)
    gdist[r, c] = True
    dgrid = ndimage.distance_transform_edt(~gdist) * base.dx
    near500 = dgrid[base.cells.rows.values[idx], base.cells.cols.values[idx]] <= 500

    fig = plt.figure(figsize=(16, 11), dpi=150)
    gs = fig.add_gridspec(3, 3, height_ratios=[1, 1, 0.55], hspace=0.3, wspace=0.12)
    nd = len(days)
    kw = dict(cmap="YlOrRd", vmin=0, vmax=nd, interpolation="nearest")
    for j, (v, t) in enumerate(((n_m, "Model"), (n_e, "Emulator"))):
        ax = fig.add_subplot(gs[0, j])
        im = ax.imshow(grid(base, idx, v), **kw)
        ax.add_patch(plt.Rectangle((win[1].start, win[0].start), 2 * h, 2 * h, fill=False, ec="#1f4e79", lw=1.2))
        ax.set_title(f"{t}: dry-season days deeper than 40 cm", fontsize=10)
        ax.axis("off")
        if j == 1:
            cax = ax.inset_axes([1.02, 0.1, 0.03, 0.8])
            plt.colorbar(im, cax=cax, label=f"days (of {nd})")
    ax = fig.add_subplot(gs[0, 2])
    d = n_e - n_m
    im = ax.imshow(grid(base, idx, d), cmap="RdBu_r", vmin=-20, vmax=20, interpolation="nearest")
    ax.set_title(f"Emulator − model (days); MAE {np.abs(d[test]).mean():.1f}\non cells not trained on", fontsize=10)
    ax.axis("off")
    cax = ax.inset_axes([1.02, 0.1, 0.03, 0.8])
    plt.colorbar(im, cax=cax)
    vmax = max(5, float(np.nanpercentile(s_m[s_m > 0], 99))) if (s_m > 0).any() else 5
    cg = np.full(base.shape, np.nan)
    cg[r, c] = 1
    for j, (v, t) in enumerate(((s_m, "Model"), (s_e, "Emulator"))):
        ax = fig.add_subplot(gs[1, j])
        bgv = grid(base, idx, n_m)
        ax.imshow(bgv[win], cmap="Greys", vmin=0, vmax=nd * 2.5, interpolation="nearest")
        im2 = ax.imshow(grid(base, idx, np.where(v > 0.5, v, np.nan))[win], cmap="viridis", vmin=0, vmax=vmax, interpolation="nearest")
        ax.imshow(cg[win], cmap="autumn", interpolation="nearest")
        ax.set_title(f"{t}: days saved by the blocks (5 km zoom, box above)", fontsize=10)
        ax.axis("off")
        if j == 1:
            cax = ax.inset_axes([1.02, 0.1, 0.03, 0.8])
            plt.colorbar(im2, cax=cax, label="days saved; red = raised canal")
    ax = fig.add_subplot(gs[1, 2])
    ax.scatter(s_m[test], s_e[test], s=3, alpha=0.3, color="#1f6f8b")
    mx = max(s_m.max(), s_e.max(), 1)
    ax.plot([0, mx], [0, mx], color="#999", lw=0.8)
    ax.set_xlabel("model: days saved")
    ax.set_ylabel("emulator: days saved")
    ok = test & ((s_m > 0) | (s_e > 0))
    rr = np.corrcoef(s_m[ok], s_e[ok])[0, 1] if ok.sum() > 2 else np.nan
    ax.set_title(f"Days saved per cell, cells not trained on (r = {rr:.2f})", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)

    ax = fig.add_subplot(gs[2, :])
    dates = base.dates[days]
    for o, p, lab, col in ((ob, pb, "without the new blocks", "#b8433a"), (ol, pl, "with the blocks", "#1f8a7a")):
        ax.plot(dates, (o[:, near500] > T).mean(1) * 100, color=col, lw=2, label=f"model, {lab}")
        ax.plot(dates, (p[:, near500] > T).mean(1) * 100, color=col, lw=1.2, ls="--", label=f"emulator, {lab}")
    ax.set_ylabel("% of land deeper than 40 cm")
    ax.set_title(f"Land within 500 m of the raised canals ({int(near500.sum())} cells)", fontsize=10, loc="left")
    ax.legend(fontsize=8, ncol=2, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle(a.title, fontsize=12, x=0.02, ha="left")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, bbox_inches="tight", facecolor="white")
    print(a.out)


if __name__ == "__main__":
    main()
