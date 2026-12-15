"""The prototype of 040 on the dump of 043 (C++ headers read with the grammar of C++), with gravitino and velox. From experiments/bench:
    P="mise x -- uv run --with numpy --with scipy --with snowballstemmer python ../043-tune-gravitino-velox"
"""
import pickle
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "040-symbol-repair"))
import final040  # noqa: E402
import last  # noqa: E402
from final040 import *  # noqa: E402, F403

OWN = EXP / "_cache/043"
l35.CACHE = CACHE = OWN
LARGE = ("t3code", "juju", "otp", "gravitino", "velox")
TASKS = [*last.TASKS, *((s, i, s, q["class"], q["relevant"], q["id"]) for s in ("gravitino", "velox") for i, q in enumerate(t3.load_queries(t3.scope_of(s)[2])))]
SET, CLASS, REPO = (np.array([t[n] for t in TASKS]) for n in (2, 3, 0))
BIG = SET != "semble"


def repos(dump="dump"):
    for d in sorted((OWN / dump).iterdir()):
        yield Repo(d.name, dump)


def candidates(dump="dump", extra=None, name=None):
    """(repo, number) -> the inputs of the last step, as recipe 040 has them. extra(r, i, o): more to keep."""
    out = OWN / f"{name or dump}.pkl"
    if not out.exists():
        made = {}
        for r in repos(dump):
            V = stored(r)
            for i in range(len(r.queries)):
                o = prepare037(r, i, V)
                if extra:
                    extra(r, i, o)
                made[r.name, i] = recipe(o)
        pickle.dump(made, out.open("wb"))
    return pickle.load(out.open("rb"))


def run(P, tasks=TASKS, step=None, **kw):
    """Rows of `measure`. step: what gives the hits instead of `results`."""
    step = step or results
    return np.array([measure(s, step(P[r, i], **{**RECIPE, **kw}), t) for r, i, s, c, t, _ in tasks])


def star(text):
    low, high = (float(x) for x in text.split("[")[1].rstrip("]").split(","))
    return "*" if low > 0 or high < 0 else ""


def cell(d, groups=None):
    s = interval(d, groups)
    return s + star(s)


def line(name, new, old, classes=True):
    """One method in two lines: every set, then the classes over the five large sets, file / span."""
    d = new - old
    short = lambda m, j: (lambda s: s.split()[0] + star(s))(interval(d[m][:, j]))  # noqa: E731
    pair = lambda m: f"{short(m, 0)}/{short(m, 1)}"  # noqa: E731
    new2 = np.isin(SET, ("gravitino", "velox"))
    print(f"{name}\n   semble {cell(d[~BIG][:, 0], list(REPO[~BIG]))}, symbol {short(~BIG & (CLASS == 'symbol'), 0)} | " + " | ".join(f"{s} {pair(SET == s)}" for s in LARGE))
    print(f"   five {cell(d[BIG][:, 0])} / {cell(d[BIG][:, 1])} | grav+velox {cell(d[new2][:, 0])} / {cell(d[new2][:, 1])} | better/worse {(d[BIG][:, 1] > 1e-9).sum()}/{(d[BIG][:, 1] < -1e-9).sum()} | r100L {d[BIG][:, 2].mean():+.3f} lines {old[BIG][:, 3].mean():.1f}->{new[BIG][:, 3].mean():.1f}")
    if classes:
        print("   " + " | ".join(f"{c} {pair(BIG & (CLASS == c))}" for c in ("nl-code", "docs", "cross-lang-misc", "config-error", "nl-ident", "symbol")))
    sys.stdout.flush()


if __name__ == "__main__":
    P = candidates()
    x = run(P)
    for s in ("semble", *LARGE):
        print(s, (SET == s).sum(), x[SET == s].mean(0).round(4))
