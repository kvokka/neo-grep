"""At which stage `ng` loses the answer on the four large sets: $P/stage.py. `-v CLASS`: the queries of gravitino and velox with the rank of their target in every signal."""
from lab043 import *  # noqa: F403

if __name__ == "__main__":
    P = candidates()
    print("| set | class | no target file among the candidates | file ranked below 10 | file, not the lines | lines at 2 to 10 | lines first |\n" + "| --- " * 7 + "|")
    for s in ("juju", "otp", "gravitino", "velox"):
        for c in sorted(set(CLASS[SET == s])):
            count = [0] * 5
            for r, i, _, _, targets, _ in (t for t in TASKS if t[2] == s and t[3] == c):
                o, best = P[r, i], [t for t in targets if t["grade"] == 2]
                hits, paths = results(o, **RECIPE), {t["path"] for t in best}
                on = [n for n, h in enumerate(hits) if any(h["path"] == t["path"] and h["start_line"] <= t["end_line"] and t["start_line"] <= h["end_line"] for t in best)]
                count[0 if not paths & set(o["paths"]) else 1 if not paths & {h["path"] for h in hits} else 2 if not on else 3 if on[0] else 4] += 1
            print(f"| {s} | {c} | " + " | ".join(map(str, count)) + " |")
