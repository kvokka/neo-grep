"""Run equality checks in disposable trees with substitutes for the expensive jobs."""

import os
from pathlib import Path
import select
import shutil
import signal
import subprocess
import tempfile

from docs.test_examples import TimedCase


EXPERIMENTS = Path(__file__).resolve().parents[1] / "experiments"
CASES = {
    47: ("047-final-measurement", 9000000, None),
    48: ("048-named-paths", 10000000, 1000),
    49: ("049-final-measurement-2", 11000000, 11000),
    50: ("050-named-files", 13000000, 31000),
}
MODES = [
    "", "", "", "hidden", "hidden", "absolute",
    "absolute", "hidden absolute", "ignored", "ignored", "hidden ignored", "absolute ignored",
    "ends", "ends", "ends hidden", "ends absolute", "ends ignored", "hidden absolute ignored",
]
CARGO = """
if [ -n "$NG_REFERENCE_DIR" ]; then
    echo export > "$NG_REFERENCE_DIR/ng.kdl"
    echo schema > "$NG_REFERENCE_DIR/tools.json"
fi
echo "cargo $* rounds=${NG_FUZZ_ROUNDS-}" >> "$HOME/jobs"
echo 'test result: ok. 1 passed'
if [ "$FAIL" = "$3" ]; then
    echo 'compiler diagnostic' >&2
    exit 101
fi
"""
PYTHON = r"""
case $1 in
    */repro*.py)
        echo "$@" >> "$HOME/jobs"
        echo "Finding 1"
        if [ "$FAIL" = "${1##*/}" ]; then
            echo 'review diagnostic' >&2
            exit 1
        fi
        exit 0 ;;
esac
exec 0<> "$HOME/$3"
IFS='|'
printf '%s\n' "$*" > "/dev/fd/$EVENTS"
read -r go
echo "$3" >> "$HOME/finished"
if [ "$3" = "$FAIL" ]; then
    echo "$DETAIL" >&2
    exit 1
fi
echo "ok 100 indexed 5"
"""


class Batches(TimedCase):
    def setUp(self):
        super().setUp()
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="equality checks ")))
        self.x = self.home / "experiments"
        scripts = list(EXPERIMENTS.glob("*.sh"))
        for directory, _, _ in CASES.values():
            scripts.extend((EXPERIMENTS / directory).glob("*.sh"))
        for source in scripts:
            relative = source.relative_to(EXPERIMENTS)
            target = self.x / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, target)
        (self.x / CASES[49][0] / "results").mkdir()
        for name, body in {
            "mise": 'test "$1 $2" = "x --" || exit 2; shift 2; exec "$@"',
            "cargo": CARGO,
            "python3": PYTHON,
            "rg": "echo 'ripgrep 16'",
            "ast-grep": "echo 'ast-grep 0.51'",
        }.items():
            path = self.home / name
            path.write_text("#!/bin/sh\n" + body + "\n")
            path.chmod(0o700)
        for name in ("target/release/ng", "experiments/_cache/047r/ng", "experiments/_cache/049/ng"):
            binary = self.home / name
            binary.parent.mkdir(parents=True)
            binary.touch()

    def batches(self, number, ng):
        directory, start, big = CASES[number]
        if number == 50:
            for offset in range(0, 48, 8):
                yield [
                    [f"{self.x}/{directory}/fuzz_named.py", str(ng), str(40000000 + i * 100000), "110"]
                    for i in range(offset, offset + 8)
                ]
        for offset in range(0, 18, 6):
            yield [
                [f"{self.x}/015-exact-path-fixes/fuzz.py", str(ng), str(start + i * 10000), "150", *MODES[i].split()]
                for i in range(offset, offset + 6)
            ]
        if big:
            yield [
                [f"{self.x}/048-named-paths/fuzz_big.py", str(ng), str(big + i * 1000), "60"]
                for i in range(9)
            ]

    def equality(self, number, fail="", detail="worker diagnostic", empty=False):
        script = self.x / CASES[number][0] / "equality.sh"
        ng = {47: self.x / "_cache/047r/ng", 49: self.x / "_cache/049/ng"}.get(number, self.home / "ng")
        argument = self.x if number in (47, 49) else ng
        reader, writer = os.pipe()
        events = self.enterContext(os.fdopen(reader, "rb", buffering=0))
        env = {
            "PATH": f"{self.home}:/usr/bin:/bin", "HOME": str(self.home),
            "FAIL": fail, "DETAIL": detail, "EVENTS": str(writer),
        }
        caller = self.home / "caller"
        caller.mkdir()
        original = {} if empty else {"ng.kdl": b"command", "tools.json": b"schema"}
        for name, data in original.items():
            (caller / name).write_bytes(data)
        env["NG_REFERENCE_DIR"] = str(caller)
        output = self.enterContext(tempfile.TemporaryFile())
        batches = list(self.batches(number, ng))
        for batch in batches:
            for job in batch:
                os.mkfifo(self.home / job[2])
        with os.fdopen(writer, "wb"):
            process = subprocess.Popen(
                ["sh", script, argument], cwd=self.home, env=env, start_new_session=True,
                stdout=output, stderr=subprocess.STDOUT, pass_fds=(writer,),
            )
        launched = []
        try:
            # Hold every worker until its entire group is ready. A serial loop
            # cannot pass, and a worker from another group trips the comparison.
            for batch in batches:
                ready = []
                for _ in batch:
                    self.assertTrue(select.select([events], [], [], 5)[0], ready)
                    event = events.readline().decode().strip()
                    if not event:
                        break
                    ready.append(event.split("|"))
                if not ready:
                    break
                self.assertCountEqual(ready, batch)
                for job in ready:
                    seed = job[2]
                    launched.append(seed)
                    with os.fdopen(os.open(self.home / seed, os.O_RDWR), "wb") as gate:
                        gate.write(b"go\n")
            self.assertTrue(select.select([events], [], [], 5)[0], launched)
            self.assertEqual(events.readline(), b"")
            process.wait(timeout=5)
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=5)
        output.seek(0)
        log = output.read().decode()
        if number == 49:
            self.assertEqual({p.name: p.read_bytes() for p in caller.iterdir()}, original)
        if launched:
            self.assertCountEqual((self.home / "finished").read_text().splitlines(), launched, log)
            self.assertEqual(log.count("ok 100 indexed 5"), len(launched) - launched.count(fail), log)
        if fail:
            self.assertNotEqual(process.returncode, 0, log)
        else:
            self.assertEqual(process.returncode, 0, log)
            self.assertEqual(len(launched), sum(map(len, batches)), log)
        return log

    def test_047(self):
        self.equality(47)
        self.assertEqual((self.home / "jobs").read_text(),
                         "cargo test --release --test oracle --test exact_review --test ast -- --nocapture rounds=\n")

    def test_048(self):
        self.equality(48)

    def test_049(self):
        self.equality(49)
        self.assertEqual((self.home / "jobs").read_text().splitlines(), [
            "cargo test --release -- --nocapture rounds=",
            "cargo test --release damaged -- --nocapture rounds=2000000",
            f"{self.x}/047-final-measurement/repro033.py",
            f"{self.x}/046-astra-review-2/repro.py",
        ])

    def test_049_empty_reference_directory(self):
        self.equality(49, empty=True)

    def test_050(self):
        self.equality(50)

    def test_selected_tests_fail(self):
        self.assertIn("compiler diagnostic", self.equality(47, "--test"))

    def test_full_tests_fail(self):
        self.assertIn("compiler diagnostic", self.equality(49, "--"))

    def test_damaged_tests_fail(self):
        self.assertIn("compiler diagnostic", self.equality(49, "damaged"))

    def test_first_review_fails(self):
        self.equality(49, "repro033.py")
        log = self.x / CASES[49][0] / "results/repro-033.txt"
        self.assertIn("review diagnostic", log.read_text())

    def test_last_review_fails(self):
        self.equality(49, "repro.py")
        log = self.x / CASES[49][0] / "results/repro-046.txt"
        self.assertIn("review diagnostic", log.read_text())

    def test_mismatch(self):
        log = self.equality(47, "9070000", "DIFF seed 9070000 phase 3")
        self.assertIn("DIFF seed 9070000 phase 3", log)
        self.assertIn("hidden absolute", log)

    def test_big_worker_fails(self):
        log = self.equality(48, "4000")
        self.assertIn("worker diagnostic", log)
        self.assertIn("big", log)
        self.assertIn("seed 4000", log)

    def test_default_worker_fails(self):
        log = self.equality(49, "11010000")
        self.assertIn("worker diagnostic", log)
        self.assertIn("seed 11010000", log)
        self.assertIn("default", log)

    def test_named_worker_fails(self):
        log = self.equality(50, "44500000")
        self.assertIn("worker diagnostic", log)
        self.assertIn("named", log)
        self.assertIn("seed 44500000", log)

    def test_worker_evidence(self):
        for folder in ("015-exact-path-fixes", "048-named-paths", "050-named-files"):
            (self.x / folder).mkdir(exist_ok=True)
            for source in (EXPERIMENTS / folder).glob("*.py"):
                shutil.copy(source, self.x / folder)
        # The scheduling tests above cover every seed. Run one real worker
        # per entry point here, with one round and cheap search commands.
        import sys
        (self.home / "python3").write_text("""#!/bin/sh
case "$1" in */repro*.py) exit 0 ;; esac
if [ "$3" != "$SEED" ]; then echo "ok 10 skipped 0"; exit; fi
if [ "$FAULT" = silent ]; then exit 0; fi
if [ "$FAULT" = zero ]; then echo "ok 0 skipped 1"; exit 0; fi
script=$1 ng=$2 seed=$3
shift 4
exec "$PYTHON" -B "$script" "$ng" "$seed" 1 "$@"
""")
        (self.home / "rg").write_text("""#!/bin/sh
if [ "$1" = --version ]; then echo ripgrep; exit; fi
ulimit -c 0
if [ "$FAULT" = skipped ] || { [ "$FAULT" = some ] && [ ! -e "$FLAG" ]; }; then
    touch "$FLAG"
    echo 'thread main panicked at grep-matcher-0.1.10/src/lib.rs:82: assertion failed: start <= end' >&2
    kill -ABRT $$
fi
if [ "$FAULT" = signal ] && [ -e "$FLAG" ]; then kill -TERM $$; fi
touch "$FLAG"
""")
        for number, seed in ((47, 9000000), (48, 1000), (49, 11000000), (50, 40000000)):
            script = self.x / CASES[number][0] / "equality.sh"
            ng = {47: self.x / "_cache/047r/ng", 49: self.x / "_cache/049/ng"}.get(number, self.home / "ng")
            ng.write_text("#!/bin/sh\nexit 0\n")
            ng.chmod(0o700)
            for fault in ("skipped", "signal", "some", "silent", "zero"):
                with self.subTest(number=number, fault=fault):
                    env = dict(HOME=str(self.home), PATH=f"{self.home}:/usr/bin:/bin", SEED=str(seed), PYTHON=sys.executable,
                               FAULT=fault, FLAG=str(self.home / f"seen-{number}-{fault}"))
                    run = subprocess.run(["sh", script, self.x if number in (47, 49) else ng], cwd=self.home, env=env,
                                         capture_output=True, text=True, timeout=20)
                    log = run.stdout + run.stderr
                    self.assertEqual(run.returncode == 0, fault == "some", log)
                    self.assertIn(str(seed), log)
                    if fault in ("skipped", "some"):
                        self.assertIn("grep-matcher", log)
                        self.assertNotIn("ok 0 ", run.stdout)
                    if fault == "signal":
                        self.assertIn("signal", log)
                    if fault in ("silent", "zero"):
                        self.assertIn("no completed comparisons", log)
