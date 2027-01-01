"""Run the Rust tests in a reproducible shuffled order under the owner's time limit."""

import json
import os
from pathlib import Path
import random
import secrets
import subprocess
import sys
import tempfile


def configuration(budget, seed, args):
    result = subprocess.run(
        ["cargo", "nextest", "list", "--message-format", "json", *args],
        check=True, stdout=subprocess.PIPE,
    )
    suites = json.loads(result.stdout)["rust-suites"]
    tests = [
        f"binary_id(={binary}) & test(={name})"
        for binary, suite in suites.items()
        for name in suite["testcases"]
    ]
    random.Random(seed).shuffle(tests)
    yield "[profile.default]"
    yield f'slow-timeout = {{ period = "{budget}s", terminate-after = 1 }}'
    # Nextest schedules higher priorities first. It accepts -100 through 100.
    for position, test in enumerate(tests):
        yield "[[profile.default.overrides]]"
        yield f"filter = {json.dumps(test)}"
        yield f"priority = {100 - position * 201 // len(tests)}"


def main():
    # Only the reference generator may tell the export test where to write.
    os.environ.pop("NG_REFERENCE_DIR", None)
    budget = int(os.environ["TEST_BUDGET_SECONDS"])
    if budget <= 0:
        sys.exit("Expected a positive TEST_BUDGET_SECONDS")
    # Resolve real executables before the tests replace HOME. A mise shim
    # would look up the project's trust settings in the empty test home.
    paths = []
    for tool in ("rg", "ast-grep", "python"):
        path = subprocess.check_output(["mise", "which", tool], text=True).strip()
        subprocess.run([path, "--version"], check=True)
        paths.append(str(Path(path).parent))
    os.environ["PATH_FOR_TESTS"] = os.pathsep.join([*paths, os.environ["PATH"]])
    seed = int(os.getenv("TEST_SEED") or secrets.randbits(64))
    print(f"TEST_SEED={seed}", flush=True)
    args = ["--locked", "--workspace", *sys.argv[1:]]
    with tempfile.TemporaryDirectory() as folder:
        config = Path(folder) / "nextest.toml"
        config.write_text("\n".join(configuration(budget, seed, args)) + "\n")
        return subprocess.call(["cargo", "nextest", "run", "--config-file", config, "--no-fail-fast", *args])


if __name__ == "__main__":
    sys.exit(main())
