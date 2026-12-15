"""How much the WordPiece vocabularies break terms apart: query words, and terms of relevant files' chunks. All 63 repos."""
from collections import Counter

from lab import *  # noqa: F403

STOP = bench._STOP


def single(words, model):
    t = wp(model)
    return {w: len(e.ids) for w, e in zip(words, t.encode_batch(words, add_special_tokens=False))}


rows = {}
C = {k: Counter() for k in ("query words", "query identifiers (camel/snake/digit)", "doc tokens, as written", "doc compound identifiers", "doc parts after splitting",
                            "definition names, as written", "definition names, parts")}
hit = Counter()
for r in REPOS:
    R = Repo(r)
    for qi, q in enumerate(R.qraw):
        for w, _, _ in q:
            if w.lower() in STOP or len(w) < 2:
                continue
            C["query words"][w] += 1
            if len(parts(w)) > 1:
                C["query identifiers (camel/snake/digit)"][w] += 1
    rel = np.zeros(R.n, bool)
    for m in R.rel:
        rel |= m.any(0)
    for f in FIELDS[:5]:
        tot = np.asarray(R.x[f][rel].sum(0)).ravel()
        for i in np.flatnonzero(tot):
            w, n = R.vocab[i], int(tot[i])
            if not w.isascii() or w.isdigit():
                continue
            ps = parts(w)
            C["doc tokens, as written"][w] += n
            if len(ps) > 1:
                C["doc compound identifiers"][w] += n
            for p in ps:
                C["doc parts after splitting"][p] += n
            if f == "name":
                C["definition names, as written"][w] += n
                for p in ps:
                    C["definition names, parts"][p] += n
print("share broken into 2+ wordpieces ('_' counts as a piece), by occurrence / by distinct word")
for k, c in C.items():
    ws = list(c)
    out = []
    for model in ("shimmer", "blink-code-16M"):
        s = single(ws, model)
        out.append(f"{model} {sum(n for w, n in c.items() if s[w] > 1) / sum(c.values()):.3f} / {sum(s[w] > 1 for w in ws) / len(ws):.3f}")
    print(f"{k:<40} n={sum(c.values()):>8} distinct={len(ws):>6}  " + "  ".join(out))
s = single(list(C["query words"]), "shimmer")
print([(w, wp("shimmer").encode(w, add_special_tokens=False).tokens) for w, n in C["query words"].most_common() if s[w] > 1][:40])
