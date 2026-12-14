#!/bin/sh
set -eu
cd "$(dirname "$0")"
node --test operations-bound-result.test.mjs work-single-admission.test.mjs \
 sc-final-pilot-acceptance.test.mjs work-button.test.mjs work-turn-reader.test.mjs work-panel-crosscheck.test.mjs work-control-read.test.mjs work-roster.test.mjs
for test in work-console-test.py delivery-contention-test.py work-restart-test.py work-codex-empty-test.py
do
  timeout 45 python3 -B "$test"
done
