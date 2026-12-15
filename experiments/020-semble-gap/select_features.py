"""Greedy forward selection on the tuning halves. Objective: semble + 2 x what t3code or its shortened queries lose beyond nothing.

select_features.py "start features" "gates"
"""
import sys

from fitlab import BASE, HEAD, Table, line, many, three

start = sys.argv[1].split() if len(sys.argv) > 1 and sys.argv[1] else []
gates = sys.argv[2].split() if len(sys.argv) > 2 else ["", "info10", "info20", "sq15", "drop20-40"]
d = Table(tab=sys.argv[3] if len(sys.argv) > 3 else "tab-0-0")
qs = d.queries("dev")
cur = list(BASE) + start
names = [n for n in d.r["flask"][0][0]["names"] if n not in BASE and not n.startswith(("exi_func", "exi_value"))]
pool = [n + ("*" if g else "") + g for n in names for g in gates] + [f"{n}*{g}" for n in ("is_docs", "is_noncode", "is_data", "is_config") for g in ("!person", "person", "how")]
base = many(d, qs, [BASE])[0]
B = three(base)


def goal(m):
    t3, short = (m[1] + m[2] - B[1] - B[2]) / 2, (m[3] + m[4] - B[3] - B[4]) / 2
    return m[0] + 2 * min(t3, 0) + min(short, 0) + 0.2 * max(t3, 0) + 0.1 * max(short, 0)


res = many(d, qs, [cur])[0]
print(HEAD)
line(" ".join(start) or "017", res, base)
g0 = goal(three(res))
for step in range(12):
    tries = [[*cur, n] for n in pool if n not in cur]
    got = many(d, qs, tries)
    rank = sorted(range(len(tries)), key=lambda i: -goal(three(got[i])))
    best = rank[0]
    g = goal(three(got[best]))
    print("   runners-up:", ", ".join(f"{tries[i][-1]} {goal(three(got[i])) - g0:+.4f}" for i in rank[:8]))
    if g < g0 + 0.001:
        break
    cur, g0 = tries[best], g
    line("+ " + cur[-1], got[best], base)
print(" ".join(cur[len(BASE):]))
