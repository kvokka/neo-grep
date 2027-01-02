"""Run both accuracy launchers with the real adapters and tiny, identical answers."""

import json
import shutil
import sys

from scripts import test_measurements
from scripts.test_stages import EXPERIMENTS, FIRST, FINAL


NG = """
echo "$1|${NG_NO_INDEX-unset}|$NG_INDEX_DIR|$PWD" >> "$HOME/jobs"
if [ "$1" = index ]; then
    case "$FAULT" in
        build) exit 2 ;;
        empty) exit 0 ;;
        unrelated) echo data > "$NG_INDEX_DIR/noise"; exit 0 ;;
    esac
    echo "$2" > "$NG_INDEX_DIR/test.idx"
    echo "ng: index written to $NG_INDEX_DIR/test.idx" >&2
    if [ "$FAULT" != partial ]; then
        echo "$2" > "$NG_INDEX_DIR/test.sem"
        echo "ng: semantic index written to $NG_INDEX_DIR/test.sem" >&2
    fi
    exit
fi
if [ -z "${NG_NO_INDEX+x}" ]; then
    test "$(cat "$NG_INDEX_DIR/test.sem")" = "$PWD"
    test "$NG_TRACE" = 1
    echo 'ng trace: open the text index: 0.12 ms' >&2
    echo 'ng trace: open the semantic index: 0.14 ms' >&2
    if [ "$FAULT" != "missing-${PWD##*/}" ] || [ "$6" != two ]; then
        echo 'ng trace: read the semantic index: 0.18 ms' >&2
    fi
    echo 'ng trace: wait for the list of files: 0.02 ms' >&2
    case "$FAULT" in
        walk) echo 'ng trace: walk: the text index has no list: 0.01 ms' >&2 ;;
        late) echo 'ng: the semantic index is not used: damaged index section' >&2 ;;
    esac
fi
echo '{"path":"item.rs","start_line":1,"end_line":2,"score":1}'
"""


class Accuracy(test_measurements.MeasurementFixture):
    def setUp(self):
        super().setUp()
        self.protect(self.tree)
        self.env.update(NG_INDEX_DIR=str(self.tree), NG_NO_INDEX="0", FAULT="")
        bench = self.x / "bench"
        for path in (EXPERIMENTS / "bench").glob("*.py"):
            shutil.copy(path, bench)
        (bench / "data/annotations").mkdir(parents=True)
        (bench / "data/repos.json").write_text(json.dumps([dict(name=n, language="rust") for n in "ab"]))
        (bench / "splits.json").write_text('{"dev":["a"]}')
        (bench / "t3-splits.json").write_text('{"dev":["one"]}')
        for name in "ab":
            (self.x / "_data/semble-bench" / name).mkdir(parents=True)
            (bench / f"data/annotations/{name}.json").write_text('[{"query":"one"},{"query":"two"}]')
        (self.x / "_data/t3code-fair").mkdir()
        questions = self.x / "005-t3code-evalset/queries.jsonl"
        questions.parent.mkdir()
        span = dict(path="item.rs", start_line=1, end_line=2, grade=2)
        questions.write_text("".join(json.dumps(dict(id=q, query=q, relevant=[span]) | {"class": "test"}) + "\n"
                                     for q in ("one", "two")))
        self.program("git", "echo 1b86da638c65818b59a5c166a7cd374294b442cd")
        self.program("uv", """
shift
if [ "$1" = python ]; then
    if [ "$FAULT" = list ]; then exit 12; fi
    exec "$@"
fi
exec python "$@"
""")
        stored = self.x / "043-tune-gravitino-velox/results"
        stored.mkdir(parents=True)
        self.program(self.cache / "ng", NG)
        for script, file in (("bench.py", "043-semble-bench.json"), ("t3.py", "043-fair.json")):
            self.invoke(sys.executable, bench / script, "run", "neo-grep", "--out", stored / file, NG_BIN=self.env["NG"])

    def test_accuracy(self):
        for experiment, name in ((FIRST, "047r"), (FINAL, "049")):
            cache = self.x / "_cache" / name
            cache.mkdir(exist_ok=True)
            self.program(cache / "ng", NG)
            output = self.x / experiment / "results/accuracy-semble-index.json"
            self.protect(cache / "idx-acc-memory")
            (cache / "idx-acc-index").symlink_to(self.tree)
            for setting, fault in [("", ""), ("0", ""), *(("1", f) for f in (
                "list", "build", "empty", "unrelated", "partial", "missing-b", "missing-t3code-fair", "walk", "late"
            ))]:
                with self.subTest(experiment=experiment, setting=setting, fault=fault):
                    output.write_text("prior run")
                    self.jobs.write_text("")
                    out = self.invoke("sh", self.x / experiment / "accuracy.sh", self.x,
                                      NG_NO_INDEX=setting, FAULT=fault, ok=not fault)
                    jobs = [row.split("|") for row in self.jobs.read_text().splitlines()]
                    self.assertEqual([row[1] for row in jobs[:7]], ["1"] * 7)
                    self.assertTrue(all(row[1] == "unset" for row in jobs[7:]))
                    if fault:
                        self.assertIn("Accuracy failed in index mode", out)
                        self.assertEqual(output.read_text(), "prior run")
                    else:
                        self.assertEqual(len(json.loads(output.read_text())["queries"]), 4)
                        self.assertEqual(len(jobs), 17)
                        self.assertEqual(len({row[2] for row in jobs}), 4)
                        self.assertEqual(out.count("0 with another row"), 4)
                    self.preserved(cache / "idx-acc-memory")
                    self.preserved(self.tree)
                    self.assertTrue((cache / "idx-acc-index").is_symlink())
                    self.assertFalse(list(cache.glob("accuracy.*")))
