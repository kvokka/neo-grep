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
import unittest
from pathlib import Path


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


class Shop(TimedCase):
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

    def run_ng(self, command, code=0):
        args = shlex.split(command)
        self.assertEqual(args[0], "ng")
        result = subprocess.run(
            args,
            cwd=self.shop,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, code, (command, result.stderr))
        return result

    def test_first_search(self):
        expected = blocks("first-search.md", "text")
        self.assertEqual(len(expected), 3)
        self.assertEqual(
            [self.run_ng(cmd).stdout.rstrip("\n") for cmd in self.commands], expected
        )
        self.assertEqual((self.shop / "shop.rs").read_text(), self.source)
        self.assertFalse(list(self.home.iterdir()))
        readme = blocks("../README.md", "sh")
        self.assertIn(
            blocks("first-search.md", "sh")[0] + "\n" + self.commands[1], readme
        )
        self.assertEqual(blocks("../README.md", "text")[0], expected[1])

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
        (build,) = blocks("indexes.md", "sh")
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

    def test_documented_settings(self):
        source = DOCS.parent / "src"
        names = set()
        for file in source.rglob("*.rs"):
            runtime = file.read_text().split("#[cfg(test)]\nmod tests")[0]
            if file.name != "reference.rs":
                names.update(re.findall(r'env::var_os\("(NG_[A-Z_]+)"\)', runtime))
        self.assertIn("NG_AUTO_INDEX", names)
        settings = (DOCS / "indexes.md").read_text()
        self.assertEqual(names, set(re.findall(r"^### (NG_\w+)", settings, re.M)))
        readme = (DOCS.parent / "README.md").read_text()
        self.assertEqual(names, set(re.findall(r"^\| `(NG_\w+)", readme, re.M)))

    def test_agent(self):
        config, params = map(json.loads, blocks("agents.md", "json"))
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
                    for number, (method, data) in enumerate(
                        [("tools/list", {}), ("tools/call", params)]
                    ):
                        request = dict(
                            jsonrpc="2.0", id=number, method=method, params=data
                        )
                        print(json.dumps(request), file=proc.stdin, flush=True)
                        self.assertTrue(ready.select(timeout=10), method)
                        result = json.loads(proc.stdout.readline())["result"]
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
                        else:
                            self.assertIn(
                                "shop.rs:3:5: charge(order)",
                                result["content"][0]["text"],
                            )
                proc.stdin.close()
                self.assertEqual(proc.wait(timeout=10), 0, proc.stderr.read())
            finally:
                if proc.poll() is None:
                    proc.kill()
