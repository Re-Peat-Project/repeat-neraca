"""Area of applicability (AOA) of an emulator, after Meyer & Pebesma (2021, doi:10.1111/2041-210X.13650), at cell level.

For every cell, the dissimilarity index DI = distance to the nearest training cell in the space of the static predictors, each
standardised by the training mean and sd and weighted by its share of the depth learner's importance, divided by the mean distance
between training cells. The threshold is the upper whisker (75th percentile + 1.5 IQR) of the training cells' own DI, each computed
against the training cells of the *other* KHG (leave-one-KHG-out, as in the published method's cross-validation folds). Cells above
the threshold are outside the AOA: the emulator has not seen predictor combinations like theirs.

Weather is KHG-wide and handled separately: `weather_range` reports how far a run's weather predictors fall outside the training range.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import features as F
from .data import Run, model_cells


def _weights(em) -> pd.Series:
    imp = pd.Series(em.meta.get("importance", {}), dtype=float).reindex(F.STATIC).fillna(0.0)
    return imp / imp.sum() if imp.sum() > 0 else pd.Series(1.0 / len(F.STATIC), index=F.STATIC)


class AOA:
    def __init__(self, em, train_runs: list[Run], cells_per_khg: int = 3000, seed: int = 0):
        """`train_runs`: one baseline run per training KHG is enough (static predictors do not change with the year)."""
        from sklearn.neighbors import KDTree
        rng = np.random.default_rng(seed)
        self.w = _weights(em)
        seen, xs, groups = set(), [], []
        for r in train_runs:
            if r.khg in seen:
                continue
            seen.add(r.khg)
            st = F.static_features(r)
            idx = np.flatnonzero(model_cells(r))
            idx = rng.choice(idx, min(cells_per_khg, idx.size), replace=False)
            xs.append(st.iloc[idx][F.STATIC])
            groups += [r.khg] * len(idx)
        x = pd.concat(xs, ignore_index=True)
        self.med = x.median()
        x = x.fillna(self.med)
        self.mu, self.sd = x.mean(), x.std().replace(0, 1.0)
        self.z = self._scale(x)
        self.groups = np.array(groups)
        self.tree = KDTree(self.z)
        s = self.z[rng.choice(len(self.z), min(2000, len(self.z)), replace=False)]
        d = np.sqrt(((s[:, None, :] - s[None, :, :]) ** 2).sum(-1))
        self.dbar = float(d[np.triu_indices(len(s), 1)].mean())
        di = np.empty(len(self.z))
        for g in np.unique(self.groups):
            m = self.groups == g
            di[m] = KDTree(self.z[~m]).query(self.z[m], k=1)[0][:, 0] / self.dbar
        q1, q3 = np.percentile(di, [25, 75])
        self.threshold = float(q3 + 1.5 * (q3 - q1))
        self.train_di = di

    def _scale(self, x: pd.DataFrame) -> np.ndarray:
        return (((x[F.STATIC] - self.mu) / self.sd) * self.w).to_numpy(float)

    def di(self, run: Run, cell_idx=None) -> np.ndarray:
        cell_idx = np.flatnonzero(model_cells(run)) if cell_idx is None else np.asarray(cell_idx)
        x = F.static_features(run).iloc[cell_idx][F.STATIC].fillna(self.med)
        return self.tree.query(self._scale(x), k=1)[0][:, 0] / self.dbar

    def summary(self, run: Run) -> dict:
        d = self.di(run)
        return {"khg": run.khg, "di_median": float(np.median(d)), "di_p90": float(np.percentile(d, 90)),
                "share_outside_aoa": float((d > self.threshold).mean()), "threshold": self.threshold}


def weather_range(train_runs: list[Run], run: Run) -> dict:
    """Largest exceedance of the training range of each weather predictor, in units of its training sd (0 = inside)."""
    tr = pd.concat([F.dynamic_features(r.dates, r.p_mm, r.et_mm) for r in train_runs], ignore_index=True)
    te = F.dynamic_features(run.dates, run.p_mm, run.et_mm)
    lo, hi, sd = tr.min(), tr.max(), tr.std().replace(0, 1.0)
    ex = (np.maximum(te - hi, 0) + np.maximum(lo - te, 0)) / sd
    return {"weather_max_exceed_sd": float(ex.max().max()), "weather_worst": str(ex.max().idxmax())}
