#!/usr/bin/env python3
"""Compares commands back to back, in a new random order in every round, and says whether the difference is real.

Usage: ab.py ROUNDS QUERIES NAME...    in the directory to search, with rg and ast-grep on PATH
  QUERIES  ids from ../003-exact-structural-baselines/queries.tsv or argument lists, joined by `;`; or `all`
  NAME     `base` for rg -n or ast-grep, or LABEL=NG_BINARY[:INDEX_DIR]
Prints medians of wall ms, CPU ms and peak RSS in MiB per name, then for every later name its ratio to the first one with
a 95% bootstrap interval of the ratio of the medians. `!` marks an interval that has 1 in it, a tie.
"""

import csv
import os
import random
import shlex
import shutil
import statistics
import sys
import time
from pathlib import Path

rounds, ids, names = int(sys.argv[1]), sys.argv[2].split(";"), sys.argv[3:]
table = Path(__file__).resolve().parent.parent / "003-exact-structural-baselines/queries.tsv"
with table.open() as file:
    queries = {row["id"]: (row["tool"], row["args"]) for row in csv.DictReader(file, delimiter="\t")}
if ids == ["all"]:
    ids = list(queries)
null = os.open("/dev/null", os.O_RDWR)


def command(name, tool, args):
    env = {**os.environ, "NG_AUTO_INDEX": "0"}
    if name == "base":
        return (["rg", "-n", *args] if tool == "rg" else ["ast-grep", *args]), env
    binary, _, index = name.split("=")[1].partition(":")
    return [binary, "grep" if tool == "rg" else "ast", *args], {**env, **({"NG_INDEX_DIR": index} if index else {})}


def run(argv, env):
    files = [(os.POSIX_SPAWN_DUP2, null, fd) for fd in (0, 1, 2)]
    path = shutil.which(argv[0])
    start = time.perf_counter()
    pid = os.posix_spawn(path, argv, env, file_actions=files)
    usage = os.wait4(pid, 0)[2]
    return (time.perf_counter() - start) * 1e3, (usage.ru_utime + usage.ru_stime) * 1e3, usage.ru_maxrss / 1024


def interval(first, other):
    pick = lambda values: statistics.median(random.choices(values, k=len(values)))
    ratios = sorted(pick(other) / pick(first) for _ in range(1000))
    return ratios[25], ratios[974]


short = [name.split("=")[0] for name in names]
print(f"# {rounds} rounds, load {os.getloadavg()[0]:.1f}")
print(f"{'':24}" + "".join(f"{name:>10} {'cpu':>6} {'MiB':>6}" for name in short))
for query in ids:
    tool, args = queries.get(query, ("rg", query))
    calls = [command(name, tool, shlex.split(args)) for name in names]
    results = [[] for _ in names]
    for call in calls:
        run(*call)
    for _ in range(rounds):
        for i in random.sample(range(len(names)), len(names)):
            results[i].append(run(*calls[i]))
    line = f"{query[:24]:24}"
    for result in results:
        wall, cpu, rss = (statistics.median(column) for column in zip(*result))
        line += f"{wall:10.1f} {cpu:6.1f} {rss:6.1f}"
    for result in results[1:]:
        for column in range(3):
            first, other = ([row[column] for row in rows] for rows in (results[0], result))
            low, high = interval(first, other)
            ratio = statistics.median(other) / statistics.median(first)
            line += f"  {['wall', 'cpu', 'rss'][column]} {ratio:.2f} [{low:.2f} {high:.2f}]{'!' if low <= 1 <= high else ' '}"
        line += " |"
    print(line, flush=True)
print(f"# load {os.getloadavg()[0]:.1f}")
