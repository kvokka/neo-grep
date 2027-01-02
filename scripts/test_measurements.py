"""Exercise archived launchers on private trees, with tiny timing and search doubles."""

import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from docs.test_examples import TimedCase
from scripts.test_stages import EXPERIMENTS, FIRST, FINAL


HELD = "juju OpenTripPlanner iggy galaxy gravitino velox OrchardCore flow".split()
SPAWN = """
echo "$PWD|$NG_INDEX_DIR|$*" >> "$HOME/jobs"
if [ "$2" = index ]; then
    if [ "$PWD" = "$HOME/proj/work/t3code" ]; then
        test -z "$(ls -A "$NG_INDEX_DIR")" || exit 23
    fi
    touch "$NG_INDEX_DIR/${PWD##*/}"
fi
echo "1 2 3072 ${CODE:-0}"
exit "${STATUS:-0}"
"""


class MeasurementFixture(TimedCase):
    def setUp(self):
        super().setUp()
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.x = self.home / "proj/work/neo-grep/experiments"
        self.cache = self.x / "_cache/047r"
        self.tree = self.home / "proj/work/t3code"
        self.tmp = self.home / "tmp"
        self.jobs = self.home / "jobs"
        self.env = dict(HOME=str(self.home), PATH=f"{self.home}:{os.environ['PATH']}", TMPDIR=str(self.tmp),
                        NG=str(self.cache / "ng"), SPAWN=str(self.cache / "bin/spawn"))
        for folder in [self.tree, self.tmp, self.cache / "bin", self.x / "_cache/029/trees/t3code-main",
                       self.x / "bench", *(self.x / "_data/heldout" / name for name in HELD)]:
            folder.mkdir(parents=True)
        for name in (FIRST, FINAL, "048-named-paths", "050-named-files", "015-exact-path-fixes",
                     "003-exact-structural-baselines", "021-heldout-sets"):
            target = self.x / name
            (target / "results").mkdir(parents=True)
            for source in (EXPERIMENTS / name).glob("*"):
                if source.suffix in (".py", ".sh"):
                    shutil.copy(source, target)
        self.first = self.x / FIRST
        self.program(self.cache / "ng", "exit 0")
        self.program(self.cache / "bin/spawn", SPAWN)
        self.program("top", "echo '%Cpu 0 0 0 0 0 0 99'")
        self.program("git", "echo abc")
        self.program("rg", "exit 0")

    def program(self, name, body):
        path = self.home / name
        path.write_text("#!/bin/sh\nset -eu\n" + body + "\n")
        path.chmod(0o700)

    def invoke(self, *args, ok=True, **env):
        result = subprocess.run(args, cwd=self.cache, env=self.env | env, timeout=10,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stdout)
        return result.stdout

    def protect(self, folder):
        folder.mkdir(exist_ok=True)
        (folder / "keep").write_text("original")
        (folder / "dir").mkdir()
        (folder / "link").symlink_to("keep")
        (folder / "linked").symlink_to("dir")

    def preserved(self, folder):
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["dir", "keep", "link", "linked"])
        self.assertEqual((folder / "link").read_text(), "original")
        self.assertEqual((folder / "linked").readlink(), Path("dir"))
        self.assertFalse(list((folder / "dir").iterdir()))


class Measurements(MeasurementFixture):
    def test_cold_builds(self):
        self.protect(self.tree)
        caller = self.home / "caller"
        self.protect(caller)
        for setting in (None, "", "dir", str(caller), str(self.tree / "linked")):
            with self.subTest(setting=setting):
                self.jobs.write_text("")
                env = {} if setting is None else {"NG_INDEX_DIR": setting}
                self.invoke("sh", self.first / "index.sh", **env)
                rows = [line.split("|") for line in self.jobs.read_text().splitlines()]
                self.assertEqual(len(rows), 22)
                self.assertEqual(len({row[1] for row in rows[:14]}), 14)
                self.assertTrue(all(row[0] == str(self.tree) for row in rows[:14]))
                self.assertEqual([Path(row[0]).name for row in rows[14:]], HELD)
                self.assertEqual([row[2].endswith("--hidden --no-ignore") for row in rows],
                                 [False] * 7 + [True] * 7 + [False] * 8)
                self.assertFalse(any(Path(row[1]).exists() for row in rows[:13]))
                final = Path(rows[13][1])
                self.assertEqual(sorted(p.name for p in final.iterdir()), sorted([*HELD, "t3code"]))
                self.preserved(self.tree)
                self.preserved(caller)

    def test_documented_index(self):
        self.protect(self.cache / "idx")
        stage = self.first / "stage.sh"
        self.invoke(stage, "index", "sh", self.first / "index.sh")
        self.preserved(self.cache / "idx")
        final = self.invoke(stage, "read", "sh", "-c", 'echo "$NG_INDEX_DIR"').strip()
        self.assertEqual(len(list(Path(final).iterdir())), 9)

    def test_failed_index(self):
        for env in (dict(CODE="2"), dict(STATUS="17"), {}):
            if not env:
                self.program("mktemp", "exit 3")
            self.jobs.write_text("")
            log = self.invoke("sh", self.first / "index.sh", NG_INDEX_DIR=str(self.tmp), ok=False, **env)
            self.assertIn("index" if env.get("STATUS") is None else "spawn", log)
            self.assertEqual(len(self.jobs.read_text().splitlines()), int(bool(env)))
            self.assertFalse(list(self.cache.glob("text.*")))

    def test_rss_copy(self):
        self.protect(self.tmp)
        self.program("rm", """
case "$*" in */tmp/ng-copy) exit 9 ;; esac
exec /bin/rm "$@"
""")
        self.program("cp", """
echo "$2" > "$HOME/dest"
case "$2" in "$TMPDIR"/*/ng-copy) ;; *) exit 3 ;; esac
if [ "${FAIL:-}" ]; then exit 4; fi
exec /bin/cp "$@"
""")
        for env in ({}, {"FAIL": "1"}, {"CODE": "2"}):
            self.jobs.write_text("")
            log = self.invoke("sh", self.first / "rss.sh", ok=not env, **env)
            dest = (self.home / "dest").read_text().strip()
            self.assertEqual(self.jobs.read_text().count(dest), 0 if env else 14)
            self.assertEqual(len(self.jobs.read_text().splitlines()), 1 if "CODE" in env else 42 if env else 66)
            if env:
                self.assertIn("RSS", log)
            self.preserved(self.tmp)

    def test_setup_failure(self):
        self.protect(self.tree)
        self.invoke("sh", self.first / "index.sh", STAGE_CACHE=str(self.tree / "linked"), ok=False)
        self.invoke("sh", self.first / "rss.sh", TMPDIR=str(self.tree / "linked"), ok=False)
        self.program("mktemp", "exit 1")
        log = self.invoke("sh", self.first / "rss.sh", ok=False)
        self.assertIn("fresh binary", log)
        self.assertFalse(self.jobs.exists())
        self.preserved(self.tree)

    def test_overlap_and_interruption(self):
        self.program("cp", """
case "$2" in "$TMPDIR"/*/ng-copy) ;; *) exit 3 ;; esac
echo "$2" > "$HOME/$ID"
exec /bin/cp "$@"
""")
        self.program(self.cache / "bin/spawn", """
case "$1" in */ng-copy) echo ready > "$HOME/ready-$ID"; exec sleep 30 ;; esac
echo '1 2 3 0'
""")
        children = []
        try:
            for name in ("one", "two"):
                child = subprocess.Popen(["sh", self.first / "rss.sh"], cwd=self.cache, start_new_session=True,
                                         env=self.env | dict(ID=name), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                children.append(child)
                deadline = time.monotonic() + 5
                while not (self.home / f"ready-{name}").exists():
                    self.assertIsNone(child.poll())
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.01)
            copies = [Path((self.home / name).read_text().strip()) for name in ("one", "two")]
            self.assertNotEqual(*copies)
            for child, path in zip(children, copies, strict=True):
                self.assertTrue(path.is_file())
                os.killpg(child.pid, signal.SIGTERM)
                child.communicate(timeout=4)
                self.assertNotEqual(child.returncode, 0)
                self.assertFalse(path.parent.exists())
        finally:
            for child in children:
                if child.poll() is None:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.communicate(timeout=4)

    def test_fuzzer_scratch(self):
        double = """
case "$PWD" in "$TMPDIR"/*) ;; *) exit 13 ;; esac
echo "$PWD" >> "$HOME_LOG"
"""
        self.program("rg", double)
        self.program(self.cache / "ng", double)
        self.protect(self.tmp)
        for script in ("015-exact-path-fixes/fuzz.py", "048-named-paths/fuzz_big.py", "050-named-files/fuzz_named.py"):
            self.jobs.write_text("")
            log = self.invoke(sys.executable, self.x / script, self.cache / "ng", "123", "1", HOME_LOG=str(self.jobs))
            self.assertIn("ok ", log)
            self.assertTrue(self.jobs.read_text())
            self.preserved(self.tmp)

    def test_fuzzer_mismatch(self):
        self.program(self.cache / "ng", 'echo different')
        for script in ("048-named-paths/fuzz_big.py", "050-named-files/fuzz_named.py"):
            with self.subTest(script=script):
                log = self.invoke(sys.executable, self.x / script, self.cache / "ng", "123", "1", ok=False)
                self.assertIn("DIFF seed 123", log)
                self.assertNotIn(str(self.tmp), log)
                self.assertFalse(list(self.tmp.iterdir()))

    def test_fuzzer_failures(self):
        # Seed 2 names several files behind a byte order mark. Seed 4
        # includes the slow multiline anchor. Inject timeouts at exec.
        named = self.x / "050-named-files/fuzz_named.py"
        big = self.x / "048-named-paths/fuzz_big.py"
        regular = self.x / "015-exact-path-fixes/fuzz.py"
        ng = self.cache / "ng"
        inject = """
import os, runpy, subprocess, sys
execute = subprocess.run
def run(cmd, **kwargs):
    if cmd[0] == "rg" and (os.environ["FAULT"] == "all" or "-U" in cmd and "^" in cmd):
        raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])
    return execute(cmd, **kwargs)
subprocess.run = run
sys.argv = sys.argv[1:]
sys.path.insert(0, os.path.dirname(sys.argv[0]))
runpy.run_path(sys.argv[0])
"""
        log = self.invoke(sys.executable, "-c", inject, named, ng, "4", "1", FAULT="anchor")
        self.assertIn("skipped 1", log)
        self.assertIn("rg -U ^ timeout", log)
        for worker in (named, big, regular):
            args = (worker, ng, "4", "1")
            self.assertIn("unexpected timeout", self.invoke(sys.executable, "-c", inject, *args, FAULT="all", ok=False))
            self.program("rg", "exit 127")
            self.assertIn("unexpected exit 127", self.invoke(sys.executable, *args, ok=False))
            self.program("rg", "exit 0")
            self.assertIn("no completed comparisons", self.invoke(sys.executable, worker, ng, "4", "0", ok=False))
        for worker, seed, retry, group in ((named, "2", '-n -H', '*--sort*'), (big, "123", '-g', '*')):
            # Force a difference only on the multi-file request.
            self.program("rg", f"""
case "$*" in *"{retry}"*) exit 17 ;; esac
case "$*" in
    {group}) case "$*" in *" a"|*" b"|*" c"|*" d"|*" ./a") ;; *) echo group ;; esac ;;
esac
""")
            log = self.invoke(sys.executable, worker, ng, seed, "1", ok=False)
            self.assertIn("unexpected exit 17", log)
            self.assertNotIn("ok ", log)
        self.program("rg", "exit 2")
        self.program(ng, 'if [ "$1" = grep ]; then exit 2; fi')
        self.assertIn("exit codes [0, 0, 60]", self.invoke(sys.executable, regular, ng, "33", "1"))

    def queries(self, tool):
        suite = self.x / "003-exact-structural-baselines"
        (suite / "queries.tsv").write_text(
            f"id\ttool\tcategory\targs\nfirst\t{tool}\tsample\tfirst\nlast\t{tool}\tsample\tlast\n"
        )
        return suite

    def fast_samples(self):
        # A clear win avoids the automatic second run of 30 rounds.
        self.program(self.cache / "bin/spawn", """
if [ "$1" = "$NG" ]; then echo "1 1 1024 0"; else echo "2 2 2048 0"; fi
""")

    def test_named_measurements(self):
        self.fast_samples()
        self.protect(self.cache / "big")
        self.protect(self.tmp)
        for name in ("flow/CHANGELOG.md", "OpenTripPlanner/pom.xml", "juju/.git/objects/pack/test.pack",
                     "OrchardCore/src/OrchardCore.Modules/OrchardCore.Resources/wwwroot/Scripts/monaco-esm/monaco-loader.js.map"):
            path = self.x / "_data/heldout" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"pull Worker Zone\n" * 512)
        self.program("git", """
test "$1" = show && test "$2" = a4abdfb612d45ef8e3808889d1ae5588ad0171a4:src/grep.rs || exit 19
echo 'fn pull() {}'
""")
        search = """
for file do :; done
test -s "$file" || exit 17
echo "$PWD" >> "$HOME/jobs"
"""
        self.program("rg", search)
        self.program(self.cache / "ng", search)
        for script, extra, count in ((self.x / FINAL / "named.py", ["050"], 17),
                                     (self.x / "050-named-files/flags.py", [], 16)):
            with self.subTest(script=script.name):
                self.jobs.write_text("")
                out = self.cache / script.with_suffix(".json").name
                self.invoke(sys.executable, script, out, "1", *extra)
                rows = json.loads(out.read_bytes())["rows"]
                self.assertEqual(len(rows), count)
                self.assertEqual(len({r["id"] for r in rows}), count)
                self.assertTrue(all(r["rounds"] == 1 for r in rows))
                if script.name == "flags.py":
                    self.assertEqual([r["args"] for r in rows if "--json" in r["args"]],
                                     [["--json", "pull", "20MB.txt"], ["--json", "ripgrep", "4MB.bin"]])
                paths = self.jobs.read_text().splitlines()
                self.assertEqual(len(paths), 4 * count)
                self.assertEqual({Path(p).parent for p in paths}, {self.tmp})
                self.preserved(self.tmp)
                self.preserved(self.cache / "big")

    def test_json_measurements(self):
        self.fast_samples()
        suite = self.x / "003-exact-structural-baselines"
        (suite / "queries.tsv").write_text("id\ttool\tcategory\targs\njson\trg\tsample\t--json pull file\n")
        out = self.cache / "out.json"
        args = (sys.executable, self.first / "measure.py", out, "1", "suite")
        match = '{"type":"match","data":{"lines":{"text":"pull"}}}'
        end = '{"type":"end","data":{"stats":{"elapsed":{"secs":1,"human":"1s"},"matches":1}}}'
        summary = '{"type":"summary","data":{"elapsed_total":{"secs":2,"human":"2s"}}}'
        self.program("rg", f"cat <<'EOF'\n{match}\n{end}\n{summary}\nEOF")
        later = end.replace('"secs":1', '"secs":3').replace('1s', '3s')
        for records, same, ordered in (
            ([match, later], True, True),
            ([match.replace("pull", "push"), later], False, False),
            ([match, later.replace('"matches":1', '"matches":2')], False, False),
            ([later, match], True, False),
            ([match, later, summary], False, False),
        ):
            with self.subTest(records=records):
                self.program(self.cache / "ng", "cat <<'EOF'\n" + "\n".join(records) + "\nEOF")
                log = self.invoke(*args, ok=same and ordered)
                self.assertIn(f"same {same} {ordered}", log)
                if not ordered:
                    self.assertIn("Missing or different search results", log)

    def test_measurements_reject_bad_samples(self):
        self.queries("rg")
        self.program("rg", 'exit "${BASE:-0}"')
        self.program(self.cache / "ng", """
case "$*" in *first*) echo different ;; esac
exit "${BASE:-0}"
""")
        self.program(self.cache / "bin/spawn", """
case "$*" in *grep*) code=${CODE:-0} ;; *) code=${BASE:-0} ;; esac
echo "1 2 3 $code"
exit "${STATUS:-0}"
""")
        rows = self.cache / "out.json"
        args = (sys.executable, self.first / "measure.py", rows, "1", "suite")
        log = self.invoke(*args, ok=False)
        self.assertIn("same False", log)
        self.assertIn("last", log)
        self.assertEqual(len(json.loads(rows.read_bytes())["rows"]), 2)
        self.assertIn("exit", self.invoke(*args, ok=False, CODE="2"))
        self.assertIn("spawn", self.invoke(*args, ok=False, STATUS="3"))
        self.program(self.cache / "ng", 'exit "$BASE"')
        self.invoke(*args, CODE="1", BASE="1")

    def test_missing_input(self):
        suite = self.queries("rg")
        (suite / "queries.tsv").write_text("id\ttool\tcategory\targs\nmissing\trg\tsample\tneedle absent.txt\n")
        for exe, key in (("rg", "BASE"), (self.cache / "ng", "CAND")):
            self.program(exe, f"""
case "$*" in
    --version) exit 0 ;;
    *--sort*) exit "${{SORT:-0}}" ;;
    *absent.txt*) exit "${{{key}:-0}}" ;;
esac
""")
        self.program("ast-grep", "exit 0")
        self.program("hyperfine", """
if [ "$1" = --version ]; then exit 0; fi
while [ "$1" != --export-json ]; do shift; done
row='{"measurements":[{"time_wall_clock":{"value":1},"time_user":{"value":1},"time_system":{"value":1},"memory_peak_resident":{"value":1},"exit_code":2}]}'
echo '{"results":['"$row"','"$row"']}' > "$2"
""")
        self.program(self.cache / "bin/spawn", 'echo "1 1 1024 2"')
        measure = (sys.executable, self.first / "measure.py", self.cache / "out.json", "1", "suite")
        for base, cand in (("2", "2"), ("2", "0"), ("0", "2")):
            env = dict(BASE=base, CAND=cand, SORT="2")
            self.assertIn("failed (2)", self.invoke("bash", suite / "run.sh", "missing", NG_RG=self.env["NG"], ok=False, **env))
            self.assertIn("absent.txt", self.invoke(*measure, ok=False, **env))
        self.assertIn("--sort", self.invoke(*measure, SORT="2", ok=False))
        self.assertIn("inconsistent measurement", self.invoke("bash", suite / "run.sh", "missing", NG_RG=self.env["NG"], ok=False))

    def test_stable_checks(self):
        self.queries("sg")
        self.program("ast-grep", 'exit "${BASE:-0}"')
        self.program(self.cache / "ng", 'exit "${CODE:-0}"')
        args = (sys.executable, self.x / FINAL / "stable.py", "2", "suite")
        self.assertIn("8", self.invoke(*args, BASE="8", CODE="8", ok=False))
        cpp = self.x / "039-ast-cpp/cpp.jsonl"
        cpp.parent.mkdir()
        rows = (EXPERIMENTS / "039-ast-cpp/cpp.jsonl").read_text().splitlines()
        cpp.write_text(next(line for line in rows if json.loads(line)["id"] == "cpp-06") + "\n")
        self.assertIn("cpp-06 bytes equal", self.invoke(*args[:-1], "cpp", BASE="8", CODE="8"))
        self.invoke(*args[:-1], "cpp", ok=False)
        self.program(self.cache / "bin/spawn", 'echo "1 2 3072 8"')
        measure = (sys.executable, self.first / "measure.py", self.cache / "out.json", "1", "cpp")
        self.assertIn("cpp-06", self.invoke(*measure, BASE="8", CODE="8"))
        self.invoke(*measure, BASE="8", CODE="1", ok=False)
        log = self.invoke(*args, CODE="1", ok=False)
        self.assertIn("DIFFERENT", log)
        self.assertIn("last", log)
        self.invoke(*args, BASE="127", CODE="127", ok=False)

    def test_hyperfine(self):
        suite = self.queries("rg")
        self.program("ast-grep", "echo version")
        self.program("rg", 'if [ "$1" = --version ]; then echo version; else exit 1; fi')
        self.program("candidate", """
if [ "$1" = first ] && [ "${DIFF:-}" ]; then echo extra; fi
exit 1
""")
        self.program("hyperfine", """
if [ "$1" = --version ]; then echo version; exit; fi
while [ "$1" != --export-json ]; do shift; done
row='{"measurements":[{"time_wall_clock":{"value":1},"time_user":{"value":1},"time_system":{"value":1},"memory_peak_resident":{"value":1},"exit_code":1}]}'
echo '{"results":['"$row"','"$row"']}' > "$2"
if [ "${FAIL:-}" ]; then exit 17; fi
""")
        args = ("bash", suite / "run.sh", "sample")
        self.invoke(*args, NG_RG="candidate")
        log = self.invoke(*args, NG_RG="candidate", DIFF="1", ok=False)
        self.assertIn("NO", log)
        self.assertIn("last", log)
        self.invoke(*args, NG_RG="candidate", FAIL="1", ok=False)

    def test_semantic_stages(self):
        self.program(self.first / "stage.sh", """
echo "$1 $SEMANTIC_WORK" >> "$HOME/jobs"
if [ "$1" = "${FAIL:-}" ]; then exit 17; fi
""")
        for experiment, cache in ((FIRST, self.cache), (FINAL, self.x / "_cache/049")):
            cache.mkdir(exist_ok=True)
            self.protect(cache / "029")
            self.jobs.write_text("")
            args = ("sh", self.x / experiment / "semantic.sh", self.x)
            self.invoke(*args)
            jobs = self.jobs.read_text().splitlines()
            self.assertEqual(len(jobs), 21)
            work = Path((cache / "semantic.current").read_text().strip())
            self.assertTrue(work.is_dir())
            self.assertTrue(all(row.endswith(str(work)) for row in jobs))
            log = self.invoke(*args, FAIL="56-query-juju", ok=False)
            self.assertIn("query failed for juju", log)
            self.assertEqual(list(cache.glob("semantic.????????")), [work])
            self.preserved(cache / "029")

    def test_named_pipeline(self):
        self.program("python3", "exit 0")
        self.program("ab", """
echo "$*" >> "$HOME/jobs"
echo 'sample'
exit "${STATUS:-0}"
""")
        directory = self.x / "_cache/048/big"
        directory.mkdir(parents=True)
        self.protect(directory)
        self.protect(self.tmp)
        args = ("bash", self.x / "048-named-paths/named.sh", "rg", "ab", "ng")
        self.invoke(*args)
        self.assertEqual(len(self.jobs.read_text().splitlines()), 10)
        self.invoke(*args, STATUS="2", ok=False)
        self.assertEqual(len(self.jobs.read_text().splitlines()), 11)
        self.preserved(directory)
        self.preserved(self.tmp)

    def test_timing_children(self):
        ab = self.home / "ab"
        self.invoke("cc", EXPERIMENTS / "048-named-paths/ab.c", "-o", ab)
        self.invoke(ab, "1", "false", "--", "false")
        self.invoke(ab, "1", "true", "--", "false", ok=False)
        self.invoke(ab, "1", "sh", "-c", "exit 2", ok=False)
        self.invoke("cc", EXPERIMENTS / FIRST / "spawn.c", "-o", self.cache / "bin/spawn")
        self.program(self.cache / "ng", "exit 2")
        log = self.invoke("sh", self.first / "index.sh", ok=False)
        self.assertIn("index failed", log)
