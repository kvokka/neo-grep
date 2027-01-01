"""Run the installation tasks with disposable projects, homes and tool paths."""

import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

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
        Path("../pid").rename("../retry" if os.getenv("RETRY") and not os.getenv("CURL_HOME") else "../active")
        signal.alarm(15)
        signal.pause()
    sys.exit(18)  # CURLE_PARTIAL_FILE
shutil.copyfile(source, output)
if os.environ.get("DISPLACE") and url == list(allowed)[-1]:
    Path(os.environ["DISPLACE"]).rename("saved-first")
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

    def prepare_download(self):
        self.requests.write_text("")
        allowed = {url: str(ROOT / path) for path, url in PAYLOADS.items()}
        curl = self.bin / "curl"
        curl.write_text(f"#!{sys.executable}\nallowed = {allowed!r}\n" + CURL)
        curl.chmod(0o700)
        self.seed("models/shimmer/unrelated")

    def transfer(self, index, sig=None, invalid=None, existing=None):
        self.prepare_download()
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
        self.check_preserved(before, paths[:index])
        self.check_retry(urls[:index + 1])

    def check_preserved(self, before, earlier):
        for path in earlier:
            before[path] = (ROOT / path).read_bytes()
        self.assertEqual(self.snapshot().keys(), before.keys())
        self.assertEqual(self.snapshot(), before)

    def check_retry(self, requests):
        before = self.snapshot()
        result = subprocess.run(self.command, cwd=self.project, env=self.env, timeout=10, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.requests.read_text().splitlines(), requests + list(PAYLOADS.values()))
        for path in PAYLOADS:
            self.assertTrue((self.project / path).is_file())
            self.assertFalse((self.project / path).is_symlink())
            before[str(Path(path).parent)] = None
            before[path] = (ROOT / path).read_bytes()
        self.assertEqual(self.snapshot(), before)

    def test_missing_after_last_transfer(self):
        self.prepare_download()
        first = next(iter(PAYLOADS))
        result = subprocess.run(self.command, cwd=self.project, env=dict(self.env, DISPLACE=first),
                                timeout=10, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(first, result.stderr)
        self.assertIn("retry mise run fetch-models", result.stderr)
        self.assertEqual((self.project / "saved-first").read_bytes(), (ROOT / first).read_bytes())
        self.check_retry(list(PAYLOADS.values()))

    def test_replacement_failure(self):
        move = self.bin / "mv"
        real = move.readlink()
        move.unlink()
        move.write_text(f"""#!/bin/sh
for dest do :; done
if [ "$dest" = "$FAIL_MOVE" ]; then
    echo "$dest" > ../failed-move
    exit 1
fi
exec "{real}" "$@"
""")
        move.chmod(0o700)
        original = self.project
        for index, path in enumerate(PAYLOADS):
            for obstacle in ("directory", "symlink", "move"):
                with self.subTest(path=path, obstacle=obstacle), tempfile.TemporaryDirectory(dir=self.base) as folder:
                    self.project = shutil.copytree(original, Path(folder), dirs_exist_ok=True)
                    self.check_replacement(index, obstacle)
        self.project = original

    def check_replacement(self, index, obstacle):
        self.prepare_download()
        paths = list(PAYLOADS)
        urls = list(PAYLOADS.values())
        path = paths[index]
        dest = self.project / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        env = self.env.copy()
        failed = self.base / "failed-move"
        failed.unlink(missing_ok=True)
        if obstacle == "move":
            shutil.copyfile(ROOT / path, dest)
            env["FAIL_MOVE"] = path
        else:
            if obstacle == "symlink":
                dest.symlink_to(self.project / "target")
            dest.resolve().mkdir()
            (dest / "unrelated").write_bytes(b"keep")
        before = self.snapshot()
        result = subprocess.run(self.command, cwd=self.project, env=env, timeout=10, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(path, result.stderr)
        self.assertIn("retry mise run fetch-models", result.stderr)
        requests = self.requests.read_text().splitlines()
        if obstacle == "move":
            self.assertEqual(failed.read_text().strip(), path)
            self.assertEqual(requests, urls[:index + 1])
        else:
            self.assertRegex(result.stderr.lower(), r"move .*aside")
            self.assertIn(requests, (urls[:index], urls[:index + 1]))
        self.check_preserved(before, paths[:index])
        if obstacle == "symlink":
            self.assertEqual(dest.readlink(), self.project / "target")
        if obstacle != "move":
            dest.rename(self.project / "saved")
        self.check_retry(requests)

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

    def retry_controller(self, action):
        allowed = {url: str(ROOT / path) for path, url in PAYLOADS.items()}
        curl = self.bin / "curl"
        curl.write_text(f"""#!{sys.executable}
import os
allowed = {allowed!r}
if os.environ.get("CURL_HOME"):
    os.environ.update(FAIL=next(iter(allowed)), HOLD="1")
""" + CURL)
        curl.chmod(0o700)
        tools = self.base / "no-curl"
        tools.mkdir()
        for tool in self.bin.iterdir():
            if tool != curl:
                (tools / tool.name).symlink_to(tool)
        controller = self.project / "scripts/check_downloads.py"
        shutil.copy(ROOT / "scripts/check_downloads.py", controller)
        paths = list(PAYLOADS)
        active = self.base / "retry"
        log = self.base / "controller.log"
        timeout = 2 if action == "timeout" else 30
        command = [sys.executable, "-Bu", "-c",
                   f"from scripts import check_downloads as check; check.RETRY_SECONDS={timeout}; check.main()"]
        env = dict(self.env, FAIL=PAYLOADS[paths[2]], HOLD="1", RETRY="1")
        neighbour = subprocess.Popen([sys.executable, "-c", "import signal; signal.pause()"], env=self.env)
        self.addCleanup(neighbour.wait, timeout=3)
        self.addCleanup(neighbour.kill)
        with log.open("w") as output, subprocess.Popen(
            command, cwd=self.project, env=env, stdout=output, stderr=output, start_new_session=True,
        ) as process:
            workers = []
            try:
                deadline = time.monotonic() + 8
                while not active.exists():
                    if process.poll() is not None or time.monotonic() > deadline:
                        self.fail(log.read_text())
                    time.sleep(0.01)
                curl_pid, shell = map(int, active.read_text().split())
                workers.extend(os.pidfd_open(pid) for pid in (curl_pid, shell))
                launcher = int(Path(f"/proc/{shell}/stat").read_text().split()[3])
                self.assertIn(b"partial " + env["FAIL"].encode(), self.snapshot().values())
                if action == "interrupt":
                    process.terminate()
                elif action == "launcher":
                    os.kill(launcher, signal.SIGKILL)
                self.assertNotEqual(process.wait(timeout=8), 0, log.read_text())
                report = log.read_text()
                self.assertIn("Missing curl.", report)
                self.assertIn("No partial files or replacements.", report)
                if action == "timeout":
                    self.assertIn("timed out", report)
                self.assertIsNone(neighbour.poll())
                for pid in (curl_pid, shell, launcher):
                    with self.assertRaises(ProcessLookupError, msg=f"{pid} survived: {report}"):
                        os.kill(pid, 0)
            finally:
                if process.poll() is None:
                    process.kill()
                for fd in workers:
                    try:
                        signal.pidfd_send_signal(fd, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    finally:
                        os.close(fd)
        files = [p for p in (self.project / "models").rglob("*") if p.is_file()]
        self.assertCountEqual(files, [self.project / p for p in paths[:2]])
        for path in paths[:2]:
            self.assertEqual((self.project / path).read_bytes(), (ROOT / path).read_bytes())
        retry = subprocess.run(self.command, cwd=self.project, env=self.env, timeout=10, capture_output=True)
        self.assertEqual(retry.returncode, 0, retry.stderr)
        for path in paths:
            self.assertEqual((self.project / path).read_bytes(), (ROOT / path).read_bytes())

    @unittest.skipUnless(sys.platform == "linux", "Linux verification")
    def test_retry_timeout(self):
        self.retry_controller("timeout")

    @unittest.skipUnless(sys.platform == "linux", "Linux verification")
    def test_retry_interruption(self):
        self.retry_controller("interrupt")

    @unittest.skipUnless(sys.platform == "linux", "Linux verification")
    def test_retry_launcher_exit(self):
        self.retry_controller("launcher")
