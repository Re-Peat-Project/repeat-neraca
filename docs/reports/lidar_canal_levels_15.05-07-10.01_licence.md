# Canal levels in the LiDAR DTM, KHG 15.05-07-10.01

Written by `scripts/check_lidar_canal_levels.py` from `bhi_2m.tif` (2 m, flown unknown) and the KHG's mapped canals. Depths are m below the land (transect median), window ±10 m around the line.

| class | transects | at the line: 25th / median / 75th percentile (m) | control at 100 m, median (m) | lowest point at the line | chance |
|---|---|---|---|---|---|
| Kanal Primer, inside licences | 80 | 0.18 / 0.46 / 0.86 | 0.10 | 44% | 7% |
| Kanal Primer, outside licences | 1160 | 0.16 / 0.44 / 0.75 | 0.09 | 50% | 7% |
| Kanal Sekunder, inside licences | 780 | 0.18 / 0.57 / 1.19 | 0.12 | 44% | 7% |
| Kanal Sekunder, outside licences | 1342 | 0.16 / 0.42 / 0.82 | 0.11 | 45% | 7% |
| Kanal Tersier, inside licences | 2400 | 0.32 / 0.70 / 1.03 | 0.14 | 39% | 7% |
| Kanal Tersier, outside licences | 1905 | 0.16 / 0.42 / 0.86 | 0.13 | 44% | 7% |

The value at the line is the canal water level on the flight date, or a shallower bound where the DTM interpolates over water. Transects where the mapped line misses the canal by more than the window dilute the median towards the control.
