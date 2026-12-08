# Canal levels in the LiDAR DTM, KHG 61.02-08.01

Written by `scripts/check_lidar_canal_levels.py` from `mempawah_2mb.tif` (2 m, flown unknown) and the KHG's mapped canals. Depths are m below the land (transect median), window ±10 m around the line.

| class | transects | at the line: 25th / median / 75th percentile (m) | control at 100 m, median (m) | lowest point at the line | chance |
|---|---|---|---|---|---|
| Kanal Primer, outside licences | 961 | 0.69 / 1.10 / 1.55 | 0.08 | 54% | 7% |
| Kanal Sekunder, outside licences | 2172 | 0.57 / 0.96 / 1.32 | 0.13 | 66% | 7% |
| Kanal Tersier, outside licences | 2356 | 0.30 / 0.72 / 1.09 | 0.15 | 52% | 7% |

The value at the line is the canal water level on the flight date, or a shallower bound where the DTM interpolates over water. Transects where the mapped line misses the canal by more than the window dilute the median towards the control.
