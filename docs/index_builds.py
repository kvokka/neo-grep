"""Exercise overlapping index commands in the guide's disposable repository."""

from contextlib import contextmanager
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import shlex
import shutil
import signal
import subprocess
import time


def printed_block(instructions, name):
    start = re.search(rf"^sh -eC? <<'{name}'$", instructions, re.M).start()
    return instructions[start:instructions.index(f"\n{name}\n", start) + len(name) + 1]


def prepare_release(profile, env, instructions):
    release = profile / "neo-grep/target/release"
    release.mkdir(parents=True)
    ng = release / "ng"
    shutil.copy(Path(env["PATH"].split(":")[0]) / "ng", ng)
    record = profile / "tmp/run"
    record.mkdir()
    write_identity(record, ng, instructions, env)
    return record


def write_identity(record, ng, instructions, env):
    version = subprocess.check_output([ng, "--version"], env=env, text=True, timeout=10)
    head = instructions.splitlines()[0].split()[-1]
    with ng.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    (record / "identity").write_text(f"{head}\n{ng}\n{version}{digest}  -\n")


class IndexBuilds:
    @contextmanager
    def holding_build(self, cwd, *flags, interrupt=False):
        # Wait for the builder to read Git settings while it owns the lock.
        # Removing a FIFO inside the repository would invalidate the new index.
        rule = self.home / ".gitconfig"
        os.mkfifo(rule)
        with subprocess.Popen(
            ["ng", "index", *flags], cwd=cwd, env=self.env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        ) as builder:
            try:
                deadline = time.monotonic() + 5
                while True:
                    try:
                        writer = os.open(rule, os.O_WRONLY | os.O_NONBLOCK)
                        break
                    except OSError as error:
                        if error.errno != errno.ENXIO or builder.poll() is not None or time.monotonic() >= deadline:
                            raise
                        time.sleep(0.01)
                with os.fdopen(writer, "w"):
                    rule.unlink()
                    yield builder
                    self.assertIsNone(builder.poll())
                    if interrupt:
                        builder.terminate()
                        self.assertEqual(builder.wait(timeout=5), -signal.SIGTERM)
                        return
                _, report = builder.communicate(timeout=10)
                self.assertEqual(builder.returncode, 0, report)
                self.assertIn("index written", report)
                if "text" not in flags:
                    self.assertIn("semantic index written", report)
            finally:
                if builder.poll() is None:
                    builder.kill()

    def contention(self, builder, cwd, command, **settings):
        result = self.run_ng(command, cwd=cwd, **settings)
        self.assertIsNone(builder.poll())
        self.assertEqual(result.stdout, "")
        self.assertIn("another process is building the index", result.stderr)

    def run_indexes(self, profile, env, commands):
        checkout = profile / "neo-grep"
        scripts = checkout / "scripts"
        scripts.mkdir(parents=True, exist_ok=True)
        shutil.copy(Path(__file__).resolve().parents[1] / "scripts/check_indexes.py", scripts)
        with subprocess.Popen(["sh", "-ec", commands], cwd=checkout, env=env, start_new_session=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
            try:
                stdout, stderr = process.communicate(timeout=60)
            except BaseException:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                raise
        return subprocess.CompletedProcess(process.args, process.returncode, stdout, stderr)

    def stage_indexes(self, profile, env, instructions):
        wrapper = profile / "bin/ng"
        wrapper.chmod(0o700)
        env.update(REAL_NG=os.path.join(self.env["PATH"], "ng"), PATH=f"{wrapper.parent}:{env['PATH']}")
        record = prepare_release(profile, env, instructions)
        mise = profile / "bin/mise"
        mise.write_text('#!/bin/sh\ntest "$*" = "which python" && echo "$python"\n')
        mise.chmod(0o700)
        return record

    def check_release_indexes(self, profile, env, instructions):
        record = self.stage_indexes(profile, env, instructions)
        return record, self.run_indexes(profile, env, printed_block(instructions, "INDEXES"))

    def test_printed_shared_index(self):
        profile, env, instructions = self.printed_stand()
        # Observe each invocation before handing it to the real test binary.
        wrapper = profile / "bin/ng"
        wrapper.write_text("""#!/bin/sh
if [ "$1" != --version ]; then
    test "${NG_INDEX_DIR-unset}" = "" && test "$NG_AUTO_INDEX" = 0 || exit 2
    case "$1" in
        index)
            if [ -f keep ] && [ -f ./*.idx.tmp ]; then
                set -- ./*.idx.tmp ./*.sem.tmp
                test -s "$1" && test -s "$2" && test "$(cat "$1")" != "$(cat "$2")" || exit 3
                if [ -L "$1" ] && [ -L "$2" ]; then echo links; else echo files; fi >> "$TMPDIR/builds"
                set -- index
            fi ;;
        grep|search)
            echo "$1 $NG_TRACE $NG_NO_INDEX" >> "$TMPDIR/queries" ;;
    esac
fi
exec "$REAL_NG" "$@"
""")
        record, result = self.check_release_indexes(profile, env, instructions)
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        self.assertEqual((profile / "tmp/builds").read_text().splitlines(), ["files", "files", "links", "links"])
        grep = ["grep 1 ", "grep  1"]
        self.assertEqual((profile / "tmp/queries").read_text().splitlines(),
                         (grep + ["search 1 ", "search  1"]) * 5)
        self.assertFalse(list((profile / "search").iterdir()))
        self.assertEqual((record / "identity").read_bytes(), (record / "checked").read_bytes())
        compared = subprocess.check_output(
            ["sha256sum", "identity", "checked", "collisions", "shared"], cwd=record, timeout=10,
        )
        self.assertEqual((record / "compared").read_bytes(), compared)
        repos = list((profile / "tmp").glob("*/repo"))
        self.assertEqual(len(repos), 2)
        for repo in repos:
            self.assertTrue((repo / ".git").is_dir())
            self.assertEqual((repo / "shop.rs").read_bytes(), b"fn checkout() { charge(order); }\n")
            index, = repo.glob("*.idx")
            for path in (index, index.with_suffix(".sem")):
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                self.assertGreater(path.stat().st_size, 0)
        repo, = [p for p in repos if (p / "keep").is_file()]
        self.assertEqual((repo / "keep").read_bytes(), b"unrelated")
        pending = sorted(repo.glob("*.tmp"))
        self.assertEqual(len(pending), 2)
        for link in pending:
            self.assertEqual(link.readlink(), repo.parent / link.name)
            self.assertEqual(link.read_bytes(), link.name.encode())
        checks = (record / "collisions").read_text()
        self.assertIn(checks, result.stdout)
        self.assertEqual(re.findall(r"^(\w+ \d) unchanged", checks, re.M),
                         ["files 1", "files 2", "links 1", "links 2"])
        self.assertEqual(checks.count("mode 0600 inode"), 8)
        self.assertNotIn("ng trace: walk", result.stderr)
        repo, = [p for p in repos if (p / "left").is_dir()]
        index, = repo.glob("*.idx")
        for sibling in ("left", "right"):
            self.assertTrue((repo / sibling / index.with_suffix(".lock").name).is_file())
        written = f"ng: index written to {index.name}\n"
        prepared, finished = result.stderr.split("ng: another process is building the index\n")
        self.assertEqual(prepared.count(written), 2)
        self.assertEqual(finished.count(written), 1)
        self.assertRegex(finished, r"(?s)index written to .*ng trace: index open:.*ng trace: candidates:")
        shared = (record / "shared").read_text()
        self.assertIn(shared, result.stdout)
        self.assertIn("right exited 0 while left was running. Both indexes unchanged.\nleft exited 0", shared)
        self.assertIn(f" -> {index.stat().st_ino}\n", shared)
        self.assertIn("shared passed. Source unchanged.", shared)
        for output, count in ((checks, 8), (shared, 2)):
            self.assertNotIn("ng trace:", output)
            for query, stage in (("grep -t rust charge .", "candidates"), ("search charge .", "read the semantic index")):
                evidence = (f"Query ng {query}\nIndex evidence: {stage}. Checked all diagnostics, no fallback. "
                            "Answer matches NG_NO_INDEX=1.\nIndexed ")
                self.assertEqual(output.count(evidence), count // 2)
            pairs = re.findall(r"^Indexed (.*)\nWalked (.*)$", output, re.M)
            self.assertEqual(len(pairs), count)
            for indexed, walked in pairs:
                self.assertEqual(indexed, walked)
                self.assertIn("charge(order)", json.loads(walked))

    def test_printed_semantic_fallback(self):
        profile, env, instructions = self.printed_stand()
        wrapper = profile / "bin/ng"
        wrapper.write_text("""#!/bin/sh
if [ "$1" = search ] && [ "$NG_TRACE" = 1 ]; then
    echo '# recent rule' >> .git/info/exclude
fi
exec "$REAL_NG" "$@"
""")
        wrapper.chmod(0o700)
        env.update(REAL_NG=os.path.join(self.env["PATH"], "ng"), PATH=f"{wrapper.parent}:{env['PATH']}")
        line, = [line for line in instructions.splitlines() if "check_indexes.py collisions" in line]
        (profile / "tmp/run").mkdir()
        result = self.run_indexes(profile, env, line)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ng trace: read the semantic index:", result.stderr)
        self.assertIn("ng trace: walk: the text index has no list", result.stderr)
        self.assertIn("Fallback walk", result.stderr)
        self.assertFalse((profile / "tmp/run/checked").exists())

    def test_printed_interruption(self):
        # Interrupt only the controller so that it must stop the writer itself.
        profile, env, instructions = self.printed_stand()
        wrapper = profile / "bin/ng"
        wrapper.write_text("""#!/bin/sh
if [ -p "$HOME/.gitconfig" ]; then
    echo $$ > "$TMPDIR/writer"
elif [ -f "$TMPDIR/writer" ]; then
    kill -INT "$PPID"
    exit 1
fi
exec "$REAL_NG" "$@"
""")
        wrapper.chmod(0o700)
        env.update(REAL_NG=os.path.join(self.env["PATH"], "ng"), PATH=f"{wrapper.parent}:{env['PATH']}")
        (profile / "tmp/run").mkdir()
        line, = [line for line in instructions.splitlines() if "check_indexes.py shared" in line]
        result = self.run_indexes(profile, env, line)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("KeyboardInterrupt", result.stderr)
        self.assertNotIn("Source unchanged", result.stdout)
        pid = int((profile / "tmp/writer").read_text())
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_recent_ignore_rule(self):
        # Keep the rule in the two-second window even if the builder is descheduled.
        rules = self.shop / ".git/info/exclude"
        rules.parent.mkdir(parents=True)
        rules.write_text("# new repository\n")
        future = time.time() + 300
        os.utime(rules, (future, future))
        left = self.shop / "left"
        left.mkdir()
        self.env["NG_INDEX_DIR"] = ""
        self.run_ng("ng index", cwd=left)
        result = self.run_ng("ng grep -t rust charge .", NG_AUTO_INDEX="0", NG_TRACE="1")
        self.assertIn("ng trace: index open:", result.stderr)
        self.assertIn("ng trace: walk and search:", result.stderr)
        self.assertNotIn("ng trace: candidates:", result.stderr)
        self.assertIn("charge(order)", result.stdout)

    def test_concurrent_build(self):
        (self.shop / ".git").mkdir()
        with self.holding_build(self.shop, ".") as builder:
            self.contention(builder, self.shop, "ng index .")
            self.assertFalse(list(self.home.rglob("*.idx")))
            # A second repository can build in the same default cache.
            other = self.home / "other"
            (other / ".git").mkdir(parents=True)
            (other / "shop.rs").write_text(self.source)
            self.assertIn("index written", self.run_ng("ng index --only text", cwd=other).stderr)
        self.assertIn("index open", self.run_ng("ng grep charge .", NG_TRACE="1").stderr)

    def shared_repo(self, *, text_link=False):
        (self.shop / ".git").mkdir()
        self.left, self.right = self.shop / "left", self.shop / "right"
        self.left.mkdir()
        self.right.mkdir()
        self.env["NG_INDEX_DIR"] = ""
        self.age_shop()
        self.run_ng("ng index")
        self.index, = self.shop.glob("*.idx")
        self.semantic, = self.shop.glob("*.sem")
        self.unrelated = self.home / "other.idx"
        self.unrelated.write_bytes(b"keep")
        for cwd in (self.left, self.right):
            (cwd / self.index.with_suffix(".lock").name).touch()
        self.pending = [p.with_name(p.name + ".tmp") for p in (self.index, self.semantic)]
        link, regular = self.pending if text_link else reversed(self.pending)
        regular.write_bytes(b"pending")
        link.symlink_to(self.unrelated)
        self.age_shop()
        self.original = self.protected_files()

    @staticmethod
    def snapshot(path):
        info = path.lstat()
        return info.st_ino, info.st_ctime_ns, info.st_mode, path.read_bytes()

    def protected_files(self):
        paths = [self.shop / "shop.rs", self.unrelated, self.index, self.semantic, *self.pending]
        return {p: self.snapshot(p) for p in paths}

    def check_queries(self):
        for command, trace in (("ng grep -t rust charge .", "ng trace: candidates:"),
                               ("ng search charge .", "read the semantic index")):
            walked = self.run_ng(command, NG_NO_INDEX="1")
            self.assertIn("shop.rs", walked.stdout)
            indexed = self.run_ng(command, NG_AUTO_INDEX="0", NG_TRACE="1")
            self.assertIn(trace, indexed.stderr)
            self.assertNotIn("not used", indexed.stderr)
            self.assertNotIn("ng trace: walk", indexed.stderr)
            self.assertEqual(indexed.stdout, walked.stdout)

    def check_finished(self):
        self.check_queries()
        self.assertEqual((self.shop / "shop.rs").read_text(), self.source)
        self.assertEqual(self.unrelated.read_bytes(), b"keep")
        for index in (self.index, self.semantic):
            self.assertEqual(index.stat().st_mode & 0o777, 0o600)
        for path in self.pending:
            self.assertEqual(self.snapshot(path), self.original[path])

    def test_shared_build(self):
        self.shared_repo()
        before = self.protected_files()
        with self.holding_build(self.left) as builder:
            for cwd, command in ((self.right, "ng index --only text"), (self.shop, "ng index"),
                                 (self.shop, "ng index --only semantic")):
                with self.subTest(cwd=cwd, command=command):
                    self.contention(builder, cwd, command)
                    self.assertEqual(self.protected_files(), before)
            self.contention(builder, self.right, "ng index", NG_INDEX_DIR=str(self.shop))
            self.assertEqual(self.protected_files(), before)
        self.check_finished()

    def test_shared_automatic_build(self):
        self.shared_repo()
        before = self.protected_files()
        with self.holding_build(self.left) as builder:
            for kind in ("grep", "search"):
                with self.subTest(kind=kind):
                    cwd = self.home / kind
                    cwd.mkdir()
                    command = f"ng {kind} charge {shlex.quote(str(self.shop))}"
                    walked = self.run_ng(command, cwd=cwd, NG_NO_INDEX="1")
                    self.assertIn("shop.rs", walked.stdout)
                    # run_ng waits for EOF from the detached builder as well as the search.
                    result = self.run_ng(command, cwd=cwd)
                    self.assertEqual(result.stdout, walked.stdout)
                    self.assertTrue((cwd / self.index.with_suffix(".lock").name).exists())
                    self.assertEqual(self.protected_files(), before)
                    self.assertIsNone(builder.poll())
        self.check_finished()

    def test_shared_interrupted_build(self):
        self.shared_repo()
        self.run_ng("ng index")
        before = self.protected_files()
        with self.holding_build(self.shop, "--only", "text", interrupt=True) as builder:
            self.contention(builder, self.right, "ng index")
        self.assertEqual(self.protected_files(), before)
        self.check_queries()
        self.settle_root()
        self.assertIn("semantic index written", self.run_ng("ng index", cwd=self.left).stderr)
        self.check_finished()

    def settle_root(self):
        # Removing a failed output also changes the root directory's timestamp.
        os.utime(self.shop, (1, 1))
        time.sleep(0.05)

    def limited_write(self, command):
        # Ignore SIGXFSZ so the writer sees EFBIG and can clean up.
        result = subprocess.run(
            ["/bin/sh", "-c", 'trap "" XFSZ; ulimit -f 0 && exec "$@"', "limit", *shlex.split(command)],
            cwd=self.shop, env=self.env, capture_output=True, text=True, timeout=10, restore_signals=False,
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("File too large", result.stderr)

    def test_shared_failed_build(self):
        self.shared_repo()
        self.run_ng("ng index")
        self.check_queries()
        for kind in ("text", "semantic"):
            with self.subTest(kind=kind):
                before = self.protected_files()
                names = set(self.shop.iterdir())
                command = f"ng index --only {kind}"
                self.limited_write(command)
                self.assertEqual(self.protected_files(), before)
                self.assertEqual(set(self.shop.iterdir()), names)
                self.check_queries()
                self.settle_root()
                self.run_ng(command)
                self.check_finished()

    def test_extra_indexes(self):
        self.shared_repo()
        for folder in (".hidden", "ignored"):
            directory = self.shop / folder
            directory.mkdir()
            (directory / "part.rs").write_text(self.source)
        (self.shop / ".ignore").write_text("ignored/\n")
        hidden, ignored, semantic = (self.index.with_suffix(ext) for ext in (".hidden", ".ignored", ".hidden.sem"))
        for index in (hidden, ignored, semantic):
            path = index.with_name(index.name + ".tmp")
            path.symlink_to(self.unrelated)
            self.pending.append(path)
        self.age_shop()
        before = self.protected_files()
        self.run_ng("ng index --hidden --no-ignore")
        for path in [self.unrelated, *self.pending]:
            self.assertEqual(self.snapshot(path), before[path])
        for path in (hidden, ignored, semantic):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        search = "ng search --hidden charge ."
        result = self.run_ng(search, NG_TRACE="1", NG_AUTO_INDEX="0")
        self.assertIn("read the semantic index", result.stderr)
        self.assertEqual(result.stdout, self.run_ng(search, NG_NO_INDEX="1").stdout)
        for flag, folder in (("--hidden", ".hidden"), ("-u", "ignored")):
            command = f"ng grep {flag} -t rust charge ."
            indexed = self.run_ng(command, NG_TRACE="1", NG_AUTO_INDEX="0")
            self.assertIn("ng trace: candidates:", indexed.stderr)
            self.assertIn(folder + "/part.rs", indexed.stdout)
            self.assertCountEqual(indexed.stdout.splitlines(), self.run_ng(command, NG_NO_INDEX="1").stdout.splitlines())

        # An OS file size limit must not publish the product's empty refusal marker.
        build = "ng index --only text --no-ignore ."
        data = ignored.read_bytes()
        names = set(self.shop.iterdir())
        self.limited_write(build)
        self.assertEqual(ignored.read_bytes(), data)
        self.assertEqual(set(self.shop.iterdir()), names)
        retry = self.run_ng("ng grep -u -t rust charge .", NG_TRACE="1", NG_AUTO_INDEX="0")
        self.assertIn("ng trace: candidates:", retry.stderr)
        self.assertIn("ignored/part.rs", retry.stdout)
        self.run_ng(build)
        huge = self.shop / "ignored/huge"
        with huge.open("wb") as file:
            file.truncate((1 << 30) + 1)
        self.assertIn("too much", self.run_ng(build, code=2).stderr)
        self.assertEqual(ignored.read_bytes(), b"")
        self.assertEqual(ignored.stat().st_mode & 0o777, 0o600)
        self.assertEqual(set(self.shop.iterdir()), names)
        for path in [self.unrelated, *self.pending]:
            self.assertEqual(self.snapshot(path), before[path])

    def test_automatic_publication(self):
        self.shared_repo(text_link=True)
        self.index.unlink()
        self.semantic.unlink()
        self.settle_root()
        for kind, index in (("grep", self.index), ("search", self.semantic)):
            command = f"ng {kind} charge ."
            self.assertEqual(self.run_ng(command).stdout, self.run_ng(command, NG_NO_INDEX="1").stdout)
            self.assertTrue(index.is_file())
        self.check_finished()

    def test_interrupted_write(self):
        self.shared_repo()
        self.run_ng("ng index")
        for kind, target in (("text", self.index), ("semantic", self.semantic)):
            with self.subTest(kind=kind):
                self.interrupt_output(kind, target)

    def interrupt_output(self, kind, target):
        before = self.protected_files()
        names = set(self.shop.iterdir())

        def limit():
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            resource.setrlimit(resource.RLIMIT_FSIZE, (128, 128))

        result = subprocess.run(
            ["ng", "index", "--only", kind], preexec_fn=limit,
            cwd=self.shop, env=self.env, capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, -signal.SIGXFSZ, result.stderr)
        self.assertEqual(self.protected_files(), before)
        partial, = set(self.shop.iterdir()) - names
        self.assertTrue(partial.name.startswith(".ng-"))
        self.assertEqual(partial.stat().st_mode & 0o777, 0o600)
        self.assertEqual(partial.stat().st_size, 128)
        saved = self.snapshot(partial)
        self.check_queries()
        self.settle_root()
        with self.holding_build(self.shop, "--only", kind) as builder:
            self.contention(builder, self.left, "ng index")
            self.assertEqual(self.protected_files(), before)
        self.assertNotEqual(target.stat().st_ino, before[target][0])
        before[target] = self.snapshot(target)
        self.assertEqual(self.protected_files(), before)
        self.assertEqual(self.snapshot(partial), saved)
        self.assertEqual(set(self.shop.iterdir()), names | {partial})
        self.check_finished()
