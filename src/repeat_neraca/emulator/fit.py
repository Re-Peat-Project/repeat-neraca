"""Train, save, load and score emulators.

An emulator (v4) has two learners:

- the **depth learner**, trained on baseline runs (no planned blocks; existing blocks included): depth per (cell, day);
- the **effect learner** (optional), trained on pairs of a baseline and a run with a block layout: the depth saved per (cell, day),
  i.e. baseline depth minus layout depth. It predicts zero beyond ``features.BLOCK_REACH_M`` from a newly raised canal and is clipped
  at zero, since under D29 a block can only raise a canal.

A layout prediction is depth(baseline) − effect(baseline, layout). Predicting the effect directly, instead of as the difference of two
depth predictions whose errors do not cancel, was the main fix of v4 (review note, ``research_notes/emulator_prior_work.md``).

A backend is any object with fit(x, y, monotone), predict(x), save(dir) and a classmethod load(dir); register it in BACKENDS. Cells
used for training are recorded and left out of every score.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import features as F
from .data import Run, model_cells

SPINUP_DAYS = 90            # the runs start saturated on 1 November; the first three months are not learned or scored
THRESHOLD_CM = 40.0         # PP 57/2016


FAST_PARAMS = {"rounds": 150, "learning_rate": 0.2, "num_leaves": 63}   # `train --fast`: ~6x fewer tree nodes than the default
PREDICT_THREADS = int(os.environ.get("EMULATOR_THREADS", os.cpu_count() or 4))


class LightGBMBackend:
    name = "lightgbm"

    def __init__(self, params: dict | None = None):
        self.params = {"objective": "regression_l1", "learning_rate": 0.05, "num_leaves": 127, "min_data_in_leaf": 200,
                       "feature_fraction": 0.9, "bagging_fraction": 0.8, "bagging_freq": 1, "verbose": -1, "num_threads": 4}
        self.params.update(params or {})
        self.rounds = int(self.params.pop("rounds", 600))
        self.booster = None

    def fit(self, x: pd.DataFrame, y: np.ndarray, monotone: dict | None = None):
        import lightgbm as lgb
        p = dict(self.params)
        if monotone:
            p["monotone_constraints"] = [int(monotone.get(c, 0)) for c in x.columns]
            p["monotone_constraints_method"] = "advanced"
            if p["objective"] in ("regression_l1", "l1", "quantile", "mape"):   # LightGBM refuses monotone constraints with these
                p["objective"], p["alpha"] = "huber", 5.0                       # Huber, delta 5 cm: L1-like for large errors
        self.booster = lgb.train(p, lgb.Dataset(x, y, free_raw_data=True), num_boost_round=self.rounds)
        self.params = p
        return self

    def predict(self, x: pd.DataFrame) -> np.ndarray:
        # all cores at prediction (training keeps 4 threads for memory): 16 threads are ~3x faster than 4 on the project laptop
        return self.booster.predict(x, num_threads=PREDICT_THREADS)

    def save(self, d: Path):
        d.mkdir(parents=True, exist_ok=True)
        self.booster.save_model(str(d / "lightgbm.txt"))

    @classmethod
    def load(cls, d: Path):
        import lightgbm as lgb
        b = cls()
        b.booster = lgb.Booster(model_file=str(d / "lightgbm.txt"))
        return b

    def importance(self) -> dict:
        g = self.booster.feature_importance("gain")
        return dict(sorted(zip(self.booster.feature_name(), (g / max(g.sum(), 1e-12)).round(4).tolist()), key=lambda kv: -kv[1]))


BACKENDS = {"lightgbm": LightGBMBackend}


class LinearBaseline:
    """Least squares on the same predictors (missing values set to the training median, standardised): a simple reference model."""

    def __init__(self, cols, med, mu, sd, coef):
        self.cols, self.med, self.mu, self.sd, self.coef = cols, np.asarray(med), np.asarray(mu), np.asarray(sd), np.asarray(coef)

    @classmethod
    def fit(cls, x: pd.DataFrame, y: np.ndarray):
        a = x.to_numpy(float)
        med = np.nanmedian(a, 0)
        med = np.where(np.isfinite(med), med, 0.0)
        a = np.where(np.isfinite(a), a, med)
        mu, sd = a.mean(0), a.std(0)
        sd = np.where(sd > 0, sd, 1.0)
        z = np.c_[np.ones(len(a)), (a - mu) / sd]
        coef = np.linalg.lstsq(z, y, rcond=None)[0]
        return cls(list(x.columns), med, mu, sd, coef)

    def predict(self, x: pd.DataFrame) -> np.ndarray:
        a = x[self.cols].to_numpy(float)
        a = np.where(np.isfinite(a), a, self.med)
        return np.c_[np.ones(len(a)), (a - self.mu) / self.sd] @ self.coef

    def to_json(self):
        return {k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in
                {"cols": self.cols, "med": self.med, "mu": self.mu, "sd": self.sd, "coef": self.coef}.items()}


def cell_key(run: Run) -> str:
    return f"{run.khg}|{len(run.cells)}"


class Emulator:
    def __init__(self, depth, meta: dict, effect=None, linear: LinearBaseline | None = None):
        self.depth, self.effect, self.linear, self.meta = depth, effect, linear, meta

    # --- persistence ---
    def save(self, d: str | Path):
        d = Path(d)
        d.mkdir(parents=True, exist_ok=True)
        self.depth.save(d / "depth")
        if self.effect is not None:
            self.effect.save(d / "effect")
        meta = dict(self.meta)
        if self.linear is not None:
            meta["linear_baseline"] = self.linear.to_json()
        (d / "meta.json").write_text(json.dumps(meta, indent=1, default=str), encoding="utf-8")

    @classmethod
    def load(cls, d: str | Path):
        d = Path(d)
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        if meta.get("feature_version") != F.FEATURE_VERSION or meta.get("features") != F.FEATURES or \
                (meta.get("effect_features") and meta["effect_features"] != F.EFFECT_FEATURES):
            raise ValueError(f"emulator {d} was trained with feature version {meta.get('feature_version')}; this code builds "
                             f"{F.FEATURE_VERSION}: retrain it")
        b = BACKENDS[meta["backend"]]
        lin = meta.get("linear_baseline")
        return cls(b.load(d / "depth"), meta, b.load(d / "effect") if (d / "effect").exists() else None,
                   LinearBaseline(**lin) if lin else None)

    def train_cells(self, run: Run) -> np.ndarray:
        return np.asarray(self.meta.get("train_cells", {}).get(cell_key(run), []), int)

    # --- prediction ---
    def predict_run(self, run: Run, day_idx=None, cell_idx=None, chunk_rows: int = 2_000_000, model=None) -> np.ndarray:
        """Depth (cm, positive down) from the depth learner for days x cells of a run's grid, canals and weather (the run's own target
        is not used). For a baseline run. `model`: another predictor with predict(x), e.g. the linear baseline."""
        model = self.depth if model is None else model
        day_idx = np.arange(len(run.dates)) if day_idx is None else np.asarray(day_idx)
        cell_idx = np.flatnonzero(model_cells(run)) if cell_idx is None else np.asarray(cell_idx)
        st, dy = F.static_features(run), F.dynamic_features(run.dates, run.p_mm, run.et_mm)
        out = np.empty((len(day_idx), len(cell_idx)), np.float32)
        per = max(1, chunk_rows // max(len(cell_idx), 1))
        for i in range(0, len(day_idx), per):
            dd = day_idx[i:i + per]
            x, _ = F.table(run, cell_idx, dd, st, dy)
            out[i:i + len(dd)] = model.predict(x).reshape(len(cell_idx), len(dd)).T
        return out

    def predict_effect(self, base: Run, blk: Run, day_idx=None, cell_idx=None, chunk_rows: int = 2_000_000) -> np.ndarray:
        """Depth saved (cm, >= 0) by the layout of `blk` over `base`; zero beyond BLOCK_REACH_M from a newly raised canal."""
        if self.effect is None:
            raise ValueError("this emulator has no effect learner (trained without block pairs)")
        day_idx = np.arange(len(blk.dates)) if day_idx is None else np.asarray(day_idx)
        cell_idx = np.flatnonzero(model_cells(blk)) if cell_idx is None else np.asarray(cell_idx)
        est = F.effect_static(base, blk)
        reach = est.dist_new_raise_m.values[cell_idx] < F.BLOCK_REACH_M
        out = np.zeros((len(day_idx), len(cell_idx)), np.float32)
        ci = cell_idx[reach]
        if ci.size == 0:
            return out
        dy = F.dynamic_features(blk.dates, blk.p_mm, blk.et_mm)
        per = max(1, chunk_rows // ci.size)
        for i in range(0, len(day_idx), per):
            dd = day_idx[i:i + per]
            x, _ = F.effect_table(base, blk, ci, dd, est, dy)
            out[i:i + len(dd)][:, reach] = np.clip(self.effect.predict(x), 0, None).reshape(ci.size, len(dd)).T
        return out

    def predict_layout(self, base: Run, blk: Run, day_idx=None, cell_idx=None, base_pred: np.ndarray | None = None) -> np.ndarray:
        """Depth with the layout of `blk`: depth learner on the baseline minus the effect learner. `base_pred`: the baseline prediction
        for the same days and cells, if already made (the effect learner only runs on cells within BLOCK_REACH_M of a raised canal)."""
        base_pred = self.predict_run(base, day_idx, cell_idx) if base_pred is None else base_pred
        return base_pred - self.predict_effect(base, blk, day_idx, cell_idx)


# --- sampling and training ---

def pairs(runs: list[Run]) -> list[tuple[Run, Run]]:
    """(baseline, layout run) pairs among runs: same folder name up to _base / _blk<tag>."""
    by: dict = {}
    for r in runs:
        stem, _, scen = r.name.rpartition("_")
        by.setdefault(stem, {})[scen] = r
    out = []
    for d in by.values():
        if "base" in d:
            out += [(d["base"], r) for s, r in d.items() if s.startswith("blk")]
    return out


def focus_cells(runs: list[Run], within_m: float = 500.0) -> dict:
    """Per KHG grid: cells within `within_m` of a canal cell that a block holds up (existing or planned) in any of its runs, or whose
    canal level differs between its runs."""
    from scipy import ndimage
    out = {}
    for key in {cell_key(r) for r in runs}:
        rr = [r for r in runs if cell_key(r) == key]
        r0 = rr[0]
        hit = np.zeros(len(r0.cells), bool)
        for r in rr:
            hit |= np.nan_to_num(F.unblocked_depth(r) - r.cells.canal_depth_m.values) > 0.01
        if len(rr) > 1:
            hit |= np.ptp(np.vstack([np.nan_to_num(r.cells.canal_depth_m.values, nan=-1) for r in rr]), axis=0) > 1e-3
        g = np.zeros(r0.shape, bool)
        g[r0.cells.rows.values[hit], r0.cells.cols.values[hit]] = True
        d = ndimage.distance_transform_edt(~g)[r0.cells.rows.values, r0.cells.cols.values] * r0.dx if g.any() else np.full(len(hit), np.inf)
        out[key] = d <= within_m
    return out


def _allowed(run: Run, units=None, exclude_units=None) -> np.ndarray:
    ok = model_cells(run)
    if units is not None:
        ok &= run.cells.unit.isin(units).values
    if exclude_units is not None:
        ok &= ~run.cells.unit.isin(exclude_units).values
    return ok


def sample(runs: list[Run], cells_per_run: int, seed: int = 0, units: set | None = None, exclude_units: set | None = None,
           focus_per_run: int = 0, day_step: int = 1, chosen: dict | None = None):
    """Depth-learner rows: per KHG grid one set of cells shared by all its runs, random model cells plus `focus_per_run` cells near
    block-raised canals; every `day_step`-th day after the spin-up. `chosen` (key -> cell indices) is filled in."""
    rng = np.random.default_rng(seed)
    focus = focus_cells(runs) if focus_per_run else {}
    chosen = {} if chosen is None else chosen
    xs, ys = [], []
    for run in runs:
        ok = _allowed(run, units, exclude_units)
        key = cell_key(run)
        if key not in chosen:
            idx = np.flatnonzero(ok)
            idx = rng.choice(idx, min(cells_per_run, idx.size), replace=False)
            if focus_per_run and key in focus:
                f = np.setdiff1d(np.flatnonzero(ok & focus[key]), idx)
                idx = np.r_[idx, rng.choice(f, min(focus_per_run, f.size // 2), replace=False)]   # at most half: the rest stays for scoring
            chosen[key] = np.sort(idx)
        idx = chosen[key][ok[chosen[key]]]
        x, y = F.table(run, idx, np.arange(SPINUP_DAYS, len(run.dates), day_step))
        keep = np.isfinite(y)
        xs.append(x[keep].astype("float32"))
        ys.append(y[keep])
    return pd.concat(xs, ignore_index=True), np.concatenate(ys)


def sample_effect(prs: list[tuple[Run, Run]], cells_per_pair: int, seed: int = 0, units=None, exclude_units=None, day_step: int = 1,
                  chosen: dict | None = None, train_frac: float = 0.5):
    """Effect-learner rows. Per KHG grid, the cells within BLOCK_REACH_M of a canal raised by any of its layouts are eligible; a random
    `train_frac` of them (at most `cells_per_pair`) is drawn once and used for every pair of that grid, so the other part is never
    trained on and stays available for scoring the block effect (without it, small KHG had no near-block cells left to score). Every
    `day_step`-th day after the spin-up; target = depth saved (cm)."""
    rng = np.random.default_rng(seed + 1)
    chosen = {} if chosen is None else chosen
    est = {id(blk): F.effect_static(base, blk) for base, blk in prs}
    near = {}
    for base, blk in prs:
        ok = _allowed(blk, units, exclude_units) & (est[id(blk)].dist_new_raise_m.values < F.BLOCK_REACH_M)
        k = cell_key(blk)
        near[k] = ok if k not in near else (near[k] | ok)
    pick = {}
    for k, ok in near.items():
        idx = np.flatnonzero(ok)
        n = min(cells_per_pair, int(np.floor(train_frac * idx.size)))
        pick[k] = np.sort(rng.choice(idx, n, replace=False)) if n > 0 else np.array([], int)
        chosen[k] = np.union1d(chosen.get(k, np.array([], int)), pick[k])
    xs, ys = [], []
    for base, blk in prs:
        e = est[id(blk)]
        idx = pick[cell_key(blk)]
        idx = idx[e.dist_new_raise_m.values[idx] < F.BLOCK_REACH_M]
        if idx.size == 0:
            continue
        x, y = F.effect_table(base, blk, idx, np.arange(SPINUP_DAYS, len(blk.dates), day_step), e)
        keep = np.isfinite(y)
        xs.append(x[keep].astype("float32"))
        ys.append(y[keep])
    if not xs:
        return None, None
    return pd.concat(xs, ignore_index=True), np.concatenate(ys)


def train(runs: list[Run], backend: str = "lightgbm", cells_per_run: int = 4000, seed: int = 0, params: dict | None = None,
          focus_per_run: int = 4000, effect_cells: int = 6000, day_step: int = 1, monotone: bool = True, effect_train_frac: float = 0.5,
          **sample_kw) -> Emulator:
    """Depth learner on the baseline runs among `runs` (all runs if none is a baseline), effect learner on the (baseline, layout)
    pairs, linear baseline on the depth rows. day_step > 1 learns every n-th day (memory)."""
    t0 = time.time()
    prs = pairs(runs)
    bases = [r for r in runs if r.name.endswith("_base")] or runs
    chosen: dict = {}
    x, y = sample(bases, cells_per_run, seed, focus_per_run=focus_per_run, day_step=day_step, chosen=chosen, **sample_kw)
    depth = BACKENDS[backend](params).fit(x, y, F.MONOTONE if monotone else None)
    lin = LinearBaseline.fit(x, y)
    rows_depth = len(y)
    del x, y
    eff, rows_eff = None, 0
    if prs:
        echosen: dict = {}
        xe, ye = sample_effect(prs, effect_cells, seed, day_step=day_step, chosen=echosen, train_frac=effect_train_frac, **sample_kw)
        if xe is not None:
            eff = BACKENDS[backend](params).fit(xe, ye, F.EFFECT_MONOTONE if monotone else None)
            rows_eff = len(ye)
            for k, v in echosen.items():
                chosen[k] = np.union1d(chosen.get(k, np.array([], int)), v)
    meta = {"backend": backend, "feature_version": F.FEATURE_VERSION, "features": F.FEATURES,
            "effect_features": F.EFFECT_FEATURES if eff is not None else None, "monotone": monotone,
            "runs": [r.name for r in runs], "baseline_runs": [r.name for r in bases],
            "pairs": [[a.name, b.name] for a, b in prs], "rows_depth": int(rows_depth), "rows_effect": int(rows_eff),
            "cells_per_run": cells_per_run, "focus_per_run": focus_per_run, "effect_cells": effect_cells, "effect_train_frac": effect_train_frac, "day_step": day_step,
            "seed": seed, "spinup_days": SPINUP_DAYS, "block_reach_m": F.BLOCK_REACH_M, "seconds": round(time.time() - t0, 1),
            "params": depth.params, "sample": {k: sorted(v) if v else v for k, v in sample_kw.items()},
            "train_cells": {k: v.astype(int).tolist() for k, v in chosen.items()}}
    if hasattr(depth, "importance"):
        meta["importance"] = depth.importance()
        if eff is not None:
            meta["importance_effect"] = eff.importance()
    return Emulator(depth, meta, eff, lin)


# --- scoring ---

def season_days(run: Run, season: str | None = None) -> np.ndarray:
    """Days of the dry season in the run's last year: --season of the run (e.g. 02-01,09-30 at Pulau Padang), else June-September."""
    if season is None:
        cs = str(run.config.get("season") or "")
        season = cs if len(cs) == 11 and cs[2] == "-" and cs[5] == "," else "06-01,09-30"
    s0, s1 = (pd.Timestamp(f"{run.dates[-1].year}-{x}") for x in season.split(","))
    return np.flatnonzero((run.dates >= s0) & (run.dates <= s1))


def _test_cells(em: Emulator, run: Run, cells, max_cells: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    idx = np.flatnonzero(model_cells(run)) if cells is None else np.asarray(cells)
    idx = np.setdiff1d(idx, em.train_cells(run))                     # never score a cell the emulator was trained on
    if idx.size > max_cells:
        idx = np.sort(rng.choice(idx, max_cells, replace=False))
    return idx


def _obs(run: Run, days, idx) -> np.ndarray:
    o = run.depth_cm[np.ix_(days, idx)].astype(float)
    o[o == -32768] = np.nan
    return o


def _metrics(pred, obs, prefix=""):
    e = pred - obs
    ok = np.isfinite(e)
    sst = np.nansum((obs - np.nanmean(obs)) ** 2)
    var = np.nansum((obs - np.nanmean(obs, 0)) ** 2, 0)
    nse = 1 - np.nansum(e ** 2, 0) / np.where(var > 0, var, np.nan)
    moving = var / max(obs.shape[0], 1) > 1.0                        # cells whose depth varies by more than 1 cm (sd) over the season
    days_obs, days_pred = (obs > THRESHOLD_CM).sum(0), (pred > THRESHOLD_CM).sum(0)
    return {f"{prefix}daily_mae_cm": float(np.abs(e[ok]).mean()), f"{prefix}daily_rmse_cm": float(np.sqrt((e[ok] ** 2).mean())),
            f"{prefix}daily_bias_cm": float(e[ok].mean()), f"{prefix}daily_r2": float(1 - np.nansum(e ** 2) / sst),
            f"{prefix}percell_nse_median": float(np.nanmedian(nse[moving])) if moving.any() else float("nan"),
            f"{prefix}days40_mae": float(np.abs(days_pred - days_obs).mean()), f"{prefix}days40_mean": float(days_pred.mean())}


def score(em: Emulator, run: Run, base: Run | None = None, cells: np.ndarray | None = None, max_cells: int = 20000, seed: int = 1,
          clim_runs: list[Run] | None = None) -> dict:
    """Emulator against the model on the dry season of one run, on cells not used for training. A layout run is predicted from its
    baseline (`base`) with the effect learner. Also scored: the linear baseline and, given `clim_runs` (training runs of the same KHG
    and scenario), the per-cell climatology (mean depth on the same day of the run over those runs)."""
    idx = _test_cells(em, run, cells, max_cells, seed)
    days = season_days(run)
    if days.size == 0:
        raise ValueError(f"{run.name}: no days of the season inside the run")
    layout = base is not None and base is not run
    pred = em.predict_layout(base, run, days, idx) if layout else em.predict_run(run, days, idx)
    obs = _obs(run, days, idx)
    share_obs, share_pred = (obs > THRESHOLD_CM).mean(1), (pred > THRESHOLD_CM).mean(1)
    out = {"run": run.name, "predicted_from": base.name if layout else "itself", "cells": int(idx.size), "days": int(days.size),
           **_metrics(pred, obs), "days40_model_mean": float((obs > THRESHOLD_CM).sum(0).mean()),
           "season_mean_mae_cm": float(np.nanmean(np.abs(np.nanmean(pred, 0) - np.nanmean(obs, 0)))),
           "share40_max_abs_err": float(np.abs(share_pred - share_obs).max()), "share40_model_mean": float(share_obs.mean()),
           "share40_emulator_mean": float(share_pred.mean())}
    if em.linear is not None:
        out.update(_metrics(em.predict_run(base if layout else run, days, idx, model=em.linear), obs, "linear_"))
    if clim_runs:
        n = min(len(r.dates) for r in clim_runs + [run])
        d = days[days < n]
        clim = np.nanmean(np.stack([_obs(r, d, idx) for r in clim_runs]), 0)
        out.update(_metrics(clim, obs[np.isin(days, d)], "climatology_"))
    return out


def score_blocks(em: Emulator, base: Run, blk: Run, max_cells: int = 30000, seed: int = 2) -> tuple[dict, pd.DataFrame]:
    """The block effect: days deeper than 40 cm saved per cell (base minus layout) in the dry season, model against emulator, by
    distance to the nearest canal whose level the layout changed; on cells not used for training. The emulator's effect comes from
    the effect learner when it has one, else from the difference of two depth predictions."""
    from scipy import ndimage
    rng = np.random.default_rng(seed)
    idx = np.flatnonzero(model_cells(base) & model_cells(blk))
    idx = np.setdiff1d(idx, np.union1d(em.train_cells(base), em.train_cells(blk)))
    changed = F.new_raise(base, blk) > 1e-3
    g = np.zeros(base.shape, bool)
    g[base.cells.rows.values[changed], base.cells.cols.values[changed]] = True
    dist = (ndimage.distance_transform_edt(~g) * base.dx)[base.cells.rows.values, base.cells.cols.values] if g.any() else \
        np.full(len(base.cells), np.inf)
    near = idx[dist[idx] <= 3000]
    if near.size > max_cells:
        near = np.sort(rng.choice(near, max_cells, replace=False))
    days = season_days(base)
    ob, ok_ = _obs(base, days, near), _obs(blk, days, near)
    pb = em.predict_run(base, days, near)
    pk = pb - em.predict_effect(base, blk, days, near) if em.effect is not None else em.predict_run(blk, days, near)
    saved_m = (ob > THRESHOLD_CM).sum(0) - (ok_ > THRESHOLD_CM).sum(0)
    saved_e = (pb > THRESHOLD_CM).sum(0) - (pk > THRESHOLD_CM).sum(0)
    rise_m, rise_e = np.nanmean(ob - ok_, 0), np.nanmean(pb - pk, 0)
    bins = [0, 100, 200, 500, 1000, 2000, 3000]
    t = pd.DataFrame({"dist_m": dist[near], "saved_model": saved_m, "saved_emulator": saved_e, "rise_model_cm": rise_m,
                      "rise_emulator_cm": rise_e})
    t["band"] = pd.cut(t.dist_m, bins, include_lowest=True)
    by = t.groupby("band", observed=True)[["saved_model", "saved_emulator", "rise_model_cm", "rise_emulator_cm"]].mean().round(2)
    by["cells"] = t.groupby("band", observed=True).size()
    corr = lambda a, b: float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else float("nan")
    s = {"pair": f"{base.name} vs {blk.name}", "cells_within_3km": int(near.size), "changed_canal_cells": int(changed.sum()),
         "saved_days_model_mean": float(saved_m.mean()), "saved_days_emulator_mean": float(saved_e.mean()),
         "saved_days_corr": corr(saved_m, saved_e), "rise_corr": corr(rise_m, rise_e),
         "method": "effect learner" if em.effect is not None else "difference of depth predictions"}
    return s, by.reset_index()
