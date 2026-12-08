"""BMKG dasarian rule (repeat_neraca.musim)."""
import numpy as np
from repeat_neraca import musim as M


def test_rules_match_bmkg_wording():
    x = np.array([60, 40, 30, 70, 90, 80, 10, 10], float)
    # dry: d0 < 50 and d0+d1+d2 < 150 -> index 1 (40+30+70 = 140); index 2 (30+70+90 = 190) is not
    assert M.dry_at(x).tolist()[:6] == [False, True, False, False, False, False]
    # wet: d0 >= 50 and d0+d1+d2 >= 150 -> index 0 (60+40+30 = 130) is not; 3, 4 are; 5 (80+10+10 = 100) is not
    assert M.wet_at(x).tolist()[:6] == [False, False, False, True, True, False]


def test_labels():
    assert M.label(0) == "Jan-I" and M.label(17) == "Jun-III" and M.label(36 + 19) == "Jul-II"


def test_normal_two_seasons_and_one_season():
    clim = np.full(36, 90.0)
    clim[18:24] = 20.0                       # Jul-I .. Agu-III dry
    n = M.normal_onsets(clim)
    assert n["tipe"] == "dua musim" and n["amk"] == 18 and n["amh"] == 24 and n["panjang"] == 6
    assert M.normal_onsets(np.full(36, 90.0))["amk"] is None


def test_year_onset_window_and_minimum_length():
    y = np.full(36 * 2, 90.0)
    y[19] = 10.0; y[20] = 10.0                # a two-dasarian dip in year 1
    y[36 + 15:36 + 22] = 5.0                  # year 2: Jun-I .. Agu-I dry (dasarian 15-21)
    r = M.year_onsets(y, [2001, 2002], centre=18)
    assert r[0]["amk_label"] == "Jul-II" and r[0]["panjang_dasarian"] >= 3       # the season lasts at least three dasarian
    assert r[1]["amk_label"] == "Jun-I" and r[1]["amh_label"] == "Agu-II" and M.shift(r[1]["amk"], 18) == "maju 3"
