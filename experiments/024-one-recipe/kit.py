"""Shared: the tables of 020 (every feature of both recipes, tuning halves only), per-class tables, change against 017."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
CACHE = EXP / "_cache" / "024"
sys.path.insert(0, str(EXP / "020-semble-gap"))
import numpy as np  # noqa: E402
from fitlab import BASE, Table, baseline, boot, cv, fit, many, summary  # noqa: E402, F401

sys.path.insert(0, str(HERE))
PRIORS = ("extra_frac", "depth_frac", "n_lines", "path_vec", "doc75")
G20 = "*drop15-30"
F17, F20 = list(BASE), [*BASE, "ex_func", *(p + G20 for p in PRIORS)]
FIT17, FIT20 = {}, {"l2": 0.1, "t3w": 0.6}
CLASSES = ("symbol", "config-error", "nl-ident", "nl-code", "docs", "cross-lang-misc")
CATS = ("symbol", "semantic", "architecture")


def cat(d, k):
    return d.r[k[0]][1].c.tasks[k[1]]["category"]


def query(d, k):
    return d.r[k[0]][1].c.tasks[k[1]]["query"]


def keys(d, res, t3, c=None):
    return [k for k in res if k[0] != "t3short" and (k[0] == "t3code") == t3 and (c is None or cat(d, k) == c)]


def table(d, rows, base=None):
    """rows: {name: results}. One line each: both sets, then every class (file / span) and category."""
    for n, r in rows.items():
        m = summary({k: v for k, v in r.items() if k[0] != "t3short"})
        out = f"{n:<34} se {m['se']:.4f} t3 {m['t3_file']:.4f}/{m['t3_span']:.4f} |"
        out += " ".join(f"{c[:6]} {np.mean([r[k][0] for k in keys(d, r, True, c)]):.3f}/{np.mean([r[k][1] for k in keys(d, r, True, c)]):.3f}" for c in CLASSES) + " |"
        out += " ".join(f"{c[:5]} {np.mean([r[k][0] for k in keys(d, r, False, c)]):.3f}" for c in CATS)
        if base is not None:
            cut = {k: v for k, v in r.items() if k[0] != "t3short"}
            out += " | " + " ".join("{:+.3f}[{:+.3f},{:+.3f}]".format(*boot(cut, base, s, c)) for s, c in (("se", 0), ("t3", 0), ("t3", 1)))
        print(out, flush=True)
PROBES = ("name", "dup", "message", "key", "words", "doc", "name+", "typo", "value", "gap", "doc/3", "doc/2")


class Probes(Table):
    """The probes of probes.py; the weights never see them."""

    def __init__(self, tab="probe"):
        import pickle

        from lab import DEV, Judge
        self.r = {r: pickle.load((CACHE / tab / f"{r}.pkl").open("rb")) for r in ("t3code", *DEV)}
        self.j = {r: Judge(s) for r, (_, s) in self.r.items()}
        self.ks = [(r, q) for r, (ts, _) in self.r.items() for q, t in enumerate(ts) if t]

    def run(self, feats, b, gap=3.0):
        """{(repo, q): (file NDCG@10, span NDCG@10, first file right)}"""
        from common import t3
        out = {}
        for r, q in self.ks:
            t, s = self.r[r][0][q], self.r[r][1]
            m = t3.score(self.j[r].hits(fit.order(t, fit.design(t, feats) @ b, gap=gap)), s.c.tasks[q]["targets"])
            out[r, q] = (m["file"]["ndcg10"], m["span"]["ndcg10"], m["file"]["s1"])
        return out

    def table(self, rows, base):
        """Change of the file and the span NDCG@10 against base; * = the 95% interval of the file change excludes zero."""
        for big in (True, False):
            ks = {c: [k for k in self.ks if cat(self, k) == c and (k[0] == "t3code") == big] for c in PROBES}
            print(f"{'t3code' if big else 'semble tuning repositories':<38}" + "".join(f"{c + ' ' + str(len(v)):>15}" for c, v in ks.items()))
            print(f"{'017, file / span':<38}" + "".join(f"{np.mean([base[k][0] for k in v]):>9.3f}/{np.mean([base[k][1] for k in v]):.3f}" for v in ks.values()))
            for n, r in rows.items():
                out = f"{n:<38}"
                for v in ks.values():
                    y = np.array([r[k][:2] for k in v]) - np.array([base[k][:2] for k in v])
                    lo, hi = np.percentile(y[np.random.default_rng(0).integers(0, len(y), (4000, len(y))), 0].mean(1), [2.5, 97.5])
                    out += f"{y[:, 0].mean():>+8.3f}{'*' if lo > 0 or hi < 0 else ' '}{y[:, 1].mean():+.3f}"
                print(out, flush=True)


def fitted(d, qs, feats, l2=1.0, t3w=1.0):
    return fit.train(d, [(r, q, w * (t3w if r == "t3code" else 1)) for r, q, w in qs], feats, l2)


def attach(d, which):
    """Puts the numbers of evidence.py next to the gates of 020."""
    import pickle
    for r, (ts, _) in d.r.items():
        for t, e in zip(ts, pickle.loads((CACHE / f"evidence-{which}" / f"{r}.pkl").read_bytes())):
            if t:
                n = [t["names"].index(x) for x in ("ex_func", "ex_type")]
                t["gate"] |= e | {"defs": int((t["X"][:, n].max(1) > 0).sum())}  # candidate files that define a name of the query
    return d


def tables():
    """(017's pool, 020's pool, probes), with evidence"""
    return attach(Table(tab="tab-0-0"), "tab"), attach(Table(tab="tab-64-0"), "tab"), attach(Probes(), "probe")


def idf_gate(a, b):
    return lambda t: min(max((b - t["gate"]["isum"]) / (b - a), 0), 1)


def soft(a, b=1.0):
    """1 while the longest run of two or more parts has up to a of the query's weight, 0 from b on."""
    return lambda t: 1.0 if t["gate"]["run_n"] < 2 else min(max((b - t["gate"]["run"]) / max(b - a, 1e-9), 0), 1)


def gates(**more):
    g = fit.GATE
    g["W"] = lambda t: float(t["gate"]["parts"] < 2 or not t["gate"]["whole"])
    for n, f in more.items():
        g[n] = f
    return g


def product(*names):
    return lambda t: float(np.prod([fit.GATE[n](t) for n in names]))


def train_on(d, qs, feats, start, l2):
    """fit.train, with the score of recipe 017 (its weights `start`) added to every file and not changed."""
    from scipy.optimize import minimize
    X, off, sizes, ys, ws = [], [], [], [], []
    for r, q, w in qs:
        t = d.r[r][0][q]
        y = np.array([d.j[r].gain(q, f) for f in t["files"]], float)
        if not y.any() or y.all():
            continue
        X.append(fit.design(t, feats)); off.append(fit.design(t, F17) @ start); sizes.append(len(y)); ys.append(y / y.sum()); ws.append(w)
    X, off, y, w = np.vstack(X).astype(float), np.concatenate(off), np.concatenate(ys), np.array(ws)
    w = w * (820 / w.sum())
    at = np.concatenate([[0], np.cumsum(sizes)[:-1]])
    qid = np.repeat(np.arange(len(sizes)), sizes)

    def loss(b):
        s = X @ b + off
        m = np.maximum.reduceat(s, at)
        e = np.exp(s - m[qid])
        z = np.add.reduceat(e, at)
        return -(w[qid] * y * (s - m[qid] - np.log(z)[qid])).sum() + l2 * (b @ b) / 2, X.T @ (w[qid] * (e / z[qid] - y)) + l2 * b

    return minimize(loss, np.zeros(X.shape[1]), jac=True, method="L-BFGS-B", options={"maxiter": 500}).x


def fit_on(d0, d, qs, feats, l2=0.1, t3w=0.6):
    """Weights of 017's features, refitted as 017 was, then of the rest on top of them."""
    a = fit.train(d0, qs, F17)
    return np.concatenate([a, train_on(d, [(r, q, w * (t3w if r == "t3code" else 1)) for r, q, w in qs], feats, a, l2)])


def cv_on(d0, d, qs, feats, l2=0.1, t3w=0.6, gap=3.0):
    """Held-out metrics of F17 + feats with 017's part fitted first; both fits leave the fold out."""
    f, out = fit.folds(qs), {}
    for k in range(f.max() + 1):
        b = fit_on(d0, d, [x for x, i in zip(qs, f) if i != k], feats, l2, t3w)
        for (r, q, _), i in zip(qs, f):
            if i == k:
                t = d.r[r][0][q]
                out[r, q] = d.j[r].score(q, fit.order(t, fit.design(t, [*F17, *feats]) @ b, gap=gap))
    return out
