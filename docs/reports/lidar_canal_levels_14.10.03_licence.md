# Canal levels in the LiDAR DTM, KHG 14.10.03

Written by `scripts/check_lidar_canal_levels.py` from `tbt_2M.tif` (2 m, flown unknown) and the KHG's mapped canals. Depths are m below the land (transect median), window ±10 m around the line.

| class | transects | at the line: 25th / median / 75th percentile (m) | control at 100 m, median (m) | lowest point at the line | chance |
|---|---|---|---|---|---|
| Kanal Primer, outside licences | 162 | 0.26 / 1.17 / 2.57 | 0.02 | 49% | 7% |
| Kanal Sekunder, inside licences | 596 | 0.92 / 2.14 / 2.55 | 0.09 | 75% | 7% |
| Kanal Sekunder, outside licences | 568 | 0.37 / 1.54 / 2.80 | 0.03 | 50% | 7% |
| Kanal Tersier, inside licences | 1140 | 0.63 / 2.29 / 2.83 | 0.06 | 72% | 7% |
| Kanal Tersier, outside licences | 2072 | 0.19 / 0.52 / 1.51 | 0.03 | 49% | 7% |

The value at the line is the canal water level on the flight date, or a shallower bound where the DTM interpolates over water. Transects where the mapped line misses the canal by more than the window dilute the median towards the control.
