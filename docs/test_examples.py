"""Run the examples against the ng on PATH, in a fresh directory outside Git."""

import json
import os
import random
import re
import secrets
import selectors
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
from pathlib import Path

from docs.index_builds import IndexBuilds, prepare_release, printed_block
from docs.index_failures import IndexFailures


DOCS = Path(__file__).parent


def load_tests(loader, tests, pattern):
    seed = int(os.getenv("TEST_SEED") or secrets.randbits(64))
    print(f"TEST_SEED={seed}", file=sys.stderr)
    order = [test for suite in tests for test in suite]
    random.Random(seed).shuffle(order)
    return unittest.TestSuite(order)


def blocks(page, language):
    text = (DOCS / page).read_text()
    return re.findall(r"^```" + language + r"\n(.*?)\n```$", text, re.M | re.S)


class TimedCase(unittest.TestCase):
    def setUp(self):
        # An installed binary can also run the examples outside mise.
        budget = int(os.environ.get("TEST_BUDGET_SECONDS", "300"))
        if budget <= 0:
            self.fail("Expected a positive TEST_BUDGET_SECONDS")

        def expired(signum, frame):
            raise TimeoutError(f"{self.id()} exceeded {budget} seconds")

        previous = signal.signal(signal.SIGALRM, expired)
        self.addCleanup(signal.signal, signal.SIGALRM, previous)
        self.addCleanup(signal.alarm, 0)
        signal.alarm(budget)


class HostCopy:
    """Run the guide with a private PATH. The substitute launcher provides no isolation."""

    def __init__(self, base):
        self.records = base
        self.home = base / "restricted home"
        self.home.mkdir(mode=0o500)
        self.parent = base / "permitted parent"
        self.search = base / "empty directory"
        self.install = base / "selected release"
        for directory in (self.parent, self.search, self.install):
            directory.mkdir(mode=0o700)
        self.ng = self.install / "ng"
        self.launcher = self.install / "nono"
        self.calls = base / "calls"
        self.other = base / "ng"
        self.other.write_text('#!/bin/sh\necho "$0|$PWD|$*" >> "$RECORDS/calls"\n')
        self.other.chmod(0o700)
        for tool in ("cat", "mkdir", "sha256sum"):
            (self.install / tool).symlink_to(shutil.which(tool))
        _, self.identify, *steps, self.verify, self.snapshot, self.compare = blocks(
            "install.md", "sh"
        )
        # Substitute only the reader's parent path. Keep all host steps in page order.
        parent = str(self.parent).replace("'", r"'\''")
        self.launch = "\n".join(steps).replace("/path/to/parent", parent)

    def forward_shell(self):
        # test_offline_host_copy checks every argument up to and after the separator.
        self.launcher.write_text(r"""#!/bin/sh
printf '%s\n' "$@" >> "$RECORDS/arguments"
printf '%s\n' "$XDG_STATE_HOME" >> "$RECORDS/state"
if [ -z "$XDG_STATE_HOME" ]; then
    echo "Cannot write to the default audit directory" >&2
    exit 42
fi
[ -d "$XDG_STATE_HOME" ] || { echo "Missing audit directory" >&2; exit 42; }
while [ "$1" != -- ]; do shift || exit 1; done
shift
exec "$@"
""")
        self.launcher.chmod(0o700)

    def run(self, command, *lines, **settings):
        return subprocess.run(
            ["/bin/sh", "-c", command], cwd=self.search, timeout=30, capture_output=True, text=True,
            env={"PATH": f"{self.install}:{self.records}", "HOME": str(self.home), "NONO_PROFILE": "workspace",
                 "RECORDS": str(self.records), **settings},
            input="\n".join([*lines, "exit", ""]),
        )


class Shop(IndexBuilds, IndexFailures, TimedCase):
    def setUp(self):
        super().setUp()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.shop = base / "shop"
        self.shop.mkdir()
        self.home = base / "home"
        self.home.mkdir()
        binary = shutil.which("ng", path=os.environ.get("PATH_FOR_NG"))
        self.assertIsNotNone(binary, "Build ng and put it on PATH")
        self.env = {
            "HOME": str(self.home),
            "PATH": str(Path(binary).absolute().parent),
        }
        setup, *self.commands = blocks("first-search.md", "sh")
        self.assertTrue(setup.startswith("cat > shop.rs <<'RUST'\n"))
        self.assertTrue(setup.endswith("\nRUST"))
        self.source = setup.split("\n", 1)[1].removesuffix("RUST")
        (self.shop / "shop.rs").write_text(self.source)

    def run_ng(self, command, code=0, *, cwd=None, **settings):
        args = shlex.split(command)
        self.assertEqual(args[0], "ng")
        env = {k: v for k, v in (self.env | settings).items() if v is not None}
        # The automatic builder inherits this descriptor even though it closes
        # standard output. EOF lets us check its effects without racing it.
        read, write = os.pipe()
        with os.fdopen(read, "rb") as done, selectors.DefaultSelector() as ready:
            with os.fdopen(write, "wb"):
                result = subprocess.run(
                    args, cwd=cwd or self.shop, env=env,
                    pass_fds=(write,), capture_output=True, text=True, timeout=10,
                )
            ready.register(done, selectors.EVENT_READ)
            self.assertTrue(ready.select(timeout=10), command)
            self.assertEqual(done.read(1), b"")
        self.assertEqual(result.returncode, code, (command, result.stderr))
        return result

    def printed_stand(self):
        state = self.home / "private state"
        state.mkdir(mode=0o700)
        project = DOCS.resolve().parent
        setup = subprocess.run(
            ["mise", "run", "stand:up"], cwd=project, text=True, capture_output=True, timeout=15,
            env={"HOME": str(self.home), "PATH": os.pathsep.join([str(Path(sys.executable).parent), os.environ["PATH"]]),
                 "STAND_ID": "example", "STAND_STATE": str(state), "STAND_REPO_PLATFORM": str(project),
                 "MISE_TRUSTED_CONFIG_PATHS": str(project), "MISE_OFFLINE": "1",
                 "MISE_AUTO_INSTALL": "0", "MISE_TASK_RUN_AUTO_INSTALL": "0"},
        )
        self.assertEqual(setup.returncode, 0, setup.stderr)
        profile = state / "neo-grep-example"
        env = {"HOME": str(profile / "home"), "TMPDIR": str(profile / "tmp"),
               "PATH": self.env["PATH"] + ":" + os.defpath, "python": sys.executable}
        return profile, env, setup.stdout

    def test_printed_offline_searches(self):
        # Exercise only the commands inside the shell. Isolation needs a host check.
        profile, env, instructions = self.printed_stand()
        search = profile / "search"
        record = prepare_release(profile, env, instructions)
        shutil.copy(record / "identity", record / "checked")
        release = profile / "neo-grep/target/release"
        env.update(PATH=f"{release}:{os.defpath}", host_net="net:[0]")
        block = printed_block(instructions, "OFFLINE")
        result = subprocess.run(["sh", "-ec", block], cwd=search, env=env,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        expected = "".join(text + "\n" for text in blocks("first-search.md", "text"))
        candidate = instructions.splitlines()[0].removeprefix("# ")
        version = self.run_ng("ng --version").stdout
        output, stamp = result.stdout.rstrip("\n").rsplit("\n", 1)
        paths = f"Expected {release}/ng\nSelected {release}/ng\n"
        saved = (record / "offline").read_text()
        self.assertEqual(result.stdout, paths + version + saved)
        self.assertIn("Offline lookup\nExpected STAND/neo-grep/target/release/ng\n"
                      "Selected STAND/neo-grep/target/release/ng\nPaths match\n", saved)
        self.assertTrue(output.endswith(f"{expected}shop.rs: OK\n{candidate}\n{version}".rstrip()))
        self.assertRegex(stamp, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual((search / "shop.rs").read_bytes(), self.source.encode())

    def test_version(self):
        package = tomllib.loads((DOCS.parent / "Cargo.toml").read_text())["package"]
        self.assertEqual(self.run_ng("ng --version").stdout, f"ng {package['version']}\n")

    def test_first_search(self):
        self.assertFalse(self.shop.resolve().is_relative_to(DOCS.resolve().parent))
        source = self.shop / "shop.rs"
        before = source.read_bytes()
        expected = blocks("first-search.md", "text")
        self.assertEqual(len(expected), 3)
        self.assertEqual(
            [self.run_ng(cmd).stdout for cmd in self.commands],
            [block + "\n" for block in expected],
        )
        self.assertEqual(source.read_bytes(), before)
        self.assertFalse(list(self.home.iterdir()))
        readme = blocks("../README.md", "sh")
        self.assertIn(
            blocks("first-search.md", "sh")[0] + "\n" + self.commands[1], readme
        )
        self.assertEqual(blocks("../README.md", "text")[0], expected[1])

    def test_offline_first_search(self):
        host = HostCopy(Path(self.temp.name))
        host.ng.symlink_to(Path(self.env["PATH"]) / "ng")
        host.forward_shell()
        setup = blocks("first-search.md", "sh")[0]
        result = host.run(
            host.identify + "\n" + host.launch,
            host.verify, "pwd", setup, host.snapshot, *self.commands, host.compare,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(host.calls.exists(), "Ran the competing ng")
        identity = f"{host.ng}\n{self.run_ng('ng --version').stdout}"
        expected = "".join(block + "\n" for block in blocks("first-search.md", "text"))
        self.assertEqual(result.stdout, f"{identity}{identity}{host.search}\n{expected}shop.rs: OK\n", result.stderr)
        self.assertEqual((host.search / "shop.rs").read_bytes(), self.source.encode())

    def test_search_variations(self):
        regex, scan, names = blocks("queries.md", "sh")
        self.assertEqual(
            [self.run_ng(cmd).stdout for cmd in (regex, scan, names)],
            [self.run_ng(cmd).stdout for cmd in self.commands],
        )
        self.run_ng(scan.replace("severity: warning", "severity: error"), 1)
        self.run_ng("ng ast scan --rule missing.yml .", 8)
        self.assertIn("query is empty", self.run_ng("ng search '' .", 2).stderr)
        self.assertEqual(self.run_ng("ng search -k 0 payment .", 1).stdout, "")

    def test_machine_output(self):
        page = (DOCS / "commands.md").read_text()
        grep, ast, search = re.findall(r"^\| `(ng [^`]*--json[^`]*)`", page, re.M)
        events = [json.loads(line) for line in self.run_ng(grep).stdout.splitlines()]
        self.assertEqual(
            [event["type"] for event in events], ["begin", "match", "match", "end"]
        )
        match = json.loads(self.run_ng(ast).stdout)
        self.assertEqual(match["metaVariables"]["single"]["A"]["text"], "order")
        self.assertEqual(match["range"]["start"], {"line": 2, "column": 4})
        hit = json.loads(self.run_ng(search).stdout)
        self.assertEqual(
            (hit["path"], hit["start_line"], hit["end_line"]), ("shop.rs", 1, 4)
        )
        self.assertIsInstance(hit["score"], (int, float))

    def test_index_and_edits(self):
        (listing,) = blocks("troubleshooting.md", "sh")
        _, build, _ = blocks("indexes.md", "sh")
        self.assertEqual(self.run_ng(listing).stdout, "./shop.rs\n")
        self.assertIn("index written", self.run_ng(build).stderr)
        query = "ng grep -F 'charge(' ."
        self.assertEqual(self.run_ng(query).stdout.count("charge("), 2)
        (self.shop / "shop.rs").write_text("fn empty() {}\n")
        self.assertEqual(self.run_ng(query, 1).stdout, "")
        (self.shop / ".hidden.rs").write_text(self.source)
        self.run_ng(query, 1)
        self.assertIn(
            ".hidden.rs", self.run_ng("ng grep --hidden -F 'charge(' .").stdout
        )

    def test_private_cache(self):
        setup, build, switches = blocks("indexes.md", "sh")
        self.assertEqual(build, "ng index .")
        self.assertEqual(switches.splitlines(), [
            "NG_AUTO_INDEX=0 NG_TRACE=0 ng grep -F 'charge(' .",
            "NG_NO_INDEX=0 NG_TRACE= ng grep -F 'charge(' .",
        ])
        cache = self.home / "ng-cache"

        def snapshot():
            return {p: p.stat().st_ctime_ns for p in [self.shop, *self.shop.rglob("*")]}

        before = snapshot()
        result = subprocess.run(
            ["sh", "-ec", "\n".join([setup, build, switches])],
            cwd=self.shop, env={**self.env, "PATH": self.env["PATH"] + ":" + os.defpath,
                                 "XDG_CACHE_HOME": "unused"},
            timeout=10, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(cache.stat().st_mode & 0o777, 0o700)
        self.assertEqual(sorted(p.suffix for p in cache.iterdir()), [".idx", ".lock", ".sem"])
        self.assertIn(f"index written to {cache}/", result.stderr)
        self.assertIn(f"semantic index written to {cache}/", result.stderr)
        self.assertEqual(result.stdout.count("charge("), 4)
        _, first, second = result.stderr.split("ng trace: start:")
        self.assertIn("ng trace: index open:", first)
        self.assertNotIn("ng trace: index open:", second)
        self.assertIn("ng trace: walk and search:", second)
        self.assertEqual(snapshot(), before)
        self.assertEqual((self.shop / "shop.rs").read_text(), self.source)

    def age_shop(self):
        # Avoid the index's guard against ignore rules changed in the same clock tick.
        for path in [self.shop, *self.shop.rglob("*")]:
            os.utime(path, (1, 1))
        time.sleep(0.05)

    def test_cache_locations(self):
        for subdir in (False, True):
            for setting, location in [
                ({"NG_INDEX_DIR": "", "XDG_CACHE_HOME": "unused"}, ""),
                ({"XDG_CACHE_HOME": ""}, "neo-grep"),
                ({}, None),
                ({"HOME": None}, ".cache/neo-grep"),
                ({"HOME": ""}, ".cache/neo-grep"),
                ({"HOME": "0"}, "0/.cache/neo-grep"),
                ({"NG_INDEX_DIR": "0"}, "0"),
                ({"XDG_CACHE_HOME": "0"}, "0/neo-grep"),
            ]:
                for first in ("ng index .", "ng grep charge .", "ng search charge ."):
                    with self.subTest(subdir=subdir, setting=setting, first=first):
                        self.check_location(subdir, setting, location, first)

    def check_location(self, subdir, setting, location, first):
        with tempfile.TemporaryDirectory(dir=self.shop) as base:
            root = Path(base) / "repo"
            (root / ".git").mkdir(parents=True)
            cwd = root / "src" if subdir else root
            cwd.mkdir(exist_ok=True)
            (cwd / "shop.rs").write_text(self.source)
            # Use a separate home so that previous runs cannot supply a cache.
            home = Path(base) / "home"
            home.mkdir()
            cache = home / ".cache/neo-grep" if location is None else cwd / location
            index_dir = root if location == "" else cache
            env = {"HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config"), "NG_TRACE": "1", **setting}
            self.run_ng(first, cwd=cwd, **env)
            files = [p for top in (root, home) for p in top.rglob("*") if p.is_file()]
            (index,) = [p for p in files if p.suffix == ".idx"]
            self.assertEqual(index.parent, index_dir)
            self.assertEqual([p for p in files if p.suffix == ".lock"], [cache / (index.stem + ".lock")])
            semantic = [p for p in files if p.suffix == ".sem"]
            self.assertEqual([p.parent for p in semantic], [] if first.startswith("ng grep") else [index_dir])
            for path in [index, *semantic]:
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            old = index.stat()
            later = self.run_ng("ng grep charge .", cwd=cwd, **env)
            self.assertIn("shop.rs:3:", later.stdout)
            if cache != index_dir:
                self.assertNotIn("ng trace: index open:", later.stderr)
                self.assertNotEqual(index.stat().st_ino, old.st_ino)
            else:
                self.assertIn("ng trace: index open:", later.stderr)

    def test_semantic_only_from_subdirectory(self):
        (self.shop / ".git").mkdir()
        cwd = self.shop / "src"
        cwd.mkdir()
        (cwd / "shop.rs").write_text(self.source)
        self.run_ng("ng index --only semantic .", cwd=cwd, NG_INDEX_DIR="")
        self.assertEqual(sorted(p.suffix for p in cwd.iterdir()), [".lock", ".rs", ".sem"])
        self.assertFalse(list(self.shop.glob("*.sem")))

    def test_build_switches(self):
        (self.shop / ".git").mkdir()
        self.age_shop()
        for value in ("", "0", "false"):
            with self.subTest(value=value):
                cache = self.home / ("auto-" + value)
                settings = dict(NG_INDEX_DIR=str(cache), NG_AUTO_INDEX=value)
                query = "ng grep charge ."
                self.assertEqual(self.run_ng(query, **settings).stderr, "")
                self.assertEqual(cache.exists(), value != "0")
                if value == "0":
                    self.run_ng("ng index .", NG_NO_INDEX=value, **settings)
                traced = dict(settings, NG_TRACE=value)
                self.assertIn("ng trace: candidates:", self.run_ng(query, **traced).stderr)
                if value == "0":
                    semantic = "ng search charge ."
                    stored = self.run_ng(semantic, **traced)
                    self.assertIn("read the semantic index", stored.stderr)
                    memory = self.run_ng(semantic, NG_NO_INDEX=value, **traced)
                    self.assertNotIn("read the semantic index", memory.stderr)
                    self.assertEqual(memory.stdout, stored.stdout)
                skipped = self.run_ng(query, NG_NO_INDEX=value, **traced)
                self.assertIn("ng trace: walk and search:", skipped.stderr)
                ast = "ng ast -l rust -p 'charge($A)' ."
                normal = self.run_ng(ast, **traced)
                self.assertIn("ng trace: candidates:", normal.stderr)
                walked = self.run_ng(ast, NG_NO_PREFILTER=value, **traced)
                self.assertNotIn("ng trace: index open:", walked.stderr)
                self.assertEqual(walked.stdout, normal.stdout)
                other = self.home / ("skip-" + value)
                for cmd in (query, "ng search charge ."):
                    self.run_ng(cmd, NG_INDEX_DIR=str(other), NG_NO_INDEX=value)
                    self.assertFalse(other.exists())

    def test_split_switch(self):
        (self.shop / "big").write_text("line\n" * 250_000 + "charge\n")
        query = "ng grep -j2 charge big"
        split = self.run_ng(query, NG_TRACE="1")
        self.assertIn("search in pieces", split.stderr)
        for value in ("", "0"):
            whole = self.run_ng(query, NG_TRACE="1", NG_NO_SPLIT=value)
            self.assertNotIn("search in pieces", whole.stderr)
            self.assertEqual(whole.stdout, split.stdout)

    def test_documented_settings(self):
        source = DOCS.parent / "src"
        names = set()
        for file in source.rglob("*.rs"):
            runtime = file.read_text().split("#[cfg(test)]\nmod tests")[0]
            if file.name != "reference.rs":
                names.update(re.findall(r'env::var_os\("(NG_[A-Z_]+)"\)', runtime))
        self.assertIn("NG_AUTO_INDEX", names)
        settings = (DOCS / "indexes.md").read_text()
        settings = re.sub(r"^### `(\w+)`$", r"### \1", settings, flags=re.M)
        entries = dict(re.findall(r"^### (\w+)\n(.*?)(?=^### |\Z)", settings, re.M | re.S))
        self.assertEqual(names | {"HOME", "XDG_CACHE_HOME"}, entries.keys())
        for name, entry in entries.items():
            with self.subTest(name=name):
                self.assertIn("empty", entry)
                self.assertIn("`0`", entry)
        readme = (DOCS.parent / "README.md").read_text()
        self.assertEqual(names, set(re.findall(r"^\| `(NG_\w+)", readme, re.M)))

    def test_agent(self):
        config, params, cancel = map(json.loads, blocks("agents.md", "json"))
        self.assertEqual(cancel, {
            "jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 7},
        })
        (overview,) = blocks("../README.md", "json")
        self.assertEqual(json.loads(overview), config)
        server = config["mcpServers"]["ng"]
        args = [server["command"], *server["args"]]
        self.assertEqual(args, ["ng", "mcp"])
        with subprocess.Popen(
            args,
            cwd=self.shop,
            env=self.env,
            text=True,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as proc:
            try:
                with selectors.DefaultSelector() as ready:
                    ready.register(proc.stdout, selectors.EVENT_READ)
                    for number, method, data in [(1, "tools/list", {}), (7, "tools/call", params)]:
                        request = dict(
                            jsonrpc="2.0", id=number, method=method, params=data
                        )
                        print(json.dumps(request), file=proc.stdin, flush=True)
                        self.assertTrue(ready.select(timeout=10), method)
                        reply = json.loads(proc.stdout.readline())
                        self.assertEqual(reply["id"], number)
                        result = reply["result"]
                        if method == "tools/list":
                            self.assertEqual(
                                [item["name"] for item in result["tools"]],
                                ["search", "grep", "ast"],
                            )
                            readme = (DOCS.parent / "README.md").read_text()
                            for tool in result["tools"]:
                                name, schema = tool["name"], tool["inputSchema"]
                                params_line = next(
                                    line for line in readme.splitlines()
                                    if line.startswith(f"| `{name}` |")
                                )
                                names = re.findall(r"`(\w+)`", params_line.split("|")[2])
                                self.assertEqual(names, list(schema["properties"]))
                                self.assertEqual(names[:1], schema["required"])
                                self.assertEqual(schema["type"], "object")
                                self.assertIs(schema["additionalProperties"], False)
                                for key, field in schema["properties"].items():
                                    if key in {"context", "k", "max_results"}:
                                        self.assertEqual(field["type"], "integer")
                                        self.assertEqual(field["minimum"], 0)
                                    elif key in {"query", "names", "path", "pattern", "glob", "type", "lang"}:
                                        self.assertEqual(field["type"], "string")
                                    else:
                                        self.assertEqual(field["type"], "boolean")
                        else:
                            self.assertIs(result["isError"], False)
                            self.assertIn(
                                "shop.rs:3:5: charge(order)",
                                result["content"][0]["text"],
                            )
                # The result already arrived. A late cancellation has no reply of its own.
                print(json.dumps(cancel), file=proc.stdin)
                proc.stdin.close()
                self.assertEqual(proc.wait(timeout=10), 0, proc.stderr.read())
                self.assertEqual(proc.stdout.read(), "")
            finally:
                if proc.poll() is None:
                    proc.kill()
