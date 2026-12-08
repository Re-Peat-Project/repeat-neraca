# Canal levels in the LiDAR DTM, KHG 62.11-14.02

Written by `scripts/check_lidar_canal_levels.py` from `DTM_KHSB_utm49s_12m.tif` (12 m, flown unknown (file dated July 2019; 12 m grid)) and the KHG's mapped canals. Depths are m below the land (transect median), window ±10 m around the line.

| class | transects | at the line: 25th / median / 75th percentile (m) | control at 100 m, median (m) | lowest point at the line | chance |
|---|---|---|---|---|---|
| Kanal Primer, inside licences | 84 | 0.35 / 0.49 / 0.64 | -0.00 | 98% | 8% |
| Kanal Primer, outside licences | 2058 | 0.00 / 0.01 / 0.51 | -0.00 | 35% | 8% |
| Kanal Sekunder, outside licences | 751 | 0.00 / 0.00 / 0.00 | 0.00 | 5% | 8% |
| Kanal Tersier, inside licences | 248 | 0.00 / 0.00 / 0.00 | 0.00 | 2% | 8% |
| Kanal Tersier, outside licences | 2203 | 0.00 / 0.00 / 0.00 | 0.00 | 2% | 8% |

The value at the line is the canal water level on the flight date, or a shallower bound where the DTM interpolates over water. Transects where the mapped line misses the canal by more than the window dilute the median towards the control.
