"""Run the installation tasks with disposable projects, homes and tool paths."""

import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from docs.test_examples import TimedCase


ROOT = Path(__file__).resolve().parents[1]
MODELS = {
    "shimmer": "5340bba846fb05cd1f1b8f027f2659f5fdbf2f06",
    "blink-code-16M-int8": "fab6ed20c9564d7c2b285cabcb977b21544bcd2c",
}
PAYLOADS = {
    f"models/{name}/{file}": f"https://huggingface.co/minishlab/{name}/resolve/{revision}/{file}"
    for name, revision in MODELS.items()
    for file in ("model.safetensors", "tokenizer.json")
}
CURL = """
import argparse
import os
from pathlib import Path
import signal
import sys

parser = argparse.ArgumentParser()
parser.add_argument("-fsSL", action="store_true")
for option in ("--max-time", "--retry", "--retry-max-time"):
    parser.add_argument(option, type=int)
parser.add_argument("-o", type=Path, required=True)
parser.add_argument("url", choices=allowed)
args = parser.parse_args()
url, output = args.url, args.o
with Path("../requests").open("a") as log:
    print(url, file=log)
if url == os.getenv("FAIL"):
    output.write_text("partial " + url)
    if os.getenv("HOLD"):
        Path("../pid").write_text(f"{os.getpid()} {os.getppid()}")
        Path("../pid").rename("../active")
        signal.alarm(15)
        signal.pause()
    sys.exit(18)  # CURLE_PARTIAL_FILE
output.write_text(url)
"""


class TaskCase(TimedCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.project = self.base / "project"
        (self.project / "scripts").mkdir(parents=True)
        for path in ("mise.toml", "mise.lock", "tasks.toml", "scripts/fetch-models.sh", "scripts/stand.py"):
            shutil.copy(ROOT / path, self.project / path)
        self.bin = self.base / "bin"
        self.bin.mkdir()
        for name in ("mise", "sh", "bash", "mkdir", "mktemp", "mv", "rm"):
            (self.bin / name).symlink_to(shutil.which(name))
        self.env = {
            "PATH": str(self.bin), "HOME": str(self.base),
            "MISE_TRUSTED_CONFIG_PATHS": str(self.project),
            "MISE_AUTO_INSTALL": "0", "MISE_TASK_RUN_AUTO_INSTALL": "0", "MISE_OFFLINE": "1",
        }

    def snapshot(self):
        return {
            str(path.relative_to(self.project)): path.read_bytes() if path.is_file() else None
            for path in self.project.rglob("*")
        }


class Fetch(TaskCase):
    def setUp(self):
        super().setUp()
        self.requests = self.base / "requests"
        self.requests.touch()
        self.command = ["mise", "run", "fetch-models"]

    def seed(self, path):
        dest = self.project / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"original")

    def test_missing_curl(self):
        # Even a directory created and then removed would be a side effect.
        mkdir = self.bin / "mkdir"
        real = mkdir.readlink()
        mkdir.unlink()
        mkdir.write_text(f'#!/bin/sh\necho mkdir >> ../requests\nexec "{real}" "$@"\n')
        mkdir.chmod(0o700)
        for existing in (False, True):
            with self.subTest(existing=existing):
                if existing:
                    self.seed("models/shimmer/model.safetensors")
                before = self.snapshot()
                result = subprocess.run(
                    self.command, cwd=self.project, env=self.env, timeout=10, capture_output=True, text=True,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.snapshot().keys(), before.keys())
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(self.requests.read_text(), "")
                self.assertIn("curl", result.stderr)
                self.assertIn("mise run fetch-models", result.stderr)

    def interrupt(self, env, sig):
        with subprocess.Popen(
            self.command, cwd=self.project, env=env, start_new_session=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        ) as task:
            try:
                active = self.base / "active"
                deadline = time.monotonic() + 5
                while not active.exists():
                    if task.poll() is not None:
                        self.fail(task.stdout.read())
                    if time.monotonic() >= deadline:
                        self.fail("curl did not start")
                    time.sleep(0.01)
                curl, shell = map(int, active.read_text().split())
                self.assertIn(("partial " + env["FAIL"]).encode(), self.snapshot().values())
                if sig == signal.SIGINT:
                    os.killpg(task.pid, sig)
                else:
                    os.kill(shell, sig)
                log, _ = task.communicate(timeout=3)
                self.assertNotEqual(task.returncode, 0, log)
                with self.assertRaises(ProcessLookupError, msg=log):
                    os.kill(curl, 0)
            except BaseException:
                try:
                    os.killpg(task.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                raise

    def transfer(self, index, sig=None):
        curl = self.bin / "curl"
        curl.write_text(f"#!{sys.executable}\nallowed = {list(PAYLOADS.values())!r}\n" + CURL)
        curl.chmod(0o700)
        self.seed("models/shimmer/unrelated")
        paths = list(PAYLOADS)
        urls = list(PAYLOADS.values())
        if index:
            self.seed(paths[index])
        before = self.snapshot()
        env = dict(self.env, FAIL=urls[index])
        if sig:
            self.interrupt(dict(env, HOLD="1"), sig)
        else:
            result = subprocess.run(self.command, cwd=self.project, env=env, timeout=10, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.requests.read_text().splitlines(), urls[:index + 1])
        for path in paths[:index]:
            before[path] = PAYLOADS[path].encode()
        self.assertEqual(self.snapshot().keys(), before.keys())
        self.assertEqual(self.snapshot(), before)

        result = subprocess.run(self.command, cwd=self.project, env=self.env, timeout=10, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.requests.read_text().splitlines(), urls[:index + 1] + urls)
        for path, url in PAYLOADS.items():
            before[str(Path(path).parent)] = None
            before[path] = url.encode()
        self.assertEqual(self.snapshot(), before)

    def test_first_error(self):
        self.transfer(0)

    def test_later_error(self):
        self.transfer(2)

    def test_terminal_interrupt(self):
        self.transfer(2, signal.SIGINT)

    def test_shell_termination(self):
        self.transfer(2, signal.SIGTERM)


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


class Stand(TaskCase):
    def setUp(self):
        super().setUp()
        # A mise shim on PATH cannot find the host interpreter in a fresh HOME.
        (self.bin / "python").symlink_to(sys.executable)
        for name in ("git", "cc", "cat", "env"):
            (self.bin / name).symlink_to(shutil.which(name))
        curl = self.bin / "curl"
        curl.write_text("#!/bin/sh\nexit 1\n")
        curl.chmod(0o700)
        (self.base / "sitecustomize.py").write_text(INTERRUPT)
        self.state = self.base / "private state"
        self.state.mkdir()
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
        self.assertIn(f"git fetch origin {head}", instructions)
        self.assertIn(f"git checkout --detach {head}", instructions)
        self.assertIn(f"git clone --no-local --no-checkout {shlex.quote(str(ROOT))}", instructions)
        self.assertIn('CURL_HOME="$HOME/../slow" mise run fetch-models', instructions)
        self.assertIn('PATH="$HOME/../no-curl" mise run fetch-models', instructions)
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
        self.assertEqual(self.task("up").stdout, instructions)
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
                input="ng grep -F charge shop.rs\n", capture_output=True, text=True, timeout=10,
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

    def test_interrupted_setup_and_removal(self):
        self.task("up", STAND_ID="one.tmp")
        neighbor = self.state / "neo-grep-one.tmp"
        (neighbor / "search/keep").write_bytes(b"neighbor")
        (self.state / "keep").write_bytes(b"unrelated")
        self.env["PYTHONPATH"] = str(self.base)

        def snapshot():
            return {
                p.relative_to(self.state): p.readlink() if p.is_symlink() else
                p.read_bytes() if p.is_file() else None
                for p in self.state.rglob("*") if p != self.root / ".owner"
            }

        def clean():
            self.task("down")
            self.assertEqual(snapshot(), before)
            self.assertEqual(os.listxattr(self.state), attributes)

        def populate():
            (self.root / "home/neighbor").symlink_to(neighbor)
            (self.root / "search/shop.rs").write_text("unfinished")

        before = snapshot()
        attributes = os.listxattr(self.state)
        start = self.task("up", STOP="0")
        ready = snapshot()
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
                            self.assertEqual(self.task("up").stdout, start.stdout)
                            self.assertEqual(snapshot(), ready)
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
