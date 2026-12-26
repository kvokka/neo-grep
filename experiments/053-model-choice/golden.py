"""The fixture of `cargo test` for the table of 4 bits: golden.py. Writes tests/recipe/reference-053.json and results-053.json from
those of 043 and the dump of tests/recipe/repo in _cache/053/dump-fixture. The features of blink are of this prototype."""
import json
import subprocess

import models as m
from common import EXP, OWN
from features import OUT, Corpus, save

TESTS = EXP.parent / "tests/recipe"
BEFORE = "a5ccddb:tests/recipe/"


def before(name):
    return json.loads(subprocess.check_output(["git", "show", BEFORE + name], cwd=EXP.parent))


corpus = Corpus("dump-fixture")
made = corpus.dense("blink-code-16M-int8", m.quantized(m.table("blink-code-16M-int8"), 4, cut=3.5))
save("golden", made, "dump-fixture")
dump = json.loads((OWN / "dump-fixture/fixture.json").read_text())["queries"]
at = {q["query"]: (start, [f["path"] for f in q["files"]]) for q, start in zip(dump, corpus.starts)}
reference = before("reference-043.json")
for q in reference["queries"]:
    start, paths = at[q["query"]]
    assert sorted(paths) == sorted(q["files"])
    for i, path in enumerate(paths, start):
        q["files"][path][3], q["files"][path][11] = (float(made[k][i]) for k in ("file_vec", "path_vec"))
(TESTS / "reference-053.json").write_text(json.dumps(reference, ensure_ascii=False) + "\n")

tasks, variants, out = (OWN / f"golden-{x}.jsonl" for x in ("tasks", "variants", "out"))
tasks.write_text("".join(json.dumps({"set": "semble", "repo": "fixture", "targets": []}) + "\n" for _ in dump))
variants.write_text(json.dumps({"name": "golden", "hits": True, **{k: str(OUT / f"dump-fixture/golden.{k}") for k in made}}) + "\n")
subprocess.run([OWN / "lab-target/release/lab053", OWN / "dump-fixture", tasks, variants, out], check=True)
found = {q["query"]: hits for q, hits in zip(dump, json.loads(out.read_text())["hits"])}
old = before("results-043.json")
print(sum(found[q] != old[q] for q in old), "of", len(old), "lists differ from 043")
(TESTS / "results-053.json").write_text("{\n" + ",\n".join(f"{json.dumps(q, ensure_ascii=False)}: {json.dumps(found[q])}" for q in old) + "\n}\n")
