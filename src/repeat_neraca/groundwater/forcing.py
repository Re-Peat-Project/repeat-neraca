"""Daily rain and evaporation of a KHG for the physical neraca air: from forcing_daily.csv, or read directly through repeat-common.

`file`    reads `<inputs_dir>/forcing_daily.csv` (written by the retired bucket experiments; the files on disk still serve), the offline route.
`direct`  reads ERA5 (and WaPOR where cached) with `repeat_common.forcing`, using the cache folder of the window first, and returns the
          same table. Needs repeat-common and the `forcing_direct:` block of the config. A cache miss reads the cloud (about 11 minutes).
`auto`    direct if the config has a `forcing_direct:` block, otherwise file.

Config block:

    forcing_direct:
      cache_dir: <folder with era5_daily_<start>_<end>_tz<h>_s<stride>.npz>
      start: 2026-04-01          # the window named by `forcing_window`
      end: 2026-10-15
      tz_hours: 7                # local day: WIB = 7
      era5: {}                   # optional overrides of the repeat-common ERA5 settings

Both routes give the columns date, window, P_era5_mm, E_era5_mm, E_wapor_mm for the window `forcing_window`.

Rain source (`rain:` in the config, or --rain): `era5` (default) or `pardig`. With `pardig`, a column P_pardig_mm is added: the
KHG-mean daily PARDIG rain on the same local days (`repeat_common.fetch_pardig`), read from `<inputs_dir>/pardig_daily.csv` when that
file covers the window, otherwise fetched (Zarr store up to 2025, Earth Engine from 2026) and written there. Evaporation stays ERA5.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd


RAIN_COLUMNS = {"era5": "P_era5_mm", "pardig": "P_pardig_mm"}


def add_pardig(f: pd.DataFrame, cfg: dict, inputs_dir: str | Path) -> pd.DataFrame:
    """f with P_pardig_mm on the same dates (cached in <inputs_dir>/pardig_daily.csv)."""
    dates = pd.DatetimeIndex(f["date"])
    path = Path(inputs_dir) / "pardig_daily.csv"
    d = pd.read_csv(path, parse_dates=["date"]) if path.exists() else pd.DataFrame(columns=["date", "P_pardig_mm", "frames"])
    if not set(dates).issubset(set(pd.DatetimeIndex(d["date"]))):
        import geopandas as gpd
        from repeat_common import fetch_pardig as FP
        geom = gpd.read_file(cfg["khg"]).to_crs(4326).geometry.union_all()
        tz = int((cfg.get("forcing_direct") or {}).get("tz_hours", 7))
        new = FP.khg_daily(geom, dates.min(), dates.max(), tz)
        d = pd.concat([d[~pd.DatetimeIndex(d["date"]).isin(new["date"])], new]).sort_values("date")
        d.to_csv(path, index=False, float_format="%.3f")
    p = d.set_index(pd.DatetimeIndex(d["date"]))["P_pardig_mm"].astype(float)
    return f.assign(P_pardig_mm=p.reindex(dates).values)


def read_forcing(cfg: dict, inputs_dir: str | Path, mode: str = "auto", rain: str | None = None) -> tuple[pd.DataFrame, str]:
    """(table of the window `cfg['forcing_window']`, 'file' or 'direct'); with rain `pardig` it also holds P_pardig_mm."""
    rain = rain or cfg.get("rain", "era5")
    if rain not in RAIN_COLUMNS:
        raise ValueError(f"rain must be one of {sorted(RAIN_COLUMNS)} (got {rain})")
    f, route = _read(cfg, inputs_dir, mode)
    return (add_pardig(f, cfg, inputs_dir) if rain == "pardig" else f), route


def _read(cfg: dict, inputs_dir: str | Path, mode: str) -> tuple[pd.DataFrame, str]:
    if mode not in ("auto", "file", "direct"):
        raise ValueError(f"forcing mode must be auto, file or direct (got {mode})")
    block = cfg.get("forcing_direct")
    if mode == "auto":
        mode = "direct" if block else "file"
    if mode == "file":
        f = pd.read_csv(Path(inputs_dir) / "forcing_daily.csv", parse_dates=["date"])
        return f[f["window"] == cfg["forcing_window"]].reset_index(drop=True), "file"
    if not block:
        raise SystemExit("forcing direct needs a `forcing_direct:` block (cache_dir, start, end) in the config")
    import geopandas as gpd
    from repeat_common import forcing as FO
    from repeat_common import grid as G
    from repeat_common import sources as SRC
    khg = gpd.read_file(cfg["khg"]).to_crs(4326)
    grid = G.make_grid(khg.geometry.union_all(), float(block.get("grid_res_m", 30)))
    label = G.label_raster(khg.to_crs(grid.crs).reset_index(drop=True), grid)
    era5 = {**SRC.SOURCE_DEFAULTS["era5"], **(block.get("era5") or {})}
    f = FO.khg_table(grid, label, era5, block["start"], block["end"], Path(block["cache_dir"]), int(block.get("tz_hours", 7)),
                     int(era5.get("evap_stride", 3)), window=cfg["forcing_window"])
    return f.reset_index(drop=True), "direct"
