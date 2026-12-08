"""Canal levels of a new block layout without running the groundwater model.

In the model (D29, ``simulate.Boundary.leak``) a block layout acts only through the canal level of the leaky canal cells on each
block's reach: the level becomes the shallower of the cell's level and the block level (``depth_m`` of repeat-pump's ``sekat_reach``,
rasterised with all_touched=True, the shallower level winning where reaches overlap; ``model.block_levels``). The baseline run's
``canal_depth_m`` already holds the class levels and the existing blocks, so the same rule applied to it gives the layout's levels.
``tests/test_emulator.py`` checks the result against the model's own block run.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np

from .data import Run


def reach_levels(run: Run, layout, layer: str = "sekat_reach") -> np.ndarray:
    """Block level (m below the land) per domain cell of the run's grid, NaN off the reaches. `layout`: a GeoDataFrame or a GeoPackage
    path (with `layer`), lines with a `depth_m` field."""
    import geopandas as gpd
    from affine import Affine
    from rasterio import features
    g = layout if hasattr(layout, "geometry") else gpd.read_file(Path(layout), layer=layer)
    g = g[g["depth_m"].notna()].to_crs(run.crs).sort_values("depth_m", ascending=False)
    if not len(g):
        return np.full(len(run.cells), np.nan)
    v = features.rasterize([(x, float(d)) for x, d in zip(g.geometry, g["depth_m"])], out_shape=run.shape,
                           transform=Affine(*run.transform), fill=np.nan, dtype="float32", all_touched=True)
    return v[run.cells.rows.values, run.cells.cols.values].astype(float)


def apply_layout(base: Run, layout, layer: str = "sekat_reach", name: str | None = None) -> Run:
    """The baseline's grid, weather and inputs with the canal levels of `layout`; the model target is dropped (unknown)."""
    lev = reach_levels(base, layout, layer)
    d = base.cells.canal_depth_m.values.astype(float)
    canal = np.isfinite(d) & ~base.cells.fixed.values
    new = np.where(canal & np.isfinite(lev), np.fmin(d, lev), d)
    cells = base.cells.copy()
    cells["canal_depth_m"] = new.astype("float32")
    return replace(base, name=name or f"{base.name}+layout", cells=cells,
                   depth_cm=np.full(base.depth_cm.shape, -32768, np.int16))
