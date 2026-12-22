#!/usr/bin/env bash
# Capstone 1: warehouse baseline, seeds 1 to 3 at each requested fleet size.
# JOBS=3 ./capstone/run_baseline.sh 100     # defaults to 100, 200 and 300 if omitted
set -euo pipefail
exec bash "$(dirname "$0")/run_batch.sh" baseline "$@"
