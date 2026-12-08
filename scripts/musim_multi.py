"""Dry season, El Nino / IOD link and design dry year for several KHG, and one summary table.

For each KHG with <khg>/03_neraca/inputs/musim_khg/ (whole-KHG CHIRPS 1991- and MOD16 2000-2025, from
repeat_common.fetch_gee_balance --whole-khg): repeat_neraca.musim_desain (BMKG season, MCWD, design values) and
repeat_neraca.musim_enso (test against RONI and DMI, plus MCWD against both) into <khg>/03_neraca/runs/musim_khg/.
Summary: repeat-neraca/docs/reports/musim_multi.csv and .md.

  python scripts/musim_multi.py 15.05-07-10.01 14.10.01 ...
"""
import json
import sys
from pathlib import Path

import pandas as pd
from scipy import stats

from repeat_common import khg as K
from repeat_neraca import musim_desain as D, musim_enso as E

HERE = Path(__file__).resolve().parents[1]
CACHE = HERE.parents[0] / "_data" / "raw" / "enso"          # RONI and DMI files (repeat_neraca.musim_enso)


def one(code: str) -> dict:
    kf = Path(K.folder(code))
    src, out = kf / "03_neraca" / "inputs" / "musim_khg", kf / "03_neraca" / "runs" / "musim_khg"
    name = K.lookup(code)["name"]
    des = D.run(src, out, None, f"KHG {name}: defisit musim kemarau dan tahun desain")
    y = E.yearly(out, src / "balance_chirps_dekad.csv", CACHE)
    t = E.test(y)
    d = pd.read_csv(out / "desain_tahunan.csv")
    m = y.merge(d[["tahun", "mcwd_mm", "musim_lengkap"]], on="tahun").dropna(subset=["roni", "dmi"])
    m = m[m.musim_lengkap & m.mcwd_mm.notna()]
    en, ot = m[m.el_nino == True], m[m.el_nino != True]  # noqa: E712
    reg = E.ols(m.mcwd_mm.to_numpy(float), m[["roni", "dmi"]].to_numpy(float), ["roni", "dmi"])
    E.figure(y, out, f"KHG {name}: musim kemarau, El Nino dan IOD")
    (out / "enso_uji.json").write_text(json.dumps(t, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)), encoding="utf-8")
    u = pd.read_csv(out / "musim_unit.csv").set_index("unit_id").loc["KHG"]
    last = des["tahun_terakhir"]
    rk = des["mcwd"]
    v26 = last.get("mcwd_mm")
    vals = d[d.musim_lengkap & (d.tahun <= 2025)].mcwd_mm
    return {"code": code, "nama": name, "hujan_tahunan_mm": u.hujan_tahunan_mm, "tipe_musim": u.tipe_musim,
            "amk_normal": u.amk_normal, "amh_normal": u.amh_normal, "panjang_median": u.panjang_median_dasarian,
            "tahun_tanpa_kemarau_1991_2020": u.tahun_tanpa_kemarau,
            "rho_roni_hujan_jun_okt": t["hujan_jun_okt_mm"]["spearman_roni"][0], "p_roni_hujan": t["hujan_jun_okt_mm"]["spearman_roni"][1],
            "rho_dmi_hujan_jun_okt": t["hujan_jun_okt_mm"]["spearman_dmi"][0], "p_dmi_hujan": t["hujan_jun_okt_mm"]["spearman_dmi"][1],
            "hujan_jun_okt_el_nino": t["hujan_jun_okt_mm"]["median_el_nino"], "hujan_jun_okt_lain": t["hujan_jun_okt_mm"]["median_lain"],
            "p_mw_hujan": t["hujan_jun_okt_mm"]["mann_whitney_p"],
            "panjang_el_nino": t["panjang"]["median_el_nino"], "panjang_lain": t["panjang"]["median_lain"], "p_mw_panjang": t["panjang"]["mann_whitney_p"],
            "rho_roni_mcwd": stats.spearmanr(m.roni, m.mcwd_mm)[0], "rho_dmi_mcwd": stats.spearmanr(m.dmi, m.mcwd_mm)[0],
            "mcwd_el_nino": float(en.mcwd_mm.median()), "mcwd_lain": float(ot.mcwd_mm.median()),
            "p_mw_mcwd": float(stats.mannwhitneyu(en.mcwd_mm, ot.mcwd_mm, alternative="greater").pvalue),
            "r2_mcwd": reg["r2"], "mcwd_roni_per_sd": reg["roni"]["per_sd"], "p_roni_mcwd": reg["roni"]["p"],
            "mcwd_dmi_per_sd": reg["dmi"]["per_sd"], "p_dmi_mcwd": reg["dmi"]["p"],
            "mcwd_median": rk["median"], "mcwd_p80": rk["p80"], "mcwd_p90": rk["p90"], "mcwd_terburuk": rk["terburuk"],
            "tahun_terburuk": rk["tahun_terburuk"], "tahun_desain": rk["tahun_desain"], "tahun_basah": rk["tahun_basah"],
            "mcwd_2026_sejauh_ini": v26, "mcwd_2026_di_atas_tahun": int((vals < v26).sum()) if v26 is not None else None,
            "n_tahun": rk["n_tahun"]}


if __name__ == "__main__":
    rows = []
    for c in sys.argv[1:]:
        try:
            rows.append(one(c))
            print("ok", c)
        except Exception as e:  # keep going: one KHG with a missing file should not stop the others
            print("FAILED", c, repr(e))
    s = pd.DataFrame(rows)
    rep = HERE / "docs" / "reports"
    rep.mkdir(parents=True, exist_ok=True)
    s.to_csv(rep / "musim_multi.csv", index=False, float_format="%.3f")
    print(s.T.to_string())
