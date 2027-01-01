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
        self.assertIn("limit-rate", (self.root / "slow/.curlrc").read_text())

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

    def test_missing_prerequisite(self):
        (self.bin / "curl").unlink()
        result = self.task("up", 75)
        self.assertIn("Install curl", result.stderr)
        self.assertIn("mise run stand:up", result.stderr)
        self.assertFalse(list(self.state.iterdir()))
