#!/usr/bin/env bash
# Capstone 2: one changed setting, same warehouse and seeds as the baseline.
# JOBS=3 ./capstone/run_variant.sh window40 100 --planning_window=40
set -euo pipefail
exec bash "$(dirname "$0")/run_batch.sh" variant "$@"
