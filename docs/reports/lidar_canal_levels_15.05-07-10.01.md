# Canal levels in the LiDAR DTM, KHG 15.05-07-10.01

Written by `scripts/check_lidar_canal_levels.py` from `bhi_2m.tif` (2 m, flown unknown (team LiDAR 2 m, received 2026-11-20)) and the KHG's mapped canals. Depths are m below the land (transect median), window ±10 m around the line.

| class | transects | at the line: 25th / median / 75th percentile (m) | control at 100 m, median (m) | lowest point at the line | chance |
|---|---|---|---|---|---|
| Kanal Primer | 1229 | 0.18 / 0.46 / 0.82 | 0.09 | 49% | 7% |
| Kanal Sekunder | 1548 | 0.16 / 0.43 / 0.85 | 0.11 | 44% | 7% |
| Kanal Tersier | 2130 | 0.20 / 0.53 / 0.95 | 0.13 | 41% | 7% |

The value at the line is the canal water level on the flight date, or a shallower bound where the DTM interpolates over water. Transects where the mapped line misses the canal by more than the window dilute the median towards the control.
