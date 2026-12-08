"""Emulator of the groundwater model (docs/emulator.md): a fast statistical stand-in trained on the model's own daily output.

It predicts the water-table depth of a cell on a date from the cell's fixed inputs (distance to and level of the nearest canal, height
above the canal water, peat depth, managed land, position on the dome) and the weather before that date. Blocks enter only through the
canal level, as they do in the model (D29). It is as good as the model at best, and the model is not validated (D27).

Modules: ``data`` reads ``model_daily.npz`` runs, ``features`` turns them into predictors (versioned), ``fit`` trains and scores a
backend, ``cli`` is the command ``python -m repeat_neraca.emulator``.
"""
