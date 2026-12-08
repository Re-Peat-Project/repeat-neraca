#!/usr/bin/env python3
"""Seasonal water-table outlook for one KHG with the emulator: observed weather to date + the 51-member ECMWF seasonal forecast
(Open-Meteo) + historical years for the days beyond the forecast (ensemble streamflow prediction), with and without the blocks.

  python scripts/emulator_seasonal.py --khg 16.06-07.02 --season 2027 --emulator <dir> [--cells 2000]

Weather, made consistent with the training weather (CHIRPS rain, MOD16 actual ET, as dekad means):
- 1 November .. yesterday: ERA5 (Open-Meteo archive; CHIRPS and MOD16 lag by weeks).
- today .. +217 days: ECMWF seasonal forecast, 51 members (Open-Meteo seasonal API; its limit is 217 days).
- after that .. 30 September: each historical year 2008-2025 (CHIRPS/MOD16 of the KHG), so every member becomes 18 traces.
- Rain and ET of ERA5 and the forecast are scaled per calendar month to the KHG's CHIRPS and MOD16 climate (2008-2025): ratio of the
  monthly means (point ERA5 / forecast at the KHG centre against the KHG-mean CHIRPS / MOD16). Forecast-model drift is not corrected.
- All daily values are averaged per dekad (1-10, 11-20, 21-end), as in the training runs.
Outputs (docs/reports/emulator_seasonal/<code>/): traces.csv (per trace and day: share of cells deeper than 40 cm, mean depth, both
scenarios), summary.json, outlook.png. Cells: a random sample (KHG-level numbers), not maps.

Data: Open-Meteo (CC BY 4.0, free for non-commercial use), ECMWF SEAS5 via Open-Meteo; ERA5 (Copernicus); CHIRPS; MOD16A2.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

from repeat_neraca.emulator import fit as E
from repeat_neraca.emulator.cli import with_forcing
from repeat_neraca.emulator.data import load_run, model_cells
from repeat_neraca.emulator.layout import apply_layout

HERE = Path(__file__).resolve().parents[1]
SCRATCH = Path("C:/Users/danyl/AppData/Local/hermes/cache/scratch/seasonal")


def get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=120) as r:
        return json.load(r)


def centre_lonlat(run) -> tuple[float, float]:
    from pyproj import Transformer
    t = run.transform
    r, c = run.cells.rows.mean(), run.cells.cols.mean()
    x, y = t[2] + (c + 0.5) * t[0], t[5] + (r + 0.5) * t[4]
    lon, lat = Transformer.from_crs(run.crs, "EPSG:4326", always_xy=True).transform(x, y)
    return float(lon), float(lat)


def dekads(s: pd.Series) -> pd.Series:
    key = s.index.to_period("M").astype(str) + "-" + np.minimum((s.index.day - 1) // 10, 2).astype(str)
    return s.groupby(key).transform("mean")


def hist_daily(d: Path, product: str) -> pd.Series:
    t = pd.read_csv(d / f"balance_{product}_dekad.csv", parse_dates=["start", "end"])
    t = t[t.time_cov >= 0.999]
    parts = [pd.Series(r.mm / r.days, index=pd.date_range(r.start, r.end - pd.Timedelta(days=1))) for r in t.itertuples()]
    return pd.concat(parts).sort_index()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--khg", required=True)
    ap.add_argument("--season", type=int, required=True, help="year of the dry season")
    ap.add_argument("--emulator", required=True)
    ap.add_argument("--inputs", default=None, help="inputs folder (default <KHG>/03_neraca/deltadtm/runs/model/inputs_mtengah)")
    ap.add_argument("--hist", default=str(SCRATCH / "hist"), help="folder with balance_chirps_dekad.csv / balance_mod16_dekad.csv 2008-2025")
    ap.add_argument("--cells", type=int, default=2000)
    ap.add_argument("--today", default=None)
    ap.add_argument("--out", default=str(HERE / "docs" / "reports" / "emulator_seasonal"))
    ap.add_argument("--replot", action="store_true", help="only redraw outlook.png from traces.csv.gz and summary.json")
    a = ap.parse_args()
    t0 = time.time()
    import os
    if a.replot:
        o = Path(a.out) / a.khg
        sm = json.loads((o / "summary.json").read_text(encoding="utf-8"))
        tr = pd.read_csv(o / "traces.csv.gz", parse_dates=["date"])
        return plot(tr, o, sm["khg"], a.season, pd.Timestamp(sm["made"]), pd.Timestamp(sm["forecast_days"][1]), sm["members"], len(sm["tail_years"]))
    kf = next(p for p in Path(os.environ["REPEAT_KHG"]).iterdir() if p.is_dir() and p.name.split("_")[0] == a.khg)
    inputs = Path(a.inputs) if a.inputs else kf / "03_neraca" / "deltadtm" / "runs" / "model" / "inputs_mtengah"
    base0 = load_run(inputs)
    lon, lat = centre_lonlat(base0)
    start, end = pd.Timestamp(f"{a.season - 1}-11-01"), pd.Timestamp(f"{a.season}-09-30")
    today = pd.Timestamp(a.today) if a.today else pd.Timestamp.now().normalize()
    out = Path(a.out) / a.khg
    out.mkdir(parents=True, exist_ok=True)

    # historical CHIRPS / MOD16 of the KHG and ERA5 at its centre, for the monthly scaling
    hp, he = hist_daily(Path(a.hist), "chirps"), hist_daily(Path(a.hist), "mod16")
    era = get(f"https://archive-api.open-meteo.com/v1/archive?latitude={lat:.4f}&longitude={lon:.4f}&start_date=2007-11-01"
              f"&end_date={(today - pd.Timedelta(days=1)).date()}&daily=precipitation_sum,et0_fao_evapotranspiration&timezone=Asia%2FJakarta")
    ed = pd.DataFrame(era["daily"]).assign(time=lambda d: pd.to_datetime(d.time)).set_index("time")
    both = pd.DataFrame({"chirps": hp, "mod16": he, "era_p": ed.precipitation_sum, "era_et0": ed.et0_fao_evapotranspiration}).dropna()
    m = both.groupby(both.index.month).mean()
    fp, fe = (m.chirps / m.era_p).clip(0.3, 3.0), (m.mod16 / m.era_et0).clip(0.2, 2.0)
    scale = pd.DataFrame({"rain_factor": fp, "et_factor": fe, "chirps_mm_day": m.chirps, "era5_mm_day": m.era_p,
                          "mod16_mm_day": m.mod16, "era5_et0_mm_day": m.era_et0}).round(3)
    scale.to_csv(out / "monthly_scaling.csv")

    # observed to yesterday (ERA5, scaled)
    obs = ed.loc[start:today - pd.Timedelta(days=1)]
    obs_p = obs.precipitation_sum * fp.reindex(obs.index.month).values
    obs_e = obs.et0_fao_evapotranspiration * fe.reindex(obs.index.month).values

    # seasonal forecast, 51 members (scaled)
    sf = get(f"https://seasonal-api.open-meteo.com/v1/seasonal?latitude={lat:.4f}&longitude={lon:.4f}"
             f"&daily=precipitation_sum,et0_fao_evapotranspiration&forecast_days=217&timezone=Asia%2FJakarta")["daily"]
    sd = pd.DataFrame(sf).assign(time=lambda d: pd.to_datetime(d.time)).set_index("time")
    sd = sd.loc[(sd.index >= today) & (sd.index <= end)]
    members = [c for c in sd.columns if c.startswith("precipitation_sum")]
    f_end = sd.index[-1]
    years = sorted({y for y in range(2008, 2026) if pd.Timestamp(f"{y}-09-30") in hp.index and pd.Timestamp(f"{y}-09-30") in he.index})

    traces = []
    for mi, pc in enumerate(members):
        ec = pc.replace("precipitation_sum", "et0_fao_evapotranspiration")
        p_f = sd[pc].fillna(sd[pc].mean()) * fp.reindex(sd.index.month).values
        e_f = sd[ec].fillna(sd[ec].mean()) * fe.reindex(sd.index.month).values if ec in sd else None
        for y in years:
            tail = pd.date_range(f_end + pd.Timedelta(days=1), end)
            src = tail - pd.DateOffset(years=a.season - y)
            p_t, e_t = pd.Series(hp.reindex(src).values, tail), pd.Series(he.reindex(src).values, tail)
            p = pd.concat([obs_p, p_f, p_t]).sort_index()
            e = pd.concat([obs_e, e_f, e_t]).sort_index()
            idx = pd.date_range(start, end)
            p, e = dekads(p.reindex(idx).interpolate().bfill()), dekads(e.reindex(idx).interpolate().bfill())
            traces.append((mi, y, pd.DataFrame({"date": idx, "P_mm": p.values, "ET_mm": e.values})))
    print(f"{len(members)} members x {len(years)} historical tails = {len(traces)} traces; forecast {today.date()}..{f_end.date()}, "
          f"history {(f_end + pd.Timedelta(days=1)).date()}..{end.date()}", flush=True)

    em = E.Emulator.load(a.emulator)
    from repeat_neraca.model import pump_gpkg
    layout = str(pump_gpkg(kf, "deltadtm", "sekat_reach")[0])
    rng = np.random.default_rng(0)
    allc = np.flatnonzero(model_cells(base0))
    cells = np.sort(rng.choice(allc, min(a.cells, allc.size), replace=False))
    rows = []
    for k, (mi, y, w) in enumerate(traces):
        b = with_forcing(base0, w)
        days = np.flatnonzero(b.dates >= pd.Timestamp(f"{a.season}-03-01"))   # 1 March .. 30 September
        p0 = em.predict_run(b, days, cells)
        p1 = em.predict_layout(b, apply_layout(b, layout), days, cells, base_pred=p0)
        rows.append(pd.DataFrame({"member": mi, "tail_year": y, "date": b.dates[days], "share40_base": (p0 > 40).mean(1),
                                  "share40_blocks": (p1 > 40).mean(1), "mean_depth_base_cm": p0.mean(1), "mean_depth_blocks_cm": p1.mean(1),
                                  "P_mm": w.P_mm.values[days], "ET_mm": w.ET_mm.values[days]}))
        if k % 50 == 0:
            print(f"trace {k + 1}/{len(traces)} {time.time() - t0:.0f} s", flush=True)
    tr = pd.concat(rows, ignore_index=True)
    tr.to_csv(out / "traces.csv.gz", index=False, float_format="%.4f")

    # summary: per day percentiles; dry season (Jun-Sep) per trace: days with > 50% of the KHG deeper than 40 cm
    dry = tr[tr.date.dt.month.isin([6, 7, 8, 9])]
    per = dry.groupby(["member", "tail_year"]).agg(days_half_deep_base=("share40_base", lambda s: int((s > 0.5).sum())),
                                                   days_half_deep_blocks=("share40_blocks", lambda s: int((s > 0.5).sum())),
                                                   mean_share40_base=("share40_base", "mean"), mean_share40_blocks=("share40_blocks", "mean"))
    q = lambda s: {f"p{int(x * 100)}": round(float(s.quantile(x)), 3) for x in (0.1, 0.5, 0.9)}
    summ = {"khg": kf.name, "season": a.season, "made": str(today.date()), "centre_lonlat": [round(lon, 4), round(lat, 4)],
            "forecast_days": [str(today.date()), str(f_end.date())], "tail_years": years, "members": len(members), "traces": len(traces),
            "cells": int(cells.size), "seconds": round(time.time() - t0),
            "jun_sep_mean_share_deeper_40cm": {"base": q(per.mean_share40_base), "blocks": q(per.mean_share40_blocks)},
            "jun_sep_days_half_khg_deeper_40cm": {"base": q(per.days_half_deep_base), "blocks": q(per.days_half_deep_blocks)},
            "chance_more_than_30_days_half_khg_deeper_40cm": {"base": round(float((per.days_half_deep_base > 30).mean()), 3),
                                                              "blocks": round(float((per.days_half_deep_blocks > 30).mean()), 3)}}
    (out / "summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
    print(json.dumps(summ, indent=1))

    plot(tr, out, kf.name, a.season, today, f_end, len(members), len(years))



def plot(tr, out, name, season, today, f_end, n_members, n_years):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    g = tr.groupby("date")
    fig, axs = plt.subplots(2, 1, figsize=(10, 6.5), dpi=150, sharex=True, gridspec_kw={"height_ratios": [1, 2]})
    w = g.P_mm.quantile(0.5)
    axs[0].fill_between(w.index, g.P_mm.quantile(0.1), g.P_mm.quantile(0.9), color="#9ecae1", step="mid", label="rain, 10-90% of traces")
    axs[0].step(w.index, w, color="#2171b5", where="mid", lw=1, label="median")
    axs[0].set_ylabel("rain (mm/day)")
    axs[0].legend(fontsize=7, frameon=False)
    for col, colr, lab in (("share40_base", "#d95f02", "without blocks"), ("share40_blocks", "#1b9e77", "with the repeat-pump blocks")):
        axs[1].fill_between(g[col].quantile(0.5).index, 100 * g[col].quantile(0.1), 100 * g[col].quantile(0.9), color=colr, alpha=0.18)
        axs[1].plot(g[col].quantile(0.5).index, 100 * g[col].quantile(0.5), color=colr, lw=1.6, label=f"{lab} (median, band 10-90%)")
    for ax in axs:
        ax.axvline(f_end, color="#555", lw=0.8, ls=":")
        ax.set_xlim(tr.date.min(), tr.date.max())
    axs[1].text(f_end, 2, " forecast ends; historical years after", fontsize=7)
    axs[1].text(tr.date.min(), 2, f" forecast made {today.date()}; blocks: the two lines overlap at KHG scale", fontsize=7)
    axs[1].set_ylabel("share of the KHG deeper than 40 cm (%)")
    axs[1].set_ylim(0, 100)
    axs[1].legend(fontsize=8, frameon=False, loc="upper left")
    for ax in axs:
        ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle(f"{name}: water-table outlook {season} (emulator; ECMWF seasonal forecast, {n_members} members x {n_years} "
                 f"historical tails), made {today.date()}", fontsize=10, x=0.02, ha="left")
    fig.savefig(out / "outlook.png", bbox_inches="tight", facecolor="white")
    print(out / "outlook.png")


if __name__ == "__main__":
    sys.exit(main())
