"""CPU per call of the resident tools: the difference of the means, with a 95% interval from 10,000 draws of the 30 queries. The CPU of
the daemon comes in steps of 10 ms, so there is no median."""
import json, random, statistics
from pathlib import Path

R = Path(__file__).resolve().parent / "results"
NAMES = {"ng-mcp": "`ng mcp`", "ng": "`ng search`", "semble": "resident semble", "semble-all": "resident semble, all content", "zvec-server": "zvec-grep daemon"}
for stage in ("latency", "pause"):
    print(f"\n| {stage}: CPU per call, ms | t3code | juju | galaxy |\n| --- | ---: | ---: | ---: |")
    data = [json.loads((R / f"{repo}-{stage}.json").read_text())["samples"] for repo in ("t3code", "juju", "galaxy")]
    for ours in ("ng-mcp", "ng"):
        for theirs in ("semble", "semble-all", "zvec-server"):
            cells = []
            for samples in data:
                a, b = ([statistics.mean(r["cpu"] + r.get("daemon_cpu", 0) for r in samples[t] if r["query"] == q) for q in range(30)] for t in (ours, theirs))
                each, rng = [x - y for x, y in zip(a, b, strict=True)], random.Random(32)
                drawn = sorted(statistics.mean(rng.choices(each, k=30)) for _ in range(10000))
                won = "won" if drawn[9749] < 0 else "lost" if drawn[249] > 0 else "tie"
                cells.append(f"{statistics.mean(each):+.1f} [{drawn[249]:+.1f}, {drawn[9749]:+.1f}], {won}")
            print(f"| {NAMES[ours]} minus {NAMES[theirs]} | " + " | ".join(cells) + " |")
