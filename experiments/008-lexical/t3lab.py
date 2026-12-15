"""t3code as a second dev set: its 240 queries (005) are split by sha256(id) into t3-dev and t3-test; raw generator only."""
import hashlib

from lab import *  # noqa: F403

ROWS = [json.loads(x) for x in (HERE.parent / "005-t3code-evalset" / "queries.jsonl").open()]
T3DEV = np.array([int(hashlib.sha256(q["id"].encode()).hexdigest(), 16) % 2 == 0 for q in ROWS])
CLS = np.array([q["class"] for q in ROWS])


class T3(Repo):
    def __init__(self):
        super().__init__("t3code")
        self.rerank = lambda *_: 0.0
        names = {p: i for i, p in enumerate(dict.fromkeys(c.file_path for c in self.chunks))}
        self.spans, self.files = self.rel, [np.array([self.file == names.get(p, -1) for p in sorted({g["path"] for g in q["relevant"]})]) for q in ROWS]

    def both(self, v):
        """array[query, (file raw10, file rec128, span raw10, span rec128)]"""
        s = generate(self, v)[0]
        out = []
        for rel in (self.files, self.spans):
            self.rel = rel
            out.append(self.evaluate(s)[:, [0, 2]])
        return np.hstack(out)


def t3show(res, mask, title):
    print(f"\n{title} ({mask.sum()} queries) | file raw10, rec128 | span raw10, rec128 | file raw10 by class: " + " ".join(sorted(set(CLS))))
    for v, e in res.items():
        m = e[mask].mean(0)
        print(f"{v:<44} {m[0]:.4f} {m[1]:.4f} | {m[2]:.4f} {m[3]:.4f} | " + " ".join(f"{e[mask & (CLS == c), 0].mean():.2f}" for c in sorted(set(CLS))), flush=True)
