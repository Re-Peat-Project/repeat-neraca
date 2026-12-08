# Canal levels in the LiDAR DTM, KHG 14.10.01

Written by `scripts/check_lidar_canal_levels.py` from `DTM_2mFloat.tif` (2 m, flown November 2016) and the KHG's mapped canals. Depths are m below the land (transect median), window ±10 m around the line.

| class | transects | at the line: 25th / median / 75th percentile (m) | control at 100 m, median (m) | lowest point at the line | chance |
|---|---|---|---|---|---|
| Kanal Primer, inside licences | 84 | 1.05 / 1.20 / 1.29 | 0.07 | 55% | 7% |
| Kanal Primer, outside licences | 332 | 0.25 / 0.63 / 1.30 | 0.06 | 44% | 7% |
| Kanal Sekunder, inside licences | 108 | 0.13 / 0.48 / 1.05 | 0.08 | 47% | 7% |
| Kanal Sekunder, outside licences | 485 | 0.12 / 0.31 / 0.67 | 0.05 | 44% | 7% |
| Kanal Tersier, inside licences | 1708 | 0.11 / 0.41 / 0.86 | 0.07 | 44% | 7% |
| Kanal Tersier, outside licences | 2056 | 0.06 / 0.18 / 0.39 | 0.06 | 27% | 7% |

The value at the line is the canal water level on the flight date, or a shallower bound where the DTM interpolates over water. Transects where the mapped line misses the canal by more than the window dilute the median towards the control.
