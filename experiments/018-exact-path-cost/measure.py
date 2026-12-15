#!/usr/bin/env python3
"""Compares ripgrep and builds of ng in one interleaved run, so that a change of the load hits all of them.

Usage: measure.py ROUNDS QUERIES NAME...    in the directory to search, with rg and hyperfine on PATH
  QUERIES  ids from ../003-exact-structural-baselines/queries.tsv or argument lists, joined by commas; or `all`
  NAME     `rg`, or LABEL=NG_BINARY:INDEX_DIR, with the index already built by that binary
Prints per name: median CPU ms, minimum CPU ms, median peak RSS in MiB, minimum wall ms; then whether the sorted output
of all is the same. A round is three runs of each.
"""

import csv
import json
import os
import shlex
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

rounds, ids, names = int(sys.argv[1]), sys.argv[2].split(","), sys.argv[3:]
table = Path(__file__).resolve().parent.parent / "003-exact-structural-baselines/queries.tsv"
with table.open() as file:
    queries = {row["id"]: row["args"] for row in csv.DictReader(file, delimiter="\t") if row["tool"] == "rg"}
if ids == ["all"]:
    ids = list(queries)


def command(name, args):
    if name == "rg":
        return ["rg", "-n", *args], dict(os.environ)
    binary, index = name.split("=")[1].split(":")
    return [binary, "grep", *args], {**os.environ, "NG_INDEX_DIR": index, "NG_AUTO_INDEX": "0"}


def bench(name, args):
    run, env = command(name, args)
    with tempfile.NamedTemporaryFile() as out:
        call = ["hyperfine", "-N", "-i", "--style", "none", "--runs", "3", "--export-json", out.name, shlex.join(run)]
        subprocess.run(call, env=env, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        runs = json.load(open(out.name))["results"][0]["measurements"]
    ms = lambda run, key: run[key]["value"] * 1e3
    cpu = [ms(run, "time_user") + ms(run, "time_system") for run in runs]
    return [
        (cpu, run["memory_peak_resident"]["value"] / 2**20, ms(run, "time_wall_clock")) for cpu, run in zip(cpu, runs)
    ]


def output(name, args):
    run, env = command(name, args)
    out = subprocess.run(run, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return sorted(out.stdout.split(b"\n"))


print(" " * 20 + "".join(f"{name.split('=')[0]:>32}" for name in names) + "  same")
for query in ids:
    args = shlex.split(queries.get(query, query))
    results = {name: [] for name in names}
    for _ in range(rounds):
        for name in names:
            results[name] += bench(name, args)
    line = f"{query[:20]:20}"
    for name in names:
        cpu, rss, wall = zip(*results[name])
        line += f"{statistics.median(cpu):10.1f} {min(cpu):7.1f} {statistics.median(rss):6.1f} {min(wall):6.1f}"
    first = output(names[0], args)
    print(line, "yes" if all(output(name, args) == first for name in names[1:]) else "NO", sep="  ", flush=True)
