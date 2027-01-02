"""Files that the user names, text of 5 bytes to 200 MB, one line of 13 MB and binary files, with measure.py of 047.

Usage: named.py OUT.json ROUNDS [049|050]      (through stage.sh of 047, default 049)
The text files are those of named.sh of 048. The binary ones are ripgrep itself (4 MB), a pack of git (20 MB) and `ng` (67 MB).
"""
import os, shutil, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "047-final-measurement"))
import measure  # noqa: E402
sys.path.insert(0, str(measure.EXP / "048-named-paths"))
from named_text import write_text_files  # noqa: E402

def prepare(directory, experiment="049"):
    H = measure.HELDOUT
    write_text_files(directory, experiment)
    shutil.copy(H / "OrchardCore/src/OrchardCore.Modules/OrchardCore.Resources/wwwroot/Scripts/monaco-esm/monaco-loader.js.map", directory / "one-line.map")
    shutil.copy(shutil.which("rg"), directory / "4MB.bin")
    shutil.copy(next((H / "juju/.git/objects/pack").glob("*.pack")), directory / "20MB.pack")
    shutil.copy(os.environ["NG"], directory / "67MB.bin")


H = measure.HELDOUT
small = ["5B.txt", str(H / "OpenTripPlanner/pom.xml"), str(H / "flow/CHANGELOG.md")]
CASES = {
    "5 bytes": ["fn", "5B.txt"], "three small files": ["fn", *small], "2 MB, no match": ["zzzq", "2MB.txt"],
    "20 MB, no match": ["zzzq", "20MB.txt"], "20 MB, some matches": ["Worker", "20MB.txt"], "20 MB, -c, many matches": ["-c", "pull", "20MB.txt"],
    "20 MB, many matches": ["pull", "20MB.txt"], "200 MB, no match": ["zzzq", "200MB.txt"],
    "one line of 13 MB, no match": ["-w", "ZZZQ", "one-line.map"], "one line of 13 MB, printed": ["-w", "Zone", "one-line.map"],
    "binary 4 MB, no match": ["zzzq_never", "4MB.bin"], "binary 4 MB, match": ["ripgrep", "4MB.bin"],
    "binary 20 MB, no match": ["zzzq_never", "20MB.pack"], "binary 20 MB, regex, no match": [r"zzzq\w+never", "20MB.pack"], "binary 20 MB, match": ["[a-z]{4}", "20MB.pack"],
    "binary 20 MB, -a -c": ["-a", "-c", "ab", "20MB.pack"], "binary 67 MB, no match": ["zzzq_never", "67MB.bin"],
}
if __name__ == "__main__":
    scratch = tempfile.TemporaryDirectory()
    D = Path(scratch.name)
    prepare(D, *sys.argv[3:])
    measure.checks = lambda _: ((name, "rg", D, args, {}) for name, args in CASES.items())
    sys.argv[3:] = ["named"]
    measure.main()
