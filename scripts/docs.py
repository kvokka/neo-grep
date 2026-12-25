"""Check project prose and repository links, including new pages before staging."""

import os
import sys
from pathlib import Path
from subprocess import check_output, run

names = check_output(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"])
paths = (Path(os.fsdecode(name)) for name in names.split(b"\0") if name)
files = [p for p in paths if p.is_file() and not p.is_symlink()]
if not files:
    sys.exit("No files to check")

# Vale returns success for suggestions and warnings. The plugin requires clean output too.
failed = run(["vale", "sync", "--no-global", "--if-needed", "--plain-progress"]).returncode
if not failed:
    prose = run(["vale", "--no-global", "--cache", "--output=line", "--", *files], capture_output=True)
    sys.stdout.buffer.write(prose.stdout)
    sys.stderr.buffer.write(prose.stderr)
    failed = bool(prose.returncode or prose.stdout or prose.stderr)

links = run(["lychee", "--cache", "--include-fragments", "--root-dir", ".", "--no-progress", *sys.argv[1:], "--", *files])
sys.exit(bool(failed or links.returncode))
