"""The features of the candidates with other models, in the order of the dump: trees by name, their queries, their files."""
import json
import resource

import numpy as np
from scipy.sparse import csr_matrix, load_npz, save_npz

import models
from common import OWN

OUT = OWN / "features"


def dumps(which="dump"):
    for p in sorted((OWN / which).glob("*.json")):
        yield json.loads(p.read_text())


class Corpus:
    """Every text that a model reads, once, and which of them each candidate needs."""

    def __init__(self, which="dump"):
        self.which = which
        self.queries, self.files, self.paths, self.near = [], [], [], []
        #: per candidate: its query, its file, its path; per read text: its candidate and its text
        self.query_of, self.file_of, self.near_of, self.near_at = [], [], [], []
        self.starts, self.gate, self.named, self.f = [0], [], [], []
        for d in dumps(which):
            place, near = {}, {}
            for path, t in d["texts"].items():
                place[path] = len(self.files)
                self.files.append(t["text"])
                self.paths.append(t["path_words"])
                for chunk, text in t["near"].items():
                    near[path, int(chunk)] = len(self.near)
                    self.near.append(text)
            for q in d["queries"]:
                for f in q["files"]:
                    for chunk in f["near"]:
                        self.near_of.append(len(self.file_of))
                        self.near_at.append(near[f["path"], chunk])
                    self.query_of.append(len(self.queries))
                    self.file_of.append(place[f["path"]])
                    self.f.append(f["f"])
                self.queries.append(q["query"])
                self.gate.append(q["gate"])
                self.named.append(q["named"])
                self.starts.append(len(self.file_of))
        for name in ("query_of", "file_of", "near_of", "near_at", "starts", "gate", "named", "f"):
            setattr(self, name, np.asarray(getattr(self, name)))
        self.bags = {}

    def bag(self, model, kind, size):
        """The counts of tokens, kept on disk by tokenizer."""
        key = f"{models.tokens(model).mark}-{kind}"
        if key not in self.bags:
            # One tokenizer at a time: the texts take hundreds of MB in each.
            self.bags = {k: v for k, v in self.bags.items() if k.split("-")[0] == key.split("-")[0]}
            path = OUT / self.which / "bags" / f"{key}.npz"
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                save_npz(path, models.tokens(model).bag(getattr(self, kind), size), compressed=False)
            self.bags[key] = load_npz(path)
        m = self.bags[key]
        return csr_matrix((m.data, m.indices, m.indptr), shape=(m.shape[0], size))

    def scaled(self, x):
        """0 to 1 among the candidates of a query."""
        low = np.minimum.reduceat(x, self.starts[:-1])
        high = np.maximum.reduceat(x, self.starts[:-1])
        return (x - low[self.query_of]) / np.maximum(high - low, 1e-6)[self.query_of]

    def gated(self, x):
        return self.gate[self.query_of] * self.scaled(x)

    def of_files(self, x):
        """A query that names a definition keeps the share by count: that is no model."""
        return np.where(self.named[self.query_of], self.f[:, 3], self.scaled(x) if x is not None else 0.0)

    def of_texts(self, scores):
        """The best score of a text of each candidate, as a share of the best of all."""
        best = np.zeros(len(self.file_of))
        np.maximum.at(best, self.near_of, scores)
        most = np.maximum.reduceat(best, self.starts[:-1])[self.query_of]
        return np.where(most > 0, best / np.maximum(most, 1e-30), 0.0)

    def dense(self, model, rows, near=False, after=None):
        """file_vec and path_vec, and instead of Shimmer the cosine of the read texts. after: what the model does with a mean."""
        n = len(rows)

        def mean(bag):
            v = np.asarray(bag @ rows)
            if after:
                v = after(v / np.maximum(np.asarray(bag.sum(1)), 1e-9))
            return v

        direction = lambda kind: models.unit(mean(self.bag(model, kind, n)))  # noqa: E731
        q, p = direction("queries"), direction("paths")
        root = self.bag(model, "files", n).copy()
        root.data = np.sqrt(root.data)
        v = mean(root)
        # The index keeps whole numbers up to 127.
        v = models.unit(np.round(v * 127 / np.maximum(np.abs(v).max(1, keepdims=True), 1e-9)))
        out = {"file_vec": self.of_files((q[self.query_of] * v[self.file_of]).sum(1)), "path_vec": self.gated((q[self.query_of] * p[self.file_of]).sum(1))}
        if near:
            t = direction("near")
            out["shimmer"] = self.of_texts(np.maximum((q[self.query_of[self.near_of]] * t[self.near_at]).sum(1), 0))
        return out

    def sparse(self, model, sparse, paths=False):
        n = sparse.codes.shape[0]
        q = sparse.queries(self.bag(model, "queries", n))
        t = sparse.saturated(sparse.documents(self.bag(model, "near", n)))
        pairs = lambda a, b: np.asarray(a.multiply(b).sum(1)).ravel()  # noqa: E731
        out = {"shimmer": self.of_texts(pairs(q[self.query_of[self.near_of]], t[self.near_at]))}
        if paths:
            p = sparse.saturated(sparse.documents(self.bag(model, "paths", n)))
            out["path_vec"] = self.gated(pairs(q[self.query_of], p[self.file_of]))
        return out

    def none(self):
        zero = np.zeros(len(self.file_of))
        return {"file_vec": self.of_files(None), "path_vec": zero, "shimmer": zero}


def save(name, features, which="dump"):
    for key, x in features.items():
        out = OUT / which / f"{name}.{key}"
        out.parent.mkdir(parents=True, exist_ok=True)
        x.astype(np.float64).tofile(out)
    return name


def peak():
    return f"peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024} MB"


if __name__ == "__main__":  # the models of today have to give the features of the binary
    c = Corpus()
    ours = {**c.dense("blink-code-16M-int8", models.table("blink-code-16M-int8")), **c.sparse("shimmer", models.Sparse(models.sparse_codes("shimmer")))}
    for name, at in (("file_vec", 3), ("path_vec", 11), ("shimmer", 2)):
        d = np.abs(ours[name] - c.f[:, at])
        print(name, "largest difference", d.max(), "above 1e-3:", (d > 1e-3).sum(), "of", len(d))
    print(len(c.queries), "queries", len(c.files), "files", len(c.near), "texts,", peak())
