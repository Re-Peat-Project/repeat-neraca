# Canal levels in the LiDAR DTM, KHG 14.10.03

Written by `scripts/check_lidar_canal_levels.py` from `tbt_2M.tif` (2 m, flown unknown (team LiDAR 2 m, received 2026-11-20)) and the KHG's mapped canals. Depths are m below the land (transect median), window ±10 m around the line.

| class | transects | at the line: 25th / median / 75th percentile (m) | control at 100 m, median (m) | lowest point at the line | chance |
|---|---|---|---|---|---|
| Kanal Primer | 222 | 0.29 / 1.75 / 2.91 | 0.02 | 56% | 7% |
| Kanal Sekunder | 1164 | 0.50 / 2.00 / 2.66 | 0.06 | 63% | 7% |
| Kanal Tersier | 2328 | 0.23 / 0.94 / 2.37 | 0.04 | 57% | 7% |

The value at the line is the canal water level on the flight date, or a shallower bound where the DTM interpolates over water. Transects where the mapped line misses the canal by more than the window dilute the median towards the control.
