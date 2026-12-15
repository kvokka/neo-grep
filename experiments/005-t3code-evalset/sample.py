"""Stratified random sample of candidate target files in t3code at the pinned commit.

Usage: uv run python sample.py ~/proj/work/t3code > candidates.txt
Strata = first two path components. Quota per stratum ~ sqrt(file count), so small areas
(docs, workflows, native) are not drowned by apps/web and apps/server.
"""

import math
import random
import re
import subprocess
import sys
from collections import defaultdict

COMMIT = "1b86da638c65818b59a5c166a7cd374294b442cd"
SKIP = re.compile(
    r"(^\"?\.repos/|node_modules/|/vendor/|_generated|generated|\.graphql\.ts$|/schema/|"
    r"pnpm-lock|\.lock$|\.min\.|\.snap$|\.ndjson$|^third-party-licenses|/i18n/translations/|"
    r"\.(png|svg|webp|ico|ttf|glb|jpg|jpeg|gif|mp4|mp3|wav|woff2?|patch|h|hpp)$)"
)


def main() -> None:
    repo = sys.argv[1]
    files = subprocess.run(
        ["git", "-C", repo, "ls-tree", "-r", "--name-only", COMMIT], capture_output=True, text=True, check=True
    ).stdout.split("\n")
    strata = defaultdict(list)
    for f in files:
        if f and not SKIP.search(f):
            parts = f.split("/")
            strata["/".join(parts[:2]) if len(parts) > 2 else parts[0] if len(parts) > 1 else "(root)"].append(f)
    rng = random.Random(5)
    for name in sorted(strata):
        fs = sorted(strata[name])
        k = min(len(fs), max(1, round(1.6 * math.sqrt(len(fs)))))
        for f in rng.sample(fs, k):
            print(f"{name}\t{f}")


if __name__ == "__main__":
    main()
