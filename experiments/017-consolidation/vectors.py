"""Question 2, the file vector: simpler ways to build it, and what it is worth. vectors.py SCOPE-TAG

semble's way is the sum of unit chunk vectors. `text` = mean of the token rows of the whole file; `int8` = the same, rounded to
one byte per dimension; the query side with stopwords left out, or with each word weighted by the idf of BM25F.
"""
import pickle
import re
import sys

from fit import Data, baseline, cv, np, show
from lab import CACHE, STOP, TOKEN, Corpus, load, token_table
from refine import TEN as BASE


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9)


def build(names):
    from semble.index.dense import load_model
    f = CACHE / "fv.pkl"
    if f.exists():
        return pickle.load(f.open("rb"))
    model, _ = load_model()
    tok, e = token_table()
    raw = np.asarray(model.embedding, np.float32)
    out = {}
    for n in names:
        c = Corpus(n)
        enc = lambda ts: unit(np.array(model.encode(ts, max_length=None), np.float32))  # noqa: E731
        texts = [t[3] for t in c.files]
        fv = np.vstack([enc(texts[i:i + 256]) for i in range(0, len(texts), 256)])
        defs = enc([" ".join(re.sub(r"([a-z0-9])([A-Z])|_", r"\1 \2", d[0]) for d in o if d[1] in ("func", "type"))[:20000] or "x" for o in c.own])
        qs = [t["query"] for t in c.tasks]
        content = [" ".join(w for w in q.split() if re.sub(r"\W", "", w.lower()) not in STOP) or q for q in qs]
        rows = [[(w.lower(), raw[tok.encode(w, add_special_tokens=False).ids].sum(0)) for w in TOKEN.findall(q)] for q in qs]
        out[n] = {"text": fv, "int8": np.round(fv * 127 / np.abs(fv).max(1, keepdims=True)).astype(np.int8), "defs": defs, "chunks": c.fv, "path": c.pv, "q": c.qv, "q content": enc(content), "rows": rows}
    pickle.dump(out, f.open("wb"), protocol=5)
    return out


def put(d, col, score):
    for r, (ts, _) in d.raw.items():
        for q, t in enumerate(ts):
            if len(t["files"]):
                t["X"][:, t["names"].index(col)] = score(r, q, np.array(t["files"]))
    return d.pool(("bm",), 500)


if __name__ == "__main__":
    tag = sys.argv[1]
    d, B = Data(load(f"se-{tag}"), load(f"t3-{tag}"), pool=("bm",), k=500), baseline("all")
    V, qs = build(list(d.raw)), d.queries("dev")
    ref = cv(d, qs, BASE, gap=3)
    show("sum of unit chunk vectors", ref, B)
    show("without it", cv(d, qs, [f for f in BASE if f != "de_file"], gap=3), ref)
    for name, fk, qk in (("mean over the text", "text", "q"), ("same, int8", "int8", "q"), ("int8, query without stopwords", "int8", "q content"), ("chunks, query without stopwords", "chunks", "q content"), ("definition names", "defs", "q")):
        put(d, "de_file", lambda r, q, f, a=fk, b=qk: unit(V[r][a][f].astype(np.float32)) @ V[r][b][q])
        show(name, cv(d, qs, BASE, gap=3), ref)
