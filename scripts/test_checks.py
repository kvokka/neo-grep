"""Exercise project checks on disposable inputs, without building the site or contacting services."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib

from docs.test_examples import HostCopy, TimedCase, blocks, load_tests
from scripts.test_accuracy import Accuracy
from scripts.test_batches import Batches
from scripts.test_comparison import Comparison
from scripts.test_daemon import Daemon
from scripts.test_hooks import Hooks
from scripts.test_measurements import Measurements
from scripts.test_stages import Stages
from scripts.test_stand import Stand
from scripts.test_tasks import Fetch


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
        for name in ("check.sh", "check_install.py", "site.toml"):
            shutil.copy(ROOT / "docs" / name, self.docs)
        self.program("docs/site.sh", "exit 0")
        (self.docs / "install.md").write_text("```sh\nbuild\n```\n```sh\nother\n```\n")
        self.setup_html = '<section class="setup"><pre><code>build</code></pre></section>'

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

    def test_shell_scripts(self):
        shutil.copy(ROOT / "hk.pkl", self.root)
        files = subprocess.check_output(["git", "ls-files", "*.sh"], cwd=ROOT, text=True, timeout=10)
        for name in files.splitlines():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, path)
        bad = self.root / "experiments/048-named-paths/equality.sh"
        original = bad.read_text()
        bad.write_text(original + 'echo $1\n')
        for args in (("init", "-q"), ("add", "*.sh")):
            result = self.invoke("git", *args)
            self.assertEqual(result.returncode, 0, result.stdout)
        for args in (("run", "pre-commit"), ("check", "--all")):
            with self.subTest(hook=args):
                result = self.invoke("hk", *args, "--step", "shellcheck")
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn("SC2086", result.stdout)
                self.assertIn("048-named-paths/equality.sh", result.stdout)
        bad.write_text(original)
        result = self.invoke("hk", "check", "--all", "--step", "shellcheck")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_examples_keep_the_integration_binary(self):
        # Exercise the real task in a tiny workspace. A dev build replaces
        # the executable even while a server can still call current_exe().
        shutil.copy(ROOT / "tasks.toml", self.root)
        (self.root / "mise.toml").write_text('[task_config]\nincludes = ["tasks.toml"]\n')
        (self.root / "Cargo.toml").write_text(
            '[package]\nname = "ng"\nversion = "0.1.0"\nedition = "2024"\n'
            '[profile.test]\nopt-level = 1\n'
        )
        (self.root / "src").mkdir()
        (self.root / "src/main.rs").write_text('fn main() { println!("child"); }')
        (self.root / "tests").mkdir()
        (self.root / "tests/child.rs").write_text('const _: &str = env!("CARGO_BIN_EXE_ng");')
        (self.docs / "test_examples.py").write_text("""
import os
from pathlib import Path
import subprocess
import unittest

class Example(unittest.TestCase):
    def test_child(self):
        binary = Path(os.environ["PATH_FOR_NG"]) / "ng"
        self.assertTrue(binary.samefile("original"))
        self.assertEqual(subprocess.check_output([binary], timeout=5), b"child\\n")
""")
        # Use the selected toolchain without a rustup shim in the disposable HOME.
        sysroot = subprocess.check_output(["rustc", "--print", "sysroot"], timeout=10, text=True).strip()
        for name in ("cargo", "rustc"):
            (self.root / name).symlink_to(Path(sysroot) / "bin" / name)
        result = self.invoke("cargo", "test", "--workspace", "--no-run")
        self.assertEqual(result.returncode, 0, result.stdout)
        original = self.root / "original"
        binary = self.root / "target/debug/ng"
        original.hardlink_to(binary)
        result = self.invoke("mise", "run", "test:examples", "--", "-k", "test_child")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("Ran 1 test", result.stdout)
        self.assertTrue(binary.samefile(original))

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
        html.write_text(self.setup_html + '<h2 id="help">Help</h2><a href="#help">Guide</a>')
        markdown.write_text("## Help\n\n[Guide](#help)\n")
        for page in (html, markdown):
            valid = page.read_bytes()
            for empty in (False, True):
                with self.subTest(page=page.name, empty=empty):
                    if empty:
                        page.write_bytes(b"")
                    else:
                        page.unlink()
                    result = self.invoke("./docs/check.sh")
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertIn(page.name, result.stdout)
                    page.write_bytes(valid)
        result = self.invoke("./docs/check.sh")
        self.assertEqual(result.returncode, 0, result.stdout)
        html.write_text(self.setup_html + '<a href="#bad-html">Guide</a>')
        markdown.write_text("[Guide](#bad-markdown)\n[Page](absent.md)\n")
        result = self.invoke("./docs/check.sh")
        self.assertNotEqual(result.returncode, 0)
        for error in ("bad-html", "bad-markdown", "absent.md"):
            self.assertIn(error, result.stdout)

    def test_home_build(self):
        (self.site / "indexes.md").write_text("## Help\n")
        html = self.site / "index.html"
        for wrong in ("<main>build</main>", self.setup_html.replace("build", "other"),
                      self.setup_html.replace("<pre>", "<pre>other</pre><pre>")):
            with self.subTest(html=wrong):
                html.write_text(wrong)
                result = self.invoke("./docs/check.sh")
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn("home page build", result.stdout)

    def assert_installation_entry(self, guide):
        entry = "Verified `2027-01-02T01:00:46Z` on version `0.1.0`."
        # Keep the record visible between the title and the first instruction.
        body = guide.partition("\n---\n")[2]
        self.assertEqual(body.strip().split("\n\n", 2)[:2], ["# Installation", entry])
        self.assertEqual(guide.count("Verified"), 1)

    def test_linux_build_record_changes(self):
        guide = (ROOT / "docs/install.md").read_text()
        entry, = [line for line in guide.splitlines() if line.startswith("Verified")]
        instruction = next(line for line in guide.splitlines() if line.startswith("On Linux, install"))
        for change in (
            "Verified `2027-01-01T18:45:21Z` on version `0.1.0`.",
            "Verified `2027-01-01T22:04:29Z` on version `0.1.0`.",
            entry.replace("46Z", "45Z"),
            entry.replace("46Z", "47Z"),
            entry.replace("0.1.0", "0.1.1"),
            "",
            f"{entry}\n\n{entry}",
            f"<!-- {entry} -->",
        ):
            with self.subTest(change=change), self.assertRaises(AssertionError):
                self.assert_installation_entry(guide.replace(entry, change))
        with self.assertRaises(AssertionError):
            self.assert_installation_entry(guide.replace(f"{entry}\n\n{instruction}", f"{instruction}\n\n{entry}"))

    def test_saved_installation_bytes(self):
        commands = blocks("../engineering/docs/index-and-installation-checks.md", "sh")
        recipe, = [command for command in commands if "linux-install.txt" in command]
        saved = b"Configuration example\n" + b"answer  \n" * 161 + b"completion time\n"
        (self.root / "linux-install.txt").write_bytes(
            b"Commands\nSaved record follows:\n" + saved + b"\nChecksum\nPending\n"
        )
        result = self.invoke("sh", "-ec", recipe)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(result.stdout, f"{len(saved)} {hashlib.sha256(saved).hexdigest()}\n")

    def test_linux_build(self):
        self.assert_installation_entry((ROOT / "docs/install.md").read_text())
        requirements = (
            "On Linux, install Git, [mise](https://mise.jdx.dev/getting-started.html), "
            "a C compiler, curl, and standard shell utilities including `sha256sum`."
        )
        for name in ("README.md", "docs/install.md"):
            with self.subTest(page=name):
                lines = (ROOT / name).read_text().splitlines()
                self.assertEqual([line for line in lines if line.startswith("On Linux, install")], [requirements])
        build = [
            "mise trust",
            "mise install",
            "mise run fetch-models",
            "mise x -- cargo build --locked --release",
            'export PATH="$PWD/target/release:$PATH"',
            "ng --version",
        ]
        self.assertEqual(blocks("../README.md", "sh")[0].splitlines(), build)
        commands = blocks("install.md", "sh")[0].splitlines()
        self.assertEqual([line for line in commands if not line.startswith("#")], [
            "git clone https://github.com/kvokka/neo-grep.git",
            "cd neo-grep",
            *build,
        ])

    def test_stand_guide(self):
        guide = (ROOT / "docs/install.md").read_text().split("## Verify a disposable installation")[1]
        self.assertRegex(guide, r"(?s)BUILD.*TOKENIZER.*models/shimmer/tokenizer.json.*directory.*link.*"
                         r"exit 1.*mise run fetch-models.*four checksums.*Tokenizer retry passed.*INDEXES")
        self.assertRegex(guide, r"(?s)STAND_STATE.*STAND_ID.*stand:up.*jobs = 47.*CLONE.*BUILD.*"
                         r"mise install --locked.*Missing curl.*INDEXES.*0600.*candidates.*read the semantic index.*"
                         r"NG_NO_INDEX=1.*walk and search.*before.*second writer.*RESUME.*SAVE.*run.txt.*"
                         r"CLEANUP.*stand:down.*STAND_ID.*STAND_STATE.*sha256sum -c.*SAVE.*VERIFY.*OK.*run.txt")
        managed = guide.partition("#### Workflow cleanup")[2].partition("#### Manual cleanup")[0]
        self.assertRegex(managed, r"(?s)QA operator stops after `SAVE`.*original checksum and path.*"
                         r"After the workflow removes the profile, the supervisor must run.*"
                         r"VERIFY.*sha256sum -c.*OK.*run.txt")
        self.assertIn("the semantic index is not used", guide)
        self.assertIn("both indexes", guide)
        self.assertIn("Build lookup", guide)
        self.assertIn("Offline lookup", guide)
        self.assertRegex(guide, r"(?s)RECOVERY.*NG_AUTO_INDEX=0.*check_indexes.py failed.*SIGXFSZ.*zero.*exit 2.*"
                         r"File too large.*replace both indexes.*check_indexes.py interrupted.*ng index --only semantic.*"
                         r"SIGXFSZ.*128 bytes.*0600.*replace the semantic index.*preserve the text index and partial file.*new ID")
        self.assertIn("install.md#check-index-recovery", (ROOT / "docs/indexes.md").read_text())

    def test_offline_instructions(self):
        guide = (ROOT / "docs/install.md").read_text().split("## Check offline use")[1]
        self.assertIn("unshare --user --map-root-user --net sh -i", guide)
        self.assertIn("readlink /proc/self/ns/net", guide)
        self.assertIn("`mise run stand:up`", guide)
        self.assertIn("`XDG_STATE_HOME=`", guide)
        self.assertRegex(guide, r"(?s)outside `/tmp`.*`TMPDIR`.*disposable profile.*`--allow`")
        self.assertRegex(guide, r"(?s)`net  outbound blocked`.*shell to open.*Stop.*unverified.*first-search.md")
        self.assertRegex(guide, r"(?s)path and version.*Stop if either differs.*first-search.md")
        self.assertRegex(guide, r"(?s)shop\.rs: OK.*version.*Coordinated Universal Time \(UTC\).*`exit`.*all have closed")
        self.assertRegex(guide, r"(?s)remove the directory you created for this run.*Leave .*in place.*unrelated data")

    def host_copy(self):
        host = HostCopy(Path(tempfile.mkdtemp(dir=self.root)))
        shutil.copy(host.other, host.ng)
        return host

    def launch(self, host, inherited):
        settings = {}
        previous = host.parent / "previous state"
        if inherited:
            previous.mkdir()
            (previous / "keep").write_text("original")
            settings["XDG_STATE_HOME"] = str(previous)
        # Inspect the same host shell after the command, including on failure.
        result = host.run(
            host.launch + '\nstatus=$?\nprintf "%s\\n" "${XDG_STATE_HOME-unset}"\nexit "$status"',
            "ng grep -F charge shop.rs", **settings,
        )
        self.assertEqual(result.stdout, settings.get("XDG_STATE_HOME", "unset") + "\n", result.stderr)
        if inherited:
            self.assertEqual(list(previous.iterdir()), [previous / "keep"])
            self.assertEqual((previous / "keep").read_text(), "original")
        self.assertFalse(list(host.search.iterdir()))
        self.assertFalse(list(host.home.iterdir()))
        return result

    def test_offline_host_copy(self):
        for inherited in (False, True):
            with self.subTest(inherited=inherited):
                host = self.host_copy()
                self.assertFalse(host.search.resolve().is_relative_to(ROOT))
                self.assertEqual(host.identify.splitlines(), ["command -v ng", "ng --version"])
                self.assertEqual(host.verify, host.identify)
                host.forward_shell()
                result = self.launch(host, inherited)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(host.calls.exists(), result.stderr)
                state = host.parent / "ng-audit"
                self.assertEqual((host.records / "state").read_text(), f"{state}\n")
                self.assertEqual(state.stat().st_mode & 0o777, 0o700)
                self.assertEqual((host.records / "arguments").read_text().splitlines(), [
                    "run", "--profile", "default", "--block-net", "--allow", str(host.search),
                    "--read-file", str(host.ng), "--", "/bin/sh", "-i",
                ])
                self.assertEqual(host.calls.read_text(), f"{host.ng}|{host.search}|grep -F charge shop.rs\n")

    def test_offline_launch_failure(self):
        for inherited in (False, True):
            for code, error in ((127, "nono"), (42, "protected state")):
                with self.subTest(inherited=inherited, code=code):
                    host = self.host_copy()
                    if code == 42:
                        self.program(host.launcher, "echo 'net  outbound blocked' >&2\necho 'protected state' >&2\nexit 42")
                    result = self.launch(host, inherited)
                    self.assertEqual(result.returncode, code, result.stderr)
                    self.assertIn(error, result.stderr)
                    self.assertFalse(host.calls.exists())
                    self.assertTrue((host.parent / "ng-audit").is_dir())

    def test_offline_setup_failure(self):
        for inherited in (False, True):
            with self.subTest(inherited=inherited):
                host = self.host_copy()
                host.forward_shell()
                state = host.parent / "ng-audit"
                state.mkdir()
                state.chmod(0o750)
                keep = state / "keep"
                keep.write_text("original")
                before = state.stat().st_ctime_ns
                result = self.launch(host, inherited)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("File exists", result.stderr)
                self.assertFalse((host.records / "arguments").exists())
                self.assertFalse(host.calls.exists())
                self.assertEqual(state.stat().st_ctime_ns, before)
                self.assertEqual(state.stat().st_mode & 0o777, 0o750)
                self.assertEqual(keep.read_text(), "original")

    def test_offline_parent_refuses_creation(self):
        host = self.host_copy()
        host.forward_shell()
        host.parent.chmod(0o500)
        result = self.launch(host, False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Permission denied", result.stderr)
        self.assertFalse((host.records / "arguments").exists())
        self.assertFalse(host.calls.exists())
        self.assertFalse(list(host.parent.iterdir()))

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
