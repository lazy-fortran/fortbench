#!/usr/bin/env bash
# Runs every suite in suites/harnesses/ side by side: one fortbench process,
# output folder and LiteLLM proxy port per harness, so all harnesses share the
# endpoint under the same load.
#
# Usage: scripts/run-harness-matrix.sh smoke|full OUTPUT_DIR
#
# Open-weight rows read FORTBENCH_ENDPOINT, FORTBENCH_SERVED_MODEL and
# FORTBENCH_UPSTREAM_API_KEY; cloud rows read FORTBENCH_CLOUD_MODEL and use the
# logins of codex and pi. Rows whose variables are unset fail at their start.
set -u
variant=${1:?smoke or full}
out=${2:?output directory}
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
mkdir -p "$out"
port=${FORTBENCH_MATRIX_FIRST_PORT:-4100}
for suite in suites/harnesses/*.yaml; do
  name=$(basename "$suite" .yaml)
  case "$variant:$name" in
    smoke:*-smoke) ;;
    full:*-smoke) continue ;;
    full:*) ;;
    *) continue ;;
  esac
  port=$((port + 1))
  FORTBENCH_LITELLM_PROXY_PORT=$port fortbench run-suite "$suite" --output-dir "$out/$name" > "$out/$name.log" 2>&1 &
  echo "$! $name port $port"
done
wait
