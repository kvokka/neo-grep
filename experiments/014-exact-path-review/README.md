# 014 — Exact search review at d1c6a45

**The index can lose matches even on an unchanged tree.** The shortest examples are
`ng grep needle .` and `ng grep -j0 needle`. Rebuilding cannot fix those. A walk restores the
missing matches in findings 1–7, but the walk itself has compatibility gaps, including 8 and 15–19.

Reviewed the source at d1c6a45 against ripgrep 16.0.0 (669cb4c755), using the release binary on
aarch64 Linux. I compared captured stdout as bytes, ignoring file order, with stdin from
`/dev/null`. No benchmarks. References to cost below are from code or experiments 003 and 006.
Line numbers refer to this revision.

## Confirmed by reproduction

These Bash helpers express the temporary fixtures used below. Run from the checkout. Each
`fresh` creates a separate directory and cache. `build` ages the tree first so the two-second
dirty window cannot conceal a missing candidate. `pair` runs ng first and rg second. In the
examples, ∅ means no stdout, ⏎ separates lines and byte escapes denote actual bytes.
`NG_NO_INDEX=1` selects the walk. `NG_NO_SPLIT=1` keeps the index and searches whole files.

```bash
ngbin=$PWD/target/release/ng
rgbin=$(command -v rg)
unset NG_NO_INDEX NG_NO_SPLIT NG_TRACE RIPGREP_CONFIG_PATH GIT_CONFIG_GLOBAL
export NG_AUTO_INDEX=0
fresh() {
    box=$(mktemp -d /tmp/ng014.XXXXXXXX)
    export HOME="$box" XDG_CONFIG_HOME="$box/config" NG_INDEX_DIR="$box/cache"
    mkdir "$box/root" && cd "$box/root"
}
build() {
    find . -exec touch -h -d @1000000000 {} +
    "$ngbin" index
}
pair() {
    "$ngbin" grep "$@" </dev/null || :
    "$rgbin" -n "$@" </dev/null || :
}
```

### 1. Wrong results — smart case can turn a possible match into an empty class

`fresh; echo abc > f; build; pair -S '[a--A]bc'` → ng ∅, rg `f:1:abc`. Same with
`-S -e '[a--A]bc' -e xyz` and with `[a&&[^A]]bc`. The ng walk agrees with rg.

`grep.rs:407–421,440–454` forces insensitive parsing for every smart-case prefilter. The matcher
sees uppercase A and stays sensitive. Subtracting A from a leaves a in that mode. Under
insensitive parsing both operands expand to the same set, leaving no possible byte.
`litquery.rs` correctly answers the wrong HIR. **Fix** by resolving case once on the combined
pattern AST exactly as grep-regex does, or OR the two case interpretations when smart case is
undecided. Keep the parse-error widening to All. Test class difference, negation and intersection
alongside ordinary literals.

### 2. Wrong results — a multiline match can follow a NUL

```bash
fresh
python3 -c 'open("f","wb").write(b"x"*300000+b"\n\0\nneedle\nend\n")'
build
pair -U 'needle\nend'
pair -U --multiline-dotall 'needle.*end'
```

Both give ng ∅, rg and ng walk `f:3:needle⏎f:4:end`. Plain `needle` returned ∅ on both.
`index.rs:329–338` truncates at the first NUL. A genuinely multiline matcher uses the in-memory
strategy (grep-searcher 0.1.18, `searcher/glue.rs:168` and `core.rs:514`). It checks the initial
buffer and emitted ranges for binary bytes. The intervening line with the NUL can escape both.
**Fix** by walking for `-U` immediately. For an indexed solution mark NUL-truncated files and
include them whenever the verifier may search past the NUL, or index their full bytes.
Invalidate old indexes. `-a` already bypasses pruning.

### 3. Wrong results — a piece can start with a second, spurious BOM

```bash
fresh
python3 -c 'open("f","wb").write(b"x"*262143+b"\n\xff\xfeneedle\n"+b"x"*(3*262144-9))'
build
pair needle
python3 -c 'open("f","wb").write(b"x"*262143+b"\n\xef\xbb\xbfneedle\n"+b"x"*(3*262144-10))'
build
pair '^needle'
```

First example gives ng ∅, rg `f:2:\xff\xfeneedle`. Second gives ng `f:2:needle`, rg ∅.
Whole-file ng agrees with rg in both. Each file is exactly 1 MiB, so piece two starts on
the BOM-like bytes. `grep.rs:301–320` checks only the real file prefix, then calls
`search_slice` with default BOM sniffing for every piece. The library either transcodes
or strips the bytes. **Fix** by using a separate slice searcher with BOM sniffing off after
the real prefix check. Keep the whole-file decoder for a real BOM. A simpler guard is to
force whole-file retry if any slice starts with BOM bytes. Set the same retry flag on a
slice error instead of losing that piece and its newline count via `.ok()?`.

### 4. Wrong results — zero threads means zero indexed searches

`fresh; echo abc > f; build; pair -j0 abc` → ng ∅, rg and ng walk `f:1:abc`.
`scope.rs:51–53,199–203` passes zero to a worker range. rg and the parallel walker treat it as
automatic. **Fix** by normalizing zero to the default before scheduling and enforcing at least
one worker for nonempty input.

### 5. Wrong results — explicit directory paths lose matches or their spelling

`fresh; mkdir -p src/sub; echo needle > src/sub/f; build`. For `pair needle .`,
`pair needle src/.` and `pair needle src//sub`, ng gives ∅. rg respectively gives
`./src/sub/f:1:needle`, `src/./sub/f:1:needle` and `src//sub/f:1:needle`.
With `pair needle ./src` ng gives `src/sub/f:1:needle`, rg `./src/sub/f:1:needle`.
`--files .` has the same empty-prefix failure.

`scope.rs:117–123,151–165` compares raw text to normalized table paths. Trimming `./`
leaves a bare dot untouched. `grep.rs:210,394,433–437` also strips explicit prefixes on the walk.
**Fix** by distinguishing implicit cwd from explicit roots, comparing path components relative
to cwd, and retaining each original root for display. Walk when that mapping is ambiguous.

### 6. Wrong results — a search root need not be reachable from the index root

```bash
fresh
mkdir .git skip .secret src
echo skip/ > .ignore
echo needle | tee skip/f .secret/f src/f >/dev/null
ln -s src sy
build
pair needle skip
pair needle .secret
pair needle sy
pair -g '!src/' needle src
(cd skip && pair needle)
```

ng gives ∅ each time. rg and the walk give, respectively, `skip/f:1:needle`,
`.secret/f:1:needle`, `sy/f:1:needle`, `src/f:1:needle` and `f:1:needle`.
An explicit directory starts a new walk, even if its parent would prune it. A symlink to
a directory passes `is_dir()`. The table lacks these trees. The ancestor check in
`scope.rs:155–157` also applies a negative directory glob to the explicit root itself.
**Fix** by walking for roots absent from the indexed directory set, symlink components,
or unverified cwd ancestry. Apply ancestor filters only below each actual walk root.
Explicit regular files and a tested explicit file symlink already take the walk.

### 7. Wrong results — positive globs and types can expand the search

```bash
fresh
mkdir d
echo needle | tee d/f.rs .h.rs b.txt >/dev/null
echo d/f.rs > .ignore
build
pair -g 'd/*.rs' needle
pair -t rust needle
pair -t rust -g '*.txt' needle
```

ng gives ∅ each time. rg and the walk give `d/f.rs:1:needle`, `.h.rs:1:needle` and
`b.txt:1:needle`. An explicit glob can whitelist an ignored file, a type match can
whitelist a hidden file, and an override takes priority over types. `scope.rs:150–158`
only intersects filters on the default index. See ignore 0.4.35 `dir.rs:527–586`.
**Fix** by walking for positive types or globs and for mixed overrides until the index
covers that universe and replays the walker's priority rules. Ordinary negations such as
`-g '!d/'` from the parent and anchored `-g '/d/f'` on a visible file agreed.

### 8. Wrong results — neither walker loads .rgignore

`fresh; echo needle > f; echo abc > keep; echo f > .rgignore; build; pair needle`
→ ng indexed and walk `f:1:needle`, rg ∅. `-u` shows the file in both.
`index.rs:32,105,128` records the ignore file's metadata, but neither walk registers
the custom filename. **Fix** by sharing walker setup across build, delta and query.
Call `add_custom_ignore_filename(".rgignore")` when respecting ignores, with rg's priority.
Bump the format or invalidate indexes built with the former rules.

### 9. Stale results — the ignore dependency list is incomplete

Start each row with `fresh; mkdir -p .git/info; echo needle > f; echo abc > keep`.
Run `pair needle` after the commands. All comparisons are on a settled tree.

| Change | ng | rg |
|---|---|---|
| `build; echo f > .gitignore` (also .ignore or .git/info/exclude) | `f:1:needle` | ∅ |
| `echo f > ../.ignore; build; echo other > ../.ignore` | ∅ | `f:1:needle` |
| `build; mkdir -p "$XDG_CONFIG_HOME/git"; echo f > "$XDG_CONFIG_HOME/git/ignore"` | `f:1:needle` | ∅ |
| `mkdir -p d/.git/info; mv f d/; echo g > d/.git/info/exclude; build; echo f > d/.git/info/exclude` | `d/f:1:needle` | ∅ |
| `mkdir -p d/sub; mv f d/sub/; echo f > .gitignore; build; mkdir d/.git` | ∅ | `d/sub/f:1:needle` |

Also reproduced switching `core.excludesFile` to a different existing file while leaving
the former file intact. ng retained the newly excluded hit. A parent `.gitignore` above
a separate Git root did **not** apply in the control case. Parent `.ignore` did.

`index.rs:128–141,523–546` only stats known present rule files in visited directories, one
root exclude and one resolved global file. Relisting a changed directory adds unknown
entries but never subtracts newly ignored known paths or revisits all affected descendants.
The test at `index.rs:644–649` checks only additions. **Fix** by tracking absent as well as
present rule inputs, effective parent rules, VCS boundaries, nested and linked-worktree
excludes and the resolved global source. On any uncertainty walk now and rebuild. Start
with a full walk on directory changes until affected subtrees can be replaced exactly.

### 10. Stale results — equal size and mtime can hide an edit or replacement

```bash
fresh
echo absent > f
build
echo needle > new
touch -r f new
mv new f
pair needle
```

ng ∅, rg `f:1:needle`. Overwriting f in place and restoring its mtime gives the same
result. Replacing an aged directory d containing f with a new d containing g and restoring
the directory timestamp on this filesystem gave ng ∅, rg `d/g:1:needle`.
The parent relist rejects d as already known. Ignore files have a further hole even
inside the two-second window. With `f` matching and `keep` nonmatching, run
`echo g > .ignore; cp -p .ignore ../stamp; "$ngbin" index; echo f > .ignore; touch -r ../stamp .ignore; pair needle`.
ng still prints `f:1:needle`, rg ∅.

`index.rs:46–54,523–544` uses only size and mtime. Files and directories close to **build**
time remain dirty until rebuilt, which protects ordinary same-tick edits there. Ignore
inputs have no such check. **Fix** by comparing no-follow type, device, inode, ctime,
mtime and size, including directory identity and a racy-write guard for rule inputs.
Hash small rule files. A metadata tuple alone cannot prove freshness on every filesystem.
For the absolute contract, require a reliable change counter or re-read bytes and enumerate
directories wherever equal metadata can conceal changes. A hash saved at build time alone
cannot detect an edit.

### 11. Stale results — removed paths persist and replacements can escape the tree

```bash
fresh
mkdir d
echo needle | tee f d/a >/dev/null
echo abc > keep
build
rm f
mv d moved
pair --files
```

ng lists `d/a f keep moved/a`, rg lists `keep moved/a` (one path per line).
Ordinary grep finds the renamed content correctly. Separately,
`fresh; echo needle > f; echo abc > keep; build; mv f ../alt; ln -s ../alt f; pair needle`
gives ng `f:1:needle`, rg ∅. Replacing a directory by a symlink to an outside directory
also made ng report a new child through the link.

`index.rs:47,533–545` follows links and walks a changed directory as an explicit root.
`scope.rs:140–166` includes stale paths even for `--files`, which never opens them.
**Fix** by distinguishing deleted, changed and retyped paths. Remove deleted IDs from
every result set, including All. Check ancestors without following links and invalidate
the subtree on a kind or identity change. A replaced FIFO could otherwise block an open.

### 12. Stale results — an incomplete build can become authoritative

As an unprivileged user run
`fresh; mkdir d; echo needle > d/f; echo abc > keep; touch -d @1000000000 d; chmod 000 d; "$ngbin" index; chmod 755 d; pair needle`.
ng ∅, rg and walk `d/f:1:needle`. Restoring access changes ctime without changing
directory mtime. `index.rs:107–114` discards traversal and stat failures before
`build_postings` can mark anything always-searchable. **Fix** by refusing to publish
incomplete walks or persisting uncertain subtrees and retrying them unconditionally.
Propagate delta walk errors as uncertainty too. A regular file that fails only the content
read already gets FLAG_ALWAYS.

### 13. Wrong results — Unix filenames lose bytes

`fresh; echo needle > $'f\xff'; echo abc > keep; build; pair needle` → ng ∅,
rg and walk `f\xff:1:needle`. In `--files` the indexed result omits the name and
the walk prints `f\xef\xbf\xbd` where rg emits `f\xff`.
`index.rs:109–114,412` requires UTF-8 and `grep.rs:394` uses lossy display.
**Fix** by storing raw Unix path bytes and using OsString/PathBuf through filtering and
printing. Until then make a non-UTF-8 entry invalidate indexed coverage, including during delta.

### 14. Wrong results — one corrupted posting silently redirects a match

```bash
fresh
printf abc > f
printf xx > g
build
python3 - <<'PY'
import os, pathlib
p = next(pathlib.Path(os.environ["NG_INDEX_DIR"]).glob("*.idx"))
b = bytearray(p.read_bytes())
assert b[-1] == 0
b[-1] = 1
p.write_bytes(b)
PY
pair abc
```

ng ∅ with exit 1 and no diagnostic, rg `f:1:abc`. There is only one gram. Its valid-looking
ID now selects g. Separately, zeroing header byte 48 hid the dictionary with the same
result. Removing the last byte instead produced a loud short read, exit 2.

`index.rs:421–482` trusts the header, top keys, dictionary and postings.
**Fix** by validating checksums over header, tables and top before lookup and over each
dictionary block and posting read, including negative lookups. Bind blocks to their positions.
Check structural bounds as in 20. On mismatch discard the query plan and walk, or fail loudly.
A range check alone cannot catch the in-range substitution above.

### 15. Wrong results — explicit files and -uuu use the wrong binary mode

```bash
fresh
printf 'a\0needle\n' > f
build
pair needle f
pair -uuu needle
pair -l needle f
```

For the first call ng gives ∅ and rg prints `binary file matches (found "\0" byte around offset 1)`.
For the second ng emits raw `f:1:a\0needle` and rg prefixes the binary message with `f: `.
For the third ng gives ∅ and rg `f`. With `-a` both emit the raw line.
Also, on a text file containing abc, `pair '\x00|abc'` gives ng `f:1:abc`, rg ∅ and
exit 2 with a NUL-pattern diagnostic.

`grep.rs:440–470` configures one policy for every target and omits the matcher byte ban.
**Fix** by matching rg's per-input binary detection. Use convert-on-NUL for explicit
files and `-uuu`, quit for ordinary discovered files, and no detection for text mode.
Apply grep-regex's NUL ban outside text mode. Preserve the distinction between explicit
files and files discovered under an explicit directory.

### 16. Wrong results — option order and output mode composition are lost

Use `fresh; echo 'abc abc' > f; build` for the first five rows.

| Command | ng | rg |
|---|---|---|
| `pair -iS ABC` | `f:1:abc abc` | ∅ |
| `pair -cl abc` | `f:1` | `f` |
| `pair --count-matches -c abc` | `f:2` | `f:1` |
| `pair -oc abc` | `f:1` | `f:2` |
| `pair --json -c abc` | begin, match, end JSON records | `f:1` |
| `fresh; echo needle > a.rs; echo abc > b.txt; build; pair -T rust -t rust needle` | ∅ | `a.rs:1:needle` |

`grep.rs:96–114,379–383,443–444` imposes fixed priority. `scope.rs:61–66` replays all
selections before every negation. **Fix** by resolving ordered case and output options
once, preserving the order of type directives, and mapping count plus only-matching to
CountMatches. Feed the resolved mode to matcher, prefilter, printer and split join.
For example, `-lc` really does print a count, whereas `-cl` prints a path.

### 17. Wrong results — context precedence and inter-file separators

`fresh; printf 'pre\nabc abc\npost\nnext\n' > f; build; pair -C1 -A2 abc` gives ng
`f-1-pre⏎f:2:abc abc⏎f-3-post`. rg adds `f-4-next`. Reversing the flags does not change it.
With `-C1 -B0` ng includes `f-1-pre`, rg omits it. After `echo abc > g; build`,
`pair -C1 -c abc` gives ng `f:1⏎--⏎g:1`, rg only the two counts. Same stray separator
for `-l`. With `--json -C1` the bare `--` line makes the stream invalid JSON Lines.

`grep.rs:186–188,277–281,467–468` gives -C unconditional priority and enables separators
for every printer. **Fix** by retaining optional per-side values including explicit zero,
resolving each as side, then C, then zero. Use that pair for split eligibility too.
Restrict context separators to standard text output.

### 18. Wrong results — JSON has no final summary

`fresh; echo abc > f; build; pair --json absent` → ng ∅, rg one `summary` record with
zero matches, one search, four bytes searched. For a hit ng emits begin, match, end.
rg emits all three plus summary. Compare parsed records ignoring elapsed time and key order.
`grep.rs:97–98,190–221,350–356` creates per-worker printers and never aggregates statistics.
**Fix** by merging per-search stats and emitting the final record even on zero hits.
Until equivalent statistics for skipped files are available, walk in JSON mode for strict
rg accounting. Leave exit status based on matches, independent of the summary bytes.

### 19. Wrong results — a bad argument suppresses results from good paths

`fresh; echo abc > f; build; pair abc f missing` → ng ∅, rg `f:1:abc`, both exit 2.
`pair abc f -` → ng ∅ and exit 2, rg `f:1:abc` and exit 0 with empty stdin.
`grep.rs:168–170` bails before searching and treats stdin as a normal path.
Conversely, after `chmod 000 f` an unprivileged `pair absent` returned ng 1 silently
and rg 2 with permission denied. With a candidate, ng logged the error but still returned 1.
In an empty tree ng returned 1 and rg 2 with “No files were searched”.

**Fix** by processing each root independently, supporting the stdin sentinel and tracking
errors and eligible inputs separately from nonempty output. Return an error after printing
valid results. Check eligibility and access changes even for skipped files if diagnostic
parity is required. Preserve the original root count when deciding whether to show paths.

### 20. Crash — a bad ID aborts the release process

Repeat 14 with `b[-1] = 2` and core dumps disabled (`ulimit -c 0`). ng aborts with
`index out of bounds: the len is 2 but the index is 2` at `scope.rs:160`. rg gives
`f:1:abc`. **Fix** by validating counts and checked offsets against file length before
allocation, consuming exactly the table section, validating top and block ordering, requiring
terminated u32 varints of at most five bytes with valid high bits, checked delta sums,
strictly increasing IDs after the first, and IDs below file count. Reject invalid paths
and flag bits. Use checked candidate access as a final guard. Release uses panic=abort.

### 21. Cosmetic — terminal file headings run together

For `a` and `b` each containing needle, with stdout on a pseudo-terminal and TERM=dumb,
`ng grep needle` gave `a⏎1:needle⏎b⏎1:needle`. `rg -n needle </dev/null` gave
`b⏎1:needle⏎⏎a⏎1:needle`. Order aside, the blank line is missing. Configure the
BufferWriter heading separator for standard terminal output (`grep.rs:109,185–188`).

## By reading

These are code-path analyses, without timing measurements, race injection or huge fixtures.

### 22. Stale results — the build can record a newer policy than the one it walked

`index.rs:194–199` walks before collecting ignore metadata. If an existing rule is edited
after its directory was visited but before `ignore_files` runs, the table can contain the
old inclusion decision and the new rule stamp. A subsequent stable query sees no policy
change. A newly ignored existing hit survives even a racy directory relist. Capture the rule
inputs used for traversal, validate them before publication and retry or abandon a changed
generation. Treat the build as incomplete on any unobserved dependency.

### 23. Stale results — case-insensitive path aliases

On a case-insensitive volume `src` can pass `is_dir()` for a table containing `Src/f`.
The string prefix test in `scope.rs:119–123,152` excludes it. A case-only rename can also
leave both spellings searchable via the old ID and delta.added. Resolve exact directory
entries for coverage, invalidate renamed subtrees and walk for an unverified spelling.
Do not infer filesystem equality by Unicode lowercasing. The review filesystem was case-sensitive.

### 24. Slow — abandoned lock recovery admits multiple writers

`index.rs:147–166` uses atomic create for a new lock, but every caller seeing a lock over
600 seconds old returns success without replacing or refreshing it. This also affects a
live slow build. Any such guard can unlink another writer's lock. Concurrent writers do
duplicate work and the last rename wins regardless of which walk was newer. Use an exclusive
nonblocking OS file lock on an open, stable lock file and let descriptor close release it.
A reader already holding the old index descriptor keeps a consistent inode across the
temporary-file rename at line 239. Keep that publication pattern. The background child
changes cwd, so resolve a relative NG_INDEX_DIR to the same absolute cache location
before spawning or a subdirectory query can repeatedly miss the child's index.

### 25. Wrong results — format bounds are assumed during build

`index.rs:207,219,302,350,512–519,578` uses unchecked lengths, ID casts and sums.
At 2³² files the exclusive end of `all()` becomes zero. More files alias IDs.
Check file, directory, path and encoded list limits and byte totals before publication.
Reject the build or widen the format with a version change. The 24-bit trigram space
itself bounds a valid dictionary at 2²⁴ entries. Enforce it on open, including the exact
top length and checked section arithmetic. Malformed lengths can otherwise cause oversized
allocations before a short read is reported.

### 26. Slow — metadata work grows with the repository, even for one subdirectory

`index.rs:407–442,523–550` copies the whole table into a buffer, allocates one String per
path and builds an absolute PathBuf for each stat. With one million files and 60-byte
average paths, the file table alone is 81 MB (21 fixed bytes per entry). On a 64-bit
layout with 48-byte Entry values the live head, entries and path bytes together are
about 189 MB before allocator overhead, directories or query work. Freshness still
examines the entire root before `scope.rs:163–165` filters a small cwd. Experiment 006
measured 1.1 ms for parallel stat at about 10k files. It provides no million-file bound.

Use a compact validated table with borrowed path slices and reusable per-worker path
buffers. Use sorted directory ranges to limit work to verified scopes plus ancestor
dependencies. For each dirty directory, line 540 launches a fresh parallel walk, even
when many siblings changed. Batch directory reconciliation. Racy entries never age out
relative to a fixed build stamp, so large fresh checkouts can repeatedly spawn rebuilds
and small dirty sets can stay on the expensive path indefinitely. Refresh the snapshot
after the racy interval with a lock and backoff.

### 27. Slow — every posting is decoded before the rarest one can stop the query

`index.rs:458–509` allocates a dictionary block and a vector of up to 256 indices to
binary-search it, then allocates encoded and decoded lists. It rereads shared blocks
and grams across literals, collects all operands before reducing, and concatenates and
sorts OR results. One absent gram can make all remaining reads unnecessary. At one million
IDs a dense decoded list alone needs about 4 MB. Many common grams multiply that cost.

Search fixed-width entries directly, cache blocks per query and deduplicate gram requests.
Read posting sizes or document frequencies first, start with rare lists and stop on empty.
Intersect incrementally, merge sorted unions, short-circuit All, and bound work by
dropping expensive necessary conditions conservatively. If the filter is already All,
skip index setup and stream the walk when that is cheaper. Never treat an omitted gram as
an empty posting. Build also holds worker maps and merged postings simultaneously and
probes every worker for every unique gram (`index.rs:366–383`). Consider a sorted merge
or bounded shards if build memory becomes limiting.

### 28. Slow — split search retains all inputs and outputs and can rescan long lines

`grep.rs:282–355` retains every split file in a OnceLock until printing finishes, even
for misses. Workers collect matching bytes and per-line offsets for `-c` and `-l` too.
Whole-file buffers, piece results and joined buffers can coexist. Printing starts after
all searches, so an early pipe close saves little. Each fallback runs a linear retain
over outputs and is searched serially. A stale size in `scope.rs:160` can send a file
that grew far beyond 256 MiB through an unbounded whole read. A newline-free file forces
two repeated suffix scans per piece. Meanwhile `scope.rs:199` caps four tasks for one
1 MiB file to a single worker.

Use current sizes and bounded reads, compute line boundaries once in a forward pass,
release shared content after the last task, and keep a bounded window of ordered results.
Use counters or a match flag for summaries and let an early match stop `-l` after binary
eligibility is known. Route exceptional files through parallel whole-file tasks before
joining. Size worker count by work bytes as well as task count.

## Checks that narrow the fault

- The fold and edge trimming agreed on Kiſs, `-i kiss`, `-S kiss`, fixed strings,
  byte fragments beginning at 84 AA or AA and ending inside LONG S, and a multiline
  dotall match. Both UTF-16 BOM orders were verified through FLAG_ALWAYS. UTF-8 BOM
  stripping at file start keeps every remaining contiguous literal in the indexed bytes.
  Word boundaries and stripping LF narrow the verifier. I found no independent failure
  in the HIR cross product or trimming. Smart-case class semantics remain the exception in 1.
- A 141-file fixture gave 1,665 dictionary entries. Lookups at positions 0, 255, 256,
  511, 512 and 1,664 agreed with rg, as did one posting spanning IDs 0, 129 and 139.
  Worker ranges are contiguous, the first ID is rebased once, and later deltas remain
  relative. The upper-bound partition selects the right block on equality and the final
  block is length-capped. An empty directory gained a searchable file after indexing.
  Single-file cases are covered throughout. This is evidence for valid input, not a
  corruption check.
- At a raw line start the previous LF gives exactly that edge. Repeated EOF edges produce
  empty slices without double counting, and offsets use the actual buffer length.
  A 1 MiB fixture with an exact edge, CRLF and an unterminated final line agreed for
  normal, `-N`, `-c`, `-l`, `-iF`, `-S`, `-w` and multiple `-e` searches. Shrinking
  it to one unterminated line also agreed. A NUL after earlier output caused a whole-file
  retry with one hit and one warning, without duplicated output. The post-join retain
  removes speculative pieces. This cannot recover candidates already lost in 2.
- Splitting is restricted to indexed, nonterminal output at stored sizes in
  [1 MiB, 256 MiB). JSON, `-o`, `--column`, `--count-matches`, `-U`, any `-m`,
  positive resolved context and NG_NO_SPLIT disable it. Check eligibility from a
  whitelist of resolved printer modes as flags evolve. The current context calculation
  can incorrectly permit splitting with `-C0 -A1`. The existing split integration test
  compares ng with itself and writes immediately before indexing, so both shared CLI
  mistakes and bad postings can pass. Add aged fixtures and an external rg oracle,
  comparing raw bytes, status and normalized JSON statistics.

## Three changes I would make first

1. **Make pruning conservative immediately.** Resolve smart case or OR both interpretations,
   bypass multiline pruning until NUL coverage is recorded, disable slice BOM sniffing,
   and normalize zero workers. Add the four tiny regressions in 1–4.
2. **Share one scope and freshness decision.** Fix .rgignore on the walk, then walk for
   unproven roots, widening filters, incomplete traversal, rule changes and ambiguous
   metadata. Reconcile removals and symlinks before reusing IDs. This covers 5–13 and
   prevents a rebuild from cementing the wrong scope.
3. **Version and validate the index before trusting negative results.** Bind checksums to
   the sections read, check lengths and decoded IDs, and fail over to a walk on corruption.
   Preserve on-demand reads. A shifted but valid ID in 14 is invisible to range checks
   and can otherwise keep hiding matches across queries.
