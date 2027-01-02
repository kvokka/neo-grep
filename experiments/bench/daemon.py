"""Own one foreground zg v0.3.1. Its CLI takes the query URL from the home record.

See zg-daemon/src/{controller,lib}.rs (server_status and admin_url). The
health address and the query URL are separate fields. Check both against
the listening socket held by our unreaped child, including around calls.
"""

from contextlib import contextmanager, ExitStack
import http.client
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import tempfile
import time


def environment(home, models, mode):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ZVEC_GREP_")}
    return env | dict(HOME=home, ZVEC_GREP_HOME=home, ZVEC_GREP_MODEL_CACHE=str(models), ZVEC_GREP_MODE=mode)


def interrupted(signum, _frame):
    raise SystemExit(f"Interrupted by signal {signum}")


@contextmanager
def managed():
    with ExitStack() as stack:
        for sig in (signal.SIGHUP, signal.SIGTERM):
            stack.callback(signal.signal, sig, signal.signal(sig, interrupted))
        yield stack


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
            raise RuntimeError("Server shutdown timed out, killed the child") from None
        if process.returncode not in (0, -signal.SIGTERM):
            raise RuntimeError(f"Server shutdown failed ({process.returncode})")


def listener(pid, port):
    # One IPv4 loopback listener. Reject SO_REUSEPORT and wildcard binds.
    sockets = []
    for line in Path("/proc/net/tcp").read_text().splitlines()[1:]:
        fields = line.split()
        host, number = fields[1].split(":")
        if fields[3] == "0A" and int(number, 16) == port and host in ("0100007F", "00000000"):
            sockets.append((host, fields[9]))
    if len(sockets) == 1 and sockets[0][0] == "0100007F":
        inode = sockets[0][1]
        for fd in Path(f"/proc/{pid}/fd").iterdir():
            try:
                if os.readlink(fd) == f"socket:[{inode}]":
                    return inode
            except FileNotFoundError:
                continue
    raise RuntimeError(f"Cannot attribute 127.0.0.1:{port} to zg, leave other jobs running and retry")


class Server:
    def __init__(self, process, env, port):
        self.process, self.env, self.port = process, env, port
        self.record = Path(env["ZVEC_GREP_HOME"]) / "daemon/instance.lock"
        self.identity = None

    def verify(self, starting=False):
        address = f"127.0.0.1:{self.port}"
        if self.process.poll() is not None:
            raise RuntimeError(f"zg exited ({self.process.returncode}) at {address}, leave other jobs running and retry")
        try:
            record = json.loads(self.record.read_bytes())
        except (FileNotFoundError, json.JSONDecodeError):
            if starting:
                return False
            raise RuntimeError("Lost zg record, retry the run") from None
        if starting and record.get("ready") is False:
            return False
        if (record.get("pid") != self.process.pid or record.get("ready") is not True
                or record.get("listen") != address or record.get("serverUrl") != f"http://{address}/mcp"
                or not record.get("instanceToken")):
            raise RuntimeError("Unexpected zg owner or client endpoint, leave other jobs running and retry")
        identity = record["instanceToken"], listener(self.process.pid, self.port)
        if self.identity is not None and self.identity != identity:
            raise RuntimeError("zg listener changed, retry the run")
        self.identity = identity
        return True

    def ready(self):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if self.verify(starting=True):
                connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2)
                try:
                    connection.request("GET", "/healthz")
                    if connection.getresponse().status == 200:
                        self.verify()
                        return
                finally:
                    connection.close()
            time.sleep(0.02)
        raise RuntimeError("zg readiness timed out, leave other jobs running and retry")

    def sample(self, read):
        self.verify()
        value = read(self.process.pid)
        self.verify()
        return value

    def query(self, run, cmd, cwd, **kwargs):
        self.verify()
        value = run(cmd, cwd, env=self.env, **kwargs)
        self.verify()
        return value


@contextmanager
def server(exe, models):
    # ListenAddress rejects port zero. Let the child bind once and fail
    # on a collision, without probing or stopping a previous occupant.
    port = 49152 + secrets.randbelow(16384)
    with managed() as stack:
        home = stack.enter_context(tempfile.TemporaryDirectory(prefix="zg-"))
        env = environment(home, models, "server")
        process = subprocess.Popen([exe, "--server", "run", "--listen", f"127.0.0.1:{port}"],
                                   env=env, cwd=home, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        stack.callback(stop, process)
        owned = Server(process, env, port)
        owned.ready()
        yield owned
        owned.verify()


@contextmanager
def deadline():
    def expired(*_):
        raise TimeoutError("Benchmark child timed out")

    previous = signal.signal(signal.SIGALRM, expired)
    signal.alarm(180)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def line(process):
    with deadline():
        return process.stdout.readline()
