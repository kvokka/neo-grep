"""Rebuild the text inputs for named paths from the sources used in each run."""

import subprocess
import sys
import tempfile
from pathlib import Path

EXP = Path(__file__).resolve().parent.parent
# The commits for 048 and 049 contain the same grep.rs. Both runs of 050 used the later text.
SOURCES = {
    "049": "4cf4f8788e70b7f92ab29b8a7716631c22529fa2",
    "050": "a4abdfb612d45ef8e3808889d1ae5588ad0171a4",
}


def write_text_files(directory, experiment="049"):
    source = subprocess.check_output(
        ["git", "show", f"{SOURCES[experiment]}:src/grep.rs"], cwd=EXP.parent, timeout=30
    )
    text = (EXP / "_data/heldout/flow/CHANGELOG.md").read_bytes() + source
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        part = Path(tmp) / "text"
        part.write_bytes(b"fn a\n")
        part.replace(directory / "5B.txt")
        for mb in (2, 20, 200):
            copies, rest = divmod(mb * 1_000_000, len(text))
            with part.open("wb") as out:
                for _ in range(copies):
                    out.write(text)
                out.write(text[:rest])
            part.replace(directory / f"{mb}MB.txt")


if __name__ == "__main__":
    write_text_files(Path(sys.argv[1]))
