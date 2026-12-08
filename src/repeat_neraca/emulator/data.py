"""Read the daily output of groundwater model runs (``model_daily.npz``, ``repeat-neraca-model --save-daily``), or only the per-cell
inputs of a KHG (``model_inputs.npz``, ``repeat-neraca-model --inputs-only``: no days, no target; for prediction on a KHG without runs)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

MISSING = -32768


@dataclass
class Run:
    name: str                 # e.g. 15.05-07-10.01/y2019_p90_free_mtengah_blk
    khg: str
    dates: pd.DatetimeIndex
    p_mm: np.ndarray          # daily rain (KHG mean)
    et_mm: np.ndarray         # daily ET (KHG mean)
    depth_cm: np.ndarray      # days x cells, int16, positive down, MISSING where not solved
    cells: pd.DataFrame       # one row per domain cell: rows, cols and the per-cell inputs
    shape: tuple
    dx: float
    transform: tuple
    crs: str
    config: dict


def load_run(path: str | Path) -> Run:
    """One run folder (or its model_daily.npz)."""
    path = Path(path)
    if path.is_dir():
        f = path / "model_daily.npz" if (path / "model_daily.npz").exists() else path / "model_inputs.npz"
    else:
        f = path
    z = np.load(f, allow_pickle=False)
    n = len(z["rows"])
    has_days = "depth_cm" in z.files                                  # model_inputs.npz (--inputs-only) has no days: weather comes later
    run_dir = f.parent
    cfg_file = run_dir / "run_config.json"
    cfg = json.loads(cfg_file.read_text(encoding="utf-8")) if cfg_file.exists() else {}
    khg_dir = run_dir.parents[4].name if len(run_dir.parents) > 4 else ""
    cells = pd.DataFrame({k: z[k] for k in ("rows", "cols", "surface_m", "peat_depth_m", "fixed", "boundary", "managed", "held",
                                            "canal_depth_m", "canal_length_m", "canal_class", "unit")})
    return Run(name=f"{khg_dir.split('_')[0]}/{run_dir.name}", khg=khg_dir.split("_")[0],
               dates=pd.DatetimeIndex(z["dates"]) if has_days else pd.DatetimeIndex([]),
               p_mm=z["P_mm"].astype(float) if has_days else np.zeros(0), et_mm=z["ET_mm"].astype(float) if has_days else np.zeros(0),
               depth_cm=z["depth_cm"] if has_days else np.zeros((0, n), np.int16), cells=cells,
               shape=tuple(int(x) for x in z["shape"]), dx=float(z["dx"]), transform=tuple(float(x) for x in z["transform"]),
               crs=str(z["crs"]), config=cfg)


def model_cells(run: Run) -> np.ndarray:
    """Cells the emulator learns and predicts: free cells inside the KHG, not on the edge ring (fixed at the edge stage) and not held by
    water management. Canal cells that stay free (leaky canals) are kept."""
    c = run.cells
    return (~c.fixed.values) & (~c.boundary.values) & (~c.held.values)
