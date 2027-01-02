"""Stage each input alone. Let hk select the tasks, then run the affected test."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from docs.test_examples import TimedCase

ROOT = Path(__file__).resolve().parents[1]


class Hooks(TimedCase):
    def test_staged_inputs(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        env = dict(HOME=str(root), PATH=f"{root}:{os.environ['PATH']}", MISE_TRUSTED_CONFIG_PATHS=str(root))

        def run(*cmd):
            return subprocess.run(cmd, cwd=root, env=env, timeout=25, capture_output=True, text=True)

        def git(*args):
            result = run("git", *args)
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout

        git("init", "-q")
        for pattern in ("hk.pkl", "scripts/*.py", "docs/*.py", "docs/check.sh", "docs/site.toml",
                        "engineering/docs/index-and-installation-checks.md", "experiments/019*/*.py", "experiments/003*/run.sh",
                        "experiments/bench/*.py", "experiments/021*/*.py", "experiments/047*/*.py"):
            for source in ROOT.glob(pattern):
                dest = root / source.relative_to(ROOT)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(source, dest)
        # Keep the normal pre-commit selection, without recursing into
        # this test or building Rust in the disposable repository.
        for name, script in {
            "check-file-lines": "exit 0", "check-markers": "exit 0",
            "mise": """
echo "$*" >> calls
case "$*" in
    'run test:checks'|'run check') exec python -B -m unittest scripts.test_checks -k "$CASE" ;;
    'run test:examples'|'run test -- '*) exit 0 ;;
    *) exit 9 ;;
esac
""",
        }.items():
            path = root / name
            path.write_text("#!/bin/sh\n" + script + "\n")
            path.chmod(0o700)
        cases = [
            ("experiments/019-recipe-port/compare.py", "test_incomplete_export"),
            ("experiments/019-recipe-port/interval.py", "test_independent_exports"),
            ("experiments/047-final-measurement/measure.py", "test_missing_input"),
            ("experiments/bench/bench.py", "test_incomplete_export"),
            ("experiments/bench/t3.py", "test_incomplete_export"),
            ("experiments/021-heldout-sets/repos.py", "test_incomplete_export"),
            ("docs/index_builds.py", "test_saved_installation_bytes"),
            ("docs/index_failures.py", "test_saved_installation_bytes"),
            ("engineering/docs/index-and-installation-checks.md", "test_saved_installation_bytes"),
        ]
        for name, case in cases:
            with self.subTest(name=name):
                git("read-tree", "--empty")
                env["CASE"] = case
                path = root / name
                original = path.read_text()
                if name.endswith(".md"):
                    broken = original.replace("lines[2:165]", "lines[2:164]")
                    reason = "AssertionError"
                else:
                    broken = 'raise RuntimeError("broken staged input")\n' + original
                    reason = "broken staged input"
                for content in (broken, original + "\n# Valid change\n"):
                    path.write_text(content)
                    git("add", name)
                    self.assertEqual(git("diff", "--cached", "--name-only").strip(), name)
                    calls = root / "calls"
                    calls.write_text("")
                    result = run("hk", "run", "pre-commit")
                    log = result.stdout + result.stderr
                    self.assertIn("run test:checks", calls.read_text().splitlines(), log)
                    if content == broken:
                        self.assertNotEqual(result.returncode, 0, log)
                        self.assertIn(reason, log)
                    else:
                        self.assertEqual(result.returncode, 0, log)
                path.write_text(original)
