#!/usr/bin/env python3
"""PARDIG, ERA5 and CHIRPS against rain gauges, by the plan in research_notes/pardig/preregistration_20261125.md.

    python scripts/check_rain_pardig.py --points $REPEAT_DATA/rain_points --out <dir>

Inputs: <points>/{gauge,pardig,era5,chirps2,chirps3}.csv (repeat_common.fetch_rain_points), long format station, date, mm.
Steps (as pre-registered):
  1. Day alignment per product: shift 0 or -1 day (product day d-1 against gauge day d), whichever gives the higher median
     daily Pearson r across stations; chosen once, before the totals.
  2. A day is used when the gauge and every product have a value. A period (month, dekad, July-October season) is used when
     at least 90% of its days are used; totals are sums over the used days only. A station needs 36 usable months.
  3. Per station: Pearson r, relative bias (sum product / sum gauge - 1), mean absolute error; months under 100 mm at the gauge:
     hit rate and false-alarm share. Then medians across stations.
  4. Decisions A (PARDIG vs ERA5, dekad) and B (PARDIG vs CHIRPS v2, dekad).
Outputs: <out>/station_metrics.csv, <out>/alignment.csv, <out>/summary.json, <out>/station_map.png.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

PRODUCTS = ["pardig", "era5", "chirps2", "chirps3"]
DRY_MM = 100.0
MIN_SHARE = 0.9
MIN_MONTHS = 36


def wide(f: Path) -> pd.DataFrame:
    d = pd.read_csv(f, dtype={"station": str}, parse_dates=["date"])
    return d.pivot_table(index="date", columns="station", values="mm", aggfunc="first")


def daily_r(g: pd.DataFrame, p: pd.DataFrame) -> float:
    rs = []
    for s in g.columns.intersection(p.columns):
        x = pd.concat([g[s], p[s]], axis=1).dropna()
        if len(x) > 300 and x.iloc[:, 0].std() > 0 and x.iloc[:, 1].std() > 0:
            rs.append(np.corrcoef(x.iloc[:, 0], x.iloc[:, 1])[0, 1])
    return float(np.median(rs)) if rs else np.nan


def period_key(idx: pd.DatetimeIndex, step: str) -> pd.Series:
    if step == "month":
        return pd.Series(idx.strftime("%Y-%m"), index=idx)
    if step == "dekad":
        k = np.where(idx.day <= 10, 1, np.where(idx.day <= 20, 2, 3))
        return pd.Series([f"{a}-{b}" for a, b in zip(idx.strftime("%Y-%m"), k)], index=idx)
    sea = pd.Series(np.where(idx.month.isin([7, 8, 9, 10]), idx.year.astype(str), ""), index=idx)
    return sea


def totals(data: dict, s: str, step: str):
    """{source: Series of period totals} over usable periods for one station (common days only)."""
    df = pd.DataFrame({k: v[s] for k, v in data.items() if s in v.columns}).dropna()
    full = pd.date_range(min(v.index.min() for v in data.values()), max(v.index.max() for v in data.values()))
    if df.empty:
        return None
    kf = period_key(full, step)
    ndays = kf[kf != ""].value_counts()
    kd = period_key(df.index, step)
    df = df[kd.values != ""]
    kd = kd[kd != ""]
    sums = df.groupby(kd.values).sum()
    cnt = df.groupby(kd.values).size()
    ok = cnt / ndays.reindex(cnt.index) >= MIN_SHARE
    return sums[ok.values]


def metrics(t: pd.DataFrame, prods, step: str) -> dict:
    out = {"n": len(t)}
    g = t["gauge"]
    for p in prods:
        x = t[p]
        out[f"{p}_r"] = float(np.corrcoef(g, x)[0, 1]) if len(t) > 2 and g.std() > 0 and x.std() > 0 else np.nan
        out[f"{p}_bias"] = float(x.sum() / g.sum() - 1) if g.sum() > 0 else np.nan
        out[f"{p}_mae"] = float((x - g).abs().mean())
        if step == "month":
            dg, dp = g < DRY_MM, x < DRY_MM
            out[f"{p}_hit"] = float((dg & dp).sum() / dg.sum()) if dg.sum() else np.nan
            out[f"{p}_false"] = float((dp & ~dg).sum() / dp.sum()) if dp.sum() else np.nan
    if step == "month":
        out["gauge_dry_months"] = int((g < DRY_MM).sum())
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--points", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    pts, out = Path(a.points), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    st = pd.read_csv(pts / "stations.csv", dtype={"id": str}).set_index("id")
    g = wide(pts / "gauge.csv")
    prods = [p for p in PRODUCTS if (pts / f"{p}.csv").exists()]
    data = {"gauge": g}
    align = []
    for p in prods:
        w = wide(pts / f"{p}.csv")
        cov = float(w.notna().mean().mean())
        r0, r1 = daily_r(g, w), daily_r(g, w.shift(1, freq="D"))
        shift = -1 if r1 > r0 else 0
        align.append({"product": p, "r_shift0": r0, "r_shift_minus1": r1, "chosen": shift, "coverage": cov})
        if cov < 0.9:
            print(f"{p}: coverage {cov:.0%}, excluded from the common days (reported as skipped)")
            continue
        data[p] = w.shift(1, freq="D") if shift == -1 else w
    pd.DataFrame(align).to_csv(out / "alignment.csv", index=False)
    prods = [p for p in prods if p in data]
    print(pd.DataFrame(align).round(3).to_string(index=False))

    rows = []
    for s in g.columns:
        tm = totals(data, s, "month")
        if tm is None or len(tm) < MIN_MONTHS:
            continue
        r = {"station": s, "name": st.loc[s, "name"], "lat": st.loc[s, "lat"], "lon": st.loc[s, "lon"]}
        for step in ["month", "dekad", "season"]:
            t = tm if step == "month" else totals(data, s, step)
            r.update({f"{step}_{k}": v for k, v in metrics(t, prods, step).items()})
        rows.append(r)
    m = pd.DataFrame(rows)
    m.to_csv(out / "station_metrics.csv", index=False)
    print(f"{len(m)} of {g.shape[1]} stations usable")

    summ = {"stations": int(len(m)), "products": prods, "alignment": align, "median": {}}
    for step in ["month", "dekad", "season"]:
        for p in prods:
            for k in ["r", "bias", "mae", "hit", "false"]:
                c = f"{step}_{p}_{k}"
                if c in m:
                    summ["median"][c] = float(m[c].median()) if k != "bias" else float(m[c].median())
            c = f"{step}_{p}_bias"
            summ["median"][f"{step}_{p}_absbias"] = float(m[c].abs().median())
    med = summ["median"]
    # Decision A: PARDIG vs ERA5 at the dekad step
    win = float((m["dekad_pardig_r"] > m["dekad_era5_r"]).mean())
    A = (med["dekad_pardig_r"] - med["dekad_era5_r"] >= 0.05) and win >= 0.6 and \
        med["dekad_pardig_absbias"] <= med["dekad_era5_absbias"]
    summ["decision_A"] = {"dr": med["dekad_pardig_r"] - med["dekad_era5_r"], "share_stations_pardig_better": win,
                          "absbias_pardig": med["dekad_pardig_absbias"], "absbias_era5": med["dekad_era5_absbias"],
                          "pass": bool(A)}
    if "chirps2" in prods:
        dr = med["dekad_pardig_r"] - med["dekad_chirps2_r"]
        better = dr >= 0.05 and med["dekad_pardig_absbias"] <= med["dekad_chirps2_absbias"]
        summ["decision_B"] = {"dr": dr, "share_stations_pardig_better": float((m["dekad_pardig_r"] > m["dekad_chirps2_r"]).mean()),
                              "outcome": "propose PARDIG for the balance" if better else
                              ("keep CHIRPS; PARDIG as cross-check and near-real-time" if dr > -0.05 else
                               "keep CHIRPS; PARDIG near-real-time only, with a note")}
    json.dump(summ, open(out / "summary.json", "w"), indent=1)
    for step in ["month", "dekad", "season"]:
        print(step, {p: (round(med[f"{step}_{p}_r"], 3), f"{med[f'{step}_{p}_bias']:+.0%}") for p in prods})
    print("A:", summ["decision_A"])
    print("B:", summ.get("decision_B"))

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(10, 4.6))
    d = m["dekad_pardig_r"] - m["dekad_era5_r"]
    sc = ax.scatter(m.lon, m.lat, c=d, cmap="RdBu", vmin=-0.3, vmax=0.3, s=60, edgecolor="k")
    for r in m.itertuples():
        ax.annotate(r.name.split("/")[0].title()[:14], (r.lon, r.lat), fontsize=6, xytext=(3, 3), textcoords="offset points")
    plt.colorbar(sc, label="dekad r: PARDIG minus ERA5")
    ax.set_title("Where PARDIG matches the rain gauges better (blue) or worse (red) than ERA5, 10-day totals 2016-2025")
    ax.set_xlabel("longitude"); ax.set_ylabel("latitude"); ax.set_aspect("equal"); ax.grid(alpha=0.3)
    fig.tight_layout(); fig.savefig(out / "station_map.png", dpi=150)


if __name__ == "__main__":
    main()
