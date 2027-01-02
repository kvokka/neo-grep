"""Exit policy and evidence shared by the three exact-search fuzz workers."""

from collections import Counter
import signal
import subprocess
import sys


class Oracle:
    def __init__(self):
        self.skips = Counter()

    def search(self, seed, command, args, cwd, env, *, compare_errors=False):
        rg = command[0] == "rg"
        context = f"seed {seed} {command} {args}"
        try:
            result = subprocess.run(command + args, cwd=cwd, stdin=subprocess.DEVNULL,
                                    capture_output=True, env=env, timeout=20)
        except subprocess.TimeoutExpired:
            if rg and "-U" in args and "-F" not in args and "-e" in args and args[args.index("-e") + 1] == "^":
                self.skips["rg -U ^ timeout"] += 1
                return None
            sys.exit(f"{context}: unexpected timeout")

        code = result.returncode
        if (rg and code == -signal.SIGABRT and b"grep-matcher" in result.stderr
                and b"assertion failed: start <= end" in result.stderr):
            self.skips["rg grep-matcher panic (start <= end)"] += 1
            return None
        if code not in (0, 1) and not (compare_errors and code == 2):
            reason = f"signal {-code}" if code < 0 else f"exit {code}"
            sys.exit(f"{context}: unexpected {reason}: {result.stderr[:300]!r}")
        return result

    def finish(self, total, *fields):
        skipped = f"skipped {self.skips.total()} {dict(self.skips)}"
        if not total:
            sys.exit(f"no completed comparisons, {skipped}")
        print("ok", total, *fields, skipped)
