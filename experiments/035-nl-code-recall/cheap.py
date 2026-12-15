"""The inherited score from what a query has in memory anyway: names in the texts of the best chunks against the definitions of the candidate files."""
from collections import Counter

from anchors import *  # noqa: F403

PART = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+")
WORD = re.compile(r"\w{5,}")


class Texts:
    """The words of a chunk, read from the tree."""

    def __init__(self):
        self.repos, self.words = {}, {}

    def of(self, repo, dump, c):
        key = (repo, dump, c)
        if key not in self.words:
            if (repo, dump) not in self.repos:
                d = CACHE / dump / repo
                f = json.loads((d / "files.json").read_text())
                count = np.array([x[2] for x in f["files"]])
                self.repos[repo, dump] = (Path(f["root"]), [x[0] for x in f["files"]], np.repeat(np.arange(len(count)), count), np.fromfile(d / "places.u32", "<u4").reshape(-1, 4))
            root, paths, file_of, places = self.repos[repo, dump]
            with (root / paths[file_of[c]]).open("rb") as f:
                f.seek(int(places[c][0]))
                text = f.read(int(places[c][1]) - int(places[c][0])).decode(errors="replace")
            self.words[key] = {w for w in WORD.findall(text) if len(PART.findall(w)) > 1}
        return self.words[key]


TEXTS = Texts()


def inherited(o, files, depth=64, most=0, unique="pool", tests=True):
    """Score that every chunk of the candidate files gets from the `depth` best chunks. most: a name in more of these chunks says nothing (0: no limit)."""
    dump = "probe" if o["class"] == "probe" else "dump"
    key, kept, s = depth, o.setdefault("names", {}), o["s"]["bm"]
    if key not in kept:
        order = pick(s, depth)
        used = [(c, TEXTS.of(o["repo"], dump, int(o["chunks"][c]))) for c in order if s[c] > 0]
        where = defaultdict(set)
        for f in files:
            for name, line, _ in o["meta"][o["files"][f]][2]:
                where[name].add((f, line))
        # Only what the texts name, or this takes gigabytes.
        said = set().union(*(ws for _, ws in used)) if used else set()
        kept[key] = [(c, {w for w in ws if w in where}) for c, ws in used], {w: at for w, at in where.items() if w in said}
        TEXTS.words.clear() if len(TEXTS.words) > 20000 else None
    used, where = kept[key]
    count = Counter(w for _, ws in used for w in ws if w in where)
    out = np.zeros(len(s), np.float32)
    for c, ws in used:
        for w in ws:
            if w not in where or (most and count[w] > most):
                continue
            at = where[w]
            if len({f for f, _ in at}) != 1:
                continue
            f, line = min(at)
            if f == o["place"][c]:
                continue
            a = o["starts"][f]
            chunks = o["meta"][o["files"][f]][1]
            at = a + max(int(np.searchsorted([x[0] for x in chunks], line, side="right")) - 1, 0)
            out[at] = max(out[at], s[c])
    return out


def run_cheap(Q, share=0.85, a=2.5, **kw):
    out = []
    for o in Q:
        files, x = features(o)
        s = o["s"]["bm"]
        v = share * inherited(o, files, **kw)
        gain = np.maximum(best_of(o, v) - best_of(o, s), 0) / 10
        out.append(scores(o, ranked(o, files, x[:, :13] @ WEIGHTS + a * gain[files], lambda _: np.maximum(s, v))))  # noqa: B023
    return np.array(out)


if __name__ == "__main__":
    D, P = load("dump"), load("probe")
    base = {id(q): evaluate(q) for q in (D, P)}
    show("031", [(Q, base[id(Q)], base[id(Q)]) for Q in (D, P)])
    for kw in (dict(), dict(most=4), dict(most=8), dict(share=1.0), dict(share=0.95), dict(a=1.24), dict(a=2), dict(a=4), dict(share=1.0, a=1.24), dict(share=0.75), dict(depth=16), dict(depth=8)):
        show(str(kw), [(Q, run_cheap(Q, **kw), base[id(Q)]) for Q in (D, P)])
