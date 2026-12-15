"""A query that asks for a test or a script: more for such files. $P/asks.py"""
from ablation import *  # noqa: F403
from maxsim import run7  # noqa: F401

TEST = re.compile(r"(^|[/_.-])(tests?|testing|specs?)([/_.-]|$)", re.I)
IS_CLASS = re.compile(r"[a-z0-9](Test|Tests|Spec|Specs|TestCase)\.\w+$")
WORDS = {"test", "testing", "spec", "fixture", "mock"}
SHELL = {"shell", "script", "bash", "sh"}


def run9(W, w_test=0.0, w_shell=0.0, tasks=TASKS):
    rows = []
    for r, i, s, c, t, _ in tasks:
        o = W[r, i]
        m = build(o, pick(o))
        said = {w.rstrip("s") if w.endswith("s") else w for w in re.findall(r"\w+", o["query"].lower())}
        plus = np.zeros(len(m["paths"]))
        if said & WORDS:
            plus += w_test * np.array([bool(TEST.search(p) or IS_CLASS.search(p)) for p in m["paths"]])
        if said & SHELL:
            plus += w_shell * np.array([p.endswith((".sh", ".bash", ".zsh")) for p in m["paths"]])
        m["plus"] = plus
        rows.append(measure(s, results(m, value=lambda o, x, g: x @ WEIGHTS + m["plus"], member=True, kind=True), t))  # noqa: B023
    return np.array(rows)


if __name__ == "__main__":
    W = wide()
    ready(W)
    use(W, "pow.5")
    base = run7(W)
    ask = [(t[2], t[5], W[t[0], t[1]]["query"]) for t in TASKS if {w.rstrip("s") for w in re.findall(r"\w+", W[t[0], t[1]]["query"].lower())} & WORDS]
    print(len(ask), {s: sum(a[0] == s for a in ask) for s in ("semble", "t3code", *NEW)})
    for w in (1, 2, 3, 4):
        diff(f"test files {w}", run9(W, w_test=w), base)
    for w in (1, 2):
        diff(f"shell files {w}", run9(W, w_shell=w), base)
