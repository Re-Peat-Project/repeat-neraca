#!/usr/bin/env python3
"""The canal-level members (D30) against the single set of D24, one KHG and year: dryness inside and outside the licences and the
block effect near the repeat-pump blocks.

  python scripts/canal_member_summary.py --khg 16.02.01 --year 2019 --label p90

Runs compared (all without the hold, D28): y<year>_<label>_free_{base,blk} (D24 levels) and y<year>_<label>_free_m<member>_{base,blk}.
Licences: the managed raster of the held run of the same year (model_managed_target.tif). Writes docs/reports/canal_members_<khg>_<year>.csv.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import model_years_figures as F  # noqa: E402

HERE = Path(__file__).resolve().parents[1]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--khg", required=True)
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--dem", default="deltadtm")
    a = ap.parse_args(argv)
    kf = Path(F.K.folder(a.khg))
    R = kf / "03_neraca" / a.dem / "runs" / "model"
    stem = f"y{a.year}_{a.label}"
    lic, _ = F.read(R / f"{stem}_base" / "model_managed_target.tif")
    lic = np.isfinite(lic)
    rows = []
    for name, tag in (("D24 (0.80/0.32/0.24)", "_free"), ("dangkal", "_free_mdangkal"), ("tengah", "_free_mtengah"), ("dalam", "_free_mdalam")):
        r = {"base": R / f"{stem}{tag}_base", "blk": R / f"{stem}{tag}_blk"}
        if not (r["base"] / "model_report.md").exists():
            continue
        dp, _ = F.read(r["base"] / "model_season_mean_depth.tif")
        dy, _ = F.read(r["base"] / "model_season_days_deeper_40cm.tif")
        sd = F.khg_row(r["base"])["season_days"]
        row = {"member": name, "season_days": sd}
        for z, m in (("outside", ~lic & np.isfinite(dp)), ("inside", lic & np.isfinite(dp))):
            row[f"{z}_mean_depth_cm"] = float(np.nanmean(dp[m]))
            row[f"{z}_share_days_deeper_40cm"] = float(np.nanmean(dy[m]) / sd)
        if (r["blk"] / "model_report.md").exists():
            e = F.near_effect(r, kf, a.dem)
            row.update({f"block_{k}": v for k, v in e.items()})
        rows.append(row)
    t = pd.DataFrame(rows)
    t.to_csv(HERE / "docs" / "reports" / f"canal_members_{a.khg}_{a.year}.csv", index=False, float_format="%.3f")
    print(t.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
