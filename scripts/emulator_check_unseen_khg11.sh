#!/usr/bin/env bash
# Unseen-KHG test with the 8 sampled KHG added (docs/emulator-method.md, E5b): train on 10 KHG, test on Pulau Padang.
set -u
PY="env -u PYTHONPATH ../.venv/Scripts/python.exe -W ignore -u"
tr=()
for k in 16.02.01 15.05-07-10.01 61.09.02 62.03.02 62.02.02 91.16.10 61.05.10 61.04.15 61.01.08 62.01.01; do
  tr+=("$k:y20*_free_mtengah_base" "$k:y20*_free_mtengah_blk")
done
$PY -m repeat_neraca.emulator experiment --train "${tr[@]}" \
    --test "14.10.01:y20*_free_mtengah_base" "14.10.01:y20*_free_mtengah_blk" --cells 2000 --focus 2000 --day-step 3 \
    --out docs/reports/emulator_unseen_khg_v4_11khg
