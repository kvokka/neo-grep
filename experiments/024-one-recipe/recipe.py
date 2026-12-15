"""Recipe 024 = the weights of recipe 017, untouched, + `ex_func` + the five file-property features of 020 behind a new gate.

    cd experiments/bench; HF_HUB_OFFLINE=1 mise x -- uv run --with snowballstemmer python ../024-one-recipe/recipe.py DIR "query"

Candidates, features and index data are those of 020 (../020-semble-gap/recipe.py). Only `gate` and the weights in model.json are new.
"""
import importlib.util
import json
import sys
from functools import cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "020-semble-gap"))

_s = importlib.util.spec_from_file_location("r20", HERE.parent / "020-semble-gap" / "recipe.py")
r20 = sys.modules["r20"] = importlib.util.module_from_spec(_s)
_s.loader.exec_module(r20)
sys.path.insert(0, str(HERE))
from r17 import PART, STOP, SYMBOL, TEXT_POOL, WORD, stem, stems  # noqa: E402
from r20 import FEATURES, GATED  # noqa: E402, F401

IDF = r20.GATE  # (15, 30): what 020 had, the whole gate there
SAID = 0.7  # this share of the query, word for word in one text, shuts the gate
r20.GATE = (1e9, 2e9)  # 020's own gate always open: its rows come without a gate


def parts(text):
    return [p.lower() for w in WORD.findall(text) for p in PART.findall(w)]


def said(query, text, weight):
    """Share of the query's weight in parts that the text has next to the same neighbour as the query."""
    have = set(zip(text, text[1:]))
    ok = [pair in have for pair in zip(query, query[1:])]
    return sum(w for w, a, b in zip(weight, [False, *ok], [*ok, False]) if a or b)


class Index(r20.Index):
    def gate(self, q, c):
        """How much the properties of a file count, 0 to 1. c: what `candidates` found."""
        content = list(dict.fromkeys(s for w in WORD.findall(q) if w.lower() not in STOP for s in stems(w) if len(s) > 1))
        content = list(dict.fromkeys(x[0] if self.typos and (x := self.correct(t)) else t for t in content))
        p = parts(q)
        weight = [self.idf(stem(x)) for x in p]
        share = max((said(p, parts(self.text(x)), weight) for x in c["order"][:TEXT_POOL]), default=0.0) / (sum(weight) or 1.0)
        one = bool(SYMBOL.match(q.strip())) and len(set(c["exact"]) & set(c["files"])) == 1  # functions and types, names equal in case
        rare = min(max((IDF[1] - sum(map(self.idf, content))) / (IDF[1] - IDF[0]), 0.0), 1.0)
        return {"idf": rare, "said": share, "one definition": one, "gate": 0.0 if one or share >= SAID else rare}

    def candidates(self, q):
        c = super().candidates(q)
        if c:
            c["why"] = self.gate(q, c)
            c["gate"] = c["why"]["gate"]
            c["rows"] = [r | {f: r[f] * c["gate"] for f in GATED} for r in c["rows"]]
        return c

    def search(self, q, k=10, w=None):
        return super().search(q, k, w or model())


@cache
def model():
    return json.loads((HERE / "model.json").read_text())["weights"]


def selfcheck():
    assert parts("resolveMarkdownFile_icon2") == ["resolve", "markdown", "file", "icon", "2"]
    assert said(["a", "b", "c", "d"], ["x", "c", "d", "a", "c", "b"], [1, 2, 3, 4]) == 7
    assert said(["a"], ["a"], [1]) == 0  # one word alone has no neighbour: it says nothing about a place


if __name__ == "__main__":
    selfcheck()
    for h in Index.from_dir(sys.argv[1]).search(sys.argv[2]):
        print(f"{h['score']:8.3f}  {h['path']}:{h['start_line']}-{h['end_line']}")
