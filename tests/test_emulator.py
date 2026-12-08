"""The emulator on a toy KHG: predictors, learning, saving, the effect learner, layouts, and that training cells are never scored."""
import numpy as np
import pandas as pd
import pytest

from repeat_neraca.groundwater import PeatTable
from repeat_neraca.groundwater import simulate as SIM
from repeat_neraca.groundwater.grid import RealKHG

pytest.importorskip("lightgbm")
from repeat_neraca.emulator import features as F  # noqa: E402
from repeat_neraca.emulator import fit as E  # noqa: E402
from repeat_neraca.emulator.data import Run  # noqa: E402

N = 15


def toy_khg(n=N):
    domain = np.ones((n, n), bool)
    boundary = np.zeros((n, n), bool)
    boundary[[0, -1], :] = boundary[:, [0, -1]] = True
    canal = np.zeros((n, n), bool)
    canal[1:-1, n // 2] = True
    yy, xx = np.mgrid[:n, :n]
    surface = 5.0 + 0.02 * np.abs(xx - n // 2)
    k = RealKHG(name="t", crs="EPSG:32648", dx=50.0, transform=None, domain=domain, boundary=boundary, surface=surface,
                peat_depth=np.full((n, n), 4.0), canal={"primary": canal, "secondary": np.zeros_like(canal), "tertiary": np.zeros_like(canal)},
                canal_length_km={}, area_km2=0.5)
    length = {"primary": np.where(canal, k.dx, 0.0), "secondary": np.zeros((n, n)), "tertiary": np.zeros((n, n))}
    return k, canal, length


def toy_run(days=334, seed=0, block=False, name=None):
    k, canal, length = toy_khg()
    rng = np.random.default_rng(seed)
    p = np.where(rng.random(days) < 0.3, rng.gamma(2, 6, days), 0.0) / 1000
    et = np.full(days, 0.004)
    reach = None
    if block:
        reach = np.full(k.shape, np.nan)
        reach[2:7, N // 2] = 0.1
    b = SIM.Boundary({"primary": 0.6}, 0.3, leak_length=length, canal_override=reach)
    r = SIM.run(k, p - et, PeatTable.named("tropical-large"), b, daily=True)
    d = k.domain
    rows, cols = np.nonzero(d)
    cells = pd.DataFrame({"rows": rows, "cols": cols, "surface_m": k.surface[d], "peat_depth_m": 4.0, "fixed": r["fixed"][d],
                          "boundary": k.boundary[d], "managed": False, "held": False,
                          "canal_depth_m": r["leak"]["depth"][d], "canal_length_m": length["primary"][d],
                          "canal_class": canal[d].astype(int), "unit": (cols > N // 2).astype(int)})
    nm = name or f"toy/y2019_t_free_{'blk' if block else 'base'}"
    return Run(nm, "toy", pd.date_range("2018-11-01", periods=days), p * 1000, et * 1000, r["daily_depth_cm"], cells, k.shape, 50.0,
               (50.0, 0, 0, 0, -50.0, 0), "EPSG:32648", {"drawdown": {"primary": 0.6}})


SMALL = {"rounds": 120, "min_data_in_leaf": 20, "num_threads": 1}


def test_features_follow_the_canal_and_the_weather():
    run = toy_run()
    st = F.static_features(run)
    assert list(st.columns) == F.STATIC and len(st) == len(run.cells)
    on = run.cells.canal_length_m.values > 0
    assert (st.dist_canal_m[on] == 0).all() and (st.dist_canal_m[~on] > 0).all()
    dy = F.dynamic_features(run.dates, run.p_mm, run.et_mm)
    assert list(dy.columns) == F.DYNAMIC and len(dy) == len(run.dates)


def test_effect_predictors_see_only_the_new_raise():
    base, blk = toy_run(), toy_run(block=True)
    nr = F.new_raise(base, blk)
    assert (nr >= 0).all() and (nr > 0.4).sum() == 5                       # the five reach cells, raised from 0.6 to 0.1 m
    est = F.effect_static(base, blk)
    assert list(est.columns) == F.EFFECT_STATIC
    assert est.dist_new_raise_m.max() <= F.BLOCK_REACH_M and (est.near_new_raise_m[est.dist_new_raise_m >= F.BLOCK_REACH_M] == 0).all()


def test_emulator_learns_saves_reloads_and_never_scores_training_cells(tmp_path):
    base, blk = toy_run(), toy_run(block=True)
    em = E.train([base, blk], cells_per_run=60, focus_per_run=30, effect_cells=60, params=SMALL)
    assert em.effect is not None and em.meta["rows_effect"] > 0
    tc = em.train_cells(base)
    assert tc.size > 0
    s = E.score(em, base)
    assert s["cells"] == int(E.model_cells(base).sum()) - np.isin(np.flatnonzero(E.model_cells(base)), tc).sum()
    assert s["daily_mae_cm"] < 6 and "linear_daily_mae_cm" in s
    eff = em.predict_effect(base, blk, [250, 300])
    assert (eff >= 0).all()
    em.save(tmp_path / "em")
    em2 = E.Emulator.load(tmp_path / "em")
    np.testing.assert_allclose(em.predict_layout(base, blk, [250, 300]), em2.predict_layout(base, blk, [250, 300]), atol=1e-4)
    sb, by = E.score_blocks(em, base, blk)
    assert sb["method"] == "effect learner"
    near_block = by[by.band.astype(str).str.startswith("(-0.001")]
    assert len(near_block) and near_block.cells.iloc[0] > 0                 # half of the near-block cells stay out of training


def test_layout_reproduces_the_model_canal_levels():
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import LineString
    from repeat_neraca.emulator.layout import apply_layout
    base, blk = toy_run(), toy_run(block=True)
    x = (N // 2 + 0.5) * 50.0
    g = gpd.GeoDataFrame({"depth_m": [0.1]}, geometry=[LineString([(x, -2.5 * 50), (x, -6.5 * 50)])], crs="EPSG:32648")
    lay = apply_layout(base, g)
    np.testing.assert_allclose(np.nan_to_num(lay.cells.canal_depth_m.values, nan=-1), np.nan_to_num(blk.cells.canal_depth_m.values, nan=-1))


def test_emulator_refuses_other_feature_versions(tmp_path, monkeypatch):
    run = toy_run(days=120)
    em = E.train([run], cells_per_run=50, focus_per_run=0, params={"rounds": 5, "min_data_in_leaf": 5, "num_threads": 1})
    em.save(tmp_path / "em")
    monkeypatch.setattr(F, "FEATURE_VERSION", F.FEATURE_VERSION + 1)
    with pytest.raises(ValueError):
        E.Emulator.load(tmp_path / "em")


def test_prediction_weather_must_start_on_1_november():
    from repeat_neraca.emulator.cli import with_forcing
    run = toy_run(days=120)
    f = pd.DataFrame({"date": pd.date_range("2019-01-01", periods=200), "P_mm": 5.0, "ET_mm": 4.0})
    with pytest.raises(SystemExit):
        with_forcing(run, f)
    f["date"] = pd.date_range("2018-11-01", periods=200)
    assert len(with_forcing(run, f).dates) == 200
