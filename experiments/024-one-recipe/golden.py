"""golden.json: the gate with its three reasons, the features and the order of recipe 024 on two small repositories, for the Rust port.
golden.py writes it, golden.py check compares it with a new run. What a file has (lines, name stems, path words): ../020-semble-gap/golden.json."""
import json
import sys

from kit import EXP, HERE, np

import recipe
from common import bench
from recipe import FEATURES, Index, model

QUERIES = {n: list(r["queries"]) for n, r in json.loads((EXP / "017-consolidation" / "golden.json").read_text())["repos"].items()}
# the gate: one definition; a message word for word, then with a word missing; the parts of a name; nothing of it; half open
MORE = {"flask": ["SecureCookieSessionInterface", "Working outside of application context", "Working outside application context", "url for", "session", "where are the signed cookies of a session read and written back"],
        "express": ["compileETag", "res send file", "how is the query string of a request parsed"]}
r = lambda v: round(float(v), 4)  # noqa: E731


def run():
    out = {"feature order": [*FEATURES, "file score"], "weights": model(), "idf": recipe.IDF, "said": recipe.SAID, "repos": {}}
    for name, qs in QUERIES.items():
        ix = Index.from_dir(bench.repo_dir(bench.load_specs()[name])).extend()
        got = out["repos"][name] = {}
        for q in [*qs, *MORE[name]]:
            c = ix.candidates(q)
            X = np.array([[x[f] for f in FEATURES] for x in c["rows"]])
            val = X @ np.array([model()[f] for f in FEATURES])
            got[q] = {"why": {k: v if isinstance(v, bool) else r(v) for k, v in c["why"].items()}, "candidate files": len(c["files"]),
                      "files in order": {ix.paths[c["files"][i]]: [*map(r, X[i]), r(val[i])] for i in np.argsort(-val, kind="stable")[:10]},
                      "top 10": [[f"{h['path']}:{h['start_line']}-{h['end_line']}", r(h["score"])] for h in ix.search(q)]}
    return json.loads(json.dumps(out))


if __name__ == "__main__":
    recipe.selfcheck()
    f = HERE / "golden.json"
    if sys.argv[1:] == ["check"]:
        assert json.loads(f.read_text()) == run()
        print("golden.json holds")
    else:
        f.write_text(json.dumps(run(), indent=1, ensure_ascii=False) + "\n")
        for n, qs in json.loads(f.read_text())["repos"].items():
            for q, v in qs.items():
                print(n, repr(q), v["why"])
