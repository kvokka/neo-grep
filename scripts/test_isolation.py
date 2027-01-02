"""Exercise the shell printed by stand:up with real mise and disposable tools."""

import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tomllib

from docs.index_builds import printed_block
from docs.index_failures import recovery_checksums, stage_recovery
from docs.test_examples import blocks
from scripts.test_tasks import CURL, PAYLOADS, ROOT


class Isolation:
    def test_isolated_inputs(self):
        instructions = self.task("up").stdout
        checkout = self.root / "neo-grep"
        parent = tomllib.loads((self.root / "mise.toml").read_text())
        self.assertEqual(parent["settings"]["jobs"], 47)
        self.assertEqual(parent["env"]["OUTSIDE"], "ancestor")
        self.assertIn("jq", parent["tools"])
        system = self.root / "system"
        for folder in (system, self.root / "home/.config/mise"):
            folder.mkdir(parents=True)
            (folder / "config.toml").write_text('[env]\nFOREIGN = "outside"\n')

        def shell(commands, code=0, *, enter=True):
            connect = next(line for line in instructions.splitlines() if line.startswith("(cd "))
            result = subprocess.run(
                ["sh", "-c", connect], text=True, capture_output=True, timeout=30,
                env={"PATH": os.defpath, "MISE_SYSTEM_CONFIG_DIR": str(system), "MISE_JOBS": "47"},
                input="export MISE_OFFLINE=1 MISE_AUTO_INSTALL=0 MISE_TASK_RUN_AUTO_INSTALL=0\n"
                      + ("cd neo-grep || exit 1\n" if enter else "") + commands + "\nexit $?\n",
            )
            self.assertEqual(result.returncode, code, result.stderr)
            return result

        clone = shell("cat mise.toml\n" + printed_block(instructions, "CLONE"), enter=False)
        self.assertIn('OUTSIDE = "ancestor"', clone.stdout)
        self.assertIn(instructions.splitlines()[0][2:], clone.stdout)
        build = printed_block(instructions, "BUILD")
        # Use the files under test even before the change has been committed.
        for name in ("verify_tools.py", "check_downloads.py"):
            shutil.copy(ROOT / "scripts" / name, checkout / "scripts")
        head = shell("git rev-parse HEAD").stdout.strip()
        self.assertEqual(shell(build.replace(head, "0" * len(head)), 1).stdout, f"Candidate {head}\n")
        self.assertFalse((self.root / "tmp/run").exists())
        with (checkout / "Cargo.lock").open("a") as file:
            file.write("# changed\n")
        self.assertIn("changed", shell(build, 1).stdout)
        shell("git restore Cargo.lock")
        self.assertFalse((self.root / "tmp/run").exists())

        manifest = tomllib.loads((checkout / "mise.toml").read_text())["tools"]
        locked = tomllib.loads((checkout / "mise.lock").read_text())["tools"]
        # Give mise a private install tree at every locked version.
        plan = shell("mise trust && mise install --locked --dry-run")
        self.assertNotIn("jq@", plan.stderr)
        selected = json.loads(shell("mise ls --current --json").stdout)
        self.assertEqual(selected.keys(), manifest.keys())
        for name, (entry,) in selected.items():
            self.assertEqual(entry["version"], locked[name][0]["version"])
            self.assertEqual(entry["source"]["path"], str(checkout / "mise.toml"))
            install = Path(entry["install_path"])
            self.assertTrue(install.is_relative_to(self.root / "home"))
            if name == "rust":
                proxy = self.root / "home/.cargo/bin"
                proxy.mkdir(parents=True)
                install.parent.mkdir(parents=True, exist_ok=True)
                install.symlink_to(proxy)
                rustup = proxy / "rustup"
                rustup.write_text("""#!/bin/sh
case "$1" in
show) echo default ;;
component) printf '%s\\n' cargo clippy rust-docs rust-std rustc rustfmt ;;
*) exit 1 ;;
esac
""")
                rustup.chmod(0o700)
            else:
                install.mkdir(parents=True, exist_ok=True)
            if name == "python":
                (install / "bin").mkdir()
                (install / "bin/python").symlink_to(sys.executable)
        cargo = self.root / "bin/cargo"
        version = tomllib.loads((checkout / "Cargo.toml").read_text())["package"]["version"]
        answers = "\n".join(f"{kind}) echo {shlex.quote(output)} ;;"
                            for kind, output in zip(("grep", "ast", "search"),
                                                    blocks("first-search.md", "text"), strict=True))
        cargo.write_text(f"""#!/bin/sh
set -e
test -z "$OUTSIDE$FOREIGN"
test "$*" = 'build --locked --release'
echo 'private diagnostic' >&2
mkdir -p target/release
cat > target/release/ng <<'NG'
#!/bin/sh
printf '\\033[31mprivate credential\\033[0m\\n' >&2
case "$1" in
{answers}
--version) echo ng {version} ;;
esac
NG
chmod 700 target/release/ng
""")
        cargo.chmod(0o700)
        # The first transfer waits for the check's interrupt. Serve real pinned bytes on retry.
        allowed = {url: str(ROOT / path) for path, url in PAYLOADS.items()}
        curl = self.bin / "curl"
        curl.write_text(f"""#!{sys.executable}
allowed = {allowed!r}
import os
if os.environ.get("CURL_HOME"):
    os.environ.update(FAIL=next(iter(allowed)), HOLD="1")
""" + CURL)
        expected = ["Configuration STAND/neo-grep/mise.toml", *[
            f"{name} requested {spec['version'] if isinstance(spec, dict) else spec} "
            f"locked {locked[name][0]['version']} active {locked[name][0]['version']}"
            for name, spec in sorted(manifest.items())
        ]]
        verify = 'python=$(mise which python) && "$python" -I scripts/verify_tools.py'
        for setting, refusal in (("MISE_BUN_VERSION=0.0.1", "bun requires"),
                                 ('MISE_SYSTEM_CONFIG_DIR="$HOME/../system"', "Expected only")):
            self.assertIn(refusal, shell("export " + setting + "\n" + verify, 1).stderr)
        lock = checkout / "mise.lock"
        original = lock.read_text()
        start = original.index("[[tools.bun]]")
        missing = original[:start] + original[original.index("[[tools.", start + 1):]
        for change in (missing, original + '\n[[tools.extra]]\nversion="1"\n'):
            lock.write_text(change)
            self.assertIn("Tool names differ", shell(verify, 1).stderr)
            lock.write_text(original)
        self.assertFalse((checkout / "target").exists())
        self.assertEqual(shell('echo "$MISE_SYSTEM_CONFIG_DIR"').stdout.strip(), "/dev/null")
        self.assertNotEqual(shell("mise settings jobs").stdout.strip(), "47")
        built = shell(build)
        self.assertIn("Missing curl", built.stderr)
        self.assertIn("private diagnostic", built.stderr)
        record = self.root / "tmp/run"
        self.assertEqual((record / "tools").read_text().splitlines(), expected)
        self.assertIn("No partial files or replacements", built.stdout)
        self.assertEqual((self.root / "requests").read_text().splitlines(), [next(iter(allowed)), *allowed])
        for path in PAYLOADS:
            self.assertEqual((ROOT / path).read_bytes(), (checkout / path).read_bytes())
            self.assertIn(path, (record / "downloads").read_text())
        digest = hashlib.sha256((checkout / "target/release/ng").read_bytes()).hexdigest()
        self.assertEqual((record / "build").read_text(), f"Candidate {head}\nmise x -- cargo build --locked --release\n"
                         "Build lookup\nExpected STAND/neo-grep/target/release/ng\n"
                         f"Selected STAND/neo-grep/target/release/ng\nPaths match\nng {version}\n"
                         f"Binary SHA-256 {digest}\n")
        self.check_tokenizer(instructions, shell, checkout)
        path, data, verify = self.check_saved_run(instructions, record)
        resumed = self.task("up").stdout
        self.assertIn(expected[-1], shell(printed_block(resumed, "RESUME")).stdout)
        shell(printed_block(instructions, "SAVE"), 1)
        self.assertEqual(list(self.state.glob("evidence-*/run.txt")), [path])
        self.task("up", STAND_ID="other")
        other = self.state / "neo-grep-other/search/keep"
        other.write_bytes(b"unrelated")
        host = {key: value for key, value in self.env.items() if not key.startswith("STAND_")}

        def on_host(command, code=0):
            result = subprocess.run(["sh", "-c", command], cwd=self.base, env=host,
                                    text=True, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, code, result.stderr)
            return result.stdout

        for output in (instructions, resumed):
            on_host(printed_block(output, "CLEANUP"))
            self.assertFalse(self.root.exists())
            self.assertTrue(on_host(verify).endswith(": OK\n"))
            self.assertEqual(self.snapshot(), self.before)
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(other.read_bytes(), b"unrelated")
        path.write_bytes(data[:-1])
        self.assertTrue(on_host(verify, 1).endswith(": FAILED\n"))
        self.assertEqual(path.read_bytes(), data[:-1])
        path.unlink()
        on_host(verify, 1)
        self.assertFalse(path.exists())

    def check_tokenizer(self, instructions, shell, checkout):
        order = ["BUILD", "TOKENIZER", "INDEXES"]
        self.assertEqual([line for line in instructions.splitlines() if line in order], order)
        command = printed_block(instructions, "TOKENIZER")
        original = {name: (checkout / name).stat().st_ino for name in PAYLOADS}
        tmp = self.root / "tmp"
        log = tmp / "requests"
        urls = list(PAYLOADS.values())
        result = shell(command)
        self.assertEqual(log.read_text().splitlines(), [urls[0], urls[0], *urls])
        for kind in ("directory", "symlink"):
            self.assertIn(f"{kind} at models/shimmer/tokenizer.json refused, exit 1", result.stdout)
        self.assertEqual(result.stderr.count("retry mise run fetch-models"), 2)
        copy, = tmp.glob("tokenizer-*")
        self.assertEqual((copy / "saved-link").readlink(), copy / "target")
        for folder in (copy / "saved-directory", copy / "target"):
            self.assertEqual(list(folder.iterdir()), [folder / "keep"])
            self.assertEqual((folder / "keep").read_bytes(), b"unrelated")
        for name, inode in original.items():
            self.assertEqual((checkout / name).stat().st_ino, inode)
            self.assertEqual((copy / name).read_bytes(), (ROOT / name).read_bytes())
            self.assertFalse((copy / name).is_symlink())
            self.assertIn(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), result.stdout)
        self.assertIn("Tokenizer retry passed.", result.stdout)

        # A failed transfer before the obstruction is not a successful refusal.
        failed = shell(f"export FAIL={urls[0]}\n" + command, 1)
        self.assertIn("Expected refusal", failed.stderr)
        self.assertNotIn("retry passed", failed.stdout)
        self.assertEqual(log.read_text().splitlines(), [urls[0], urls[0], *urls, urls[0]])
        failed = shell(f"export FAIL={urls[-1]} INVALID=wrong\n" + command, 1)
        self.assertIn("Invalid download", failed.stderr)
        self.assertNotIn("retry passed", failed.stdout)

        # Even the right refusal and exit code cannot excuse a write through the link.
        with (self.bin / "curl").open("a") as curl:
            curl.write('dest = Path("models/shimmer/tokenizer.json")\n'
                       'if dest.is_symlink(): (dest / "extra").touch()\n')
        failed = shell(command, 1)
        self.assertIn("Unexpected change after refusal", failed.stderr)
        self.assertNotIn("retry passed", failed.stdout)

    def check_saved_run(self, instructions, record):
        # Keep this a recording test. The examples check the real writers and searches.
        save = printed_block(instructions, "SAVE")
        search = self.root / "search"
        release = self.root / "neo-grep/target/release"
        env = {"PATH": f"{release}:{os.defpath}", "TMPDIR": str(record.parent),
               "STAND_NONO": "1", "PS1": "private prompt> "}
        for name in ("collisions", "shared"):
            (record / name).write_text(json.dumps([name, "match  "]) + "\n")
        stage_recovery(record)
        (record / "compared").write_bytes(subprocess.check_output(
            ["sha256sum", "identity", "checked", "collisions", "shared"], cwd=record, timeout=10,
        ))

        def refuse():
            failed = subprocess.run(["sh", "-c", save], cwd=self.base, env=env, timeout=10, capture_output=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertFalse(list(self.state.glob("evidence-*/run.txt")))

        refuse()
        confirmation, = [line for line in instructions.splitlines() if line.startswith("export outbound_blocked=")]
        result = subprocess.run(["sh", "-i"], cwd=search, env=env, text=True, capture_output=True, timeout=10,
                                input=confirmation + "\n" + printed_block(instructions, "OFFLINE") + "\nexit $?\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("private prompt", result.stderr)
        self.assertIn("private credential", result.stderr)
        # A nonempty fragment or diagnostic copied into a finished run
        # must invalidate it before SAVE creates a public file.
        results = ("tools", "downloads", "build", "collisions", "shared", "failed", "interrupted", "offline")
        for part in (*results, "identity", "checked", "built", "compared", "recovered", "completed"):
            with self.subTest(part=part):
                target = record / part
                original = target.read_bytes()
                try:
                    target.unlink()
                    refuse()
                    target.write_bytes(original[:10] + b"private credential\n")
                    refuse()
                finally:
                    target.write_bytes(original)
        # Even a replacement pair with fresh checksums did not precede the offline run.
        failed, interrupted = record / "failed", record / "interrupted"
        first, second = failed.read_bytes(), interrupted.read_bytes()
        recovered = record / "recovered"
        original = recovered.read_bytes()
        failed.write_bytes(second)
        interrupted.write_bytes(first)
        recovered.write_bytes(recovery_checksums(record))
        refuse()
        failed.write_bytes(first)
        interrupted.write_bytes(second)
        recovered.write_bytes(original)
        saved = subprocess.run(["sh", "-c", save], cwd=self.base, env=env, timeout=10, capture_output=True, text=True)
        self.assertEqual(saved.returncode, 0, saved.stderr)
        path, = self.state.glob("evidence-*/run.txt")
        self.assertIn(str(path), saved.stdout)
        data = path.read_bytes()
        verify = saved.stdout[saved.stdout.index("LC_ALL=C sha256sum -c"):]
        self.assertTrue(verify.endswith(f"{hashlib.sha256(data).hexdigest()}  {path}\nVERIFY\n"))
        self.assertEqual(data, b"".join((record / name).read_bytes() for name in results))
        digest = hashlib.sha256((release / "ng").read_bytes()).hexdigest()
        self.assertEqual(data.count(f"Binary SHA-256 {digest}\n".encode()), 2)
        self.assertNotIn(str(self.base).encode(), data)
        self.assertNotIn(b"private", data)
        self.assertNotRegex(data, rb"[^\x20-\x7e\n]| +\n")
        self.assertIn(b'"match  "', data)
        self.assertEqual(data.count(b"Selected STAND/neo-grep/target/release/ng\nPaths match\n"), 2)
        self.assertRegex(data, rb"Build lookup[\s\S]*Offline lookup[\s\S]*shop.rs: OK\nCandidate .*\nng .*\n.*Z\n\Z")
        return path, data, verify
