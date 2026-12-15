"""Compute exact.jsonl (ripgrep 16) and structural.jsonl (ast-grep 0.51) for the pinned t3code checkout.

Usage: uv run python gen_checks.py ~/proj/work/t3code
Both tools run from the repository root with their default filters (.gitignore honoured, hidden
files and directories such as .github and the vendored .repos skipped, binary files skipped).
The checkout must be clean at commit 1b86da638c.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
REPO = sys.argv[1] if len(sys.argv) > 1 else str(Path.home() / "proj/work/t3code")
RG = shutil.which("rg") or "rg"
SG = shutil.which("ast-grep") or "ast-grep"

# (id, pattern, flags, path)
EXACT = [
    ("ex-01", "T3CODE_DEV_AUTH_TOKEN", ["-F"], "."),
    ("ex-02", "Duplicate attachment ids are not allowed.", ["-F"], "."),
    ("ex-03", "This redirect URL does not belong to the current sign-in.", ["-F"], "."),
    ("ex-04", "linked_environments_off", ["-F"], "."),
    ("ex-05", "Effect.fn(", ["-F"], "apps/server/src"),
    ("ex-06", "yield* Effect.logWarning(", ["-F"], "."),
    ("ex-07", "Schema.TaggedError<", ["-F"], "packages"),
    ("ex-08", "oxlint-disable-next-line", ["-F"], "."),
    ("ex-09", "settings → labs", ["-F", "-i"], "."),
    ("ex-10", "→", ["-F"], "docs"),
    ("ex-11", "T3CODE_[A-Z0-9_]+", [], "."),
    ("ex-12", r"export (async )?function \w+Atom\b", [], "apps/web/src"),
    ("ex-13", r"^import \* as \w+ from \"effect/\w+\";$", [], "packages/shared/src"),
    ("ex-14", r"\bTODO\b", [], "."),
    ("ex-15", r"process\.env\.[A-Z_]+", [], "scripts"),
    ("ex-16", r"https://[a-z0-9.-]+\.t3\.codes", [], "."),
    ("ex-17", r"\d+_\d{3}", [], "apps/server/src/orchestration-v2"),
    ("ex-18", r"^#{2} ", [], "docs/user"),
    ("ex-19", r"(?i)websocket", [], "packages/client-runtime/src"),
    ("ex-20", r"fun \w+\(", [], "apps/mobile/modules"),
    ("ex-21", "tailscale", ["-i"], "."),
    ("ex-22", "worktree", ["-i"], "docs"),
    ("ex-23", "sqlite", ["-i", "-F"], "apps/server/src/persistence"),
    ("ex-24", "pairing url", ["-i", "-F"], "."),
    ("ex-25", "layer", ["-w"], "apps/server/src"),
    ("ex-26", "make", ["-w"], "packages/contracts/src"),
    ("ex-27", "id", ["-w", "-i"], "infra/relay/src"),
    ("ex-28", "ProviderInstanceId", ["-w"], "."),
    ("ex-29", "null", ["-w", "-F"], "native"),
    ("ex-30", r"Config\.(Boolean|String|Int|Redacted)\(\"[A-Z_]+\"", [], "."),
]

# (id, lang, pattern, path)
STRUCTURAL = [
    ("st-01", "ts", "Effect.fn($NAME)", "apps/server/src"),
    ("st-02", "ts", "Schema.TaggedError<$T>()($$$ARGS)", "packages/contracts/src"),
    ("st-03", "ts", "yield* Effect.logWarning($$$ARGS)", "apps/server/src"),
    ("st-04", "ts", "Config.Boolean($NAME)", "."),
    ("st-05", "ts", "new URL($A)", "packages/shared/src"),
    ("st-06", "ts", "JSON.parse($A)", "apps/server/src"),
    ("st-07", "ts", "console.log($$$A)", "scripts"),
    ("st-08", "ts", "$A ?? $B", "packages/client-runtime/src/state"),
    ("st-09", "ts", "export const $NAME = Effect.gen(function* () { $$$BODY })", "apps/server/src"),
    ("st-10", "ts", "Layer.effect($A, $B)", "packages"),
    ("st-11", "tsx", "useEffect($FN, [])", "apps/web/src"),
    ("st-12", "tsx", "<T>$$$CHILDREN</T>", "apps/web/src/components/settings"),
    ("st-13", "tsx", "useState($INIT)", "apps/mobile/src"),
    ("st-14", "rust", "fn $NAME($$$ARGS) -> Result<$T> { $$$BODY }", "native"),
    ("st-15", "kotlin", "override fun $NAME($$$ARGS) = $BODY", "apps/mobile-nitro/Modules"),
]


def run(cmd: list[str]) -> str:
    out = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if out.returncode not in (0, 1):
        raise SystemExit(f"{cmd}: {out.stderr}")
    return out.stdout


def exact_counts(pattern: str, flags: list[str], path: str) -> tuple[int, int]:
    # --count reports matching lines per file; --no-config keeps a user's ripgreprc out of it.
    lines = run([RG, "--no-config", "--count", *flags, "-e", pattern, "--", path]).splitlines()
    return sum(int(line.rsplit(":", 1)[1]) for line in lines), len(lines)


def structural_count(lang: str, pattern: str, path: str) -> int:
    out = run([SG, "run", "--lang", lang, "--pattern", pattern, "--json=stream", path])
    return sum(1 for line in out.splitlines() if line.strip())


def main() -> None:
    with open(HERE / "exact.jsonl", "w") as f:
        for id_, pattern, flags, path in EXACT:
            lines, files = exact_counts(pattern, flags, path)
            assert files > 0, f"{id_} matches nothing"
            f.write(json.dumps({"id": id_, "pattern": pattern, "flags": flags, "path": path,
                                "expected_match_lines": lines, "expected_files": files}, ensure_ascii=False) + "\n")
            print(id_, lines, files)
    with open(HERE / "structural.jsonl", "w") as f:
        for id_, lang, pattern, path in STRUCTURAL:
            n = structural_count(lang, pattern, path)
            assert n > 0, f"{id_} matches nothing"
            f.write(json.dumps({"id": id_, "lang": lang, "pattern": pattern, "path": path, "expected_matches": n}) + "\n")
            print(id_, n)


if __name__ == "__main__":
    main()
