"""Mean and spread of LSMART stats, one row per folder and robot count.

    python capstone/summarize.py results/baseline results/window40

Files are named n<robots>_s<seed>.json (any other name is grouped by folder).
"""
import glob
import json
import math
import os
import re
import statistics
import sys

KEYS = ["throughput", "total_finished_tasks", "cpu_runtime", "n_planner_invokes", "n_rule_based_calls", "congested"]


def rows(folder, labels=None, run_name=None):
    groups = {}
    files = (glob.glob(os.path.join(folder, "*.json")) if labels is None else
             [os.path.join(folder, label + ".json") for label in labels])
    for filename in sorted(files):
        m = re.search(r"n(\d+)_s(\d+)", os.path.basename(filename))
        with open(filename) as f:
            groups.setdefault(m.group(1) if m else "-", []).append(json.load(f))
    for n, runs in sorted(groups.items(), key=lambda kv: (kv[0] == "-", int(kv[0]) if kv[0].isdigit() else 0)):
        out = {"run": run_name or os.path.basename(folder.rstrip("/")), "robots": n, "seeds": len(runs)}
        for k in KEYS:
            vals = [float(r[k]) for r in runs if k in r]
            if not vals:
                continue
            mean = statistics.mean(vals)
            sd = statistics.stdev(vals) if len(vals) > 1 else 0.0
            out[k] = f"{mean:.3f} ± {sd:.3f}" if k != "congested" else f"{int(sum(vals))}/{len(vals)}"
        yield out


def validate(folder, labels):
    for label in labels:
        filename = os.path.join(folder, label + ".json")
        try:
            with open(filename) as f:
                stats = json.load(f)
            required = ("throughput", "total_finished_tasks", "cpu_runtime")
            for key in required:
                if key not in stats:
                    raise KeyError(key)
            for key in KEYS:
                if key not in stats:
                    continue
                value = stats[key]
                if key == "congested" and isinstance(value, bool):
                    continue
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                    raise ValueError(f"{key} must be a finite number")
        except (OSError, KeyError, TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"Invalid LSMART stats in {filename}: {exc}") from exc


def print_table(table):
    if not table:
        sys.exit("No stats files. Did the runs finish? Check that results/ is writable.")
    cols = ["run", "robots", "seeds"] + [k for k in KEYS if any(k in r for r in table)]
    width = {c: max(len(c), *(len(str(r.get(c, ""))) for r in table)) for c in cols}
    print("  ".join(c.ljust(width[c]) for c in cols))
    for r in table:
        print("  ".join(str(r.get(c, "")).ljust(width[c]) for c in cols))


def main(folders):
    print_table([r for f in folders for r in rows(f)])


def batch_summary(name, stage, labels):
    # Only the exact fresh labels; leave historical files untouched.
    validate(stage, labels)
    table = list(rows(stage, labels, name))
    if name != "baseline":
        try:
            validate("results/baseline", labels)
            table = list(rows("results/baseline", labels)) + table
        except ValueError:
            print("No complete matching baseline; run that fleet size before comparing.", file=sys.stderr)
    print_table(table)


if __name__ == "__main__":
    try:
        if sys.argv[1:2] == ["--validate"]:
            validate(sys.argv[2], sys.argv[3:])
        elif sys.argv[1:2] == ["--batch"]:
            batch_summary(sys.argv[2], sys.argv[3], sys.argv[4:])
        else:
            main(sys.argv[1:] or ["results/baseline"])
    except ValueError as exc:
        sys.exit(f"{exc}. No results replaced.")
