#!/usr/bin/env bash
# v4 emulator checks (docs/emulator-method.md, E1-E6). Run from repeat-neraca/ with REPEAT_KHG set.
set -u
L=C:/Users/danyl/AppData/Local/hermes/cache/scratch
PY="env -u PYTHONPATH ../.venv/Scripts/python.exe -W ignore -u"
S=(16.02.01 15.05-07-10.01 14.10.01)
run() { echo "=== $1 start $(date +%T)"; shift; "$@"; echo "=== exit $? $(date +%T)"; }

run PILOT $PY -m repeat_neraca.emulator pilot --khg 15.05-07-10.01 --train-year 2019 --train-label p90 --test-year 2017 \
    --test-label median --member tengah --out docs/reports/emulator_pilot_v4 > $L/v4_pilot.log 2>&1

tr=(); te=()
for k in "${S[@]}"; do
  tr+=("$k:y20*_[bmp]*_free_mtengah_base" "$k:y20*_[bmp]*_free_mtengah_blk")
done
te=("16.02.01:y2015_terburuk_free_mtengah_base" "16.02.01:y2015_terburuk_free_mtengah_blk"
    "15.05-07-10.01:y2015_terburuk_free_mtengah_base" "15.05-07-10.01:y2015_terburuk_free_mtengah_blk"
    "14.10.01:y2005_terburuk_free_mtengah_base" "14.10.01:y2005_terburuk_free_mtengah_blk")
run ELNINO $PY -m repeat_neraca.emulator experiment --train "${tr[@]}" --test "${te[@]}" --cells 2000 --focus 2000 --day-step 3 \
    --out docs/reports/emulator_elnino_v4 > $L/v4_elnino.log 2>&1

run UNSEEN_KHG $PY -m repeat_neraca.emulator experiment \
    --train "16.02.01:y20*_free_mtengah_base" "16.02.01:y20*_free_mtengah_blk" "15.05-07-10.01:y20*_free_mtengah_base" "15.05-07-10.01:y20*_free_mtengah_blk" \
    --test "14.10.01:y20*_free_mtengah_base" "14.10.01:y20*_free_mtengah_blk" --cells 2000 --focus 2000 --day-step 3 \
    --out docs/reports/emulator_unseen_khg_v4 > $L/v4_unseen.log 2>&1

tr=(); te=()
for k in "${S[@]}"; do
  tr+=("$k:y20*_free_mtengah_base" "$k:y20*_free_mtengah_blk"); te+=("$k:y2019_p90_free_mtengah_blkhalf50")
done
run UNSEEN_LAYOUT $PY -m repeat_neraca.emulator experiment --train "${tr[@]}" --test "${te[@]}" --cells 2000 --focus 2000 --day-step 3 \
    --out docs/reports/emulator_unseen_layout_v4 > $L/v4_layout.log 2>&1
