"""The prototype of 035 on the dump of 037: the dev halves, otp and juju. From experiments/bench:
    P="mise x -- uv run --with numpy --with scipy python ../037-tune-otp-juju"; $P/lab.py same
"""
import importlib.util
import sys
from pathlib import Path

import numpy as np

EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP / "bench"))
_spec = importlib.util.spec_from_file_location("lab035", EXP / "035-nl-code-recall/lab.py")
l35 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(l35)
l35.CACHE = CACHE = EXP / "_cache/037"
import bench  # noqa: E402
import t3  # noqa: E402

l31, interval, Repo = l35.l31, l35.l31.interval, l35.Repo
WEIGHTS, NAMES, F = l35.WEIGHTS, l35.NAMES, l35.F
NEW = ("juju", "otp")


def asked():
    """(repo, number of the query in its dump, set, class, targets, id)"""
    for repo, i, t in l31.tasks("dev"):
        yield repo, i, "semble", t["category"], t["targets"], f"{repo}-{i}"
    for n, (_, _, t) in enumerate(l31.t3tasks("dev")):
        yield "t3code", n, "t3code", t["class"], t["relevant"], t["id"]
    for s in NEW:
        for i, q in enumerate(t3.load_queries(t3.scope_of(s)[2])):
            yield s, i, s, q["class"], q["relevant"], q["id"]


COLUMNS = ("file", "span", "r100L", "lines5", "cov5")


def measure(which, hits, targets):
    if which == "semble":
        s = bench.score_query(hits, targets)[0]
        return s, s, s, sum(h["end_line"] - h["start_line"] + 1 for h in hits[:5]), s
    s = t3.score(hits, targets)
    return s["file"]["ndcg10"], s["span"]["ndcg10"], s["span"]["r100L"], s["lines5"], s["span"]["cov5"]


if __name__ == "__main__":
    l35.same()
