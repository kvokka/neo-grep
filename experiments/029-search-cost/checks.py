"""Two checks behind README.md, "What is noise": the daemon of zvec-grep on galaxy with and without refresh, and `ng` alone.

    python3 ../029-search-cost/checks.py     # from experiments/bench, after `cost.py build`
"""

import statistics
import time

import cost
from tables import p95

median = statistics.median


def main():
    cost.daemon("galaxy", False)
    cost.bring_up_to_date("galaxy")
    pid = cost.daemon("galaxy", True)
    tree, env, queries = cost.tree_of("galaxy", "zvec"), cost.env_of("galaxy", "zvec-server"), cost.queries("galaxy")
    for _ in range(3):
        for extra in ((), ("--refresh", "off")):
            time.sleep(15)
            before = cost.ticks(pid)
            wall = [cost.run(cost.ask("zvec-server", q, *extra), tree, env)["wall"] for q in queries]
            print(f"galaxy, daemon {' '.join(extra)}: median {median(wall):.1f} ms, p95 {p95(wall):.1f} ms, daemon CPU {(cost.ticks(pid) - before) / 30:.0f} ms per query")
    cost.daemon("galaxy", False)

    tree, env = cost.tree_of("t3code", "ng"), cost.env_of("t3code", "ng")
    for _ in range(3):
        rows = [cost.run(cost.ask("ng", q), tree, env) for q in cost.queries("t3code")]
        print(f"t3code, ng and no other tool: median {median(r['wall'] for r in rows):.1f} ms, CPU {median(r['cpu'] for r in rows):.1f} ms")


if __name__ == "__main__":
    main()
