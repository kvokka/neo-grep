"""The variants of a round: run.py ROUND. Writes their features, runs lab/ on them, and keeps the rows in _cache/053/rows/ROUND.jsonl."""
import json
import subprocess
import sys

import models as m
from common import OWN, tasks
from features import OUT, Corpus, save

LAB = OWN / "lab-target/release/lab053"
BLINK, SHIMMER = "blink-code-16M-int8", "shimmer"
FULL = """minishlab/blink-code-16M minishlab/potion-code-16M minishlab/potion-code-16M-v2 Takara-DS1/miru-codev3-tokenlearn Takara-DS1/miru-codev3-distill-fuse
astanguyen/jina-code-static-256 dominguesm/CodeRankEmbed-Model2Vec sarthak1/codemalt WiseIntelligence/static-bge-code-v1-st jeadie/octen-embedding-8b-static-256
minishlab/blink-8M minishlab/blink-multilingual-64M-int8 erikkaum/lattice-retrieval waypoint-ML/pebble-25m hotchpotch/bekko-static-embedding-v1
flowercomputers/bekko-static-v1-slim-32k flowercomputers/bekko-static-v1-slim-50k RikkaBotan/stable-static-embedding-fast-retrieval-mrl-en-v2
sentence-transformers/static-retrieval-mrl-en-v1 minishlab/potion-base-32M minishlab/potion-retrieval-32M minishlab/potion-base-8M minishlab/potion-base-4M
minishlab/potion-base-2M veeso/usem-1m-en veeso/usem-500k-en cnmoro/static-nomic-384-pten-v2""".split()


def write_tasks():
    """In the order of the dump: trees by name, then their queries."""
    rows = sorted(tasks(), key=lambda t: t[1])
    out = OWN / "tasks.jsonl"
    out.write_text("".join(json.dumps({"set": s, "repo": r, "class": c, "id": i, "targets": t}) + "\n" for s, r, c, _, t, i, _ in rows))
    return out


def dense(c):
    """Another table in the place of blink, at its best."""
    yield "today", {}
    for name in FULL:
        yield name.split("/")[1], c.dense(name, m.table(name), after=m.transform(name))
        m.table.cache_clear()


def small(c):
    """blink with less of everything."""
    rows = m.table(BLINK)
    turned = m.axes(rows)
    for dims in (192, 128, 96, 64, 32, 16):
        yield f"blink first {dims}", c.dense(BLINK, rows[:, :dims])
        yield f"blink axes {dims}", c.dense(BLINK, m.quantized(turned[:, :dims], 8))
    for bits in (4, 2, 1):
        yield f"blink 256 at {bits} bits", c.dense(BLINK, m.quantized(rows, bits))
        yield f"blink 256 at {bits} bits, scale per row", c.dense(BLINK, m.quantized(rows, bits, True))
    for dims in (128, 64):
        yield f"blink axes {dims} at 4 bits, scale per row", c.dense(BLINK, m.quantized(turned[:, :dims], 4, True))


def less(c):
    """Without one model or both, and one in the place of the other."""
    rows, sparse, none = m.table(BLINK), m.Sparse(m.sparse_codes(SHIMMER)), c.none()
    yield "no dense model", {k: none[k] for k in ("file_vec", "path_vec")}
    yield "no dense model, Shimmer reads the path", {"file_vec": none["file_vec"], "path_vec": c.sparse(SHIMMER, sparse, paths=True)["path_vec"]}
    yield "no vector per file", {"file_vec": none["file_vec"]}
    yield "no vector per path", {"path_vec": none["path_vec"]}
    yield "no sparse model", {"shimmer": none["shimmer"]}
    yield "no sparse model, blink reads the texts", {"shimmer": c.dense(BLINK, rows, near=True)["shimmer"]}
    yield "no model", none


def sparse(c):
    """Another table in the place of Shimmer, or the same with other powers for the rare tokens of a query."""
    codes = m.sparse_codes(SHIMMER)
    for power in (0.5, 1.5, 2.0):
        yield f"shimmer, power {power}", c.sparse(SHIMMER, m.Sparse(codes, power))
    for power in (1.0, 2.0):
        yield f"shimmer without related tokens, power {power}", c.sparse(SHIMMER, m.Sparse(m.csr_matrix(m.diags(codes.diagonal())), power))
    other = "minishlab/shimmer-multilingual"
    for power in (1.0, 1.5, 2.0):
        yield f"shimmer-multilingual, power {power}", c.sparse(other, m.Sparse(m.sparse_codes(other), power))
    for name in ("minishlab/blink-code-16M", "minishlab/potion-code-16M-v2", "minishlab/blink-8M"):
        made = m.sparse_from(name)
        for power in (0.5, 1.0, 2.0):
            yield f"made from {name.split('/')[1]}, power {power}", c.sparse(name, m.Sparse(made, power))
        print(name, made.nnz, "values", flush=True)


def between(c):
    """Sizes near the one that passed, and how much its scale matters."""
    rows = m.table(BLINK)
    turned = m.axes(rows)
    for cut in (2.0, 2.5, 3.5, 4.0):
        yield f"blink 256 at 4 bits, cut at {cut}", c.dense(BLINK, m.quantized(rows, 4, cut=cut))
    yield "blink 256 at 3 bits", c.dense(BLINK, m.quantized(rows, 3))
    for dims in (224, 192, 160):
        yield f"blink axes {dims} at 4 bits", c.dense(BLINK, m.quantized(turned[:, :dims], 4))
        yield f"blink axes {dims} at 4 bits, scale per row", c.dense(BLINK, m.quantized(turned[:, :dims], 4, True))
        yield f"blink first {dims} at 4 bits", c.dense(BLINK, m.quantized(rows[:, :dims], 4))


def both(c):
    """The nearest dense models with the nearest sparse ones."""
    many, code = "minishlab/shimmer-multilingual", "minishlab/potion-code-16M-v2"
    others = {"shimmer-multilingual": c.sparse(many, m.Sparse(m.sparse_codes(many))), "sparse made from potion-code-16M-v2": c.sparse(code, m.Sparse(m.sparse_from(code)))}
    small = c.dense(BLINK, m.quantized(m.table(BLINK), 4))
    yield "blink at 4 bits + shimmer-multilingual", {**small, **others["shimmer-multilingual"]}
    for name in ("minishlab/potion-code-16M-v2", "Takara-DS1/miru-codev3-distill-fuse", "minishlab/blink-8M"):
        vectors = c.dense(name, m.table(name))
        for title, texts in others.items():
            yield f"{name.split('/')[1]} + {title}", {**vectors, **texts}


ROUNDS = {"dense": dense, "small": small, "less": less, "sparse": sparse, "between": between, "both": both}


def run(name, variants, which="dump"):
    listed = OWN / f"variants-{name}.jsonl"
    with listed.open("w") as f:
        for i, (title, features) in enumerate(variants):
            save(f"{name}-{i}", features, which)
            paths = {k: str(OUT / which / f"{name}-{i}.{k}") for k in features}
            f.write(json.dumps({"name": title, "all": name != "small", **paths}) + "\n")
            print(title, flush=True)
    (OWN / "rows").mkdir(exist_ok=True)
    subprocess.run([LAB, OWN / which, write_tasks(), listed, OWN / f"rows/{name}.jsonl"], check=True)


if __name__ == "__main__":
    corpus = Corpus()
    for asked in sys.argv[1:]:
        run(asked, ROUNDS[asked](corpus))
