"""Run the installation tasks with disposable projects, homes and tool paths."""

import os
from pathlib import Path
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
import shutil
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
source = Path(allowed[url])
if url == os.getenv("FAIL"):
    invalid = os.getenv("INVALID")
    if invalid:
        if invalid == "absent":
            output.unlink()
        elif invalid == "empty":
            output.write_bytes(b"")
        elif invalid == "truncated":
            output.write_bytes(source.read_bytes()[:-1])
        elif invalid == "wrong":
            data = bytearray(source.read_bytes())
            data[-1] ^= 1
            output.write_bytes(data)
        else:
            sys.exit(2)
        sys.exit(0)
    output.write_text("partial " + url)
    if os.getenv("HOLD"):
        Path("../pid").write_text(f"{os.getpid()} {os.getppid()}")
        Path("../pid").rename("../active")
        signal.alarm(15)
        signal.pause()
    sys.exit(18)  # CURLE_PARTIAL_FILE
shutil.copyfile(source, output)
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
        for name in ("mise", "sh", "bash", "mkdir", "mktemp", "mv", "rm", "sha256sum"):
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

    def test_missing_checksum_tool(self):
        (self.bin / "sha256sum").unlink()
        (self.bin / "curl").symlink_to("sh")
        before = self.snapshot()
        result = subprocess.run(self.command, cwd=self.project, env=self.env, timeout=10, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Missing sha256sum", result.stderr)
        self.assertIn("retry mise run fetch-models", result.stderr)
        self.assertEqual(self.snapshot(), before)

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

    def transfer(self, index, sig=None, invalid=None, existing=None):
        self.requests.write_text("")
        allowed = {url: str(ROOT / path) for path, url in PAYLOADS.items()}
        curl = self.bin / "curl"
        curl.write_text(f"#!{sys.executable}\nallowed = {allowed!r}\n" + CURL)
        curl.chmod(0o700)
        self.seed("models/shimmer/unrelated")
        paths = list(PAYLOADS)
        urls = list(PAYLOADS.values())
        dest = self.project / paths[index]
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Start each subtest without any of the preceding retry's downloads.
        for path in paths:
            (self.project / path).unlink(missing_ok=True)
        if existing:
            shutil.copyfile(ROOT / paths[index], dest)
        elif existing is None and index:
            self.seed(paths[index])
        before = self.snapshot()
        env = dict(self.env, FAIL=urls[index])
        if sig:
            self.interrupt(dict(env, HOLD="1"), sig)
        else:
            if invalid:
                env["INVALID"] = invalid
            result = subprocess.run(self.command, cwd=self.project, env=env, timeout=10, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            if invalid:
                self.assertIn(paths[index], result.stderr)
                self.assertIn("retry mise run fetch-models", result.stderr)
        self.assertEqual(self.requests.read_text().splitlines(), urls[:index + 1])
        for path in paths[:index]:
            before[path] = (ROOT / path).read_bytes()
        self.assertEqual(self.snapshot().keys(), before.keys())
        self.assertEqual(self.snapshot(), before)

        result = subprocess.run(self.command, cwd=self.project, env=self.env, timeout=10, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.requests.read_text().splitlines(), urls[:index + 1] + urls)
        for path in PAYLOADS:
            before[str(Path(path).parent)] = None
            before[path] = (ROOT / path).read_bytes()
        self.assertEqual(self.snapshot(), before)

    def test_invalid_download(self):
        for index in range(len(PAYLOADS)):
            for invalid in ("absent", "empty", "truncated", "wrong"):
                for existing in (False, True):
                    with self.subTest(index=index, invalid=invalid, existing=existing):
                        self.transfer(index, invalid=invalid, existing=existing)

    def test_first_error(self):
        self.transfer(0)

    def test_later_error(self):
        self.transfer(2)

    def test_terminal_interrupt(self):
        self.transfer(2, signal.SIGINT)

    def test_shell_termination(self):
        self.transfer(2, signal.SIGTERM)
