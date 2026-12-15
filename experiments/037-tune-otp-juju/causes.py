"""Why `main` is behind the best other tool, for every query of juju and otp where it is. $P/causes.py [-v]"""
from diagnose import load
from last import *  # noqa: F403

ORDER = ("`Type.member`, or a name and its kind", "no target file among the candidates", "a target file ranked below 10", "only a whole entity of zvec-grep has the lines", "right file, other lines before", "other files before")


def cause(o, q, s):
    best = {lv: max(v for t, v in s[lv].items() if t != "neo-grep") for lv in s}
    new = measure("x", results(o, member=True, kind=True), q["relevant"])
    if new[0] > s["file"]["neo-grep"] + 1e-9 or new[1] > s["span"]["neo-grep"] + 1e-9:
        return 0
    top = {x["path"] for x in q["relevant"] if x["grade"] == 2}
    if not top & set(o["paths"]):
        return 1
    if not top & {h["path"] for h in results(o)}:
        return 2
    if s["file"]["neo-grep"] >= best["file"] - 1e-9:
        short = max(v for t, v in s["span"].items() if t not in ("neo-grep", "zvec-grep"))
        return 3 if s["span"]["neo-grep"] >= short - 1e-9 else 4
    return 5


if __name__ == "__main__":
    P = prepared()
    at = {t[5]: (t[0], t[1]) for t in TASKS}
    count, classes = defaultdict(int), ("symbol", "nl-ident", "config-error", "docs", "cross-lang-misc", "nl-code")
    for scope, q, s, _ in load():
        if any(max(v for t, v in s[lv].items() if t != "neo-grep") > s[lv]["neo-grep"] + 1e-9 for lv in s):
            c = cause(P[at[q["id"]]], q, s)
            count[c, scope, q["class"]] += 1
            if "-v" in sys.argv:
                print(q["id"], ORDER[c])
    print("| cause | " + " | ".join(f"{c}, juju / otp" for c in classes) + " | all |\n" + "| --- " * 8 + "|")
    for c, name in enumerate(ORDER):
        print(f"| {name} | " + " | ".join(f"{count[c, 'juju', k]} / {count[c, 'otp', k]}" for k in classes) + f" | {sum(v for (x, *_), v in count.items() if x == c)} |")
    print("| all | " + " | ".join(f"{sum(count[c, 'juju', k] for c in range(6))} / {sum(count[c, 'otp', k] for c in range(6))}" for k in classes) + f" | {sum(count.values())} of 300 |")
