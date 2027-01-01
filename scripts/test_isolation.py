"""Exercise the shell printed by stand:up with real mise and disposable tools."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib

from scripts.test_tasks import ROOT


class Isolation:
    def test_isolated_inputs(self):
        instructions = self.task("up").stdout
        checkout = self.root / "neo-grep"
        shutil.copytree(self.project, checkout)
        shutil.copy(ROOT / "scripts/verify_tools.py", checkout / "scripts")
        (self.root / "mise.toml").write_text(
            '[tools]\njq = "1.7"\n[env]\nOUTSIDE = "ancestor"\n[settings]\njobs = 47\n'
        )
        system = self.root / "system"
        system.mkdir()
        for folder in (system, self.root / "home/.config/mise"):
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "config.toml").write_text('[env]\nFOREIGN = "outside"\n')
        manifest = tomllib.loads((checkout / "mise.toml").read_text())["tools"]
        locked = tomllib.loads((checkout / "mise.lock").read_text())["tools"]

        def shell(commands, code=0):
            connect = next(line for line in instructions.splitlines() if line.startswith("(cd "))
            result = subprocess.run(
                ["sh", "-c", connect], text=True, capture_output=True, timeout=20,
                env={"PATH": os.defpath, "MISE_SYSTEM_CONFIG_DIR": str(system), "MISE_JOBS": "47"},
                input="export MISE_OFFLINE=1 MISE_AUTO_INSTALL=0 MISE_TASK_RUN_AUTO_INSTALL=0\n"
                      "cd neo-grep || exit 1\n" + commands + "\nexit $?\n",
            )
            self.assertEqual(result.returncode, code, result.stderr)
            return result

        # Use a dry run for downloads. Give mise a private install tree at every locked version.
        plan = shell("mise trust && mise install --dry-run")
        self.assertNotIn("jq@", plan.stderr)
        selected = json.loads(shell("mise ls --current --json").stdout)
        self.assertEqual(selected.keys(), manifest.keys())
        for name, (entry,) in selected.items():
            self.assertEqual(entry["version"], locked[name][0]["version"])
            self.assertEqual(entry["source"]["path"], str(checkout / "mise.toml"))
            install = Path(entry["install_path"])
            self.assertTrue(install.is_relative_to(self.root / "home"))
            install.mkdir(parents=True, exist_ok=True)
        (self.root / "bin/python").symlink_to(sys.executable)
        cargo = self.root / "bin/cargo"
        cargo.write_text('#!/bin/sh\ntest -z "$OUTSIDE$FOREIGN" && echo "$@"\n')
        cargo.chmod(0o700)
        for resume in (False, True):
            if resume:
                instructions = self.task("up").stdout
            self.assertEqual(shell('echo "$MISE_SYSTEM_CONFIG_DIR"').stdout.strip(), "/dev/null")
            self.assertNotEqual(shell("mise settings jobs").stdout.strip(), "47")
            self.assertIn("Missing curl", shell('PATH="$HOME/../no-curl" mise run fetch-models', 1).stderr)
            verified = shell("mise x -- python -I scripts/verify_tools.py")
            self.assertEqual(verified.stdout.splitlines(), ["Configuration", str(checkout / "mise.toml"), *[
                f"{name} {spec['version'] if isinstance(spec, dict) else spec} -> {locked[name][0]['version']}"
                for name, spec in sorted(manifest.items())
            ]])
            self.assertEqual(shell("mise x -- cargo build --locked --release").stdout.strip(), "build --locked --release")

        # A different selection can have the right number of tools.
        result = shell("MISE_BUN_VERSION=0.0.1 mise x -- python -I scripts/verify_tools.py", 1)
        self.assertIn("bun requires", result.stderr)
        result = shell('MISE_SYSTEM_CONFIG_DIR="$HOME/../system" python -I scripts/verify_tools.py', 1)
        self.assertIn("Expected only", result.stderr)

    def test_same_version_at_another_path(self):
        instructions = self.task("up").stdout
        release = self.root / "neo-grep/target/release"
        release.mkdir(parents=True)
        for directory in (release, self.bin):
            binary = directory / "ng"
            binary.write_text("#!/bin/sh\necho 'ng 0.1.0'\n")
            binary.chmod(0o700)
        search = self.root / "search"
        before = instructions.split("sh -e <<'RELEASE'\n")[1].split("\nRELEASE\n")[0]
        offline = instructions[instructions.index("sh -eC <<'OFFLINE'"):]
        self.assertIn(before, offline)
        for block in (before, offline):
            result = subprocess.run(["sh", "-ec", block], cwd=search, text=True, capture_output=True,
                                    timeout=10, env={"PATH": f"{self.bin}:{release}:{os.defpath}"})
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, f"Expected {release}/ng\nSelected {self.bin}/ng\n")
            self.assertFalse(list(search.iterdir()))
