"""The scores of the signals without context for every chunk of a tree: the mean of blink's token vectors, and MaxSim over them by idf. As 009 and 035 had them.
Writes _cache/052/static/TREE.npz: `mean` and `maxsim`, a row per query."""
import numpy as np
from lab import CACHE, EXP, TREES, Tree
from safetensors.numpy import load_file
from tokenizers import Tokenizer


def main():
    home = EXP.parent / "models/blink-code-16M-int8"
    tokenizer = Tokenizer.from_file(str(home / "tokenizer.json"))
    tokenizer.no_padding()
    tokenizer.no_truncation()
    table = max(load_file(home / "model.safetensors").values(), key=np.size).astype(np.float32)
    unit = table / np.maximum(np.linalg.norm(table, axis=1, keepdims=True), 1e-9)
    ids = lambda texts: [np.array(e.ids, np.int64) for e in tokenizer.encode_batch(texts, add_special_tokens=False)]  # noqa: E731
    (CACHE / "static").mkdir(exist_ok=True)
    for tree in TREES:
        if (CACHE / f"static/{tree}.npz").exists():
            continue
        t = Tree(tree)
        flat, sizes, mean = [], [], []
        for at in range(0, len(t.file), 4096):  # in blocks: all texts and tokens of a tree at once take 3 GB
            part = ids([t.document(c) for c in range(at, min(at + 4096, len(t.file)))])
            mean.append(np.stack([table[x].sum(0) if len(x) else np.ones(table.shape[1], np.float32) for x in part]))
            mean[-1] /= np.maximum(np.linalg.norm(mean[-1], axis=1, keepdims=True), 1e-9)
            part = [np.unique(x) if len(x) else np.zeros(1, np.int64) for x in part]
            sizes += map(len, part)
            flat.append(np.concatenate(part).astype(np.int32))
        flat, mean, count = np.concatenate(flat), np.concatenate(mean), len(t.file)
        starts = np.cumsum(sizes) - sizes
        counts = np.bincount(flat, minlength=len(table))
        idf = np.log(1 + (count - counts + 0.5) / (counts + 0.5))
        rows = {"mean": [], "maxsim": []}
        for q in ids([q["query"].strip() for q in t.queries]):
            v = table[q].sum(0)
            rows["mean"].append(mean @ (v / np.linalg.norm(v)))
            q = np.unique(q)
            near = unit[q] @ unit.T  # of every token of the question to the whole vocabulary
            rows["maxsim"].append(sum(w * np.maximum.reduceat(row[flat], starts) for w, row in zip(idf[q], near)) / idf[q].sum())
        np.savez(CACHE / f"static/{tree}.npz", **{k: np.array(v, np.float32) for k, v in rows.items()})
        print(tree, count, flush=True)


if __name__ == "__main__":
    main()
