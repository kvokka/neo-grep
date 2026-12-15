"""More for a documentation file: always, for a question, or where the query says much. On recipe 040. $P/docs.py"""
from final040 import *  # noqa: F403

DOC = re.compile(r"(?i)\.(md|mdx|rst|adoc|txt)$")
ASKS = re.compile(r"(?i)^(how|what|why|when|which|where|who|can|may|should|is|are|do|does|until|in what)\b")
WHEN = {"always": lambda o: True, "question": lambda o: bool(ASKS.match(o["query"])), "gate shut": lambda o: o["gate"] == 0 or o["said"] >= l35.SAID, "6 words": lambda o: len(o["query"].split()) >= 6}

if __name__ == "__main__":
    P = {k: recipe(o) for k, o in candidates().items()}
    for o in P.values():
        o["doc"] = np.array([float(bool(DOC.search(p))) for p in o["paths"]])
    base = run(P, **RECIPE)
    for when, test in WHEN.items():
        for w in (0.25, 0.5, 1.0, 1.5):
            line(f"{when} {w}", run(P, **RECIPE, value=lambda o, x, g: x @ WEIGHTS + w * o["doc"] * (test(o) and not l31.is_symbol(bare(o["query"])))), base)  # noqa: B023
