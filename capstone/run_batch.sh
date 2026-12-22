#!/usr/bin/env bash
# Shared runner. Commands and their arguments stay separate (no shell eval).
set -eo pipefail
cd "$(dirname "$0")/.."
mode=${1:?batch mode required}; shift
jobs=${JOBS:-1}
if [[ ! $jobs =~ ^[1-9][0-9]*$ ]]; then echo "JOBS must be a positive integer." >&2; exit 2; fi
if [[ $mode == baseline ]]; then
  name=baseline
  counts=("$@")
  if [[ ${#counts[@]} == 0 ]]; then counts=(100 200 300); fi
  opts=()
elif [[ $mode == variant ]]; then
  name=${1:?variant name required}; count=${2:?robot count required}; shift 2
  if [[ ! $name =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]*$ || $name == baseline ]]; then
    echo "Use a variant name other than baseline, containing only letters, numbers, underscores or hyphens." >&2; exit 2
  fi
  counts=("$count"); opts=("$@")
  for option in "${opts[@]}"; do
    case "$option" in
      --num_agents=*|--seed=*|--sim_duration=*|--save_stats=*|--stats_name=*|--container=*|--visualizer=*)
        echo "The experiment controls this option: $option" >&2; exit 2 ;;
      --*=*) ;;
      *) echo "Use --option=value: $option" >&2; exit 2 ;;
    esac
  done
else
  echo "Unknown batch mode: $mode" >&2; exit 2
fi
for count in "${counts[@]}"; do
  if [[ ! $count =~ ^[1-9][0-9]*$ ]]; then echo "Invalid robot count: $count" >&2; exit 2; fi
done
mkdir -p results
stage=$(mktemp -d results/.capstone.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
# The simulator runs as a different UID from the host.
chmod a+rwx "$stage"
pids=(); labels=(); files=(); failed=0
drain() {
  local i
  for i in "${!pids[@]}"; do
    if wait "${pids[i]}" && [[ -s "$stage/${labels[i]}.json" ]]; then
      printf 'Finished: %s\n' "${labels[i]}"
    else
      printf 'Failed or missing stats: %s\n' "${labels[i]}" >&2
      cat "$stage/${labels[i]}.log" >&2
      failed=1
    fi
  done
  pids=(); labels=()
}
for count in "${counts[@]}"; do
  for seed in 1 2 3; do
    label=n${count}_s${seed}
    # Duplicate fleet sizes must not write the same stats file concurrently.
    case " ${files[*]} " in *" $label "*) continue ;; esac
    files+=("$label")
    ./mrp lsmart "${stage#results/}/$label" --num_agents="$count" --sim_duration=6000 --seed="$seed" "${opts[@]}" > "$stage/$label.log" 2>&1 &
    pids+=("$!"); labels+=("$label")
    if [[ ${#pids[@]} -ge $jobs ]]; then drain; fi
  done
done
drain
if [[ $failed != 0 ]]; then
  echo "No results replaced. Fix the failed run and retry." >&2
  exit 1
fi
# Parse and summarize the exact fresh stats before replacing previous outputs.
./mrp run python capstone/summarize.py --batch "$name" "$stage" "${files[@]}" > "$stage/summary.txt"
mkdir -p "results/$name"
for label in "${files[@]}"; do mv -- "$stage/$label.json" "results/$name/$label.json"; done
cat "$stage/summary.txt"
