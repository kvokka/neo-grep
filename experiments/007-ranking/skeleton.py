"""Stage 1b: file-level views scored by the same two static models: no new model, one extra row per file in each index.

Skeleton = path words, definition names, the signature lines and the first comment block. Writes _cache/007/skeleton.pkl.
"""
import pickle
import re

from semble.index.dense import load_model
from semble.index.sparse_index import load_sparse_model

from features import WORD, comment_mask, split
from lab import CACHE, TASKS, load, np

model, _ = load_model()
sparse = load_sparse_model()


def words(text):
    return " ".join(p for t in WORD.findall(text) for p in split(t))


def unit(m):
    return m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)


def views(repo):
    d = load(repo)
    path, names, skel, head = [], [], [], []
    for f, (_, text, defs) in d["files"].items():
        lines = text.split("\n")
        p = re.sub(r"\.\w+$", "", f)
        dn = list(dict.fromkeys(n for n, k, *_ in defs if k in ("func", "type")))
        mask = comment_mask(lines)
        first = [l for l, m in zip(lines[:120], mask) if m][:25]
        sig = [lines[s - 1].strip()[:200] for n, k, s, e, o in defs if k in ("func", "type") and s <= len(lines)]
        path.append(words("/".join(p.split("/")[-2:])) or "x")
        names.append(words(" ".join(dn))[:8000] or "x")
        skel.append(f"{words(p)} {words(p.rsplit('/', 1)[-1])} {words(' '.join(dn))} {' '.join(sig)} {' '.join(first)}"[:30000])
        head.append("\n".join(first) or "x")
    qv = unit(np.array(model.encode(d["queries"]), np.float32))
    cv = unit(np.array(model.encode([c.content for c in d["chunks"]]), np.float32))
    fid = {f: i for i, f in enumerate(d["files"])}
    cf = np.array([fid[c.file_path] for c in d["chunks"]])
    cent = np.zeros((len(fid), cv.shape[1]), np.float32)
    np.add.at(cent, cf, cv)
    res = {"de_file": qv @ unit(cent).T}
    for k, t in (("de_path", path), ("de_names", names), ("de_head", head)):
        res[k] = qv @ unit(np.array(model.encode(t, max_length=None), np.float32)).T
    for k, t in (("sp_skel", skel), ("sp_head", head)):
        m = sparse.encode_document(t, max_length=None)
        res[k] = np.stack([np.asarray((m @ sparse.encode_query(q, max_length=None).reshape(1, -1).T).todense()).ravel() for q in d["queries"]])
    return res


if __name__ == "__main__":
    out = {repo: views(repo) for repo in sorted(TASKS)}
    with open(CACHE / "skeleton.pkl", "wb") as fh:
        pickle.dump(out, fh)
    print({k: v.shape for k, v in out["flask"].items()})
