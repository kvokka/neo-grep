"""Exercise project checks on disposable inputs, without building the site or contacting services."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib

from docs.test_examples import TimedCase, load_tests


ROOT = Path(__file__).resolve().parents[1]


class Checks(TimedCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.docs = self.root / "docs"
        self.site = self.docs / ".vitepress/dist"
        self.site.mkdir(parents=True)
        for name in ("check.sh", "site.toml"):
            shutil.copy(ROOT / "docs" / name, self.docs)
        self.program("docs/site.sh", "exit 0")

    def program(self, name, body):
        path = self.root / name
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o700)

    def invoke(self, *args):
        env = {
            "HOME": str(self.root),
            "MISE_TRUSTED_CONFIG_PATHS": str(self.root),
            "PATH": os.pathsep.join([str(self.root), os.environ["PATH"]]),
        }
        return subprocess.run(
            args, cwd=self.root, env=env, timeout=20, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )

    def test_independent_docs(self):
        shutil.copy(ROOT / "tasks.toml", self.root)
        (self.root / "mise.toml").write_text('[task_config]\nincludes = ["tasks.toml"]\n')
        self.program("docs/site.sh", "echo failed-build >&2; exit 1")
        for name in ("cargo", "python", "check-docs"):
            self.program(name, f'echo "{name} $*" >> calls')
        result = self.invoke("mise", "run", "docs", "--offline")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("failed-build", result.stdout)
        calls = (self.root / "calls").read_text()
        self.assertIn("python -B -m unittest docs/test_examples.py", calls)
        self.assertIn("check-docs --offline", calls)

    def test_site_links(self):
        html = self.site / "index.html"
        markdown = self.site / "indexes.md"
        for missing in (html, markdown):
            with self.subTest(missing=missing.name):
                result = self.invoke("./docs/check.sh")
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn(missing.suffix, result.stdout)
            missing.write_text("## Help\n")
        html.write_text('<h2 id="help">Help</h2><a href="#help">Guide</a>')
        markdown.write_text("## Help\n\n[Guide](#help)\n")
        result = self.invoke("./docs/check.sh")
        self.assertEqual(result.returncode, 0, result.stdout)
        html.write_text('<a href="#bad-html">Guide</a>')
        markdown.write_text("[Guide](#bad-markdown)\n[Page](absent.md)\n")
        result = self.invoke("./docs/check.sh")
        self.assertNotEqual(result.returncode, 0)
        for error in ("bad-html", "bad-markdown", "absent.md"):
            self.assertIn(error, result.stdout)

    def test_shared_pins(self):
        def workflow(file, job):
            return subprocess.check_output(
                ["yq", "-e", f".jobs.{job}.uses", ROOT / f".github/workflows/{file}.yml"],
                timeout=10, text=True,
            ).strip()

        tools = tomllib.loads((ROOT / "mise.toml").read_text())["tools"]
        locked = tomllib.loads((ROOT / "mise.lock").read_text())["tools"]
        vale = {k: v for k, v in locked["vale"][0].items() if k.startswith("platforms.")}
        self.assertTrue(vale, "No Vale downloads in mise.lock")
        for platform, entry in vale.items():
            self.assertIn(f'/v{tools["vale"]}/', entry["url"], platform)
        dependencies = tomllib.loads((ROOT / "Cargo.toml").read_text())["dependencies"]
        for name, pin in dependencies.items():
            if name.startswith("ast-grep-"):
                self.assertEqual(pin, "=" + locked["ast-grep"][0]["version"], name)
        key = "github:kvokka/gh-workflows"
        release = tools[key]
        self.assertEqual(release, "v" + locked[key][0]["version"])
        for name, job in (("git-hooks", "hooks"), ("laws-and-docs", "laws-and-docs")):
            self.assertEqual(workflow(name, job), f"kvokka/gh-workflows/.github/workflows/{name}.yml@{release}")
        revision = workflow("docs-site", "site").split("@")[-1]
        self.assertRegex(revision, r"^[0-9a-f]{40}$")
        for path in ["docs/site.sh", "video/introduction/package.json"]:
            content = (ROOT / path).read_text()
            if path.endswith(".json"):
                content = json.loads(content)["scripts"]["update"]
            self.assertEqual(re.findall(r"kvokka-harness-plugins@(\w+)#", content), [revision], path)
