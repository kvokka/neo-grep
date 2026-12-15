"""golden.json: every stage of recipe.py on two small benchmark repos, for the Rust port. golden.py check compares the file with a new run."""
import json
import sys

from recipe import FEATURES, HERE, Index, model, np, terms

sys.path.insert(0, str(HERE.parent / "bench"))
import bench  # noqa: E402

QUERIES = {"flask": ["url_for", "how does the blueprint register routes", "Blueprint", "session cookie signing", "streaming response with context", "reqest context teardown"],
           "express": ["res.redirect", "how app.render resolves views", "javascript middleware error handling tests", "Router"]}
WORDS = ["getHTTPResponse", "retry_delay", "RetryDelays", "utf8", "HTTP2Server", "__init__", "websockets", "parseJSON", "x"]
r = lambda v: round(float(v), 4)  # noqa: E731


def run():
    out = {"weights": model(), "terms": {w: {"any field": terms(w)[0], "name and stem fields": terms(w)[1]} for w in WORDS}, "repos": {}}
    for name, qs in QUERIES.items():
        ix = Index.from_dir(bench.repo_dir(bench.load_specs()[name]))
        at = lambda c: f"{ix.paths[ix.chunks[c][0]]}:{ix.chunks[c][1]}-{ix.chunks[c][2]}"  # noqa: B023, E731
        repo = {"files": len(ix.paths), "chunks": ix.n, "terms in the dictionary": len(ix.post), "postings": sum(len(i) for i, _ in ix.post.values()),
                "chunks of the first 2 files": [{"chunk": at(c), "header": ix.chunks[c][5]} for c in range(ix.first[2])][:20],
                "definitions of the first 2 files": [[n, k, line] for d in ix.defs[:2] for _, k, line, n in d][:20], "queries": {}}
        for q in qs:
            c = ix.candidates(q)
            w = [c["rows"][i] for i in range(len(c["files"]))]
            val = [sum(model()[f] * x[f] for f in FEATURES) for x in w]
            best = np.argsort(-np.array(val), kind="stable")[:10]
            first = int(c["order"][0])
            byte = lambda t, ch: next((int(b) for i, b in zip(*ix.post[t]) if i == ch), 0) if t in ix.post else 0  # noqa: B023, E731
            repo["queries"][q] = {
                "terms, sqrt(x) * idf": {t: r(g) for t, g in c["weights"]},
                "best BM25F chunk": {"chunk": at(first), "postings, u8": {t: b for t, _ in c["weights"] if (b := byte(t, first))}},
                "BM25F top 10": [[at(x), r(c["score"][x])] for x in c["order"][:10]],
                "Shimmer of these 10": [r(x) for x in ix.shimmer(q, c["order"][:10])],
                "candidate files": len(c["files"]),
                "features of the 10 best files": {ix.paths[c["files"][i]]: [r(w[i][f]) for f in FEATURES] + [r(val[i])] for i in best},
                "top 10": [[f"{h['path']}:{h['start_line']}-{h['end_line']}", r(h["score"])] for h in ix.search(q)]}
        out["repos"][name] = repo
    out["feature order"] = [*FEATURES, "file score"]
    return json.loads(json.dumps(out))


if __name__ == "__main__":
    f = HERE / "golden.json"
    if sys.argv[1:] == ["check"]:
        assert json.loads(f.read_text()) == run()
        print("golden.json holds")
    else:
        f.write_text(json.dumps(run(), indent=1, ensure_ascii=False) + "\n")
