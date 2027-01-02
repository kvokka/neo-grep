"""Compare tiny answers with the real scorers and both modes of experiment 019."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from docs.test_examples import TimedCase


class Comparison(TimedCase):
    def setUp(self):
        super().setUp()
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        source = Path(__file__).resolve().parents[1] / "experiments"
        self.cache = self.root / "_cache/019"
        self.script = self.root / "019-recipe-port/compare.py"
        for path in ("019-recipe-port/compare.py", "019-recipe-port/interval.py", "bench/bench.py", "bench/daemon.py", "bench/t3.py", "021-heldout-sets/repos.py"):
            (self.root / path).parent.mkdir(exist_ok=True)
            shutil.copy(source / path, self.root / path)
        bench = self.root / "bench"
        (bench / "data/annotations").mkdir(parents=True)
        (bench / "splits.json").write_text('{"dev":["a"],"test":["b"]}')
        (bench / "t3-splits.json").write_text('{"dev":["one"]}')
        (bench / "data/repos.json").write_text(json.dumps([dict(name=n, language="rust") for n in "ab"]))
        for name in "ab":
            (bench / f"data/annotations/{name}.json").write_text('[{"query":"one"},{"query":"two"}]')
        t3 = self.root / "005-t3code-evalset/queries.jsonl"
        t3.parent.mkdir()
        target = dict(path="a.rs", start_line=1, end_line=2, grade=2)
        t3.write_text("".join(json.dumps(dict(id=q, query=q, relevant=[target]) | {"class": "test"}) + "\n"
                              for q in ("one", "two")))
        self.paths = []
        self.rows = [dict(query=q, terms=[], gate=1.0, files={}, bm25f=[], hits=[]) for q in ("one", "two")]
        for mode in ("reference", "ours", "ours-hidden"):
            (self.cache / mode).mkdir(parents=True)
            for name in ("a", "b", "t3code"):
                path = self.cache / mode / f"{name}.json"
                self.paths.append(path)
                path.write_text(json.dumps(dict(queries=self.rows) if mode == "reference" else self.rows))
        self.marker = self.cache / "queries.sha256"
        self.publish()

    def publish(self):
        self.marker.write_text("".join(
            f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(self.cache)}\n" for p in self.paths
        ))

    def compare(self, ok, mode="ours"):
        result = subprocess.run([sys.executable, "-B", self.script, mode], cwd=self.root, text=True,
                                env=dict(PATH=os.environ["PATH"], HOME=str(self.root)), capture_output=True, timeout=5)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        if ok:
            self.assertIn("| semble | 4 |", result.stdout)
            self.assertIn("| t3code | 2 |", result.stdout)
        return result.stdout

    def test_incomplete_export(self):
        self.compare(True)
        self.marker.unlink()
        self.compare(False)
        self.marker.touch()
        self.compare(False)
        self.publish()
        for path in self.paths:
            with self.subTest(path=path):
                before = path.read_bytes()
                path.unlink()
                self.compare(False)
                path.write_bytes(before + b" ")
                self.compare(False)
                path.write_bytes(before)
        self.compare(True, "ours-hidden")

    def test_query_order_and_differences(self):
        path = self.cache / "ours-hidden/a.json"
        for rows in ([], self.rows[:1], self.rows[::-1], self.rows * 2, [self.rows[0]] * 2):
            path.write_text(json.dumps(rows))
            self.publish()
            self.compare(False)
        self.rows[0]["hits"] = [["a.rs", 1, 2, 1.0]]
        path.write_text(json.dumps(self.rows))
        self.publish()
        self.assertIn("75.0%", self.compare(True, "ours-hidden"))

    def interval(self, a, b, error=None, **env):
        run = subprocess.run([sys.executable, "-B", self.script.with_name("interval.py"), a, b],
                             env=dict(PATH=os.environ["PATH"], HOME=str(self.root), **env), cwd=self.root,
                             capture_output=True, text=True, timeout=10)
        if error:
            self.assertNotEqual(run.returncode, 0)
            self.assertIn(error, run.stderr)
            self.assertEqual(run.stdout, "")
        else:
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(len(run.stdout.splitlines()), 9)
        return run.stdout

    def test_independent_exports(self):
        a = self.root / "previous/ours"
        b = self.cache / "ours"
        shutil.copytree(self.cache, a.parent)
        for side in (a, b):
            marker = side.parent / "queries.sha256"
            checksums = marker.read_bytes()
            marker.unlink()
            self.interval(a, b, "checksummed exporter")
            marker.write_bytes(b"")
            self.interval(a, b, "checksummed exporter")
            marker.write_bytes(checksums)
            for scope in ("ours", "ours-hidden", "reference"):
                path = side.parent / scope / "b.json"
                before = path.read_bytes()
                path.unlink()
                self.interval(a, b, "b.json")
                path.write_bytes(before + b" ")
                self.interval(a, b, "Stale or incomplete")
                path.write_bytes(before)
        for path in self.paths:
            before = path.read_bytes()
            value = json.loads(before)
            rows = value["queries"] if isinstance(value, dict) else value
            rows.reverse()
            path.write_text(json.dumps(value))
            self.publish()
            self.interval(a, b, "reordered queries")
            rows.reverse()
            del rows[0]["bm25f"]
            path.write_text(json.dumps(value))
            self.publish()
            self.interval(b, a, "Incomplete results")
            path.write_bytes(before)
            self.publish()
        self.assertEqual(self.interval(a, b).count("+0.0000"), 27)
        for name in "ab":
            questions = [dict(query=q, relevant=["a.rs"]) for q in ("one", "two")]
            (self.root / f"bench/data/annotations/{name}.json").write_text(json.dumps(questions))
        for row in self.rows:
            row["hits"] = [["a.rs", 1, 2, 1.0]]
        for name in ("a", "t3code"):
            (b / f"{name}.json").write_text(json.dumps(self.rows))
        self.publish()
        for left, right, sign in ((a, b, "+"), (b, a, "-")):
            output = self.interval(left, right)
            self.assertIn(f"| dev semble | {sign}1.0000 |", output)
            self.assertIn("| test semble | +0.0000 |", output)
            self.assertIn(f"| all semble | {sign}0.5000 |", output)
            for split in ("dev", "test", "all"):
                for metric in ("file", "span"):
                    self.assertIn(f"| {split} t3code {metric} | {sign}1.0000 |", output)
        self.assertIn("| all semble | +0.5000 |", self.interval("ours-hidden", "ours"))

    def test_repeat_and_change(self):
        import fcntl
        path = self.root / "bench/data/annotations/a.json"
        path.write_text('[{"query":"one"},{"query":"two"},{"query":"one"}]')
        for mode in ("reference", "ours", "ours-hidden"):
            rows = self.rows + self.rows[:1]
            (self.cache / mode / "a.json").write_text(json.dumps({"queries": rows} if mode == "reference" else rows))
        self.publish()
        self.interval("ours", "ours-hidden")
        (self.cache / "ours/a.json").write_text(json.dumps([self.rows[0], *self.rows]))
        self.publish()
        self.interval("ours", "ours-hidden", "reordered queries")
        fd = os.open(self.cache, os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        self.interval("ours", "ours-hidden", "Retry after benchmark_queries")

    def test_changing_export(self):
        # A second reader can see the same checksums even when an
        # uncooperative writer replaces a file after validation.
        (self.root / "sitecustomize.py").write_text("""
import sys
from pathlib import Path
def changed(event, args):
    if event == "open" and str(args[0]).endswith("ours-hidden/t3code.json"):
        path = Path(args[0]).parents[1] / "reference/a.json"
        path.write_bytes(path.read_bytes() + b" ")
sys.addaudithook(changed)
""")
        self.interval("ours", "ours", "Stale or incomplete", PYTHONPATH=str(self.root))
        self.publish()
        other = self.root / "other"
        shutil.copytree(self.cache, other)
        self.interval("ours", other / "ours", "Export changed", PYTHONPATH=str(self.root))
        self.publish()
        self.interval("ours", "ours-hidden")
