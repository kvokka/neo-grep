"""Zero-df fallback on synthetic typos and abbreviations of the queries. Raw generator only (dense is not recomputed).

Typo: one seeded edit (delete, insert, substitute or transpose, never the first letter) in the content word of the query
with the highest idf x tf evidence = the longest word of 5+ letters that the repo contains.
Abbreviation: every word of ABBR in the query is replaced by its short form.
Run: typos.py [dev|test]
"""
import random

from lab import *  # noqa: F403
from recipe import RECIPE

ABBR = {"configuration": "cfg", "config": "cfg", "configure": "cfg", "context": "ctx", "request": "req", "requests": "reqs", "response": "resp", "message": "msg",
        "messages": "msgs", "connection": "conn", "connections": "conns", "database": "db", "authentication": "auth", "initialization": "init", "implementation": "impl",
        "function": "fn", "functions": "fns", "parameter": "param", "parameters": "params", "argument": "arg", "arguments": "args", "environment": "env",
        "directory": "dir", "library": "lib", "buffer": "buf", "string": "str", "strings": "strs", "error": "err", "errors": "errs", "command": "cmd", "commands": "cmds",
        "package": "pkg", "server": "srv", "service": "svc", "index": "idx", "number": "num", "allocator": "alloc", "memory": "mem", "expression": "expr", "expressions": "exprs",
        "statement": "stmt", "pointer": "ptr", "reference": "ref", "references": "refs", "variable": "var", "variables": "vars", "attribute": "attr", "attributes": "attrs",
        "object": "obj", "process": "proc", "dependency": "dep", "dependencies": "deps", "specification": "spec", "synchronization": "sync", "asynchronous": "async",
        "repository": "repo", "document": "doc", "documentation": "docs", "button": "btn", "window": "win", "manager": "mgr", "handler": "hdlr", "temporary": "tmp", "utility": "util", "utilities": "utils",
        "source": "src", "destination": "dst", "property": "prop", "properties": "props", "callback": "cb", "information": "info", "maximum": "max", "minimum": "min", "operation": "op", "operations": "ops"}
L = "abcdefghijklmnopqrstuvwxyz"


def typo(w, rng):
    while True:
        i, op = rng.randrange(1, len(w)), rng.choice("dist")
        x = {"d": w[:i] + w[i + 1:], "i": w[:i] + rng.choice(L) + w[i:], "s": w[:i] + rng.choice(L) + w[i + 1:],
             "t": w[:i - 1] + w[i] + w[i - 1] + w[i + 1:] if i > 1 else w}[op]
        if x.lower() != w.lower():
            return x


def corrupt(R, kind, seed=0):
    d, _ = R.dictionary("porter")
    out, hit = [], []
    for qi, t in enumerate(R.tasks):
        q, rng = t["query"], random.Random(f"{seed}{R.name}{t['query']}")
        if kind == "abbr":
            n = re.sub(r"[A-Za-z]+", lambda m: ABBR.get(m.group().lower(), m.group()), q)
        else:
            ws = [m for m in re.finditer(r"[A-Za-z]{5,}", q) if m.group().lower() not in bench._STOP and any(p in d for _, p in terms(m.group(), "porter"))]
            n = q
            if ws:
                m = max(ws, key=lambda m: len(m.group()))
                n = q[:m.start()] + typo(m.group(), rng) + q[m.end():]
        out.append(n), hit.append(n != q)
    return out, np.array(hit)


def work(a):
    name, kind, V = a
    R = Repo(name)
    R.rerank = lambda *_: 0.0  # raw only
    hit = np.ones(len(R.tasks), bool)
    if kind != "clean":
        qs, hit = corrupt(R, kind)
        R.set_queries(qs)
    fired = [sum(bool(R.fallback(w, next(v for v in V.values() if v.get("fallback")))) for raw, _, _ in q for k, w in terms(raw, "porter") if k == "p") for q in R.qraw]
    return name, kind, hit, np.array(fired) > 0, {vn: R.evaluate(*generate(R, v)[:2]) for vn, v in V.items()}


if __name__ == "__main__":
    B = RECIPE
    repos = SPLITS[sys.argv[1]]
    V = {"shimmer": SHIM, "recipe, no fallback": B, "neighbours, no fallback": opt(B, exp=0.6, exp_model="potion-code-16M-v2")}
    for n, kw in {"trigram .4 top3": dict(fallback="tri", tri_min=0.4), "trigram .5 top3": dict(fallback="tri", tri_min=0.5), "trigram .5 top1": dict(fallback="tri", tri_min=0.5, fb_top=1),
                  "trigram .6 top3": dict(fallback="tri", tri_min=0.6), "edit top1": dict(fallback="edit", fb_top=1), "edit top3": dict(fallback="edit"),
                  "edit+trigram .5 top3": dict(fallback="edit tri"), "edit+abbr top3": dict(fallback="edit abbr"), "edit+abbr top5": dict(fallback="edit abbr", fb_top=5), "abbr top3": dict(fallback="abbr")}.items():
        V[n] = opt(B, **kw)
    jobs = [(r, k, V) for k in ("clean", "typo", "abbr") for r in sorted(repos, key=lambda r: -(CACHE / f"{r}.pkl").stat().st_size)]
    with get_context("fork").Pool(4, maxtasksperchild=4) as p:
        res = p.map(work, jobs, chunksize=1)
    for kind in ("clean", "typo", "abbr"):
        rs = [r for r in res if r[1] == kind]
        hit, fired = np.concatenate([r[2] for r in rs]), np.concatenate([r[3] for r in rs])
        print(f"\n{kind}: {hit.sum()} changed queries of {len(hit)}, fallback fires on {(fired & hit).sum()}  (mean over the changed queries; last two columns: where it fires)")
        for vn in V:
            x = np.concatenate([r[4][vn] for r in rs])
            print(f"{vn:<24} ndcg10 {x[hit, 0].mean():.4f} rec10 {x[hit, 1].mean():.4f} rec128 {x[hit, 2].mean():.4f} | {x[hit & fired, 0].mean():.4f} {x[hit & fired, 2].mean():.4f}")
