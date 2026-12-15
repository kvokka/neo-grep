"""golden.json: gate, candidate files, the new features and the final order of recipe 020 on two small repos, for the Rust port.
golden.py writes it, golden.py check compares it with a new run. Earlier stages: ../017-consolidation/golden.json."""
import json
import sys

from common import EXP, HERE, bench
from recipe import FEATURES, Index, base_name, model, name_stems, np, path_words

QUERIES = {n: list(r["queries"]) for n, r in json.loads((EXP / "017-consolidation" / "golden.json").read_text())["repos"].items()}
r = lambda v: round(float(v), 4)  # noqa: E731


def run():
    out = {"feature order": [*FEATURES, "file score"], "weights": model(), "repos": {}}
    for name, qs in QUERIES.items():
        ix = Index.from_dir(bench.repo_dir(bench.load_specs()[name])).extend()
        repo = {"files": {p: {"base name": base_name(p), "name stems": name_stems(p), "path words": path_words(p), "lines": ix.lines[i], "depth": ix.depth[i], "parts": ix.file_len[i]} for i, p in enumerate(ix.paths)},
                "mean depth": r(ix.mean_depth), "mean parts": r(ix.mean_len), "queries": {}}
        for q in qs:
            c = ix.candidates(q)
            X = np.array([[x[f] for f in FEATURES] for x in c["rows"]])
            val = X @ np.array([model()[f] for f in FEATURES])
            repo["queries"][q] = {"gate": r(c["gate"]), "candidate files": len(c["files"]),
                                  "files in order": {ix.paths[c["files"][i]]: [*map(r, X[i]), r(val[i])] for i in np.argsort(-val, kind="stable")[:10]},
                                  "top 10": [[f"{h['path']}:{h['start_line']}-{h['end_line']}", r(h["score"])] for h in ix.search(q)]}
        out["repos"][name] = repo
    return json.loads(json.dumps(out))


if __name__ == "__main__":
    f = HERE / "golden.json"
    if sys.argv[1:] == ["check"]:
        assert json.loads(f.read_text()) == run()
        print("golden.json holds")
    else:
        f.write_text(json.dumps(run(), indent=1, ensure_ascii=False) + "\n")
