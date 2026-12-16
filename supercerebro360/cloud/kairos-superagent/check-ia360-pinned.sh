#!/bin/bash
# Run from a repository with the following lab commits fetched locally.
set -eu
base=$(cd "$(dirname "$0")" && pwd)
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/work"
central=8123b1eb122b6f06db6cfd0a2f0399c89a2a8fcd
motors=7c593e132f5dcdbba02be2075fe468f9221968bc
panel=2da1ef8e92abf16bc01401c625131849c51dfc98
for file in core collective providers retrieval service gateway; do
  git show "$central:supercerebro360/$file.py" > "$stage/$file.py"
done
for file in private_motor_route private_qwen_gateway test_private_motor_route test_private_qwen_gateway test_gemini_external_gate; do
  git show "$motors:supercerebro360/$file.py" > "$stage/$file.py"
done
git show "$panel:supercerebro360/work/ia360-radar-panel.js" > "$stage/work/ia360-radar-panel.js"
python3 -m unittest discover -s "$stage"
SJM_HTTP_ONLY=1 python3 "$base/check-ia360-session.py" "$stage"
if [ "${SJM_CHECK_BROWSER:-0}" = 1 ]; then
  SJM_HTTP_ONLY=0 python3 "$base/check-ia360-session.py" "$stage"
fi
