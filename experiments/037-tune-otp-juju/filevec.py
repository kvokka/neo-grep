"""Other ways to make one vector of a file: recall of the grade-2 file. $P/filevec.py WAY.."""
import scipy.sparse as sp

from last import *  # noqa: F403

WAYS = ("pow1", "pow1 words", "pow.7", "pow.5", "pow.3", "log", "pow.5 path3", "pow.5 center", "pow.5 ext", "pow.5 head", "n1 m1 c0 pow.5", "n1 m1 c0 pow.5 prose2", "n1 m1 c.4 pow.5 split prose2", "n1 m1 c.4 pow.7 split prose2")


WORDY = np.array([1.0 if re.search(r"\w", t) else 0.0 for t in json.loads((EXP.parent / "models/blink-code-16M-int8/tokenizer.json").read_text())["model"]["vocab"]])


def vectors(r, way):
    B = l35.blink()
    g = sp.csr_matrix((np.ones(r.n, np.float32), (r.file_of, np.arange(r.n))), (len(r.files), r.n))
    if m := re.match(r"n([\d.]+) m([\d.]+) c([\d.]+)", way):  # names, comments, code
        parts, power = [r.counts(x, 62500) for x in ("f_name", "f_comment", "f_code")], float(re.search(r"pow([\d.]+)", way)[1])
        if "prose" in way:  # the text of a file without names and comments is prose
            bare_ = np.array([p.lower().endswith((".md", ".mdx", ".rst", ".txt")) for p in r.paths]) if "md" in way else np.asarray(parts[1].sum(1)).ravel() + np.asarray(parts[0].sum(1)).ravel() == 0
            if "prose2" in way:
                bare_ = bare_ | np.array([p.lower().endswith((".md", ".mdx", ".rst", ".txt")) for p in r.paths])
            keep, move = sp.diags((~bare_).astype(np.float32)), sp.diags(bare_.astype(np.float32))
            parts[1], parts[2] = (parts[1] + move @ parts[2]).tocsr(), (keep @ parts[2]).tocsr()
        if "split" in way:  # every field has its own root
            C = sum(float(w) * x.power(power) for w, x in zip(m.groups(), parts) if float(w)).tocsr()
        else:
            C = sum(float(w) * x for w, x in zip(m.groups(), parts) if float(w)).tocsr().power(power)
        return l35.unit(np.asarray(C @ B))
    C = (g @ (r.text + r.head if "head" in way else r.text)).tocsr()
    if "words" in way:
        C = (C @ sp.diags(WORDY)).tocsr()
    if "log" in way:
        C.data = np.log1p(C.data)
    elif m := re.search(r"pow([\d.]+)", way):
        C.data = C.data ** float(m[1])
    if m := re.search(r"path(\d)", way):  # its words count like m words that occur once, for their share of the file
        C = (C + float(m[1]) * r.path).tocsr()
    V = l35.unit(np.asarray(C @ B))
    if "center" in way:
        V = l35.unit(V - V.mean(0))
    if "ext" in way:
        ext = np.array([p.rsplit(".", 1)[-1] for p in r.paths])
        for e in set(ext):
            m = ext == e
            if m.sum() > 20:
                V[m] -= V[m].mean(0) - V.mean(0)
        V = l35.unit(V)
    return V


def targets_of(r, targets):
    out = []
    for x in targets:
        if x.get("grade", 2) == 2:
            p = x["path"]
            out += [r.at[p]] if p in r.at else [f for q, f in r.at.items() if q.endswith("/" + p) or p.endswith("/" + q)]
    return out


if __name__ == "__main__":
    ways = sys.argv[1:] or WAYS
    got = defaultdict(list)
    for name in ("juju", "otp", "t3code", *sorted({t[0] for t in TASKS} - {"juju", "otp", "t3code"})):
        r = Repo(name)
        mine = [t for t in TASKS if t[0] == name and t[3] != "symbol"]
        D = np.array([r.direction(t[1]) for t in mine])
        for w in ways:
            S = vectors(r, w) @ D.T
            for n, (_, _, s, c, targets, _) in enumerate(mine):
                fs = targets_of(r, targets)
                group = "semble" if s == "semble" else ("long " if c != "nl-ident" else "ident ") + ("new" if s in NEW else s)
                got[group, w].append(min((int((S[:, n] > S[f, n]).sum()) + 1 for f in fs), default=10**6))
                if s in NEW and c != "nl-ident":
                    got[c, w].append(got[group, w][-1])
    for g in sorted({k[0] for k in got}):
        print(g, len(got[g, ways[0]]))
        for w in ways:
            v = np.array(got[g, w])
            print(f"   {w:20}" + " ".join(f"@{n}: {np.mean(v <= n):.3f}" for n in (1, 5, 10, 32, 64, 128, 256)) + f"  mrr {np.mean(1 / v):.3f}")
