"""The prototype of 037 with both vectors of a file kept: `x` has the new one (root of the counts), `fv1` the one of 031. From experiments/bench:
    P="mise x -- uv run --with numpy --with scipy python ../040-symbol-repair"
"""
import pickle
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "037-tune-otp-juju"))
from final import *  # noqa: E402, F403

OWN = EXP / "_cache/040"
TEST_WORDS = re.compile(r"(?i)^(tests?|testings?|specs?|fixtures?|mocks?)$")


def candidates(dump="dump"):
    out = OWN / f"{dump}.pkl"
    if not out.exists():
        made = {}
        for d in sorted((CACHE / dump).iterdir()):
            r = Repo(d.name, dump)
            V = stored(r)
            g = sp.csr_matrix((np.ones(r.n, np.float32), (r.file_of, np.arange(r.n))), (len(r.files), r.n))
            for i in range(len(r.queries)):
                o = prepare037(r, i, V)
                o["fv1"] = l35.scaled(r.features[i][o["ids"], F["file_vec"]].astype(float))
                o["lines"], o["words"] = r.lines[o["ids"]], r.words[o["ids"]]
                o["raw5"] = V[o["ids"]] @ r.direction(i)
                made[d.name, i] = o
        pickle.dump(made, out.open("wb"))
    return pickle.load(out.open("rb"))


def with_fv(o, fv):
    x = o["x"].copy()
    x[:, F["file_vec"]] = fv
    return o | {"x": x}


def only_symbols(P, fv):
    """The vector that `fv` gives for a query that is one symbol, the new one for all others."""
    return {k: with_fv(o, fv(o)) if l31.is_symbol(bare(o["query"])) else o for k, o in P.items()}
