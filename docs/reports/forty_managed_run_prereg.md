# ForTy managed land outside the licences in the groundwater model: pre-registered run (2026-11-25, before any run)

Question (report section 8, item 6): does holding the ForTy 2020 tree crops and plantation outside the managed licences at a
target water table bring the model closer to the community stations at Mendahara-Batanghari?

Background (`forest_type_managed.md`): 43.7% of the KHG is ForTy tree crops with no licence; the community stations sit closer to
the surface than the model where tree crops surround them.

Set-up: `repeat-neraca-model`, the D25 batch set-up (tropical-large, canals 0.80/0.32/0.24 m, licences at 0.4 m, peat base,
bbsdlp depth fallback, mod16nrt ET, CHIRPS rain, canals inside cells, screened stations, supply cap climate), DeltaDTM, 100 m,
2025-11-01 to 2026-10-01. Baseline: run `pardig_test_chirps` (identical to `d22_climate_2026`).
New: `--managed-forty tree_crop,plantation --forty $REPEAT_DATA/forest_type/forty_2020_v1_Mendahara_Batanghari.tif`, a model
cell counted when at least half its 10 m pixels have tree crops or plantation as the most likely ForTy class.
- run `forty_t0.6`: target 0.6 m (published oil palm water tables 0.6-0.85 m; smallholder land is not held to the 0.4 m rule);
- run `forty_t0.4`: target 0.4 m, sensitivity only.

Scores, on the 8 community stations (the stations outside licences): median absolute error of the mean level (|sim - obs|),
median absolute error of the drawdown, median per-station r; plus the run's own six gate checks.
Decision for `forty_t0.6`: ForTy managed land becomes part of the recommended set-up (and the 11-KHG batch is rerun with it) if,
against the baseline, the median absolute level error and the median absolute drawdown error both fall, and the gate passes no
fewer checks. Otherwise it stays an option. Eight stations is too few for a statistical test; the result is read as direction.
The supply the new managed land takes is reported against the station-based deficit (119 mm), not used in the decision.
