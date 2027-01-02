"""Run installation checks against disposable stand state."""

import fcntl
import os
import shlex
import shutil
import subprocess
import sys

from docs.index_builds import printed_block, write_identity
from docs.index_failures import stage_recovery
from docs.test_examples import blocks
from scripts.test_isolation import Isolation
from scripts.test_tasks import ROOT, TaskCase


# Inject into the task interpreter only. Stop after a successful filesystem
# change, before Python can close files or run exception handlers.
INTERRUPT = """
import io
import os
import sys

stop = os.environ.get('STOP', '')
remaining = int(stop) if stop.isdigit() else 0
active = False

def trace(frame, event, function):
    global remaining, active
    if event != 'c_return':
        return
    name = function.__name__
    if name == 'flock':
        active = True
    if not active:
        return
    if name in ('write', '__exit__'):
        stream = function.__self__
        if not isinstance(stream, io.IOBase) or stream in (sys.stdout, sys.stderr):
            return
    elif name not in ('mkdir', 'rename', 'symlink', 'unlink', 'rmdir', 'open',
                      'setxattr', 'removexattr'):
        return
    print('change', name, file=sys.stderr, flush=True)
    remaining -= 1
    if remaining == 0 or name == stop:
        os._exit(92)

if stop == 'unsupported':
    import errno
    def unsupported(*args):
        raise OSError(errno.ENOTSUP, "Operation not supported")
    os.getxattr = unsupported
elif stop:
    sys.setprofile(trace)
"""


class Stand(Isolation, TaskCase):
    def setUp(self):
        super().setUp()
        # A mise shim on PATH cannot find the host interpreter in a fresh HOME.
        (self.bin / "python").symlink_to(sys.executable)
        for name in ("git", "cc", "cat", "env", "date", "readlink"):
            (self.bin / name).symlink_to(shutil.which(name))
        curl = self.bin / "curl"
        curl.write_text("#!/bin/sh\nexit 1\n")
        curl.chmod(0o700)
        (self.base / "sitecustomize.py").write_text(INTERRUPT)
        self.state = self.base / "stands/private state"
        self.state.parent.mkdir(mode=0o700)
        self.state.mkdir(mode=0o700)
        self.root = self.state / "neo-grep-one"
        self.env.update(STAND_ID="one", STAND_STATE=str(self.state), STAND_REPO_PLATFORM=str(ROOT))
        self.before = self.snapshot()

    def task(self, action, code=0, **settings):
        result = subprocess.run(
            ["mise", "run", "stand:" + action], cwd=self.project, env={**self.env, **settings},
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertEqual(self.snapshot(), self.before)
        return result

    def test_profile(self):
        instructions = self.task("up").stdout
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, timeout=10).strip()
        self.assertTrue(instructions.startswith(f"# Candidate {head}\n"))
        self.assertIn("# Fresh profile", instructions)
        self.assertIn("cat mise.toml", instructions)
        self.assertIn('jobs = 47', (self.root / "mise.toml").read_text())
        self.assertIn("# File and link collisions", instructions)
        self.assertIn("# Shared index", instructions)
        self.assertIn("# Offline use", instructions)
        before_offline = instructions.split("\nBUILD\n", 1)[1].split("# Offline use", 1)[0]
        for label, case in (("Failed index writes", "failed"), ("Interrupted semantic write", "interrupted")):
            with self.subTest(case=case):
                self.assertRegex(before_offline, rf"(?s)# {label}.*scripts/check_indexes.py {case} ")
        self.assertFalse(list((self.root / "home").iterdir()))
        self.assertFalse(list((self.root / "search").iterdir()))
        self.assertFalse((self.root / "neo-grep").exists())
        self.assertEqual((self.root / "slow/.curlrc").read_bytes(), b"limit-rate = 256K\n")

        connect = next(line for line in instructions.splitlines() if line.startswith("(cd "))
        shell = subprocess.run(
            ["sh", "-c", connect], env={"PATH": os.defpath, "NG_INDEX_DIR": "outside"},
            input="""test -z "$NG_INDEX_DIR" || exit 1
test "$HOME" = "$PWD/home" || exit 2
test "$TMPDIR" = "$PWD/tmp" || exit 3
PATH="$HOME/../no-curl" command -v curl && exit 4
command -v curl
""", text=True, capture_output=True, timeout=10,
        )
        self.assertEqual(shell.returncode, 0, shell.stderr)
        self.assertEqual(shell.stdout.strip(), str(self.root / "bin/curl"))
        result = subprocess.run(
            ["mise", "run", "fetch-models"], cwd=self.project,
            env=dict(self.env, HOME=str(self.root / "home"), PATH=str(self.root / "no-curl")),
            text=True, capture_output=True, timeout=10,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Missing curl", result.stderr)
        self.assertEqual(self.snapshot(), self.before)

    def test_reuse_and_shutdown(self):
        instructions = self.task("up").stdout
        self.task("up", STAND_ID="two")
        other = self.state / "neo-grep-two"
        neighbor = other / "search/keep"
        neighbor.write_text("untouched")
        work = self.root / "search/shop.rs"
        work.write_text("unfinished")
        (self.root / "home/other").symlink_to(other)
        reopened = self.task("up").stdout
        self.assertIn("# Fresh profile", instructions)
        self.assertIn("# Resumed profile", reopened)
        self.assertNotIn("git clone", reopened)
        self.assertNotIn("RECOVERY", reopened)
        self.assertNotIn("OFFLINE", reopened)
        self.assertRegex(reopened, r"(?s)cd neo-grep.*git rev-parse HEAD.*git diff.*verify_tools.py.*export PATH=")
        self.assertEqual(work.read_text(), "unfinished")
        for _ in range(2):
            self.task("down")
            self.assertFalse(self.root.exists())
            self.assertEqual(neighbor.read_text(), "untouched")
        self.task("down", STAND_ID="two")
        self.assertFalse(list(self.state.iterdir()))

    def test_partial_start(self):
        self.task("up")
        # Recreate an interruption after the first directories, before tool setup.
        for name in ("bin", "no-curl", "slow", "tmp"):
            shutil.rmtree(self.root / name)
        (self.root / "tmp").symlink_to(self.state)
        self.assertIn("Refusing", self.task("up", 1).stderr)
        self.task("down")
        self.assertFalse(list(self.state.iterdir()))

    def test_foreign_state(self):
        neighbor = self.state / "keep"
        neighbor.mkdir()
        self.root.symlink_to(neighbor)
        for action in ("up", "down"):
            self.assertIn("Refusing", self.task(action, 1).stderr)
        self.assertTrue(self.root.is_symlink())
        self.assertFalse(list(neighbor.iterdir()))
        self.root.unlink()
        self.root.mkdir()
        self.task("up", STAND_ID="two")
        shutil.copy(self.state / "neo-grep-two/.owner", self.root)
        for action in ("up", "down"):
            self.assertIn("unowned", self.task(action, 1).stderr)
        self.assertTrue(self.root.exists())

    def test_offline_completion(self):
        instructions = self.task("up").stdout
        self.assertRegex(instructions, r"(?s)# Shared index.*# Offline use.*unshare --.*"
                         r"outbound blocked.*unverified.*OFFLINE.*exit.*SAVE.*stand:down")
        block = printed_block(instructions, "OFFLINE")
        self.assertEqual(instructions.count("date -u '+%Y-%m-%dT%H:%M:%SZ'"), 1)
        self.assertRegex(block, r"(?s)command -v ng.*ng --version.*identity.*shop.rs.*sha256sum -c -.*date -u")

    def test_incomplete_offline_check(self):
        instructions = self.task("up").stdout
        block = printed_block(instructions, "OFFLINE")
        ng = self.root / "neo-grep/target/release/ng"
        ng.parent.mkdir(parents=True)
        cases = "\n".join(f"{kind}) echo {shlex.quote(output)} ;;"
                          for kind, output in zip(("grep", "ast", "search"), blocks("first-search.md", "text"), strict=True))
        ng.write_text(f"""#!/bin/sh
if [ "$1" = "$FAIL" ]; then echo unexpected; exit 0; fi
if [ "$1" = search ] && [ "$FAIL" = checksum ]; then echo edit >> shop.rs; fi
case "$1" in
{cases}
--version) echo version ;;
esac
""")
        ng.chmod(0o700)
        shutil.copy(ng, self.bin / "ng")
        search = self.root / "search"
        record = self.root / "tmp/run"
        record.mkdir()
        env = {"PATH": f"{ng.parent}:{os.defpath}", "TMPDIR": str(record.parent)}
        write_identity(record, ng, instructions, env)
        stage_recovery(record)

        def run(**settings):
            return subprocess.run(["sh", "-c", block], cwd=search, text=True, capture_output=True, timeout=10,
                                  env={**env, **settings})

        confirmed = dict(STAND_NONO="1", outbound_blocked="yes")
        (record / "interrupted").unlink()
        self.assertNotEqual(run(**confirmed).returncode, 0)
        self.assertFalse(list(search.iterdir()))
        stage_recovery(record)
        (search / ".keep").write_text("unrelated")
        self.assertNotEqual(run(**confirmed).returncode, 0)
        self.assertEqual((search / ".keep").read_text(), "unrelated")
        (search / ".keep").unlink()
        for settings in ({}, {"host_net": os.readlink("/proc/self/ns/net")}, {"STAND_NONO": "1"},
                         dict(confirmed, FAIL="--version"), dict(confirmed, PATH=f"{self.bin}:{env['PATH']}")):
            with self.subTest(settings=settings):
                result = run(**settings)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(list(search.iterdir()))
                if "PATH" in settings:
                    self.assertIn(f"Selected {self.bin}/ng", result.stdout)
                self.assertFalse((record / "offline").exists())
        with ng.open("a") as file:
            file.write("# changed\n")
        self.assertNotEqual(run(**confirmed).returncode, 0)
        self.assertFalse(list(search.iterdir()))
        shutil.copy(self.bin / "ng", ng)
        for failure in ("grep", "ast", "search", "checksum"):
            with self.subTest(failure=failure):
                result = run(**confirmed, FAIL=failure)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("Candidate", result.stdout)
                self.assertNotRegex(result.stdout, r"T\d\d:\d\d:\d\dZ")
                self.assertFalse((record / "offline").exists())
                (search / "shop.rs").unlink()
        self.task("up")
        self.assertNotEqual(run(**confirmed).returncode, 0)
        self.assertFalse(list(search.iterdir()))
        self.assertFalse((record / "offline").exists())

    def test_offline_shell(self):
        instructions = self.task("up").stdout
        self.assertIn("unshare --user --map-root-user --net", instructions)
        self.assertRegex(instructions, r"(?s)outbound blocked.*unverified")
        command, = [line for line in instructions.splitlines() if "nono run --" in line]
        release = self.root / "neo-grep/target/release"
        release.mkdir(parents=True)
        log = self.base / "calls"
        host = self.base / "host tools"
        host.mkdir()
        (host / "env").symlink_to(shutil.which("env"))
        for folder in (host, self.root / "bin", release):
            ng = folder / "ng"
            ng.write_text(f'#!/bin/sh\necho "$0|$PWD|$HOME|$TMPDIR|$NG_INDEX_DIR" >> {shlex.quote(str(log))}\n')
            ng.chmod(0o700)
        launcher = host / "nono"

        def launch(**settings):
            return subprocess.run(
                ["/bin/sh", "-c", command], cwd=host,
                env={"PATH": str(host), "HOME": str(host), "NG_INDEX_DIR": "outside",
                     "NONO_PROFILE": "workspace", **settings},
                input='test "$STAND_NONO" = 1 && test -z "$outbound_blocked" && ng grep -F charge shop.rs\n', capture_output=True, text=True, timeout=10,
            )

        self.assertEqual(launch().returncode, 127)
        self.assertFalse(log.exists())
        launcher.write_text("#!/bin/sh\nexit 42\n")
        launcher.chmod(0o700)
        self.assertEqual(launch().returncode, 42)
        self.assertFalse(log.exists())
        launcher.write_text(f"""#!/bin/sh
[ "$1" = run ] && [ "$2" = --profile ] && [ "$3" = default ] &&
[ "$4" = --block-net ] && [ "$5" = --allow ] &&
[ "$6" = {shlex.quote(str(self.root / "search"))} ] && [ "$7" = --allow ] &&
[ "$8" = {shlex.quote(str(self.root / "tmp"))} ] && [ "$9" = --read-file ] &&
[ "${{10}}" = {shlex.quote(str(release / "ng"))} ] && [ "${{11}}" = -- ] || exit 2
echo "$XDG_STATE_HOME"
shift 11
exec "$@"
""")
        result = launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(self.root))
        self.assertEqual(log.read_text(), f"{release}/ng|{self.root}/search|{self.root}/home|{self.root}/tmp|\n")
        self.assertEqual(launch(XDG_STATE_HOME="/private audit").stdout.strip(), "/private audit")

    def test_substituted_stage(self):
        self.task("up")
        (self.root / "search/work").write_text("unfinished")
        self.task("down", 92, STOP="rename", PYTHONPATH=str(self.base))
        stage, = self.state.iterdir()
        saved = stage.rename(self.base / "saved")
        stage.symlink_to(saved)
        for action in ("up", "down"):
            self.assertIn("Refusing", self.task(action, 1).stderr)
            self.assertTrue(stage.is_symlink())
        stage.unlink()
        stage.mkdir()
        shutil.copy(saved / ".owner", stage)
        for action in ("up", "down"):
            self.assertIn("unowned", self.task(action, 1).stderr)
            self.assertEqual((stage / ".owner").read_bytes(), (saved / ".owner").read_bytes())
        self.assertEqual((saved / "search/work").read_text(), "unfinished")
        shutil.rmtree(stage)
        saved.rename(stage)
        # rmtree can visit the old marker first, regardless of directory order.
        (stage / ".owner").unlink()
        self.assertIn(f"Cleared interrupted setup or removal for {self.root}", self.task("down").stderr)
        self.assertFalse(list(self.state.iterdir()))

    def test_substituted_marker(self):
        self.task("up")
        marker = self.root / ".owner"
        saved = marker.rename(self.state / "keep")
        marker.symlink_to(saved)
        for action in ("up", "down"):
            self.assertIn("unowned", self.task(action, 1).stderr)
            self.assertTrue(marker.is_symlink())
            self.assertTrue(saved.is_file())

    def test_unowned_empty_directory(self):
        attributes = os.listxattr(self.state)
        self.root.mkdir()
        for action in ("up", "down"):
            self.assertIn("unowned", self.task(action, 1).stderr)
            self.assertEqual(list(self.state.iterdir()), [self.root])
            self.assertFalse(list(self.root.iterdir()))
            self.assertEqual(os.listxattr(self.state), attributes)

    def state_snapshot(self):
        return {
            p.relative_to(self.state): p.readlink() if p.is_symlink() else
            p.read_bytes() if p.is_file() else None
            for p in self.state.rglob("*") if p != self.root / ".owner"
        }

    def test_state_access(self):
        self.task("up", STAND_ID="two")
        (self.state / "neo-grep-two/search/keep").write_bytes(b"neighbor")
        (self.state / "keep").write_bytes(b"unrelated")
        os.setxattr(self.state, "user.keep", b"unrelated")

        def attributes():
            return {key: os.getxattr(self.state, key) for key in os.listxattr(self.state)}

        before, attrs = self.state_snapshot(), attributes()
        for folder, mode in ((self.state, 0o300), (self.state, 0o500),
                             (self.state, 0o600), (self.state.parent, 0o600)):
            with self.subTest(folder=folder.name, mode=oct(mode)):
                folder.chmod(mode)
                try:
                    result = self.task("up", 75)
                    self.assertEqual(folder.stat().st_mode & 0o777, mode)
                finally:
                    folder.chmod(0o700)
                self.assertEqual(result.stdout, "")
                # mise appends its own failure footer after the task exits.
                report = result.stderr.rstrip().removesuffix("\n[stand:up] ERROR task failed")
                self.assertRegex(report.splitlines()[-1],
                                 "STAND_STATE.*accessible private writable directory.*user extended attributes"
                                 ".*retry mise run stand:up")
                self.assertEqual(self.state_snapshot(), before)
                self.assertEqual(attributes(), attrs)
                self.assertIn("# Candidate", self.task("up").stdout)
                for _ in range(2):
                    self.task("down")
                    self.assertEqual(self.state_snapshot(), before)
                    self.assertEqual(attributes(), attrs)

    def test_lost_access_after_interruption(self):
        self.task("up", STAND_ID="two")
        (self.state / "neo-grep-two/search/keep").write_bytes(b"neighbor")
        (self.state / "keep").write_bytes(b"unrelated")
        os.setxattr(self.state, "user.keep", b"unrelated")

        def snapshot():
            attributes = {key: os.getxattr(self.state, key) for key in os.listxattr(self.state)}
            return self.state_snapshot(), attributes

        initial = snapshot()
        for action, stop in (("up", "mkdir"), ("up", "symlink"), ("down", "rename")):
            with self.subTest(action=action, stop=stop):
                if action == "down":
                    self.task("up")
                    (self.root / "search/keep").write_text("unfinished")
                self.task(action, 92, STOP=stop, PYTHONPATH=str(self.base))
                stage, = self.state.glob(".ng-*")
                os.setxattr(stage, "user.keep", b"staged")
                before = snapshot()
                self.state.chmod(0o500)
                try:
                    for retry in ("up", "down"):
                        result = self.task(retry, 75)
                        self.assertEqual(result.stdout, "")
                        report = result.stderr.rstrip().removesuffix(f"\n[stand:{retry}] ERROR task failed")
                        self.assertRegex(report.splitlines()[-1], f"STAND_STATE.*writable.*retry mise run stand:{retry}")
                        self.assertEqual(snapshot(), before)
                        self.assertEqual(os.getxattr(stage, "user.keep"), b"staged")
                finally:
                    self.state.chmod(0o700)
                if action == "up":
                    self.assertIn("# Candidate", self.task("up").stdout)
                for _ in range(2):
                    self.task("down")
                    self.assertEqual(snapshot(), initial)

    def test_busy_state(self):
        fd = os.open(self.state, os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertIn("Cannot prepare", self.task("up", 1).stderr)
            self.assertFalse(list(self.state.iterdir()))
        finally:
            os.close(fd)

    def test_interrupted_setup_and_removal(self):
        self.task("up", STAND_ID="one.tmp")
        neighbor = self.state / "neo-grep-one.tmp"
        (neighbor / "search/keep").write_bytes(b"neighbor")
        (self.state / "keep").write_bytes(b"unrelated")
        self.env["PYTHONPATH"] = str(self.base)

        def clean():
            self.task("down")
            self.assertEqual(self.state_snapshot(), before)
            self.assertEqual(os.listxattr(self.state), attributes)

        def populate():
            (self.root / "home/neighbor").symlink_to(neighbor)
            (self.root / "search/shop.rs").write_text("unfinished")

        before = self.state_snapshot()
        attributes = os.listxattr(self.state)
        start = self.task("up", STOP="0")
        ready = self.state_snapshot()
        populate()
        stop = self.task("down", STOP="0")
        for action, result in (("down", stop), ("up", start)):
            changes = [line for line in result.stderr.splitlines() if line.startswith("change ")]
            required = {"rename", "setxattr", "removexattr"}
            required.update({"mkdir", "open", "write", "symlink"} if action == "up" else {"unlink", "rmdir"})
            for name in required:
                self.assertIn("change " + name, changes)
            for step, event in enumerate(changes, 1):
                for retry in (("up", "down") if action == "up" else ("down",)):
                    with self.subTest(action=action, step=step, event=event, retry=retry):
                        if action == "down":
                            self.task("up")
                            populate()
                        self.task(action, 92, STOP=str(step))
                        if retry == "up":
                            retry_output = self.task("up").stdout
                            expected = ready.copy()
                            if "# Resumed profile" in retry_output:
                                expected[self.root.relative_to(self.state) / "tmp/resumed"] = None
                                self.assertIn(event, ("change rename", "change removexattr"))
                            else:
                                self.assertEqual(retry_output, start.stdout)
                            self.assertEqual(self.state_snapshot(), expected)
                        clean()

    def test_unsupported_attributes(self):
        attributes = os.listxattr(self.state)
        result = self.task("up", 75, STOP="unsupported", PYTHONPATH=str(self.base))
        self.assertIn("STAND_STATE on a filesystem with user extended attributes", result.stderr)
        self.assertFalse(list(self.state.iterdir()))
        self.assertEqual(os.listxattr(self.state), attributes)

    def test_discard_partial_start(self):
        self.task("up", 92, STOP="mkdir", PYTHONPATH=str(self.base))
        self.assertIn(f"Cleared interrupted setup or removal for {self.root}", self.task("down").stderr)
        self.assertFalse(list(self.state.iterdir()))
        self.assertNotIn(str(self.root), self.task("down").stderr)

    def test_missing_candidate(self):
        attributes = os.listxattr(self.state)
        result = self.task("up", 75, STAND_REPO_PLATFORM=str(self.base / "absent"))
        self.assertIn("Set STAND_REPO_PLATFORM", result.stderr)
        self.assertFalse(list(self.state.iterdir()))
        self.assertEqual(os.listxattr(self.state), attributes)

    def test_missing_prerequisite(self):
        attributes = os.listxattr(self.state)
        (self.bin / "curl").unlink()
        result = self.task("up", 75)
        self.assertEqual(os.listxattr(self.state), attributes)
        self.assertIn("Install curl", result.stderr)
        self.assertIn("mise run stand:up", result.stderr)
        self.assertFalse(list(self.state.iterdir()))
