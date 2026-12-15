"""Failure table of semble on dev: one hand-assigned class per query whose first result is not relevant.

mise x -- uv run ../007-ranking/failures.py > ../007-ranking/failures-dev.tsv   (counts go to stderr)
"""
import sys
from collections import Counter

from lab import SPLITS, TASKS, load, score_query

CLASSES = {
    "N": "target's own file or directory name says the concept, another file outranks it",
    "S": "sibling with the same vocabulary (platform twin, version, reader/writer, same family)",
    "U": "usage, docs-heavy facade or re-export outranks the defining file",
    "L": "narrow file named after the concept outranks the large central file",
    "D": "label doubtful: the first result answers the query at least as well",
    "G": "vocabulary gap: almost no query word in the target's name or definitions",
    "C": "right file, wrong chunk (span labels)",
    "R": "the project's own name in the query lifts a file that carries it",
    "T": "test file outranks the implementation",
}
# Row numbers of the table below, assigned by reading query, targets and the first four results.
ASSIGNED = {
    "N": "1 5 6 7 9 10 12 17 18 22 23 27 28 31 42 46 47 59 61 62 63 65 66 68 69 71 72 73 74 79 80 81 82 83 84 85 86 102 103 104 107 108 "
         "109 110 111 117 118 120 122 123 124 125 128 129 130 134 136 138 142 143 144 145 150 153 156 157 158 162 175 176 177 178",
    "S": "3 11 29 41 60 64 67 78 87 88 89 90 93 94 96 99 100 113 116 121 126 131 133 135 140 146 147 148 152 154 155 179 180 181 182 183 184 186 187 188",
    "U": "4 39 49 50 51 53 54 55 57 76 112 132 159 160 161 163 164 165 166 167 168 169 170 171 174",
    "L": "24 25 32 33 34 35 36 37 38 40 58 70 97 98 101 105 139 149",
    "D": "2 8 13 14 15 19 20 21 26 30 52 56 75 91 92 95 106 114 115 127 185",
    "G": "48 77 119 137 151",
    "C": "43 44 45",
    "R": "16 141",
    "T": "172 173",
}

if __name__ == "__main__":
    by_row = sorted((int(n), c) for c, v in ASSIGNED.items() for n in v.split())
    assert [n for n, _ in by_row] == list(range(1, len(by_row) + 1)), "every row needs exactly one class"
    codes = [c for _, c in by_row]
    rows = []
    for repo in SPLITS["dev"]:
        d = load(repo)
        for qi, t in enumerate(TASKS[repo]):
            h = [{"path": a, "start_line": b, "end_line": c} for a, b, c in d["semble"][qi]]
            if score_query(h[:1], t["targets"], 1)[2] > 0:
                continue
            tg = []
            for g in t["targets"]:
                rank = next((i for i, x in enumerate(h, 1) if score_query([x], [g], 1)[2]), "-")
                span = f":{g['start_line']}-{g['end_line']}" if "start_line" in g else ""
                tg.append(f"{g['path']}{span} @{rank}")
            rows.append((repo, t["category"], t["query"], "; ".join(tg), "; ".join(dict.fromkeys(x["path"] for x in h[:3]))))
    assert len(rows) == len(codes), (len(rows), len(codes))
    print("n\tclass\trepo\tcategory\tquery\ttargets @rank\tfirst results")
    for n, (c, r) in enumerate(zip(codes, rows), 1):
        print(n, c, *r, sep="\t")
    for c, n in Counter(codes).most_common():
        print(f"{n:>4} {n / len(codes):>4.0%}  {c}  {CLASSES[c]}", file=sys.stderr)
