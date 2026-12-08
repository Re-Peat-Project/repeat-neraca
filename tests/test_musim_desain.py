"""Cumulative water deficit and design values (repeat_neraca.musim_desain)."""
import numpy as np
import pandas as pd
from repeat_neraca import musim_desain as D


def test_cwd_resets_when_wet():
    t = pd.DataFrame({"p": [100, 10, 10, 10, 200, 10], "et": [40, 40, 40, 40, 40, 40]})
    assert D.cwd(t).tolist() == [0, -30, -60, -90, 0, -30]


def test_design_weibull_and_years():
    d = pd.DataFrame({"tahun": range(2001, 2010), "mcwd_mm": [10, 20, 30, 40, 50, 60, 70, 80, 90.], "musim_lengkap": True})
    r = D.design(d, last_complete=2025)
    # n = 9: P90 sits at rank 0.9 * 10 = 9, the largest; the median at rank 5
    assert r["median"] == 50 and r["p90"] == 90 and r["tahun_desain"] == 2009 and r["tahun_basah"] == 2001
