# 039: `ng ast` on C++

1. **Cause: the lexer of the C++ grammar was compiled without the optimizer.** Ten of the bundled grammars (bash, c, cpp, c-sharp, css, elixir, kotlin, ruby, scala, swift) have `#pragma GCC optimize ("O0")` in `parser.c`, to compile faster. The binary of ast-grep names gcc 5.4, which still makes a jump table for the `switch` over the lexer states. gcc 15 makes none under that pragma: `ts_lex` of C++ compares the state with up to 659 numbers, one after the other, for every character.
2. **Fix: `-D__clang__` in `CFLAGS`.** `parser.c` then takes the branch `#pragma clang optimize off`, which gcc does not know. The headers are included before that point. C++ parses 2.9 times faster, C# 2.1 times, the grammars without the pragma as before.
3. **A second defect, in the output:** `Cargo.lock` had tree-sitter 0.27.3, ast-grep 0.51.3 has 0.27.2. They repair some syntax errors differently. `Exceptions.h` of velox gave 10 matches instead of 13 for `#define $NAME $VALUE` in C; cpp-14 and cpp-19 below differed because of it. The version is pinned now.
4. **Result:** on the 107 checks of the task (15 of velox, 17 of t3code, 75 of juju, otp, iggy, galaxy, gravitino) `ng ast` is below ast-grep in wall time, CPU time and peak RSS, with the same output. On 20 more C and C++ patterns: CPU 20 of 20, wall 19 and one tie, RSS 19, the same output.

## Where the time went

`return $X->size();` on `velox`, 3,241 files:

| | ast-grep | `ng` before | what it says |
| --- | ---: | ---: | --- |
| user CPU with `-j1` | 9.8 s | 15.3 s | not the threads and not the order of the files |
| minor page faults | 37,521 | 27,940 | not the memory |
| user CPU with huge pages allowed (6,298 faults) | | 15.8 s against 15.1 s | not `set_thp_disable` |
| files parsed | 3,241 | about 2,270, 80% of the bytes | the prefilter works, but the words are common |
| allocator | glibc of the system | glibc of the system | not the allocator |

So `ng` read fewer files and needed 1.55 times the CPU. `objdump` of `ts_lex` shows why: ast-grep has `cmp w0, #0x292; b.hi; ldr; br x0`, `ng` had `cmp; b.eq; cmp; b.gt` for each state.

Parse alone, one thread, three rounds, ms. `velox/exec` 8.8 MB, `iggy/foreign/csharp` 3.6, `gravitino/core` 16.2, `t3code/apps/web` 8.0:

| `CFLAGS` besides `-fno-strict-aliasing` | C++ | C# | Java | TypeScript |
| --- | ---: | ---: | ---: | ---: |
| none (before) | 1,859-1,923 | 778-783 | 853-855 | 598-609 |
| `-fjump-tables` | 891-904 | 457-462 | 851-861 | 597-617 |
| **`-D__clang__`** | **638-646** | **372-464** | 849-898 | 599-657 |
| `-D__clang__ -O2` | 681-743 | 390-404 | 893-968 | 634-679 |
| `-D__clang__`, no stack protector, no fortify | 643-649 | 362-376 | 853-887 | 601-610 |

## Result

ast-grep 0.51.3 / `ng` before / `ng` after, medians of 7 rounds in random order, text index built before. The load of the shared machine was 4 to 26, so compare within a row. All columns and ranges: `results/<set>.tsv`.

| set | checks | wall ms | CPU ms | after: wall, CPU, RSS lower | RSS lower than without huge pages | same output, before and after |
| --- | ---: | --- | --- | --- | ---: | --- |
| velox | 15 | 4,752 / 5,292 / 2,290 | 28,272 / 32,047 / 12,976 | 15, 15, 15 | 15 | 15, 15 |
| cpp | 20 | 24,560 / 23,486 / 12,401 | 123,759 / 90,310 / 41,396 | 19, 20, 18 | 17 | 18, 20 |
| t3code | 17 | 20,219 / 6,733 / 6,475 | 148,356 / 44,303 / 44,107 | 17, 17, 17 | 17 | 17, 17 |
| juju | 15 | 7,501 / 2,923 / 2,873 | 44,070 / 15,637 / 15,556 | 15, 15, 15 | 15 | 15, 15 |
| otp | 15 | 1,377 / 384 / 394 | 8,330 / 1,946 / 1,933 | 15, 15, 15 | 15 | 15, 15 |
| iggy | 15 | 2,947 / 1,398 / 1,339 | 23,747 / 9,850 / 9,522 | 15, 15, 15 | 15 | 15, 15 |
| galaxy | 15 | 2,216 / 1,140 / 1,124 | 14,807 / 6,294 / 6,334 | 15, 15, 15 | 15 | 15, 15 |
| gravitino | 15 | 2,327 / 915 / 915 | 18,585 / 6,264 / 6,300 | 15, 15, 15 | 15 | 15, 15 |

### The 15 checks of velox

| id | pattern | matches | wall ms | wall range of ng | CPU ms | MiB | same |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| velox-st-01 | `VELOX_CHECK_EQ($A, $B)` cpp, `velox/exec` | 262 | 279 / 179 / 159 | 64.2 to 317.4 | 1,192 / 886 / 399 | 59.3 / 35.8 / 34.3 | yes / yes |
| velox-st-02 | `std::make_unique<$T>($$$A)` cpp, `velox/connectors` | 314 | 86.8 / 98.0 / 42.1 | 39.3 to 46.6 | 453 / 476 / 197 | 38.2 / 29.4 / 29.8 | yes / yes |
| velox-st-03 | `$V.push_back($X)` cpp, `velox/expression` | 260 | 63.0 / 86.8 / 43.7 | 35.4 to 49.4 | 279 / 351 / 149 | 37.6 / 29.4 / 29.6 | yes / yes |
| velox-st-04 | `static_cast<$T>($X)` cpp, `velox/common` | 361 | 75.9 / 95.7 / 40.6 | 36.4 to 48.8 | 374 / 467 / 182 | 37.7 / 30.4 / 30.3 | yes / yes |
| velox-st-05 | `if ($X == nullptr) { $$$B }` cpp, `.` | 993 | 2,036 / 2,213 / 904 | 770.2 to 1872.5 | 11,153 / 12,838 / 5,185 | 611 / 117 / 113 | yes / yes |
| velox-st-06 | `for (auto $I = 0; $I < $N; ++$I) { $$$BODY }` cpp, `velox/vector` | 149 | 151 / 236 / 125 | 87.6 to 202.7 | 300 / 504 / 209 | 37.3 / 30.5 / 28.8 | yes / yes |
| velox-st-07 | `return $X->size();` cpp, `velox` | 38 | 1,485 / 1,936 / 760 | 748.7 to 975.8 | 11,071 / 14,443 / 5,732 | 605 / 110 / 111 | yes / yes |
| velox-st-08 | `reinterpret_cast<$T>($X)` cpp, `velox/dwio/dwrf` | 54 | 64.2 / 64.7 / 30.7 | 29.9 to 33.9 | 308 / 218 / 94.3 | 52.9 / 30.4 / 30.6 | yes / yes |
| velox-st-09 | `std::optional<$T>` cpp, `velox/core` | 55 | 35.4 / 50.3 / 23.4 | 22.2 to 24.2 | 89.5 / 106 / 44.9 | 34.5 / 20.1 / 20.5 | yes / yes |
| velox-st-10 | `while ($C) { $$$BODY }` cpp, `velox/functions` | 123 | 169 / 76.5 / 35.4 | 32.9 to 45.1 | 1,211 / 462 / 187 | 41.4 / 26.5 / 26.6 | yes / yes |
| velox-st-11 | `EXPECT_EQ($A, $B)` cpp, `velox/type` | 848 | 34.9 / 39.4 / 19.4 | 18.3 to 23.4 | 152 / 138 / 65.2 | 36.0 / 23.3 / 23.1 | yes / yes |
| velox-st-12 | `switch ($X) { $$$CASES }` cpp, `velox/exec` | 90 | 165 / 119 / 51.5 | 49.1 to 59.7 | 1,109 / 634 / 259 | 55.5 / 40.2 / 40.1 | yes / yes |
| velox-st-13 | `$X.emplace_back($$$A)` cpp, `velox/connectors` | 207 | 72.9 / 73.7 / 33.0 | 31.9 to 35.2 | 441 / 418 / 172 | 38.4 / 29.4 / 31.0 | yes / yes |
| velox-st-14 | `def $NAME($$$ARGS): $$$BODY` python, `.` | 289 | 23.3 / 17.1 / 17.6 | 15.5 to 19.1 | 122 / 88.1 / 88.9 | 29.4 / 16.9 / 16.5 | yes / yes |
| velox-st-15 | `local $X` bash, `scripts` | 82 | 10.0 / 6.5 / 4.6 | 4.4 to 6.3 | 16.3 / 16.6 / 10.9 | 29.8 / 10.7 / 10.6 | yes / yes |

### 20 more patterns

Written before any run of `ng` on them. ast-grep cannot parse 04, 05, 06, 12 and 15 as I meant them (an ERROR node or no pattern at all). They stay in, and 16 to 20 were added, also before `ng` ran.

| id | pattern | matches | wall ms | wall range of ng | CPU ms | MiB | same |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| cpp-01 | `TEST_F($FIXTURE, $NAME) { $$$BODY }` cpp, `velox/exec` | 1,797 | 167 / 161 / 71.7 | 69.9 to 76.5 | 1,158 / 995 / 428 | 63.4 / 57.9 / 57.8 | yes / yes |
| cpp-02 | `VELOX_USER_FAIL($$$ARGS)` cpp, `.` | 299 | 1,370 / 184 / 84.5 | 74.4 to 99.6 | 10,076 / 1,118 / 444 | 610 / 47.4 / 52.1 | yes / yes |
| cpp-03 | `template <typename T> struct $NAME { $$$BODY };` cpp, `velox` | 229 | 1,707 / 1,085 / 427 | 375.2 to 531.6 | 10,759 / 6,970 / 2,785 | 606 / 117 / 118 | yes / yes |
| cpp-04 | `[&]($$$PARAMS) { $$$BODY }` cpp, `velox/exec` | 0 | 323 / 563 / 188 | 139.3 to 281.4 | 1,432 / 2,363 / 951 | 59.0 / 39.1 / 42.1 | yes / yes |
| cpp-05 | `[this]() { $$$BODY }` cpp, `.` | 0 | 2,996 / 5,381 / 2,135 | 1945.4 to 5660.4 | 13,163 / 21,528 / 9,027 | 607 / 367 / 408 | yes / yes |
| cpp-06 | `class $NAME : public $BASE { $$$BODY };` cpp, `velox/connectors` | 0 | 1.2 / 1.2 / 1.2 | 1.1 to 1.3 | 1.0 / 0.9 / 0.9 | 8.1 / 8.8 / 8.7 | yes / yes |
| cpp-07 | `namespace $NS { $$$BODY }` cpp, `velox/common` | 184 | 89.3 / 142 / 70.6 | 58.0 to 102.4 | 393 / 706 / 295 | 39.8 / 39.9 / 40.1 | yes / yes |
| cpp-08 | `#define $NAME($$$PARAMS) $VALUE` cpp, `.` | 337 | 2,182 / 2,326 / 1,120 | 962.8 to 1923.3 | 10,754 / 4,635 / 2,020 | 595 / 416 / 414 | yes / yes |
| cpp-09 | `#include "velox/common/base/Exceptions.h"` cpp, `.` | 241 | 1,572 / 191 / 92.1 | 75.4 to 121.5 | 10,488 / 1,111 / 433 | 616 / 29.1 / 28.4 | yes / yes |
| cpp-10 | `dynamic_cast<$T*>($X)` cpp, `.` | 399 | 1,439 / 370 / 164 | 141.9 to 183.1 | 10,604 / 2,630 / 1,057 | 615 / 60.0 / 60.4 | yes / yes |
| cpp-11 | `std::vector<$T> $NAME;` cpp, `velox/dwio` | 5,970 | 911 / 1,565 / 727 | 401.1 to 887.6 | 3,116 / 5,157 / 2,132 | 84.5 / 73.0 / 73.0 | yes / yes |
| cpp-12 | `catch (const $E& $NAME) { $$$BODY }` cpp, `velox` | 0 | 1,409 / 643 / 265 | 259.1 to 296.3 | 10,372 / 4,509 / 1,771 | 611 / 112 / 116 | yes / yes |
| cpp-13 | `$A = $A + $B` cpp, `velox/functions` | 1 | 177 / 306 / 125 | 120.5 to 153.1 | 1,333 / 2,259 / 900 | 41.7 / 31.7 / 32.1 | yes / yes |
| cpp-14 | `#define $NAME $VALUE` c, `.` | 2,256 | 3,649 / 3,853 / 2,893 | 2778.2 to 2997.1 | 8,224 / 4,611 / 3,372 | 313 / 246 / 244 | NO / yes |
| cpp-15 | `static_cast($X)` c, `velox/common` | 0 | 77.9 / 47.7 / 39.4 | 36.5 to 53.4 | 338 / 183 / 138 | 29.1 / 14.5 / 14.4 | yes / yes |
| cpp-16 | `auto $F = [&]($$$P) { $$$B };` cpp, `velox` | 1,656 | 1,511 / 2,076 / 844 | 836.4 to 887.4 | 11,300 / 16,194 / 6,496 | 616 / 119 / 120 | yes / yes |
| cpp-17 | `try { $$$B } catch (const $E& $N) { $$$C }` cpp, `.` | 289 | 1,398 / 611 / 257 | 248.8 to 283.6 | 10,326 / 4,341 / 1,711 | 617 / 136 / 137 | yes / yes |
| cpp-18 | `$X->as<$T>()` cpp, `velox/functions` | 466 | 173 / 259 / 105 | 101.8 to 107.9 | 1,328 / 1,920 / 764 | 43.7 / 32.6 / 33.5 | yes / yes |
| cpp-19 | `#ifndef $G` c, `velox/common` | 6 | 69.3 / 15.6 / 11.1 | 10.9 to 12.1 | 336 / 28.9 / 17.2 | 29.4 / 9.8 / 9.2 | NO / yes |
| cpp-20 | `return $X->$F;` c, `.` | 88 | 3,338 / 3,706 / 2,780 | 2750.6 to 2878.7 | 8,259 / 9,050 / 6,656 | 313 / 248 / 246 | yes / yes |

- cpp-06 is an invalid pattern: both tools print an error after 1 ms. A tie. Its RSS was 8.7 against 8.1 MiB here, 7.7 against 8.1 in the last run.
- cpp-07 prints whole namespaces. `ng` keeps all output until the end to print it in path order: 40.1 against 39.8 MiB, and 36.0 when ast-grep gets no huge pages. Not closed.
- cpp-05, cpp-08 and cpp-14 wait for one file: data tables of 4 to 5 MB (`tpch_constants.hpp`, `tpcds_idx.hpp`) and `perfetto.h` with 8 MB, about 3 s as C. In cpp-05 one thread takes the two tables one after the other. Two at once would be faster and take twice the memory, the 600 MiB of ast-grep. In another run this row was level in wall time (1,691 against 1,691 ms).

## Other changes

- **Output buffers give back their spare capacity** before they wait for the end. 7 runs: `yield* $X` on t3code 176 to 170 MiB, cpp-01 57.8 to 55.7, `async ($$$) => { $$$ }` 144.2 to 142.2, CPU within the noise (4,769-6,491 against 4,771-5,795 ms). cpp-07 stays a tie. The tables above were made before this change. The final binary ran all 127 checks again for 2 rounds (`results/final.tsv`, load 20 to 27): the same output on 127, CPU lower on 127, RSS on 126 (not cpp-07, 40.5 against 39.6), wall on 126: gravitino-st-09 had 53 and 232 ms. A repeat of that set with 9 rounds (`results/final-gravitino.tsv`) has it at 36.9 against 72.5 ms and is lower on 15 of 15 in all three. Against ast-grep without huge pages the final run is also level on iggy-st-14 (45.8 against 45.5 MiB) and gravitino-st-11 (14.8 against 14.7).
- `ng search` uses the same runtime and grammars. Scores before and after are equal on semble's benchmark (NDCG@10 0.8893, 1,251 queries) and on t3code, juju, otp, iggy and galaxy (840 queries; recipe 031, before 040 was merged). One query of iggy has another border in one result.

## Rejected

- **`->`, `++`, `==` as literals of C++.** They would select 3.7%, 4.3% and 8.5% fewer bytes on st-07, st-06 and st-05, and each needs a proof like those of 013.
- **`-fjump-tables` alone**: enough to beat ast-grep, but C++ takes 1.4 times longer than with the optimizer.
- **Another allocator**: both tools use glibc, and parsing is not limited by it.

## Tests

- `tests/ast.rs`: a C++ file, a C++ header that is parsed as C, 33 queries and the cut header that the two runtimes repair differently. 1,268 argument lists equal ast-grep.
- The fuzzer of `src/astquery.rs` has C and C++ sources and 13 patterns more: 2,000,000 rounds, 0 counterexamples. Experiment 026 fuzzes `ng grep` only; for `ng ast` it has the lists above.
- `build.rs` stops when one of the two flags is missing.

## Limits

- With clang as the C compiler the pragma of the grammars holds, as in ast-grep's own build. Not measured.
- The price is the build: a small binary with all grammars took 146 s of CPU instead of 80. `ng` builds in 54 to 90 s, 65 s before, on the loaded machine.

## Reproduce

```sh
python3 bench.py 7 results/velox.tsv velox sg="ast-grep run" before="<old ng> ast" ng="<new ng> ast"
```

The other sets are `cpp t3code juju otp iggy galaxy gravitino`.
