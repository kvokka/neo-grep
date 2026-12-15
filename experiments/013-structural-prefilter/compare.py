#!/usr/bin/env python3
"""Checks that `ng ast` returns exactly what ast-grep returns.

Usage: compare.py NG CORPUS QUERIES...    (run with ast-grep 0.51 on PATH and an index built for CORPUS)

A query file is a `.jsonl` (`id`, `lang` + `pattern` or `rule`, optional `path` and `expected_matches`) or the
`queries.tsv` of experiment 003. Each query runs four times: ast-grep, ng with the index, ng without the index, ng without
the prefilter. Compared: the exit code and the set of matches with file, range, text, lines, language, rule and
meta-variables. The order of the matches is not compared: ast-grep prints files in the order its threads finish them.
"""
import csv
import hashlib
import json
import os
import shlex
import subprocess
import sys


def run(command, corpus, env=None):
    process = subprocess.Popen(command, cwd=corpus, env=os.environ | {env: "1"} if env else None, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    count = total = 0
    for line in process.stdout:
        match = json.loads(line)
        keys = ("file", "range", "text", "lines", "charCount", "language", "metaVariables", "ruleId", "severity", "message")
        digest = hashlib.blake2b(json.dumps([match.get(k) for k in keys], sort_keys=True).encode()).digest()
        count, total = count + 1, (total + int.from_bytes(digest)) % 2**512  # a sum does not depend on the order
    return count, total, process.wait()


def load(path):
    if path.endswith(".tsv"):
        rows = csv.DictReader(open(path), delimiter="\t", quoting=csv.QUOTE_NONE)
        return [(row["id"], shlex.split(row["args"]), None) for row in rows if row["tool"] == "sg"]
    queries = []
    for query in map(json.loads, open(path)):
        if "rule" in query:
            args = ["scan", "--inline-rules", query["rule"]]
        else:
            args = ["run", *(["-l", query["lang"]] if "lang" in query else []), "-p", query["pattern"]]
        # `expected_matches` without a path is for the fixture tree.
        path_args = [query["path"]] if "path" in query else []
        queries.append((query["id"], args + path_args, query.get("expected_matches") if path_args else None))
    return queries


ng, corpus, *files = sys.argv[1:]
bad = checked = 0
for path in files:
    for name, args, expected in load(path):
        args.append("--json=stream")
        base = run(["ast-grep", *args], corpus)
        runs = {env or "index": run([ng, "ast", *args], corpus, env) for env in (None, "NG_NO_INDEX", "NG_NO_PREFILTER")}
        wrong = [f"{env}: {got[0]} matches, exit {got[2]}" for env, got in runs.items() if got != base]
        if expected not in (None, base[0]):
            wrong.append(f"expected {expected}")
        checked, bad = checked + 1, bad + bool(wrong)
        print("BAD" if wrong else "ok", name, f"{base[0]} matches, exit {base[2]}", *wrong, sep="\t", flush=True)
print(f"{checked} queries, {bad} bad")
sys.exit(bad > 0)
