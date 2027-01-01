"""Fail real index outputs without changing the executable."""

import ctypes
import errno
import os
import resource
import shutil
import subprocess
import sys
import time
import unittest

from docs.index_builds import printed_block


def recovery_checksums(record):
    return subprocess.check_output(
        ["sha256sum", "identity", "checked", "failed", "interrupted"], cwd=record, timeout=10,
    )


def stage_recovery(record):
    # The offline tests start with a completed index check.
    shutil.copy(record / "identity", record / "checked")
    (record / "failed").write_text("Combined retry passed.\n")
    (record / "interrupted").write_text("Semantic retry passed.\n")
    (record / "recovered").write_bytes(recovery_checksums(record))


def forbid_removal():
    # Linux Landlock ABI 1. Handle only REMOVE_FILE, leaving creation and writes alone.
    libc = ctypes.CDLL(None, use_errno=True)
    remove = ctypes.c_uint64(1 << 5)
    create_ruleset, restrict_self = 444, 446
    no_new_privileges = 38
    fd = libc.syscall(create_ruleset, ctypes.byref(remove), ctypes.sizeof(remove), 0)
    if fd < 0 or libc.prctl(no_new_privileges, 1, 0, 0, 0) or libc.syscall(restrict_self, fd, 0):
        raise OSError(ctypes.get_errno(), "cannot restrict removal")
    os.close(fd)


def fail_write_and_cleanup():
    forbid_removal()
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))


class IndexFailures:
    def one_failure(self, *args, text=False):
        # Each walk opens Git settings. Give each open its own pipe so the next
        # walk cannot start before we have lifted the failed walk's size limit.
        pipe = self.home / ".gitconfig"
        os.mkfifo(pipe)
        with subprocess.Popen(
            ["ng", "index", *args], cwd=self.shop, env=dict(self.env, NG_TRACE="1"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, restore_signals=False,
        ) as process:
            try:
                deadline = time.monotonic() + 10
                os.set_blocking(process.stderr.fileno(), False)
                report = b""
                while process.poll() is None:
                    if time.monotonic() > deadline:
                        self.fail(report)
                    try:
                        writer = os.open(pipe, os.O_WRONLY | os.O_NONBLOCK)
                    except OSError as error:
                        if error.errno != errno.ENXIO:
                            raise
                        time.sleep(0.005)
                        continue
                    with os.fdopen(writer, "w"):
                        pipe.unlink()
                        os.mkfifo(pipe)
                        report += process.stderr.read() or b""
                        attempts = report.count(b"ng trace: start:")
                        size = 0 if attempts == (0 if text else 1) else resource.RLIM_INFINITY
                        resource.prlimit(process.pid, resource.RLIMIT_FSIZE, (size, resource.RLIM_INFINITY))
                report += process.stderr.read() or b""
                self.assertEqual(process.returncode, 2, report)
                self.assertIn(b"File too large", report)
                self.assertEqual(process.stdout.read(), b"")
                return report.decode()
            finally:
                if process.poll() is None:
                    process.kill()
                pipe.unlink(missing_ok=True)

    @unittest.skipUnless(sys.platform == "linux", "requires prlimit")
    def test_transient_semantic_write(self):
        self.shared_repo()
        self.run_ng("ng index")
        for flags in (("--only", "semantic"), ()):
            with self.subTest(flags=flags):
                self.settle_root()
                before = self.protected_files()
                report = self.one_failure(*flags)
                self.assertNotIn("semantic index written", report)
                self.assertIn("semantic index", report)
                if not flags:
                    self.assertIn("ng: index written", report)
                    self.assertNotEqual(self.index.stat().st_ino, before[self.index][0])
                    before[self.index] = self.snapshot(self.index)
                self.assertEqual(self.protected_files(), before)
                self.assertFalse(list(self.shop.glob(".ng-*")))
                self.settle_root()
                self.run_ng("ng index --only semantic")
                self.assertNotEqual(self.semantic.stat().st_ino, before[self.semantic][0])
                self.check_finished()

    @unittest.skipUnless(sys.platform == "linux", "requires prlimit")
    def test_text_failure_keeps_semantic_success(self):
        self.shared_repo()
        before = self.protected_files()
        report = self.one_failure(text=True)
        self.assertIn("text index", report)
        self.assertIn("semantic index written", report)
        self.assertNotEqual(self.semantic.stat().st_ino, before[self.semantic][0])
        before[self.semantic] = self.snapshot(self.semantic)
        self.assertEqual(self.protected_files(), before)

    @unittest.skipUnless(sys.platform == "linux", "requires Landlock")
    def test_both_writes_and_cleanup_fail(self):
        self.shared_repo()
        before = self.protected_files()
        result = subprocess.run(
            ["ng", "index"], cwd=self.shop, env=self.env, capture_output=True, text=True,
            timeout=10, restore_signals=False, preexec_fn=fail_write_and_cleanup,
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(self.protected_files(), before)
        for kind in ("text", "semantic"):
            self.assertRegex(result.stderr, rf"{kind} index.*File too large.*cannot clean up .*Permission denied")
        partials = list(self.shop.glob(".ng-*"))
        self.assertEqual(len(partials), 2)
        for path in partials:
            self.assertIn(path.name, result.stderr)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.settle_root()
        self.run_ng("ng index")
        self.check_finished()

    @unittest.skipUnless(sys.platform == "linux", "requires Landlock")
    def test_semantic_replacement_failure(self):
        self.shared_repo()
        before = self.protected_files()
        result = subprocess.run(
            ["ng", "index", "--only", "semantic"], cwd=self.shop, env=self.env,
            capture_output=True, text=True, timeout=10, preexec_fn=forbid_removal,
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("Permission denied", result.stderr)
        self.assertEqual(self.protected_files(), before)
        pending, = self.shop.glob(".ng-*")
        self.assertGreater(pending.stat().st_size, 0)
        self.assertIn(pending.name, result.stderr)
        self.run_ng("ng index --only semantic")
        self.assertNotEqual(self.semantic.stat().st_ino, before[self.semantic][0])

    def test_damaged_reuse(self):
        # Keep generated indexes out of the walk so the last outline belongs
        # to the unchanged source that the next build will reuse.
        (self.shop / ".ignore").write_text("*\n!shop.rs\n")
        self.shared_repo()
        self.run_ng("ng index")
        with self.semantic.open("r+b") as data:
            data.seek(-1, os.SEEK_END)
            last = data.read()[0]
            data.seek(-1, os.SEEK_END)
            data.write(bytes([last ^ 1]))
        built = self.run_ng("ng index --only semantic", NG_TRACE="1")
        self.assertEqual(built.stderr.count("ng trace: start:"), 2, built.stderr)
        self.assertIn("0 files reused, 1 made", built.stderr)
        self.check_finished()

    def test_extra_index_failures(self):
        self.shared_repo()
        hidden = self.index.with_suffix(".hidden")
        ignored = self.index.with_suffix(".ignored")
        hidden.mkdir()
        report = self.run_ng("ng index --hidden --no-ignore", code=2).stderr
        self.assertIn("hidden index", report)
        self.assertIn("skipped ignored index", report)
        self.assertIn("semantic index written", report)
        self.assertFalse(ignored.exists())
        hidden.rmdir()
        ignored.mkdir()
        (self.shop / ".ignore").write_text("large/\n")
        large = self.shop / "large"
        large.mkdir()
        with (large / "file").open("wb") as file:
            file.truncate((1 << 30) + 1)
        report = self.run_ng("ng index --hidden --no-ignore", code=2).stderr
        self.assertIn("hidden index written", report)
        self.assertIn("too much", report)
        self.assertIn("cannot write refusal marker", report)
        self.assertTrue(ignored.is_dir())

    def test_printed_read_error(self):
        # Damage a lazily checked outline after publication, before the
        # controller snapshots the files. The header still opens normally.
        profile, env, instructions = self.printed_stand()
        wrapper = profile / "bin/ng"
        wrapper.write_text(f"""#!{sys.executable}
import os
from pathlib import Path
import struct
import subprocess
import sys

args = [os.environ["REAL_NG"], *sys.argv[1:]]
if args[1] == "index" and Path("keep").exists():
    subprocess.run(args, check=True, timeout=10)
    path, = Path.cwd().glob("*.sem")
    data = bytearray(path.read_bytes())
    # The order of outlines depends on which files the build reused.
    count, = struct.unpack_from("<I", data, 8)
    entries = struct.iter_unpack("<IQQQ", data[12:12 + count * 28])
    start, = [offset for section, offset, _, _ in entries if section == 6]
    for i in range(start, len(data)):
        data[i] ^= 1
    path.write_bytes(data)
else:
    os.execv(args[0], args)
""")
        record, result = self.check_release_indexes(profile, env, instructions)
        repo, = [p for p in (profile / "tmp").glob("*/repo") if (p / "keep").exists()]
        settings = dict(cwd=repo, HOME=str(repo.parent), NG_INDEX_DIR="", NG_AUTO_INDEX="0")
        answer = self.run_ng("ng search charge .", NG_TRACE="1", **settings)
        walk = self.run_ng("ng search charge .", NG_NO_INDEX="1", **settings)
        self.assertIn("charge(order)", answer.stdout)
        self.assertEqual(answer.stdout, walk.stdout)
        for stream in (answer.stderr, result.stderr):
            self.assertIn("ng trace: read the semantic index:", stream)
            self.assertIn("the semantic index is not used", stream)
            self.assertNotIn("ng trace: walk", stream)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("Fallback", result.stderr)
        self.assertFalse((record / "checked").exists())

    def test_printed_missing_candidates(self):
        self.missing_evidence("grep")

    def test_printed_missing_semantic_read(self):
        self.missing_evidence("search")

    def missing_evidence(self, kind):
        profile, env, instructions = self.printed_stand()
        (profile / "bin/ng").write_text(f"""#!/bin/sh
if [ "$1" = {kind} ]; then unset NG_TRACE; fi
exec "$REAL_NG" "$@"
""")
        record, result = self.check_release_indexes(profile, env, instructions)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f"Missing or ambiguous index evidence for {kind}", result.stderr)
        self.assertFalse((record / "checked").exists())

    def test_printed_recovery(self):
        profile, env, instructions = self.printed_stand()
        # Repeat the revision check against a real checkout. Use the test executable
        # behind a release that observes the arguments, settings and independent walks.
        clone = subprocess.run(["sh", "-ec", printed_block(instructions, "CLONE")], cwd=profile,
                               env=env, capture_output=True, timeout=30)
        self.assertEqual(clone.returncode, 0, clone.stderr)
        (profile / "bin/ng").write_text("""#!/bin/sh
set -e
if [ "$1" != --version ]; then
    test "$0" = "${TMPDIR%/tmp}/neo-grep/target/release/ng"
    test "${NG_INDEX_DIR-unset}" = "" && test "$NG_AUTO_INDEX" = 0 || exit 4
    test -d .git && test -f shop.rs || exit 5
    case "$1" in
        index)
            case "$*" in
                index|'index --only semantic') ;;
                *) exit 6 ;;
            esac
            if [ -s ./.ng-* ]; then
                test "$*" = 'index --only semantic'
                echo retry >> "$TMPDIR/queries"
            fi ;;
        grep|search)
            echo "$1 $NG_TRACE $NG_NO_INDEX" >> "$TMPDIR/queries" ;;
    esac
fi
exec "$REAL_NG" "$@"
""")
        record = self.stage_indexes(profile, env, instructions)
        shutil.copy(record / "identity", record / "checked")
        block = printed_block(instructions, "RECOVERY")
        other = self.home / "other"
        other.mkdir()
        result = self.run_indexes(profile, dict(env, TMPDIR=str(other)), block)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(list(other.iterdir()))
        release = profile / "neo-grep/target/release/ng"
        original = release.read_bytes()
        with release.open("a") as file:
            file.write("# changed without changing the version\n")
        result = self.run_indexes(profile, env, block)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((record / "failed").exists())
        release.write_bytes(original)
        head = instructions.splitlines()[0].split()[-1]
        result = self.run_indexes(profile, env, block.replace(head, "0" * len(head)))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, f"Candidate {head}\n")
        self.assertFalse((record / "failed").exists())

        result = self.run_indexes(profile, env, block)
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        self.assertEqual(result.stderr.count("cannot build text index"), 1)
        self.assertEqual(result.stderr.count("cannot build semantic index"), 1)
        self.assertEqual(result.stderr.count("File too large"), 2)
        self.assertNotIn("ng trace: walk", result.stderr)
        self.assertFalse(list((profile / "search").iterdir()))
        exact = ["grep 1 ", "grep  1"]
        semantic = ["search 1 ", "search  1"]
        self.assertEqual((profile / "tmp/queries").read_text().splitlines(),
                         (exact + semantic) * 3 + semantic * 2 + ["retry"] + semantic)
        repos = list((profile / "tmp").glob("*/repo"))
        self.assertEqual(len(repos), 2)
        partial, = (profile / "tmp").glob("*/repo/.ng-*")
        self.assertEqual(partial.stat().st_size, 128)
        self.assertEqual(partial.stat().st_mode & 0o777, 0o600)
        for repo in repos:
            interrupted = repo == partial.parent
            name = "interrupted" if interrupted else "failed"
            report = (record / name).read_text()
            self.assertIn(report, result.stdout)
            self.assertNotIn(str(profile), report)
            self.assertNotIn("ng trace:", report)
            self.assertIn("Both indexes, source and unrelated files unchanged.", report)
            self.assertTrue(report.endswith("Semantic retry passed.\n" if interrupted else "Combined retry passed.\n"))
            for other in ("keep", "notes"):
                self.assertEqual((repo / other).read_bytes(), b"unrelated")
            self.assertEqual((repo / "shop.rs").read_text(), "fn checkout() { charge(order); }\n")
            self.assertEqual(report.count("Index evidence: candidates."), 0 if interrupted else 3)
            self.assertEqual(report.count("Index evidence: read the semantic index."), 3)
            self.assertEqual(report.count("Answer matches NG_NO_INDEX=1."), 3 if interrupted else 6)
            self.assertEqual(report.count("mode 0600 inode"), 1 if interrupted else 2)
            index, = repo.glob("*.idx")
            for path in (index, index.with_suffix(".sem")):
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                self.assertGreater(path.stat().st_size, 0)
                if path.suffix == ".sem" or not interrupted:
                    self.assertIn(f" -> {path.stat().st_ino}\n", report)
            if interrupted:
                self.assertIn("SIGXFSZ stopped ng index --only semantic. Partial file 128 bytes, mode 0600.", report)
                self.assertIn("Text index and partial file unchanged.", report)
            else:
                self.assertIn("exited 2", report)
                self.assertIn("Text index write failed", report)
                self.assertIn("Semantic index write failed", report)
                self.assertIn("Retry replaced both indexes.", report)
        self.assertEqual((record / "recovered").read_bytes(), recovery_checksums(record))

    def test_printed_bad_recovery(self):
        profile, env, instructions = self.printed_stand()
        # Change one outcome at a time. The real binary still produces the files
        # and answers, including the limited and interrupted writes.
        wrapper = profile / "bin/ng"
        wrapper.write_text("""#!/bin/sh
set -e
if [ "$1" = index ]; then
    if [ "$(ulimit -f)" = 0 ] && [ "$FAULT" = error ]; then
        "$REAL_NG" "$@" 2> /dev/null || test "$?" = 2
        set -- *.idx
        echo "ng: cannot build text index $1: File too large (os error 27)" >&2
        exit 2
    fi
    if [ -s ./.ng-* ]; then
        case "$FAULT" in
            partial) chmod 644 ./.ng-* ;;
            retry) exit 0 ;;
            interrupt) kill -INT "$PPID"; exit 1 ;;
        esac
    fi
elif [ "$FAULT" = fallback ] && [ "$1" = search ] && [ "$NG_TRACE" = 1 ] && [ -s ./.ng-* ]; then
    echo 'ng: the semantic index is not used: read error' >&2
fi
exec "$REAL_NG" "$@"
""")
        wrapper.chmod(0o700)
        record = profile / "tmp/run"
        record.mkdir()
        env.update(PATH=f"{wrapper.parent}:{env['PATH']}", REAL_NG=os.path.join(self.env["PATH"], "ng"),
                   record=str(record))
        for fault, error in (("error", "separate file size errors"), ("partial", "Unexpected change"),
                             ("retry", "did not replace"), ("interrupt", "KeyboardInterrupt"),
                             ("fallback", "Fallback or unexpected diagnostic")):
            with self.subTest(fault=fault):
                case = "failed" if fault == "error" else "interrupted"
                command, = [line for line in instructions.splitlines() if f"check_indexes.py {case} " in line]
                result = self.run_indexes(profile, dict(env, FAULT=fault), command)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn(error, result.stderr)
                report = record / case
                self.assertNotIn("passed.", report.read_text())
                report.unlink()
