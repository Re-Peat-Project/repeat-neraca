#!/usr/bin/env bash
# Leave-one-KHG-out with 14 training KHG (docs/emulator-method.md, E5c): each test KHG is predicted by an emulator trained on the
# other 13. Run from repeat-neraca/ with REPEAT_KHG set. Test KHG span typical to atypical (distance to the nearest other KHG).
set -u
L=C:/Users/danyl/AppData/Local/hermes/cache/scratch
PY="env -u PYTHONPATH ../.venv/Scripts/python.exe -W ignore -u"
# Defaults reproduce E5c (14 KHG); override with ALL="...", TESTS="...", OUT=... (E5d: the three high domes added).
read -r -a ALL <<< "${ALL:-16.02.01 15.05-07-10.01 14.10.01 61.09.02 62.03.02 62.02.02 91.16.10 61.05.10 61.04.15 61.01.08 62.01.01 14.02-04.01 14.10.03 15-16.01}"
read -r -a TESTS <<< "${TESTS:-14.10.01 62.02.02 62.03.02 91.16.10}"
OUT=${OUT:-docs/reports/emulator_lokho_v4}
for test in "${TESTS[@]}"; do
  tr=()
  for k in "${ALL[@]}"; do
    [ "$k" = "$test" ] && continue
    tr+=("$k:y20*_free_mtengah_base" "$k:y20*_free_mtengah_blk")
  done
  echo "=== $test start $(date +%T)"
  $PY -m repeat_neraca.emulator experiment --train "${tr[@]}" \
      --test "$test:y20*_free_mtengah_base" "$test:y20*_free_mtengah_blk" --cells 1500 --focus 1500 --effect-cells 4000 --day-step 3 \
      --out $OUT/$test > $L/$(basename $OUT)_$test.log 2>&1
  echo "=== $test exit $? $(date +%T)"
done
