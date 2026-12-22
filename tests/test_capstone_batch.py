"""Exercise the learner-facing capstone scripts without a Docker daemon."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def workspace(tmp_path):
    shutil.copytree(ROOT / "capstone", tmp_path / "capstone")
    mrp = tmp_path / "mrp"
    mrp.write_text(
        """#!/usr/bin/env bash
set -eu
case "$1" in
  lsmart)
    dest=$2
    if [[ "$dest" == *_s2 ]]; then
      case "${FAULT:-}" in
        failed) echo "Simulator exited early"; exit 1 ;;
        missing) exit 0 ;;
        malformed) echo '{}' > "results/$dest.json"; exit 0 ;;
        bad_optional) echo '{"throughput": 1.5, "total_finished_tasks": 900, "cpu_runtime": 60, "n_rule_based_calls": "bad"}' > "results/$dest.json"; exit 0 ;;
        failed_with_file) echo '{"throughput": 99, "total_finished_tasks": 99, "cpu_runtime": 99}' > "results/$dest.json"; exit 1 ;;
      esac
    fi
    if [[ "$dest" == *n200_* && "${EXPECT_OPTION:-}" == 1 ]]; then
      [[ "$6" == "--test_option=two words" ]]
    fi
    echo '{"throughput": 1.5, "total_finished_tasks": 900, "cpu_runtime": 60}' > "results/$dest.json"
    ;;
  run) shift; exec python3 "${@:2}" ;;
esac
"""
    )
    mrp.chmod(0o755)
    return tmp_path


def launch(workspace, script, *args, **env):
    return subprocess.run(
        ["bash", f"capstone/run_{script}.sh", *args],
        cwd=workspace, env={**os.environ, "JOBS": "2", **env},
        text=True, capture_output=True, check=False,
    )


def test_successfully_writes_each_requested_seed(workspace):
    run = launch(workspace, "baseline", "100", "100")
    assert run.returncode == 0, run.stderr
    assert sorted(p.name for p in (workspace / "results/baseline").glob("*.json")) == [
        "n100_s1.json", "n100_s2.json", "n100_s3.json"
    ]
    assert "1.500" in run.stdout
    variant = launch(workspace, "variant", "named-run", "200", "--test_option=two words", EXPECT_OPTION="1")
    assert variant.returncode == 0, variant.stderr
    assert len(list((workspace / "results/named-run").glob("*.json"))) == 3


@pytest.mark.parametrize("fault", ["failed", "missing", "malformed", "bad_optional", "failed_with_file"])
@pytest.mark.parametrize("script, name", [("baseline", "baseline"), ("variant", "one-variant")])
def test_failure_never_summarizes_or_replaces_old_results(workspace, fault, script, name):
    old = workspace / "results" / name / "n100_s2.json"
    old.parent.mkdir(parents=True)
    old.write_text('{"throughput": 99}')
    run = launch(workspace, script, *([name, "100"] if script == "variant" else ["100"]), FAULT=fault)
    assert run.returncode != 0
    assert "n100_s2" in run.stderr
    assert "No results replaced" in run.stderr
    assert "99.000" not in run.stdout
    assert old.read_text() == '{"throughput": 99}'
    assert list(old.parent.glob("*.json")) == [old]
    assert not list((workspace / "results").glob(".capstone.*"))


def test_rejects_variant_that_can_overwrite_baseline(workspace):
    assert launch(workspace, "variant", "baseline", "100").returncode == 2
    assert launch(workspace, "variant", "variant", "100", "--seed=0").returncode == 2


def test_fresh_summary_excludes_stale_unrequested_results(workspace):
    folder = workspace / "results/baseline"
    folder.mkdir(parents=True)
    for filename in ("n100_s4.json", "n200_s1.json", "n100_s2.json"):
        (folder / filename).write_text('{"throughput": 99, "total_finished_tasks": 99, "cpu_runtime": 99}')
    run = launch(workspace, "baseline", "100")
    assert run.returncode == 0, run.stderr
    table = [line.split() for line in run.stdout.splitlines() if line.startswith("baseline")]
    assert len(table) == 1
    assert table[0][:4] == ["baseline", "100", "3", "1.500"]
    assert "99.000" not in run.stdout
    assert (folder / "n100_s4.json").exists()
    assert (folder / "n200_s1.json").exists()


def test_variant_summary_compares_only_matching_baseline_seeds(workspace):
    assert launch(workspace, "baseline", "100", "200").returncode == 0
    folder = workspace / "results/window40"
    folder.mkdir()
    (folder / "n200_s1.json").write_text('{"throughput": 99, "total_finished_tasks": 99, "cpu_runtime": 99}')
    run = launch(workspace, "variant", "window40", "100")
    assert run.returncode == 0, run.stderr
    table = [line.split() for line in run.stdout.splitlines() if line.startswith(("baseline", "window40"))]
    assert [row[:4] for row in table] == [["baseline", "100", "3", "1.500"], ["window40", "100", "3", "1.500"]]
    assert "99.000" not in run.stdout
    assert (folder / "n200_s1.json").exists()


def test_missing_matching_baseline_is_explicit(workspace):
    assert launch(workspace, "baseline", "100").returncode == 0
    (workspace / "results/baseline/n100_s2.json").unlink()
    run = launch(workspace, "variant", "window40", "100")
    assert run.returncode == 0, run.stderr
    assert "No complete matching baseline" in run.stderr
    assert not any(line.startswith("baseline") for line in run.stdout.splitlines())
    assert any(line.startswith("window40") for line in run.stdout.splitlines())
