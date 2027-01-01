"""Cases of named files that 049 did not have: context and other flags that print in a way of their own, and what is still read whole.

Usage: flags.py OUT.json ROUNDS      (through stage.sh of 047, using the same inputs as named.py of 049)
"""
import sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "047-final-measurement"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "049-final-measurement-2"))
from named import measure, prepare

scratch = tempfile.TemporaryDirectory()
D = Path(scratch.name)
prepare(D, "050")

D = Path(os.environ["NG"]).parent / "big"
CASES = {
    "text 20 MB, -C2, some matches": ["-C2", "Worker", "20MB.txt"], "text 20 MB, -C2, no match": ["-C2", "zzzq", "20MB.txt"],
    "text 20 MB, -m1": ["-m1", "pull", "20MB.txt"], "text 20 MB, -b, many matches": ["-b", "pull", "20MB.txt"],
    "text 20 MB, --json, many matches": ["--json", "pull", "20MB.txt"], "text 20 MB, -U": ["-U", "pull\\n", "20MB.txt"],
    "text 20 MB, regex, no match": [r"[a-z]+\d{9}", "20MB.txt"],
    "binary 4 MB, -C2, no match": ["-C2", "zzzq", "4MB.bin"], "binary 4 MB, -b, match": ["-b", "ripgrep", "4MB.bin"],
    "binary 4 MB, -c": ["-c", "ripgrep", "4MB.bin"], "binary 4 MB, --json, match": ["--json", "ripgrep", "4MB.bin"], "binary 4 MB, -U": ["-U", "ripgrep\\n", "4MB.bin"],
    "one line of 13 MB, -c": ["-c", "Zone", "one-line.map"], "one line of 13 MB, -o": ["-o", "Zone", "one-line.map"], "one line of 13 MB, -v": ["-v", "ZZZQ", "one-line.map"],
    "one line of 13 MB, unbounded": ["-i", "zone[a-z]*", "one-line.map"],
}
measure.checks = lambda _: ((name, "rg", D, args, {}) for name, args in CASES.items())
sys.argv[3:] = ["flags"]
measure.main()
