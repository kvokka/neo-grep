"""At which stage `ng` loses the answer, by class of juju and otp. $P/stages.py"""
from last import *  # noqa: F403

IMPORT = re.compile(r"\s*(import|package|from|use|using|#include|require)\b|\s*$|\s*[)}(]\s*$|\s*\"[\w./-]+\"\s*$|\s*\w+ \"[\w./-]+\"\s*$")

if __name__ == "__main__":
    P = prepared()
    rows = defaultdict(lambda: defaultdict(list))
    top_import = defaultdict(list)
    roots = {s: Path(json.loads((CACHE / "dump" / s / "files.json").read_text())["root"]) for s in (*NEW, "t3code")}
    for r, i, s, c, targets, _ in TASKS:
        if s == "semble":
            continue
        o = P[r, i]
        hits = results(o)
        cores = results(o, context=0)
        for h in cores[:5]:
            lines = (roots[r] / h["path"]).read_text(errors="replace").splitlines()[h["start_line"] - 1 : h["end_line"]]
            top_import[s, c].append(sum(bool(IMPORT.match(x)) for x in lines) > 0.8 * len(lines))
        best = [t for t in targets if t["grade"] == 2]
        paths = {t["path"] for t in best}
        files = [h["path"] for h in hits]
        x = o["x"].copy()
        sc = measure(s, hits, targets)
        if not paths & set(o["paths"]):
            stage = "1 no file in the pool"
        elif not paths & set(files):
            stage = "2 file ranked out of the 10"
        elif not any(h["path"] == t["path"] and h["start_line"] <= t["end_line"] and t["start_line"] <= h["end_line"] for h in hits for t in best):
            stage = "3 file, not the lines"
        else:
            n = min(n for n, h in enumerate(hits, 1) for t in best if h["path"] == t["path"] and h["start_line"] <= t["end_line"] and t["start_line"] <= h["end_line"])
            stage = "5 lines first" if n == 1 else "4 lines at 2 to 10"
        rows[s, c][stage].append(1 - sc[1])
    stages = sorted({k for v in rows.values() for k in v})
    print("| set | class | " + " | ".join(stages) + " | import chunks in the top 5 |")
    for k in sorted(rows):
        print(f"| {k[0]} | {k[1]} | " + " | ".join(str(len(rows[k][x])) for x in stages) + f" | {np.mean(top_import[k]):.2f} |")
