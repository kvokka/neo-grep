#!/usr/bin/env bash
# Exact/structural search baselines: match counts, wall time, CPU time and peak RSS per query.
#
# Usage: ./run.sh [result-name]
#   RG, SG         baseline commands (default: rg, ast-grep); may include arguments, e.g. SG="ng ast"
#   NG_RG, NG_SG   optional candidate commands; when set, each query is timed for the baseline and the
#                  candidate back to back in one hyperfine run, and the table shows both plus a result check
#   CORPUS         directory to search (default: ~/proj/work/t3code); commands run inside it with no path
#   RUNS, WARMUP   hyperfine runs/warmups (default 10/3)
#   J1             1 = also time "$RG -j1 <args>" for rg queries (default 1; 0 when a candidate is set)
#   ONLY           regex on query id, e.g. ONLY='^sg' (default: all)
# Output: results/<name>/{counts.tsv,<id>.json,summary.tsv}; the summary table is printed at the end.
# Result check: rg output lines (sorted) and sg matches (file:start-end from --json=stream, sorted)
# must have the same count and SHA-256 as the baseline.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
RG=${RG:-rg} SG=${SG:-ast-grep} NG_RG=${NG_RG:-} NG_SG=${NG_SG:-}
CORPUS=${CORPUS:-$HOME/proj/work/t3code} RUNS=${RUNS:-10} WARMUP=${WARMUP:-3} ONLY=${ONLY:-.}
if [[ -n $NG_RG$NG_SG ]]; then J1=${J1:-0}; else J1=${J1:-1}; fi
out=$here/results/${1:-$(date +%Y%m%d-%H%M%S)}
mkdir -p "$out"
printf 'id\tlabel\tcommand\tlines\tsha256\texit\n' > "$out/counts.tsv"
{ echo "# $(date -Is) $(uname -m) $(nproc) cores; corpus $CORPUS @ $(git -C "$CORPUS" rev-parse --short HEAD 2>/dev/null)"
  $RG --version; $SG --version; hyperfine --version; } > "$out/versions.txt" 2>&1

# sg matches as sorted "file:line:col-line:col", independent of the text printer.
sg_norm() { python3 -I -c '
import json, sys
for l in sys.stdin:
    m = json.loads(l); s, e = m["range"]["start"], m["range"]["end"]
    print("%s:%d:%d-%d:%d" % (m["file"], s["line"], s["column"], e["line"], e["column"]))'; }

count() { # label tool command
  local norm n=0 cmd=$3
  code=0
  if [[ $2 == sg ]]; then cmd+=" --json=stream"; fi
  eval "$cmd" </dev/null > "$tmp/raw" || code=$?
  if ((code > 2)) && [[ $2 != sg || $code != 8 ]]; then echo "$id: $cmd failed ($code)" >&2; exit "$code"; fi
  if [[ $2 == sg ]]; then norm=$(sg_norm < "$tmp/raw" | LC_ALL=C sort)
  else norm=$(LC_ALL=C sort "$tmp/raw"); fi
  if [[ -n $norm ]]; then n=$(wc -l <<<"$norm"); fi
  digest=$(printf '%s' "$norm" | sha256sum | cut -c1-16)
  printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$id" "$1" "$3" "$n" "$digest" "$code" >> "$out/counts.tsv"
}

tmp=$(mktemp -d "$out/run.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
cd "$CORPUS"
tail -n +2 "$here/queries.tsv" | while IFS=$'\t' read -r id tool category args; do
  [[ $id =~ $ONLY ]] || continue
  if [[ $tool == rg ]]; then base=$RG cand=$NG_RG; else base=$SG cand=$NG_SG; fi
  labels=(base) cmds=("$base $args")
  if [[ $tool == rg && $J1 == 1 ]]; then labels+=(base-j1) cmds+=("$base -j1 $args"); fi
  if [[ -n $cand ]]; then labels+=(cand) cmds+=("$cand $args"); fi
  hf=()
  accepted=1
  for i in "${!cmds[@]}"; do
    count "${labels[$i]}" "$tool" "${cmds[$i]}"
    if ((code > 1)); then accepted+=",$code"; fi
    hf+=(-n "${labels[$i]}" "${cmds[$i]}")
  done
  echo ">> $id ($category)" >&2
  hyperfine -N --ignore-failure="$accepted" --style none --warmup "$WARMUP" --runs "$RUNS" --export-json "$tmp/$id.json" "${hf[@]}" \
    > /dev/null 2>> "$out/hyperfine.log" < /dev/null
  mv -T "$tmp/$id.json" "$out/$id.json"
done

python3 -I - "$here/queries.tsv" "$out" <<'EOF'
import csv, json, statistics as st, sys, os
queries, out = sys.argv[1], sys.argv[2]
counts = {}  # hyperfine exports results in command order, the same order as counts.tsv
for r in csv.DictReader(open(f"{out}/counts.tsv"), delimiter="\t"):
    counts.setdefault(r["id"], []).append(r)
rows = []
for q in csv.DictReader(open(queries), delimiter="\t"):
    path = f"{out}/{q['id']}.json"
    if q["id"] not in counts:
        continue
    for r, c in zip(json.load(open(path))["results"], counts[q["id"]], strict=True):
        ms = [m for m in r["measurements"]]
        if not ms or any(m["exit_code"] != int(c["exit"]) for m in ms):
            sys.exit(f"{c['id']} {c['label']}: inconsistent measurement exit codes")
        wall = [m["time_wall_clock"]["value"] * 1e3 for m in ms]
        cpu = [(m["time_user"]["value"] + m["time_system"]["value"]) * 1e3 for m in ms]
        rss = [m["memory_peak_resident"]["value"] / 2**20 for m in ms]
        rows.append(dict(id=q["id"], label=c["label"], exit=c["exit"], lines=c["lines"], sha256=c["sha256"],
                         wall_med_ms=f"{st.median(wall):.1f}", wall_min_ms=f"{min(wall):.1f}",
                         cpu_med_ms=f"{st.median(cpu):.1f}", rss_med_mb=f"{st.median(rss):.1f}",
                         category=q["category"], command=c["command"]))
with open(f"{out}/summary.tsv", "w") as f:
    w = csv.DictWriter(f, rows[0].keys(), delimiter="\t"); w.writeheader(); w.writerows(rows)
by = {}
for r in rows:
    by.setdefault(r["id"], {})[r["label"]] = r
labels = [l for l in ("base", "base-j1", "cand") if any(l in v for v in by.values())]
head = f"{'id':5} {'matches':>8}" + "".join(f" {l+' ms':>12} {'cpu':>7} {'MiB':>6}" for l in labels)
if "cand" in labels: head += "  ratio  same"
print(head)
failed = False
for i, v in by.items():
    line = f"{i:5} {v['base']['lines']:>8}"
    for l in labels:
        r = v.get(l)
        line += f" {r['wall_med_ms']:>12} {r['cpu_med_ms']:>7} {r['rss_med_mb']:>6}" if r else " " * 27
    if "cand" in v:
        b, c = v["base"], v["cand"]
        same = "yes" if all(b[k] == c[k] for k in ("lines", "sha256", "exit")) else "NO"
        failed |= same == "NO"
        line += f"  {float(c['wall_med_ms']) / float(b['wall_med_ms']):5.2f}  {same}"
    print(line)
sys.exit(int(failed))
EOF
