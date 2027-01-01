"""Exercise overlapping index commands in the guide's disposable repository."""

from contextlib import contextmanager
import errno
import os
import shlex
import signal
import subprocess
import time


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

    def run_shared(self, profile, env, instructions):
        checkout = profile / "neo-grep"
        checkout.mkdir()
        shared = instructions[instructions.index("# Shared index"):instructions.index("# Offline use")]
        self.assertIn('NG_AUTO_INDEX="0"', shared)
        self.assertIn('NG_NO_INDEX="1"', shared)
        with subprocess.Popen(["sh", "-ec", shared], cwd=checkout, env=env, start_new_session=True,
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

    def test_printed_shared_index(self):
        profile, env, instructions = self.printed_stand()
        result = self.run_shared(profile, env, instructions)
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        self.assertFalse(list((profile / "search").iterdir()))
        repo, = (profile / "tmp").glob("*/repo")
        self.assertTrue((repo / ".git").is_dir())
        index, = repo.glob("*.idx")
        for sibling in ("left", "right"):
            self.assertTrue((repo / sibling / index.with_suffix(".lock").name).is_file())
        self.assertEqual((repo / "shop.rs").read_bytes(), b"fn checkout() { charge(order); }\n")
        written = f"ng: index written to {index.name}\n"
        prepared, finished = result.stderr.split("ng: another process is building the index\n")
        self.assertEqual(prepared.count(written), 2)
        self.assertEqual(finished.count(written), 1)
        self.assertRegex(finished, r"(?s)index written to .*ng trace: index open:.*ng trace: candidates:")
        self.assertNotIn("walk and search", result.stderr)
        _, prior, busy, winner, indexed, walked, unchanged = result.stdout.splitlines()
        earlier = int(prior.removeprefix("Earlier index "))
        self.assertEqual(busy, f"right exited 0 while left was running. Index {earlier}")
        self.assertNotEqual(index.stat().st_ino, earlier)
        self.assertEqual(winner, f"left exited 0 and replaced the index with {index.stat().st_ino}")
        self.assertEqual(indexed, "./shop.rs:1:fn checkout() { charge(order); }")
        self.assertEqual(walked, indexed)
        self.assertEqual(unchanged, "Source unchanged")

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
        result = self.run_shared(profile, env, instructions)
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

    def shared_repo(self):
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
        for path in self.pending:
            path.write_bytes(b"pending")
        self.age_shop()

    def protected_files(self):
        def snapshot(path):
            info = path.stat()
            return info.st_ino, info.st_ctime_ns, info.st_mode, path.read_bytes()

        paths = [self.shop / "shop.rs", self.unrelated, self.index, self.semantic, *self.pending]
        return {p: snapshot(p) for p in paths}

    def check_queries(self):
        for command, trace in (("ng grep -t rust charge .", "ng trace: candidates:"),
                               ("ng search charge .", "read the semantic index")):
            walked = self.run_ng(command, NG_NO_INDEX="1")
            self.assertIn("shop.rs", walked.stdout)
            indexed = self.run_ng(command, NG_AUTO_INDEX="0", NG_TRACE="1")
            self.assertIn(trace, indexed.stderr)
            self.assertEqual(indexed.stdout, walked.stdout)

    def check_finished(self):
        self.check_queries()
        self.assertEqual((self.shop / "shop.rs").read_text(), self.source)
        self.assertEqual(self.unrelated.read_bytes(), b"keep")
        for index in (self.index, self.semantic):
            self.assertEqual(index.stat().st_mode & 0o777, 0o600)
        for path in self.pending:
            self.assertFalse(path.exists())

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
        before = self.protected_files()
        with self.holding_build(self.shop, "--only", "text", interrupt=True) as builder:
            self.contention(builder, self.right, "ng index")
        self.assertEqual(self.protected_files(), before)
        self.assertIn("semantic index written", self.run_ng("ng index", cwd=self.left).stderr)
        self.check_finished()

    def test_shared_failed_build(self):
        self.shared_repo()
        self.run_ng("ng index")
        self.check_queries()
        # Force a failure at the temporary file without depending on the user's permissions.
        blocked, _ = self.pending
        blocked.mkdir()
        before = {p: p.read_bytes() for p in (self.index, self.semantic, self.unrelated, self.shop / "shop.rs")}
        failed = self.run_ng("ng index --only text", code=2, cwd=self.left)
        self.assertIn("no index for", failed.stderr)
        self.assertTrue(blocked.is_dir())
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        self.check_queries()
