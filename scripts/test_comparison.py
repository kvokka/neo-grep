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
        for path in ("019-recipe-port/compare.py", "bench/bench.py", "bench/t3.py", "021-heldout-sets/repos.py"):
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
        self.rows = [dict(query=q, terms={}, files={}, bm25f=[], hits=[]) for q in ("one", "two")]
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
