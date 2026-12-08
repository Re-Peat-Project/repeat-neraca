"""Predictors of the emulator. Two kinds:

- static, per cell, from the run's own inputs: where the nearest canal is, how deep its water stands (blocks included), how high the
  cell lies above that water, peat depth, managed land, distance to the KHG edge, position on the dome;
- dynamic, per day, from the KHG's rain and ET: exponentially weighted sums of rain minus ET with time constants of days to months.
  These are the basis functions of a linear groundwater response (Pastas, Collenteur et al. 2019, doi:10.1111/gwat.12925); the
  learner combines them per cell instead of fitting one response per well.

Add a predictor by appending to STATIC or DYNAMIC and bumping FEATURE_VERSION: a saved emulator records the version and the names it was
trained with, and refuses data built differently.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import ndimage

from .data import Run

FEATURE_VERSION = 4                     # 2: canal raise above the unblocked level; 3: block predictors cut off beyond BLOCK_REACH_M;
                                        # 4: effect predictors (EFFECT_FEATURES) for the block-effect learner
BLOCK_REACH_M = 1000.0                  # the model shows no block effect beyond ~500 m (docs/emulator.md, v2)
TAUS_DAYS = (3, 10, 30, 90, 180)        # time constants of the weighted rain-minus-ET sums
WINDOWS_DAYS = (7, 30, 90)              # plain rain sums


def _grid(run: Run, values, fill=np.nan):
    g = np.full(run.shape, fill, dtype=float)
    g[run.cells.rows.values, run.cells.cols.values] = values
    return g


def unblocked_depth(run: Run) -> np.ndarray:
    """Canal level below the land per cell without any block: the class level of the run (``drawdown``, and ``drawdown_managed`` in
    managed land, D30) from run_config.json; without a config, the deepest level of the same class and land kind in the run."""
    c = run.cells
    cls = c.canal_class.values
    man = c.managed.values.astype(bool)
    names = {1: "primary", 2: "secondary", 3: "tertiary"}
    dd, ddm = run.config.get("drawdown") or {}, run.config.get("drawdown_managed") or {}
    out = np.full(len(c), np.nan)
    depth = c.canal_depth_m.values
    for k, nm in names.items():
        for m in (False, True):
            sel = (cls == k) & (man == m)
            lev = (ddm if m and ddm.get(nm) is not None else dd).get(nm)
            if lev is None and sel.any() and np.isfinite(depth[sel]).any():
                lev = float(np.nanmax(depth[sel]))
            if lev is not None:
                out[sel] = float(lev)
    return np.where(np.isfinite(depth), out, np.nan)


def static_features(run: Run) -> pd.DataFrame:
    """One row per domain cell (same order as run.cells)."""
    c = run.cells
    r, k = c.rows.values, c.cols.values
    dx = run.dx
    canal = _grid(run, (c.canal_length_m.values > 0) | (c.canal_class.values > 0), 0) > 0
    domain = _grid(run, 1.0, 0) > 0
    surface = _grid(run, c.surface_m.values)
    cdepth = _grid(run, c.canal_depth_m.values)
    cclass = _grid(run, c.canal_class.values, 0)
    c_raise = np.clip(np.nan_to_num(unblocked_depth(run) - c.canal_depth_m.values), 0, None)
    craise = _grid(run, c_raise, 0)
    out = {}
    if canal.any():
        dist, (ir, ic) = ndimage.distance_transform_edt(~canal, return_indices=True)
        out["dist_canal_m"] = dist[r, k] * dx
        nr, nc = ir[r, k], ic[r, k]
        near_depth = cdepth[nr, nc]
        near_depth = np.where(np.isfinite(near_depth), near_depth, np.nanmedian(cdepth) if np.isfinite(cdepth).any() else 1.0)
        out["near_canal_depth_m"] = near_depth
        out["near_canal_class"] = cclass[nr, nc]
        out["height_above_canal_water_m"] = surface[r, k] - (surface[nr, nc] - near_depth)
        out["near_canal_raise_m"] = np.where(out["dist_canal_m"] <= BLOCK_REACH_M, craise[nr, nc], 0.0)
        raised = craise > 0.01                                  # canal cells held up by a block
        if raised.any():
            dr = ndimage.distance_transform_edt(~raised) * dx
            out["dist_raised_canal_m"] = np.minimum(dr[r, k], BLOCK_REACH_M)
            wr = max(3, int(round(500 / dx)) | 1)
            out["raise_mean_500m_m"] = ndimage.uniform_filter(craise, size=wr)[r, k]
        else:
            out["dist_raised_canal_m"] = np.full(len(c), BLOCK_REACH_M)
            out["raise_mean_500m_m"] = np.zeros(len(c))
        dens = ndimage.uniform_filter(_grid(run, c.canal_length_m.values, 0), size=max(3, int(round(1000 / dx)) | 1))
        out["canal_m_per_ha_1km"] = dens[r, k] / (dx * dx / 1e4)
    else:
        n = len(c)
        out.update(dist_canal_m=np.full(n, 1e5), near_canal_depth_m=np.full(n, np.nan), near_canal_class=np.zeros(n),
                   height_above_canal_water_m=np.full(n, np.nan), canal_m_per_ha_1km=np.zeros(n), near_canal_raise_m=np.zeros(n),
                   dist_raised_canal_m=np.full(n, BLOCK_REACH_M), raise_mean_500m_m=np.zeros(n))
    out["canal_length_in_cell_m"] = c.canal_length_m.values
    out["peat_depth_m"] = c.peat_depth_m.values
    out["managed"] = c.managed.values.astype(float)
    out["dist_edge_m"] = ndimage.distance_transform_edt(domain)[r, k] * dx
    s = c.surface_m.values
    out["surface_above_khg_p5_m"] = s - np.nanpercentile(s, 5)
    w = max(3, int(round(2000 / dx)) | 1)                       # dome position: height above the 2 km neighbourhood mean
    filled = np.where(np.isfinite(surface), surface, np.nanmean(s))
    out["surface_above_2km_mean_m"] = s - ndimage.uniform_filter(filled, size=w)[r, k]
    return pd.DataFrame(out)


STATIC = ["dist_canal_m", "near_canal_depth_m", "near_canal_class", "height_above_canal_water_m", "near_canal_raise_m",
          "dist_raised_canal_m", "raise_mean_500m_m", "canal_m_per_ha_1km",
          "canal_length_in_cell_m", "peat_depth_m", "managed", "dist_edge_m", "surface_above_khg_p5_m", "surface_above_2km_mean_m"]


def dynamic_features(dates: pd.DatetimeIndex, p_mm, et_mm) -> pd.DataFrame:
    """One row per day. The weighted sums start at zero on the first day; the model runs start saturated in the wet season, so the
    emulator is meant for days after a spin-up (the season, not the first weeks)."""
    p, et = np.asarray(p_mm, float), np.asarray(et_mm, float)
    net = p - et
    out = {}
    for tau in TAUS_DAYS:
        a = np.exp(-1.0 / tau)
        s, acc = np.zeros(net.size), 0.0
        for t, x in enumerate(net):
            acc = a * acc + x
            s[t] = acc
        out[f"net_ew{tau}_mm"] = s
    ps = pd.Series(p)
    for w in WINDOWS_DAYS:
        out[f"p_sum{w}_mm"] = ps.rolling(w, min_periods=1).sum().values
    out["et_mean30_mm"] = pd.Series(et).rolling(30, min_periods=1).mean().values
    out["net_cum_mm"] = np.cumsum(net)
    doy = dates.dayofyear.values
    out["doy_sin"], out["doy_cos"] = np.sin(2 * np.pi * doy / 365.25), np.cos(2 * np.pi * doy / 365.25)
    return pd.DataFrame(out)


DYNAMIC = [f"net_ew{t}_mm" for t in TAUS_DAYS] + [f"p_sum{w}_mm" for w in WINDOWS_DAYS] + ["et_mean30_mm", "net_cum_mm", "doy_sin",
                                                                                         "doy_cos"]
FEATURES = STATIC + DYNAMIC


def table(run: Run, cell_idx: np.ndarray, day_idx: np.ndarray, static: pd.DataFrame | None = None,
          dynamic: pd.DataFrame | None = None) -> tuple[pd.DataFrame, np.ndarray]:
    """Predictors and target for every (cell, day) pair of cell_idx x day_idx. Target: depth in cm, NaN where not solved."""
    static = static_features(run) if static is None else static
    dynamic = dynamic_features(run.dates, run.p_mm, run.et_mm) if dynamic is None else dynamic
    ci = np.repeat(cell_idx, len(day_idx))
    di = np.tile(day_idx, len(cell_idx))
    x = pd.concat([static.iloc[ci].reset_index(drop=True), dynamic.iloc[di].reset_index(drop=True)], axis=1)[FEATURES]
    y = run.depth_cm[di, ci].astype(float)
    y[y == -32768] = np.nan
    return x, y


# --- block effect: predictors of the difference between a run with a block layout and its baseline (same grid, weather, set-up) ---

def new_raise(base: Run, blk: Run) -> np.ndarray:
    """Per cell: how much the layout raises the canal above the baseline's level (m, >= 0; 0 without a canal)."""
    return np.clip(np.nan_to_num(base.cells.canal_depth_m.values - blk.cells.canal_depth_m.values), 0, None)


def effect_static(base: Run, blk: Run, st_base: pd.DataFrame | None = None, st_blk: pd.DataFrame | None = None) -> pd.DataFrame:
    """STATIC of the layout run plus the extra raise the layout brings over the baseline: change of the nearest canal's raise, distance
    to the nearest newly raised canal cell (capped at BLOCK_REACH_M), the new raise of that cell (0 beyond the reach), and the mean new
    raise within ~500 m."""
    if len(base.cells) != len(blk.cells):
        raise ValueError(f"{base.name} and {blk.name} are not on the same grid")
    st_base = static_features(base) if st_base is None else st_base
    st_blk = static_features(blk) if st_blk is None else st_blk
    c = blk.cells
    r, k = c.rows.values, c.cols.values
    nr_ = _grid(blk, new_raise(base, blk), 0)
    out = st_blk.copy()
    out["d_near_canal_raise_m"] = st_blk.near_canal_raise_m.values - st_base.near_canal_raise_m.values
    hit = nr_ > 0.01
    if hit.any():
        d, (ir, ic) = ndimage.distance_transform_edt(~hit, return_indices=True)
        dist = d[r, k] * blk.dx
        out["dist_new_raise_m"] = np.minimum(dist, BLOCK_REACH_M)
        out["near_new_raise_m"] = np.where(dist <= BLOCK_REACH_M, nr_[ir[r, k], ic[r, k]], 0.0)
        w = max(3, int(round(500 / blk.dx)) | 1)
        out["new_raise_mean_500m_m"] = ndimage.uniform_filter(nr_, size=w)[r, k]
    else:
        out["dist_new_raise_m"] = BLOCK_REACH_M
        out["near_new_raise_m"] = 0.0
        out["new_raise_mean_500m_m"] = 0.0
    return out


EFFECT_STATIC = STATIC + ["d_near_canal_raise_m", "dist_new_raise_m", "near_new_raise_m", "new_raise_mean_500m_m"]
EFFECT_FEATURES = EFFECT_STATIC + DYNAMIC

# Physical direction of a predictor's effect, for monotone constraints (D29: a block can only raise a canal). For the depth learner
# (positive down): a higher canal or more raise -> shallower; a deeper canal or farther from a raised canal -> deeper. For the effect
# learner (depth saved): more new raise -> larger; farther from it -> smaller.
MONOTONE = {"near_canal_raise_m": -1, "raise_mean_500m_m": -1, "dist_raised_canal_m": +1, "near_canal_depth_m": +1}
EFFECT_MONOTONE = {"d_near_canal_raise_m": +1, "near_new_raise_m": +1, "new_raise_mean_500m_m": +1, "dist_new_raise_m": -1}


def effect_table(base: Run, blk: Run, cell_idx, day_idx, est: pd.DataFrame | None = None, dynamic: pd.DataFrame | None = None):
    """Effect predictors and target (depth saved, cm = baseline depth minus layout depth) per (cell, day)."""
    est = effect_static(base, blk) if est is None else est
    dynamic = dynamic_features(blk.dates, blk.p_mm, blk.et_mm) if dynamic is None else dynamic
    ci = np.repeat(cell_idx, len(day_idx))
    di = np.tile(day_idx, len(cell_idx))
    x = pd.concat([est.iloc[ci].reset_index(drop=True), dynamic.iloc[di].reset_index(drop=True)], axis=1)[EFFECT_FEATURES]
    y0 = base.depth_cm[di, ci].astype(float)
    y1 = blk.depth_cm[di, ci].astype(float)
    y = np.where((y0 == -32768) | (y1 == -32768), np.nan, y0 - y1)
    return x, y

