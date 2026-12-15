"""Why recipe 040 is behind the best other tool on gravitino and velox: one cause per query, the first that fits. A cause with a fix counts where the fix alone raises the score. $P/causes.py [-v]"""
import behind
from wide043 import *  # noqa: F403

FIXES = ("a C++ header read as C", "the member named behind its type", "a message that a string literal has word for word", "a document whose sections were not read")
REST = ("no target file among the candidates", "a target file ranked below 10", "right file, only a whole entity of zvec-grep reaches the lines", "right file, other lines before", "other files before")
CLASSES = ("symbol", "nl-ident", "config-error", "docs", "cross-lang-misc", "nl-code")

if __name__ == "__main__":
    W, at, count = wide(), {t[5]: (t[0], t[1]) for t in TASKS}, defaultdict(int)
    for scope, q, s, hits in behind.load():
        best = {lv: max(s[lv][t] for t in behind.OTHERS) for lv in s}
        if not any(best[lv] > s[lv]["neo-grep"] + 1e-9 for lv in s):
            continue
        o, targets = W[at[q["id"]]], q["relevant"]
        score = lambda h: measure("x", h, targets)[:2]  # noqa: B023, E731
        was, plain = np.array([s[lv]["neo-grep"] for lv in ("file", "span")]), build(o)
        base = score(step(plain))
        up = lambda a, b: max(a[0] - b[0], a[1] - b[1]) > 1e-9  # noqa: E731
        fixes = (up(base, was), up(score(step(plain, pair="only", pair_any=True)), base), up(score(step(plain, says=3, says_from=0.3)), base), up(score(step(deeper(o))), base))
        files = {t["path"] for t in targets if t["grade"] == 2}
        if any(fixes):
            c = FIXES[fixes.index(True)]
        elif not files & set(plain["paths"]):
            c = REST[0]
        elif not files & {h["path"] for h in hits["neo-grep"]}:
            c = REST[1]
        elif s["file"]["neo-grep"] >= best["file"] - 1e-9:
            c = REST[2 if s["span"]["neo-grep"] >= max(s["span"][t] for t in behind.OTHERS if t != "zvec-grep") - 1e-9 else 3]
        else:
            c = REST[4]
        count[c, scope, q["class"]] += 1
        if "-v" in sys.argv:
            print(q["id"], c)
    print("| cause, gravitino / velox | " + " | ".join(CLASSES) + " | all |\n" + "| --- " * 8 + "|")
    for c in (*FIXES, *REST):
        print(f"| {c} | " + " | ".join(f"{count[c, 'gravitino', k]} / {count[c, 'velox', k]}" for k in CLASSES) + f" | {sum(v for (x, *_), v in count.items() if x == c)} |")
    print("| all | " + " | ".join(" / ".join(str(sum(v for (_, b, d), v in count.items() if b == s and d == k)) for s in behind.SETS) for k in CLASSES) + f" | {sum(count.values())} of 300 |")
