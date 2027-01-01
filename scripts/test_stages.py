"""Check exact benchmark scheduling without launching benchmark jobs."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from docs.test_examples import TimedCase


EXPERIMENTS = Path(__file__).resolve().parents[1] / "experiments"
FIRST = "047-final-measurement"
FINAL = "049-final-measurement-2"
COMMON = "1-suite-huge 1-suite-plain 1-measure 2-run.py 2-measure 3-cpp 4-moved"
WORKLOADS = {
    FIRST: COMMON,
    "048-named-paths": "1-measure 2-measure 4-moved 1-suite-huge 1-suite-plain dynamic",
    FINAL: COMMON + " bytes named",
    "050-named-files": "named-before flags-before named-after flags-after 1-suite 2-trees 4-moved",
}
STAGE = """#!/bin/sh
set -eu
echo "$1" >> "$HOME/calls"
if [ "$1" = "$FAIL" ]; then
    echo "Stage $1 failed (17)" >&2
    exit 17
fi
if [ "$1" = 2-measure ]; then
    echo '{"rows":[{"group":"juju"},{"group":"otp"}]}' > "$4"
fi
"""


class Stages(TimedCase):
    def invoke(self, experiment, script, *args, fail=""):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        x = home / "experiments"
        results = x / experiment / "results"
        results.mkdir(parents=True)
        for cache in ("047r", "049"):
            (x / "_cache" / cache).mkdir(parents=True)
        stage = x / FIRST / "stage.sh"
        stage.parent.mkdir(exist_ok=True)
        stage.write_text(STAGE)
        stage.chmod(0o700)
        runner = results.parent / script
        shutil.copy(EXPERIMENTS / experiment / script, runner)
        calls = home / "calls"
        calls.touch()
        result = subprocess.run(
            ["sh", runner, *([x] if script == "exact.sh" else args)],
            cwd=home,
            env={"HOME": str(home), "PATH": os.environ["PATH"], "FAIL": fail},
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result, calls.read_text().splitlines(), results

    def test_exact_workloads(self):
        for experiment, workload in WORKLOADS.items():
            with self.subTest(experiment=experiment):
                result, calls, results = self.invoke(experiment, "exact.sh")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(calls, workload.split())
                if experiment in (FIRST, FINAL):
                    for group in ("juju", "otp"):
                        tree = json.loads((results / f"trees-{group}.json").read_text())
                        self.assertEqual(tree["rows"], [{"group": group}])

    def test_exact_stops_at_failed_stage(self):
        for experiment, workload in WORKLOADS.items():
            stages = workload.split()
            for index, stage in enumerate(stages):
                with self.subTest(experiment=experiment, stage=stage):
                    result, calls, _ = self.invoke(experiment, "exact.sh", fail=stage)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(calls, stages[: index + 1])
                    self.assertIn(stage, result.stderr)

    def test_all_rejects_missing_or_unknown_stage(self):
        for args in ((), ("unknown",)):
            with self.subTest(args=args):
                result, calls, _ = self.invoke(FINAL, "all.sh", *args)
                self.assertEqual(result.returncode, 2)
                self.assertIn("Usage:", result.stderr)
                self.assertEqual(calls, [])
