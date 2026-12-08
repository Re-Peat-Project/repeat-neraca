# ForTy managed land outside the licences: result (2026-11-25)

Pre-registration: `forty_managed_run_prereg.md`. Scores: `forty_managed_run_scores.csv` (from the runs' `station_scores.csv`).
Runs in `_khg/15.05-07-10.01_mendahara_batanghari/03_neraca/deltadtm/runs/model/`: baseline `pardig_test_chirps` (= `d22_climate_2026`),
`forty_t0.6`, `forty_t0.4`. ForTy tree crops and plantation outside the licences: 44.1% of the KHG's model cells.

| run | community level error, median abs (cm) | community drawdown error, median abs (cm) | median r | gate checks passed | supply to managed land |
|---|---|---|---|---|---|
| baseline | 7.9 | 4.9 | 0.30 | 4 of 6 | 157 mm, 47 million m3 |
| ForTy at 0.6 m | 11.1 | 5.0 | 0.30 | 2 of 6 (3 not testable) | 111 mm, 103 million m3 |
| ForTy at 0.4 m | 11.1 | 3.5 | 0.30 | 2 of 6 (3 not testable) | 149 mm, 138 million m3 |

Decision (pre-registered rule for 0.6 m): not met. ForTy managed land stays an option (`--managed-forty`), not part of the set-up.

Reading:
- Only 2 of the 8 community stations fall in ForTy managed cells; one of them is now held at the target (60 cm against 15 cm
  observed), which raises the level error. The other 6 barely change.
- Three gate checks become not testable because two more stations are flagged as managed and too few unflagged stations remain.
- With the D24 canal levels (0.80/0.32/0.24 m) the community stations already fit well in the baseline (median level error 8 cm,
  bias +1.5 cm). The 2026-11-04 finding that tree-crop stations sit shallower than the model came from the older LiDAR run with
  canals at 1.2 m; the LiDAR canal levels have since taken most of that gap away.
- Holding 44% of the KHG at a target more than doubles the water the model has to supply (47 to 103-138 million m3 over the dry
  window), well beyond the station-based deficit (119 mm over the whole KHG). If unlicensed tree crops are held wet in reality,
  that water would have to come from somewhere the model does not see.
