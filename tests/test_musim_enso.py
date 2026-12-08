"""El Nino episodes and the statistics helpers (repeat_neraca.musim_enso)."""
import numpy as np
import pandas as pd
from repeat_neraca import musim_enso as E


def test_episode_needs_five_overlapping_seasons(tmp_path):
    vals = [0.6] * 4 + [0.0] + [0.5] * 5 + [-0.6] * 2       # 4 warm seasons: no episode; 5 at exactly 0.5: an episode
    seas = (E.SEAS * 2)[: len(vals)]
    yrs = [2000] * 12 + [2001] * (len(vals) - 12)
    (tmp_path / "RONI.ascii.txt").write_text("SEAS YR ANOM\n" + "\n".join(f"{s} {y} {v}" for s, y, v in zip(seas, yrs, vals)))
    r = E.roni(tmp_path)
    assert not r.el_nino[:4].any() and r.el_nino[5:10].all() and not r.la_nina.any()


def test_ols_recovers_coefficients():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(200, 2))
    y = 3 + 2 * X[:, 0] - 1 * X[:, 1] + rng.normal(scale=.1, size=200)
    o = E.ols(y, X, ["a", "b"])
    sd = X.std(0, ddof=1)
    assert abs(o["a"]["per_sd"] / sd[0] - 2) < .05 and abs(o["b"]["per_sd"] / sd[1] + 1) < .05 and o["r2"] > .99


def test_permutation_is_one_sided():
    a, b = np.array([10., 11, 12]), np.array([1., 2, 3, 2, 1])
    assert E.perm_diff(a, b, n=2000) < .05 and E.perm_diff(b, a, n=2000) > .9
