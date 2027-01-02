"""Run the benchmark clients against a foreground substitute with a shared default port."""

import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

from docs.test_examples import TimedCase
from scripts.test_stages import EXPERIMENTS


ZG = r'''
import json, os, signal, socket, sys
from pathlib import Path

home = Path(os.environ["ZVEC_GREP_HOME"])
record = home / "daemon/instance.lock"
fault = os.getenv("FAULT")
shared = os.environ["SHARED"]
log = Path(os.environ["LOG"])
def note(event):
    with log.open("a") as out:
        print(event, os.getpid(), home, file=out)
if "--server" in sys.argv:
    action = sys.argv[2]
    note(action)
    if action == "on":
        sys.exit(0)
    if action != "run":
        sys.exit(2)
    address = sys.argv[sys.argv.index("--listen")+1]
    host, port = address.split(":")
    sock = socket.socket()
    if fault != "pretend":
        sock.bind((host, int(shared.split(":")[1] if fault == "busy" else port)))
        sock.listen()
    target = shared if fault == "route" else address
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(9 if fault == "stop" else 0))
    record.parent.mkdir()
    record.write_text(json.dumps(dict(pid=os.getpid(), listen=address, ready=True,
                                     serverUrl="http://"+target+"/mcp", instanceToken="one")))
    if fault == "pretend":
        signal.pause()
    while True:
        conn, _ = sock.accept()
        with conn:
            data = conn.recv(4096)
            if data.startswith(b"GET /healthz"):
                conn.sendall(b"HTTP/1.0 200 OK\r\n\r\n")
            else:
                note("answer")
                conn.sendall(b"#1 owned:1\n")
                if fault == "loss":
                    sys.exit(0)
else:
    note(os.environ["ZVEC_GREP_MODE"])
    if os.environ["ZVEC_GREP_MODE"] == "direct":
        print("#1 direct:1")
        sys.exit()
    url = json.loads(record.read_text())["serverUrl"].split("/")[2] if record.exists() else shared
    host, port = url.split(":")
    with socket.create_connection((host, int(port)), 2) as client:
        client.sendall(b"query")
        print(client.recv(1024).decode())
    if fault == "client" or (fault == "second" and sys.argv[-1] == "question"):
        sys.exit(3)
'''
T3 = '''
import t3
with t3.ADAPTERS["zvec-grep"]() as search:
    print(search(t3.FAIR, "question", 10), flush=True)
    print("peak", search.rss_mb(), flush=True)
'''
NEIGHBOR = '''
import socket, sys
s = socket.socket()
s.bind(("127.0.0.1", 0))
s.listen()
print("127.0.0.1:%s" % s.getsockname()[1], flush=True)
while True:
    c, _ = s.accept()
    with c:
        c.recv(1024)
        print("neighbor queried", file=sys.stderr, flush=True)
        c.sendall(b"#1 plausible:1\\n")
'''


class Daemon(TimedCase):
    def setUp(self):
        super().setUp()
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for folder in ("bench", "021-heldout-sets", "029-search-cost", "030-resident-mode", "032-resident-speed",
                       "047-final-measurement", "049-final-measurement-2"):
            (self.root / folder).mkdir()
            for path in (EXPERIMENTS / folder).glob("*.py"):
                shutil.copy(path, self.root / folder)
        (self.root / "_data/t3code-zg").mkdir(parents=True)
        self.log = self.root / "log"
        exe = self.root / "_data/zg-install/node_modules/.bin/zg"
        exe.parent.mkdir(parents=True)
        exe.write_text(f"#!{sys.executable}\n" + ZG)
        exe.chmod(0o700)
        self.env = dict(PATH=f"{self.root}:{os.environ['PATH']}", HOME=str(self.root), LOG=str(self.log),
                        PYTHONPATH=str(self.root / "029-search-cost"), TMPDIR=str(self.root))
        self.events = self.enterContext(tempfile.TemporaryFile())
        self.neighbor = self.enterContext(subprocess.Popen(
            [sys.executable, "-c", NEIGHBOR], env=self.env, stdout=subprocess.PIPE, stderr=self.events, text=True))
        self.addCleanup(self.neighbor.kill)
        self.env["SHARED"] = self.neighbor.stdout.readline().strip()
        self.env["ZVEC_GREP_HOME"] = str(self.root / "neighbor")
        self.env["ZVEC_GREP_SERVER_URL"] = "http://" + self.env["SHARED"] + "/mcp"
        self.assertTrue(self.env["SHARED"])

    def invoke(self, code, fault=""):
        self.log.write_text("")
        with subprocess.Popen([sys.executable, "-B", "-c", code], cwd=self.root / "bench",
                              env=self.env | {"FAULT": fault}, start_new_session=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
            try:
                out, err = process.communicate(timeout=10)
            except BaseException:
                os.killpg(process.pid, signal.SIGKILL)
                raise
            result = subprocess.CompletedProcess(process.args, process.returncode, out, err)
        self.assertEqual(result.returncode == 0, not fault, result.stdout + result.stderr)
        self.assertIsNone(self.neighbor.poll())
        self.assertFalse((self.root / "neighbor").exists())
        self.assertEqual(self.events.tell(), 0, "contacted the other job")
        lines = [line.split(maxsplit=2) for line in self.log.read_text().splitlines()]
        for action, pid, home in lines:
            self.assertNotIn(action, ("on", "off"))
            if action == "run":
                self.assertFalse(Path(f"/proc/{pid}").exists())
                self.assertFalse(Path(home).exists())
        return result, lines

    def test_shared_address(self):
        for fault in ("busy", "pretend", "route"):
            with self.subTest(fault=fault):
                result, lines = self.invoke(T3, fault)
                self.assertIn("retry", result.stderr)
                self.assertEqual([row[0] for row in lines], ["run"])
                self.assertFalse(result.stdout)

    def test_owned_server(self):
        homes = set()
        for fault in ("loss", "client", "stop", ""):
            with self.subTest(fault=fault):
                result, lines = self.invoke(T3, fault)
                self.assertEqual([row[0] for row in lines], ["run", "server", "answer"])
                self.assertEqual(lines[0][1], lines[2][1])
                self.assertEqual(len({row[2] for row in lines}), 1)
                homes.add(lines[0][2])
                if not fault:
                    self.assertIn("owned", result.stdout)
                    self.assertGreater(float(result.stdout.split("peak ")[1]), 0)
                elif fault == "stop":
                    self.assertIn("shutdown", result.stderr)
        self.assertEqual(len(homes), 4)

    def test_t3_command(self):
        git = self.root / "git"
        git.write_text("#!/bin/sh\necho 1b86da638c65818b59a5c166a7cd374294b442cd\n")
        git.chmod(0o700)
        questions = self.root / "005-t3code-evalset/queries.jsonl"
        questions.parent.mkdir()
        target = dict(path="owned", start_line=1, end_line=1, grade=2)
        questions.write_text(json.dumps(dict(id="a", query="question", relevant=[target]) | {"class": "test"}))
        code = """
import t3, sys
sys.argv = ['t3.py', 'run', 'zvec-grep-short', '--out', 'result.json']
t3.main()
"""
        path = self.root / "bench/result.json"
        for fault in ("route", "second", "stop"):
            self.invoke(code, fault)
            self.assertFalse(path.exists())
        self.invoke(code)
        report = json.loads(path.read_text())
        self.assertGreater(report["cost"]["peak_rss_mb"], 0)
        self.assertEqual(report["queries"][0]["hits"][0]["path"], "owned")

    def test_direct(self):
        result, lines = self.invoke("""
import bench
search = bench._zvec("full", lambda repo: repo, "direct")
print(search(bench.HERE, "query", 10))
""")
        self.assertIn("direct", result.stdout)
        self.assertEqual([row[0] for row in lines], ["direct"])

    def test_resident_jobs(self):
        # Keep the stage loops, the CLI, wait4, /proc, and real pipes.
        # Give the drivers one question and advance their idle periods.
        for folder in ("_cache/029/trees/t3code-main", "_cache/029/trees/galaxy-main", "_cache/029/trees/galaxy-zg"):
            (self.root / folder).mkdir(parents=True)
        for name in (".local/bin/semble", "_cache/029/ng", "_cache/030/ng", "_cache/030/ng-main", "_cache/032/ng",
                     "_cache/032/ng-main", "_cache/047r/ng", "_cache/049/ng"):
            exe = self.root / name
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.write_text(f"#!{sys.executable}\n" + """
import sys
if "mcp" in sys.argv:
    for line in sys.stdin:
        print('{"result":{"isError":false,"content":[{"text":"ok"}]}}', flush=True)
""")
            exe.chmod(0o700)
        setup = """
import cost, sys, os, runpy, types, time
sys.path.insert(0, str(cost.EXP / '030-resident-mode'))
cost.time = types.SimpleNamespace(**(vars(time) | dict(sleep=lambda _: None)))
cost.queries = lambda repo: ['question']
cost.SEMBLE_SERVER = 'import sys; print("ready", flush=True)\\nfor line in sys.stdin: print("[1,2]", flush=True)'
import resident
resident.time = cost.time
resident.SEMBLE_SERVER = cost.SEMBLE_SERVER.replace('[1,2]', '[1,2,true]')
os.environ['SEMANTIC_WORK'] = str(cost.WORK)
sys.argv = ['driver', 'pause', 'galaxy']
"""
        for driver in ("029-search-cost/checks.py", "029-search-cost/cost.py", "030-resident-mode/resident.py",
                       "032-resident-speed/speed.py", "047-final-measurement/semantic.py", "049-final-measurement-2/semantic.py"):
            with self.subTest(driver=driver):
                action = f"runpy.run_path(str(cost.EXP / '{driver}'))"
                if driver.endswith("checks.py"):
                    action = "import checks; checks.time = cost.time; checks.main()"
                elif driver.endswith("cost.py"):
                    action = "cost.private_run(lambda: cost.stage_resident('galaxy'))()"
                else:
                    action += "\ncost.private_run(lambda: resident.stage_pause('galaxy'))()"
                if "measurement" in driver:
                    cache = self.root / "_cache" / ("047r" if "047" in driver else "049")
                    (cache / "bin").mkdir()
                    (cache / "bin/spawn").write_text("#!/bin/sh\necho 1 2 3 0\n")
                    (cache / "bin/spawn").chmod(0o700)
                _, lines = self.invoke(setup + action)
                pid, = [pid for event, pid, _ in lines if event == "run"]
                self.assertEqual({p for event, p, _ in lines if event == "answer"}, {pid})

    def test_edit_failure_restores_each_tree(self):
        for name in ("git", "pgrep", "_cache/029/ng", ".local/bin/semble"):
            exe = self.root / name
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.write_text("#!/bin/sh\necho base\n")
            exe.chmod(0o700)
        paths = [self.root / f"_cache/029/trees/galaxy-{suffix}/lib/galaxy/security/vault.py"
                 for suffix in ("main", "zg")]
        for path, content in zip(paths, ["main copy", "zg copy"], strict=True):
            path.parent.mkdir(parents=True)
            path.write_text(content)
        code = """
import cost
cost.private_run(lambda: cost.stage_edit('galaxy'))()
"""
        result, lines = self.invoke(code, "client")
        self.assertIn("RuntimeError", result.stderr)
        self.assertIn("answer", [row[0] for row in lines])
        self.assertEqual([path.read_text() for path in paths], ["main copy", "zg copy"])

    def test_partial_start(self):
        # Fail a companion after zg starts and make another cleanup fail.
        code = """
import cost, subprocess, sys
with cost.daemon.managed() as stack:
    stack.enter_context(cost.server())
    child = subprocess.Popen([sys.executable, "-c", "import signal; signal.pause()"])
    stack.callback(cost.daemon.stop, child)
    stack.callback(int, "companion cleanup")
    raise RuntimeError("partial start")
"""
        result, _ = self.invoke(code, "partial")
        self.assertIn("partial start", result.stderr)
        self.assertIn("companion cleanup", result.stderr)

    def test_interruption(self):
        for failure in ("interrupt", "cleanup"):
            code = """
import cost, os, signal
with cost.server() as server:
    if os.environ['FAULT'] == 'interrupt':
        os.kill(os.getpid(), signal.SIGTERM)
    raise RuntimeError('companion cleanup failed')
"""
            result, _ = self.invoke(code, failure)
            self.assertIn("Interrupted" if failure == "interrupt" else "companion cleanup failed", result.stderr)
