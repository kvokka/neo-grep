# 003 — Exact and structural search baselines (ripgrep, ast-grep) on t3code

The speed and memory floor that neo-grep must beat for exact (`rg`) and structural (`ast-grep`) search, and the
fixed query set to check that neo-grep returns identical results.

- Corpus: `~/proj/work/t3code` @ `1b86da6`, searched in place with default ignore rules. `rg` sees 10,415 files
  (238 MB, of which 10,151 text files = 156 MB); the hidden `.repos/` (32k files) and git-ignored `node_modules/` are
  skipped. ast-grep TypeScript: 6,858 `.ts/.cts/.mts` files (76 MB); TSX: 1,753 files (18.5 MB).
- Tools: ripgrep 16.0.0, ast-grep 0.51.3, hyperfine 2.0.0 (all from mise).
- Machine: aarch64 Linux (OrbStack VM), 9 cores, 11 GB RAM. Other agents ran benchmarks at the same time (load
  average 3–7). Warm page cache.

## Run

```sh
PATH=$(dirname $(mise which rg)):$(dirname $(mise which ast-grep)):$(dirname $(mise which hyperfine)):$PATH
./run.sh baseline                                  # rg + ast-grep (+ rg -j1), 3 warmups, 10 runs
NG_RG=ng NG_SG="ng ast" ./run.sh ng-vs-baseline    # neo-grep later: same queries back to back, side-by-side table
ONLY='^sg' RUNS=20 ./run.sh sg-only                # subset
```

[`run.sh`](run.sh) reads [`queries.tsv`](queries.tsv) (`id, tool, category, args`; args are shell words appended to
`$RG` or `$SG`, run inside `$CORPUS` with no path). Per query it:

1. records the result: rg → stdout lines, sorted; ast-grep → `--json=stream` matches as `file:line:col-line:col`,
   sorted. Stored as line count + SHA-256 prefix in `results/<name>/counts.tsv`;
2. runs one hyperfine invocation over all commands of the query (baseline, `rg -j1`, candidate), so compared tools run
   back to back; per-run wall, user, sys and peak RSS go to `results/<name>/<id>.json`;
3. writes `summary.tsv` and prints the table. With a candidate it prints `ratio` (candidate / baseline wall median)
   and `same` = `yes` when count, hash and exit status agree, or `NO` otherwise.

For new runs, only exits 0 and 1 (no match) qualify. Each measured repetition must repeat its command’s
initial status. Two empty answers after an error give no comparison. Fix the input or command and retry
with a fresh result name. Discard partial output from a failed run.

"out lines" for rg means output lines: matching lines by default, files for `-l`, `path:count` lines for `-c`, and
context lines plus `--` separators for `-C2`. A replacement must print the same lines for `same = yes`.

## Results (`results/baseline/`, medians of 10 runs)

| id | category | args | out lines | wall med / min ms | CPU ms | RSS MiB | `-j1` wall ms | `-j1` CPU ms | `-j1` RSS MiB |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rg01 | rare literal | `-F ProviderService` | 5 | 22.1 / 20.6 | 84.5 | 30.2 | 68.9 | 68.8 | 11.1 |
| rg02 | rare literal, dotted | `-F Effect.runPromiseExit` | 7 | 22.0 / 20.1 | 89.6 | 30.6 | 70.2 | 70.0 | 11.1 |
| rg03 | common literal | `-F Effect.gen` | 11739 | 23.4 / 18.9 | 90.6 | 30.4 | 72.0 | 71.9 | 11.1 |
| rg04 | very common token | `import` | 84247 | 33.0 / 29.3 | 108.3 | 49.3 | 82.4 | 81.5 | 11.0 |
| rg05 | very common token | `-F 'yield*'` | 105834 | 23.8 / 21.0 | 97.9 | 48.0 | 79.5 | 79.3 | 11.1 |
| rg06 | case-insensitive literal | `-i websocket` | 1153 | 26.0 / 24.1 | 102.0 | 35.6 | 89.2 | 88.9 | 12.0 |
| rg07 | smart case, lowercase | `-S providerservice` | 5 | 45.4 / 40.1 | 124.9 | 30.3 | 108.7 | 97.6 | 11.8 |
| rg08 | word-boundary identifier | `-w useEffect` | 1145 | 34.8 / 23.6 | 95.9 | 30.3 | 76.5 | 75.7 | 11.1 |
| rg09 | alternation of literals | `'useState\|useEffect\|useMemo'` | 5542 | 25.8 / 20.9 | 108.3 | 30.3 | 87.2 | 85.7 | 12.1 |
| rg10 | literal set, -e | `-F -e useState -e useEffect -e useMemo -e useCallback -e useRef` | 7184 | 26.0 / 23.7 | 103.3 | 30.3 | 88.8 | 88.5 | 11.4 |
| rg11 | alternation, short literals | `'TODO\|FIXME\|HACK\|XXX'` | 121 | 24.4 / 22.3 | 100.0 | 41.3 | 101.2 | 100.4 | 11.0 |
| rg12 | regex, no required literal prefix | `'\w+Error\('` | 12196 | 76.5 / 28.9 | 170.6 | 33.6 | 111.2 | 106.4 | 11.1 |
| rg13 | regex, class + suffix literal | `'\b[A-Z][a-z]+Service\b'` | 1350 | 120.1 / 113.4 | 213.0 | 30.3 | 179.6 | 179.3 | 11.1 |
| rg14 | regex, anchored | `'^export (async )?function \w+'` | 11416 | 46.0 / 29.3 | 165.1 | 15.5 | 181.6 | 179.1 | 11.6 |
| rg15 | case-insensitive regex | `-i 'error.*timeout'` | 174 | 45.0 / 41.9 | 134.3 | 48.9 | 128.0 | 127.1 | 10.8 |
| rg16 | multiline | `-U 'catch \([^)]*\) \{\s*\}'` | 9 | 27.8 / 24.1 | 113.0 | 80.8 | 90.2 | 88.3 | 29.9 |
| rg17 | multiline, newline in class | `-U 'import \{[^}]*\n[^}]*\} from "effect"'` | 0 | 29.5 / 26.6 | 115.6 | 84.5 | 94.5 | 93.8 | 30.0 |
| rg18 | unicode literal | `→` | 1019 | 30.2 / 22.3 | 90.1 | 30.4 | 74.0 | 72.5 | 11.1 |
| rg19 | unicode class | `'\p{Cyrillic}+'` | 22590 | 94.4 / 77.0 | 363.9 | 32.1 | 351.3 | 349.3 | 11.5 |
| rg20 | only-matching | `-o 'https?://[^\s"<>)]+'` | 8547 | 24.8 / 22.6 | 96.2 | 30.3 | 85.9 | 85.2 | 11.1 |
| rg21 | files-with-matches | `-l Effect.gen` | 1881 | 54.6 / 35.9 | 122.4 | 14.5 | 89.0 | 86.9 | 11.1 |
| rg22 | count lines per file | `-c 'yield\*'` | 2205 | 27.1 / 23.0 | 106.8 | 14.0 | 82.8 | 81.4 | 11.0 |
| rg23 | count matches per file | `--count-matches readonly` | 4206 | 30.3 / 25.6 | 126.0 | 14.1 | 92.5 | 92.3 | 11.2 |
| rg24 | type filter | `-t ts Schema.Struct` | 8816 | 24.5 / 21.7 | 81.4 | 8.4 | 57.5 | 57.4 | 5.7 |
| rg25 | glob filter | `-g '*.tsx' useEffect` | 1144 | 18.0 / 14.4 | 34.7 | 7.2 | 23.9 | 23.7 | 5.6 |
| rg26 | glob filter, directory | `-g 'apps/server/**' -F Layer.effect` | 432 | 17.4 / 13.4 | 37.7 | 7.8 | 29.2 | 29.0 | 6.1 |
| rg27 | context lines | `-C2 -F 'throw new Error'` | 10122 | 48.0 / 30.6 | 161.3 | 48.3 | 134.0 | 95.1 | 11.1 |
| rg28 | zero matches, literal | `-F zvec_never_matches_xyzzy` | 0 | 26.2 / 22.9 | 99.6 | 30.3 | 74.1 | 73.7 | 11.1 |
| rg29 | zero matches, regex | `'qqq\d{5}zzz'` | 0 | 29.0 / 24.2 | 105.5 | 30.4 | 76.6 | 76.4 | 12.2 |
| rg30 | hidden files (adds .repos, 4x files) | `--hidden -F Effect.gen` | 55934 | 62.0 / 53.9 | 317.0 | 35.1 | 245.3 | 243.9 | 11.9 |
| rg31 | file listing only (walker floor) | `--files` | 10415 | 11.0 / 10.5 | 28.3 | 25.2 | 15.6 | 15.6 | 5.4 |

| id | category | args | matches | wall med / min ms | CPU ms | RSS MiB |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| sg01 | rare call | `run -l ts -p 'Effect.runPromiseExit($$$)'` | 6 | 1070.4 / 991.9 | 8049.1 | 165.6 |
| sg02 | broad call, all languages | `run -p 'console.log($$$)'` | 60 | 2114.3 / 1843.6 | 12926.1 | 352.7 |
| sg03 | tsx, call with literal arg | `run -l tsx -p 'useEffect($FN, [])'` | 95 | 332.0 / 307.0 | 2212.5 | 40.7 |
| sg04 | very broad, metavariable | `run -l ts -p 'yield* $X'` | 106333 | 1470.4 / 1196.5 | 10146.8 | 168.9 |
| sg05 | broad method call | `run -l ts -p '$X.pipe($$$)'` | 26892 | 1366.5 / 1246.6 | 9549.1 | 174.7 |
| sg06 | constructor call in throw | `run -l ts -p 'throw new Error($MSG)'` | 1479 | 1341.8 / 1244.2 | 8566.8 | 169.7 |
| sg07 | nested metavariables | `run -l ts -p 'Effect.fail(new $E($$$))'` | 886 | 1522.1 / 1232.1 | 9745.4 | 160.2 |
| sg08 | import statement | `run -l ts -p 'import { $$$ } from "effect"'` | 9 | 1249.1 / 1212.2 | 9648.4 | 169.4 |
| sg09 | arrow function | `run -l ts -p 'async ($$$) => { $$$ }'` | 3012 | 1166.5 / 1117.8 | 8720.4 | 177.0 |
| sg10 | type assertion | `run -l ts -p '$X as unknown as $T'` | 946 | 1241.5 / 1164.8 | 9449.9 | 169.7 |
| sg11 | jsx element | `run -l tsx -p '<Button $$$>$$$</Button>'` | 899 | 286.6 / 282.9 | 2096.7 | 40.1 |
| sg12 | repeated metavariable, zero matches | `run -l ts -p '$A === $A'` | 0 | 1271.3 / 1206.8 | 9608.2 | 166.1 |
| sg13 | rule: kind only | `scan --inline-rules '{id: r, language: TypeScript, rule: {kind: interface_declaration}}'` | 4489 | 1451.8 / 1348.4 | 11738.9 | 163.2 |
| sg14 | rule: kind + has(field, regex) | `scan --inline-rules '{id: r, language: TypeScript, rule: {kind: catch_clause, has: {field: body, regex: "^[{][[:space:]]*[}]$"}}}'` | 164 | 1567.7 / 1460.7 | 11755.9 | 167.0 |
| sg15 | rule: kind + has(pattern, stopBy end) | `scan --inline-rules '{id: r, language: TypeScript, rule: {kind: function_declaration, has: {pattern: "await $X", stopBy: end}}}'` | 1004 | 1480.2 / 1351.6 | 11985.0 | 175.1 |
| sg16 | rule: kind + inside + has | `scan --inline-rules '{id: r, language: Tsx, rule: {kind: arrow_function, inside: {pattern: "useEffect($$$)", stopBy: end}, has: {pattern: "setTimeout($$$)", stopBy: end}}}'` | 48 | 338.8 / 320.1 | 2827.5 | 40.9 |
| sg17 | rule: kind + has(regex) + inside, rare | `scan --inline-rules '{id: r, language: TypeScript, rule: {kind: call_expression, has: {field: function, regex: "^console[.](log\|debug)$"}, inside: {kind: class_declaration, stopBy: end}}}'` | 1 | 1466.4 / 1399.2 | 12531.7 | 164.4 |

Repeat run of 8 queries 20 minutes later ([`results/repeat.txt`](results/repeat.txt)): identical counts and hashes;
CPU medians within 0–11 % except rg12 (171 → 91 ms); wall medians of sub-100 ms rg queries moved by up to 3× (rg12: 76.5 → 23.6 ms, rg19:
94.4 → 51.5 ms) because of the other agents' load. **Compare CPU time, or wall time only from one back-to-back
run.**

### What the numbers say

- **rg floor on 10k files, warm**: 17–35 ms wall and 80–125 ms CPU for literal queries, whatever the match count;
  `--files` (walk only) is 11 ms wall / 28 ms CPU, so the walker is about half the wall time of a rare-literal
  search. Peak RSS 30–50 MiB (8–15 MiB with `-t`/`-g`/`-l`/`-c`; 81–85 MiB for `-U`).
- Single thread (`-j1`): 57–90 ms for literals, i.e. ≈ 2.2 GB/s of text per core including the walk; regex-heavy
  queries (`\b[A-Z][a-z]+Service\b`, `^export …`, `\p{Cyrillic}+`) cost 180–350 ms CPU. Parallel rg buys 2.5–3× wall on
  9 cores for literals, at 1.2–1.35× the CPU.
- Expensive rg cases: Unicode `\b` around a class (rg13, 120 ms), `\p{Cyrillic}+` (rg19, 364 ms CPU), `--hidden`
  (rg30: 4× the files → 62 ms / 317 ms CPU).
- **ast-grep costs the same for every TypeScript pattern or rule, selective or not**: 0.95–2.1 s wall and 8–13 s
  CPU. Same literal in both tools: sg01 `Effect.runPromiseExit($$$)` 1,070 ms / 8.0 s CPU vs rg02
  `-F Effect.runPromiseExit` 22 ms / 0.09 s CPU (49× wall, 90× CPU); sg04 finds 106k matches in 1,470 ms. That is ≈ 1.2–1.8 ms CPU per
  `.ts` file, i.e. the cost of parsing every file. TSX-only queries (1,753 files): 0.29–0.34 s. Peak RSS 160–180 MiB
  (353 MiB for `console.log` over all languages).

## How the baselines get their speed (from the source)

### ripgrep 16.0.0

- **Literal prefilters in the regex engine** (`regex-automata` meta regex): a required literal or literal set is
  found with `memchr`/`memmem` (NEON on aarch64) or Teddy (SIMD multi-literal from `aho-corasick`; aarch64 uses
  "slim" Teddy), falling back to Aho-Corasick for many literals; the lazy DFA verifies.
- **Inner literal extraction** in `grep-regex` (`crates/regex/src/literal.rs`, `InnerLiterals`): for a regex such
  as `\w+Error\(` it searches for `Error(` first, finds the enclosing line, and runs the full regex only on that line.
  Valid because search is line-oriented (not with `-U`).
- **Buffer-at-a-time search** in `grep-searcher`: the matcher runs over a whole 64 KiB buffer (grown as needed),
  not line by line; line boundaries are computed only around matches; NUL bytes mark a binary file and stop the
  search.
- **Parallel walker** (`ignore::WalkParallel`): work-stealing directory traversal with gitignore matching through
  `globset`; threads = min(available cores, 12) (`hiargs.rs:1368`); `--sort` forces 1 thread.
- **mmap heuristic** (`crates/core/flags/hiargs.rs:251`): memory maps only when ≤ 10 explicit paths are given and all
  are files; a recursive search like ours always uses `read()` into the buffer.

### ast-grep 0.51.3

- Walks with the same `ignore::WalkParallel` (threads min(cores, 12)), filters by language from the file extension,
  reads each file with `read_to_string` (skips files > 3 MB **and** > 200k lines).
- **Pattern mode** (`run -p`, `crates/cli/src/utils/mod.rs:170 filter_file_pattern`): it **parses the file with
  tree-sitter first** (`lang.ast_grep(&file_content)`), then checks `pattern.fixed_string()` — the longest
  non-metavariable leaf text of the pattern, e.g. `runPromiseExit` — with `str::contains`, and skips only the tree
  match when the string is absent. So there is a text prefilter, but it runs **after** the parse and saves none of the
  parse cost. That is why selective patterns cost as much as broad ones.
- **Rule mode** (`scan`, `filter_file_rule`): no text prefilter at all; every file of the rule's language is parsed.
  `potential_kinds()` (a bitset of node kinds a rule can match, `crates/config/src/combined.rs:254`) only skips nodes
  during the tree walk.

## Where neo-grep can skip work

1. **Structural, without any index**: check the pattern's literal leaves (all of them, not only the longest) with
   `memmem` **before** parsing. For sg01 only the files containing `runPromiseExit` (≤ 7) need a parse: the cost
   drops from 1,070 ms to about the rg cost of the same literal (22 ms), ~50×. This works for every pattern with a
   non-trivial literal (sg01–sg11 all have one: `Effect.fail`, `pipe`, `Button`, `===`…).
2. **Structural, with an index**: a per-file bitset of tree-sitter node kinds present lets kind-only rules (sg13
   `interface_declaration`, sg14 `catch_clause`) skip files without that kind; literal leaves in `has`/`inside`
   sub-rules (sg15 `await`, sg16 `useEffect`/`setTimeout`, sg17 `console`) give n-gram candidates as in 3.
3. **Exact, with a trigram or sparse n-gram index**: rare literals and regexes with extractable literals (rg01, rg02,
   rg07, rg11, rg12 `Error(`, rg13 `Service`, rg15, rg16, rg26, rg28, rg29) only need to read the candidate files. The
   floor is then process start + index open + reading a few files: a few ms instead of 20–120 ms wall and
   80–210 ms CPU. Zero-match queries (rg28, rg29) become nearly free. Case-insensitive queries need case-folded
   n-grams.
4. **An index does not help** for very common tokens (rg04 `import`, rg05 `yield*`: output-bound, every file
   matches), regexes without literals (rg19 `\p{Cyrillic}+`), or `--files`; there neo-grep must match rg's
   scan speed (parallel walk, SIMD literal search, buffer-at-a-time).
5. The index must stay fresh: a stale index must fall back to a scan for files changed since indexing (mtime/size
   check), or results differ from rg — the `same` column of `run.sh` catches that.

## Crates usable as libraries (crates.io, 2026-12-15)

| Crate | Version | Use | `unsafe` needed in the caller? |
| --- | --- | --- | --- |
| `grep` (facade) | 0.4.2 | re-exports the crates below | no |
| `grep-searcher` | 0.1.18 | line-oriented buffer search, binary detection, context | no; only `MmapChoice::auto()` is `unsafe fn` (`searcher/src/searcher/mmap.rs:49`), and the default `MmapChoice::never()` is what rg uses for recursive search |
| `grep-regex` | 0.1.15 | `RegexMatcher` with inner-literal optimisation | no |
| `grep-matcher` | 0.1.10 | `Matcher` trait | no |
| `grep-printer` | 0.3.2 | rg-compatible standard/JSON/summary output | no |
| `ignore` | 0.4.35 | parallel gitignore-aware walker, file types | no |
| `regex` / `regex-automata` | 1.13.2 | engine | no |
| `memchr` | 2.8.4 | SIMD `memchr`/`memmem` | no |
| `aho-corasick` | 1.1.5 | Teddy / multi-literal | no |
| `ast-grep-core` | 0.51.4 | `Pattern`, `Matcher`, `find_all`, `Pattern::fixed_string()`, `potential_kinds()` | no; `Node::readopt` (`core/src/node.rs:108`) is the only public `unsafe fn` and is not needed for matching |
| `ast-grep-language` | 0.51.4 | `SupportLang` with bundled tree-sitter grammars (TS, TSX, …) | no |
| `ast-grep-config` | 0.51.4 | YAML rules (`kind`, `has`, `inside`, …) for rule mode | no |
| `tree-sitter` | 0.27.3 | parser (ast-grep 0.51 and zvec-grep both use 0.27) | no |

zvec-grep builds with `grep 0.4.1` and `ignore 0.4.33` under `unsafe_code = "deny"`, which confirms the
`grep`/`ignore` part in practice.
