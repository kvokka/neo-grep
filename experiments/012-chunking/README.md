# 012 — Which chunking gives the best span accuracy per returned line?

**Answer:** symbol-aware chunks of at most 750 bytes, with the enclosing signatures and a `kind name` line indexed as a
header (markdown sections at 500 bytes). In semble's unchanged pipeline, over the same files, this lifts span NDCG@10
from .551 to .606 (+0.055, 95% CI +0.027 to +0.084), span recall within 100 returned lines from .621 to .670, and
returns 51 lines in the top 5 instead of 74. On semble's public dev split the file NDCG stays at .866-.868 (semble: .866).

## Setup

`lab.py` runs semble 0.9.1 (Shimmer + blink + RRF + rerank) and replaces only its chunker and its file filter.
`chunker.py` is one line-based algorithm; every variant is a setting of `Params`. Check of the lab: with semble's own
chunker it gives the numbers of the plain semble adapter on both sets (t3code span .549, dev .8661).
Coverage check on 23,212 chunker runs (t3code and the 41 dev repositories, 3 settings): no non-blank line lost, none in two chunks.

```bash
cd experiments/bench && mise x -- uv run ../012-chunking/chunker.py   # self-check
../012-chunking/run.sh t3 final-pack200                               # one variant, t3code; takes the heavy lock
../012-chunking/run.sh dev sym750                                     # one variant, public dev split
mise x -- uv run ../012-chunking/lab.py table                         # all tables; --reference NAME changes the Δ column
```

Files: `semble` = semble's `--content all`; `wide` = every tracked text file (hidden ones too) except lock files, `.svg`, `.ndjson`,
`.snap`, `.map`, minified files, and files over 1 MB. The dev split uses semble's code-only filter for every variant.
Metrics are defined in [010](../010-t3code-eval/README.md#metrics). `r100L` (span recall inside the first 100 returned
lines) is the accuracy-per-line number.

## Variants

| name | setting |
| --- | --- |
| `semble`, `semble-wide`, `semble500` | semble's anonymous tree chunks at 750 bytes with its filter, with the wide filter, at 500 bytes |
| `entity-pure` | zvec-grep's design: one chunk per symbol plus gap chunks, split only above 3,600 bytes; header `sym` |
| `base` | symbol chunks, max 1000 bytes, tiny definitions joined up to 200 bytes, header = enclosing signatures |
| `maxN`, `packN`, `pack-all` | `base` with another maximum, another joining limit (`pack-all`: joined up to the maximum, symbols ignored) |
| `header-none`, `header-sym`, `header-doc` | no header; signatures + `kind name` of the chunk's own definition; signatures + doc comment of the enclosing definition |
| `comments150`, `comments400` | a comment block of at least N bytes is its own chunk instead of part of the next definition |
| `md-tree`, `md500`, `md2000` | markdown through tree-sitter like code; heading sections with another maximum |
| `data-tree` | yaml, json, toml, xml, css through tree-sitter instead of indentation blocks |
| `symN`, `symN-…` | header `sym`, maximum N; `-narrow` = semble's file filter |
| `final`, `final-pack200` | max 750, header `sym`, markdown 500, joining limit 0 or 200 |

## Results

| variant | file NDCG | span NDCG | span R@5 | span R@10 | S@1 | r100L | cov5 | lines top 5 | chunks/file | lines p50/p90 | Δ span NDCG vs semble-wide (95% CI) | Δ r100L (95% CI) | dev NDCG |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| semble | .647 | .549 | .573 | .650 | .442 | .615 | .441 | 74 | 18.1 | 16/23 | -0.002 (-0.010, +0.006) | -0.006 (-0.021, +0.008) | .866 |
| semble-wide | .648 | .551 | .571 | .656 | .446 | .621 | .440 | 74 | 19.8 | 16/23 | - | - |  |
| entity-pure | .652 | .586 | .615 | .685 | .479 | .579 | .634 | 153 | 15.7 | 8/60 | +0.035 (+0.004, +0.066) | -0.042 (-0.087, +0.004) | .858 |
| base | .669 | .571 | .583 | .654 | .492 | .624 | .537 | 64 | 26.1 | 9/24 | +0.019 (-0.011, +0.048) | +0.003 (-0.035, +0.044) | .863 |
| max500 | .684 | .569 | .584 | .642 | .496 | .642 | .418 | 38 | 38.2 | 7/14 | +0.018 (-0.014, +0.048) | +0.021 (-0.015, +0.059) |  |
| max750 | .679 | .583 | .600 | .667 | .508 | .664 | .517 | 53 | 30.3 | 8/19 | +0.032 (+0.003, +0.058) | +0.043 (+0.007, +0.082) | .866 |
| max1500 | .662 | .571 | .585 | .665 | .483 | .608 | .580 | 85 | 21.5 | 9/34 | +0.020 (-0.012, +0.052) | -0.013 (-0.051, +0.027) | .861 |
| max2500 | .653 | .569 | .591 | .680 | .454 | .574 | .597 | 122 | 16.9 | 9/49 | +0.018 (-0.016, +0.050) | -0.047 (-0.091, -0.005) |  |
| pack0 | .676 | .575 | .586 | .657 | .496 | .631 | .539 | 63 | 29.1 | 7/24 | +0.023 (-0.007, +0.053) | +0.010 (-0.027, +0.048) |  |
| pack400 | .675 | .573 | .577 | .662 | .496 | .627 | .528 | 67 | 22.1 | 11/25 | +0.022 (-0.007, +0.050) | +0.006 (-0.029, +0.043) |  |
| pack-all | .665 | .573 | .603 | .665 | .475 | .616 | .564 | 89 | 15.6 | 20/29 | +0.022 (-0.004, +0.048) | -0.005 (-0.040, +0.032) | .862 |
| header-none | .660 | .554 | .567 | .645 | .475 | .615 | .523 | 66 | 26.1 | 9/24 | +0.003 (-0.029, +0.033) | -0.006 (-0.044, +0.032) |  |
| header-sym | .679 | .587 | .615 | .670 | .508 | .658 | .569 | 64 | 26.1 | 9/24 | +0.035 (+0.008, +0.064) | +0.037 (-0.000, +0.076) | .868 |
| header-doc | .671 | .571 | .581 | .646 | .492 | .616 | .533 | 63 | 26.1 | 9/24 | +0.019 (-0.014, +0.051) | -0.005 (-0.044, +0.035) |  |
| comments150 | .672 | .548 | .560 | .626 | .479 | .606 | .525 | 59 | 27.3 | 8/24 | -0.003 (-0.034, +0.026) | -0.015 (-0.057, +0.028) |  |
| comments400 | .667 | .561 | .577 | .643 | .483 | .614 | .529 | 63 | 26.3 | 8/24 | +0.010 (-0.020, +0.038) | -0.007 (-0.045, +0.033) |  |
| md-tree | .658 | .561 | .580 | .649 | .483 | .619 | .518 | 65 | 26.1 | 9/24 | +0.010 (-0.023, +0.041) | -0.001 (-0.044, +0.042) |  |
| md500 | .675 | .583 | .593 | .659 | .508 | .634 | .508 | 61 | 26.2 | 8/24 | +0.032 (+0.004, +0.060) | +0.014 (-0.022, +0.051) |  |
| md2000 | .664 | .565 | .587 | .650 | .483 | .624 | .541 | 65 | 26.1 | 9/24 | +0.014 (-0.015, +0.041) | +0.003 (-0.035, +0.043) |  |
| data-tree | .668 | .568 | .575 | .654 | .487 | .618 | .535 | 64 | 26.2 | 9/24 | +0.017 (-0.013, +0.045) | -0.003 (-0.041, +0.037) |  |
| sym500 | .687 | .581 | .602 | .653 | .508 | .653 | .431 | 39 | 38.2 | 7/14 | +0.029 (-0.003, +0.061) | +0.032 (-0.005, +0.069) | .868 |
| sym600 | .691 | .588 | .604 | .662 | .521 | .662 | .478 | 44 | 34.3 | 8/16 | +0.036 (+0.005, +0.068) | +0.041 (+0.004, +0.081) |  |
| sym750 | .683 | .595 | .611 | .668 | .533 | .666 | .529 | 53 | 30.3 | 8/19 | +0.044 (+0.015, +0.072) | +0.045 (+0.010, +0.083) | .868 |
| sym750-pack0 | .689 | .601 | .613 | .676 | .542 | .672 | .529 | 52 | 33.5 | 7/19 | +0.050 (+0.021, +0.079) | +0.051 (+0.016, +0.090) | .866 |
| sym750-pack400 | .682 | .591 | .604 | .680 | .521 | .676 | .524 | 56 | 25.8 | 11/20 | +0.040 (+0.014, +0.066) | +0.055 (+0.018, +0.094) |  |
| sym750-doc | .679 | .586 | .607 | .666 | .508 | .664 | .523 | 53 | 30.3 | 8/19 | +0.035 (+0.005, +0.065) | +0.043 (+0.008, +0.081) |  |
| sym750-narrow | .682 | .593 | .611 | .671 | .521 | .670 | .529 | 52 | 29.0 | 8/19 | +0.041 (+0.013, +0.070) | +0.049 (+0.010, +0.089) |  |
| semble500 | .648 | .528 | .552 | .625 | .429 | .618 | .354 | 51 | 29.3 | 10/16 | -0.023 (-0.054, +0.008) | -0.003 (-0.043, +0.037) | .864 |
| final | .692 | .609 | .623 | .676 | .546 | .672 | .517 | 50 | 33.6 | 7/19 | +0.057 (+0.029, +0.087) | +0.051 (+0.018, +0.087) | .866 |
| final-pack200 | .692 | .606 | .621 | .673 | .546 | .670 | .517 | 51 | 30.3 | 8/19 | +0.055 (+0.027, +0.084) | +0.049 (+0.015, +0.085) |  |

Per class, `file NDCG@10 / span NDCG@10 / span r100L / cov5`:

| variant | config-error | cross-lang-misc | docs | nl-code | nl-ident | symbol |
| --- | --- | --- | --- | --- | --- | --- |
| semble | .522 / .332 / .392 / .319 | .595 / .504 / .550 / .409 | .705 / .599 / .758 / .612 | .218 / .150 / .212 / .088 | .954 / .862 / .879 / .620 | .890 / .848 / .900 / .596 |
| semble-wide | .530 / .343 / .400 / .319 | .603 / .512 / .600 / .403 | .710 / .604 / .733 / .617 | .205 / .141 / .212 / .088 | .954 / .862 / .879 / .620 | .889 / .847 / .900 / .596 |
| entity-pure | .527 / .421 / .404 / .512 | .544 / .502 / .463 / .586 | .711 / .576 / .625 / .734 | .186 / .152 / .125 / .153 | .990 / .929 / .908 / .944 | .954 / .938 / .950 / .876 |
| base | .594 / .384 / .435 / .366 | .615 / .518 / .588 / .487 | .718 / .605 / .721 / .733 | .207 / .163 / .237 / .098 | .999 / .936 / .912 / .857 | .882 / .818 / .850 / .682 |
| max500 | .626 / .396 / .469 / .363 | .595 / .493 / .642 / .315 | .713 / .611 / .750 / .533 | .266 / .192 / .250 / .112 | .982 / .891 / .879 / .624 | .920 / .834 / .863 / .560 |
| max750 | .598 / .409 / .481 / .411 | .629 / .529 / .633 / .458 | .703 / .612 / .804 / .647 | .244 / .190 / .279 / .133 | .990 / .927 / .912 / .783 | .910 / .831 / .875 / .668 |
| max1500 | .598 / .428 / .454 / .447 | .611 / .523 / .579 / .545 | .674 / .562 / .679 / .731 | .204 / .159 / .150 / .128 | .990 / .927 / .912 / .909 | .894 / .831 / .875 / .721 |
| max2500 | .550 / .477 / .525 / .564 | .576 / .497 / .446 / .516 | .694 / .555 / .604 / .733 | .216 / .163 / .108 / .128 | .982 / .896 / .883 / .914 | .902 / .827 / .875 / .724 |
| pack0 | .602 / .388 / .452 / .359 | .622 / .522 / .613 / .487 | .726 / .612 / .721 / .733 | .203 / .160 / .237 / .123 | .999 / .936 / .912 / .857 | .903 / .831 / .850 / .679 |
| pack400 | .595 / .397 / .423 / .371 | .626 / .524 / .583 / .483 | .724 / .610 / .746 / .683 | .227 / .178 / .258 / .098 | .999 / .942 / .925 / .856 | .880 / .788 / .825 / .676 |
| pack-all | .582 / .410 / .429 / .394 | .623 / .522 / .554 / .485 | .710 / .595 / .746 / .721 | .222 / .173 / .192 / .130 | .972 / .897 / .875 / .858 | .884 / .842 / .900 / .798 |
| header-none | .613 / .416 / .479 / .389 | .594 / .499 / .567 / .492 | .645 / .501 / .646 / .603 | .225 / .177 / .283 / .147 | .999 / .911 / .863 / .817 | .886 / .822 / .850 / .689 |
| header-sym | .580 / .378 / .463 / .384 | .620 / .524 / .613 / .512 | .702 / .597 / .758 / .738 | .212 / .156 / .250 / .137 | .998 / .934 / .912 / .864 | .960 / .931 / .950 / .781 |
| header-doc | .584 / .375 / .435 / .366 | .603 / .518 / .579 / .487 | .695 / .568 / .696 / .683 | .265 / .209 / .221 / .111 | .999 / .936 / .912 / .867 | .884 / .818 / .850 / .682 |
| comments150 | .596 / .357 / .402 / .334 | .609 / .478 / .546 / .423 | .707 / .588 / .708 / .733 | .259 / .149 / .217 / .136 | .980 / .902 / .887 / .843 | .880 / .816 / .875 / .682 |
| comments400 | .594 / .359 / .410 / .341 | .615 / .518 / .588 / .487 | .719 / .599 / .708 / .738 | .206 / .162 / .237 / .098 | .990 / .911 / .887 / .832 | .882 / .818 / .850 / .682 |
| md-tree | .606 / .415 / .454 / .391 | .611 / .516 / .588 / .487 | .635 / .515 / .662 / .595 | .215 / .167 / .250 / .098 | .999 / .936 / .912 / .857 | .882 / .818 / .850 / .682 |
| md500 | .587 / .388 / .435 / .366 | .605 / .511 / .588 / .487 | .767 / .684 / .783 / .558 | .211 / .164 / .237 / .098 | .999 / .936 / .912 / .857 | .882 / .818 / .850 / .682 |
| md2000 | .600 / .386 / .435 / .366 | .618 / .521 / .600 / .492 | .686 / .572 / .721 / .753 | .200 / .158 / .225 / .099 | .999 / .936 / .912 / .857 | .882 / .818 / .850 / .682 |
| data-tree | .597 / .381 / .435 / .366 | .610 / .512 / .600 / .501 | .713 / .600 / .688 / .712 | .205 / .161 / .221 / .091 | .999 / .936 / .912 / .857 | .882 / .818 / .850 / .682 |
| sym500 | .622 / .393 / .460 / .362 | .598 / .495 / .650 / .315 | .716 / .583 / .750 / .502 | .245 / .177 / .217 / .103 | .980 / .915 / .904 / .642 | .960 / .922 / .938 / .661 |
| sym600 | .622 / .414 / .477 / .379 | .602 / .491 / .637 / .363 | .719 / .583 / .742 / .589 | .254 / .192 / .275 / .107 | .988 / .922 / .904 / .709 | .960 / .926 / .938 / .723 |
| sym750 | .604 / .423 / .506 / .407 | .625 / .517 / .600 / .434 | .689 / .598 / .779 / .652 | .231 / .174 / .246 / .107 | .988 / .926 / .912 / .787 | .960 / .931 / .950 / .783 |
| sym750-pack0 | .613 / .442 / .506 / .411 | .627 / .519 / .600 / .409 | .698 / .598 / .779 / .652 | .233 / .182 / .283 / .132 | .998 / .936 / .912 / .787 | .963 / .931 / .950 / .780 |
| sym750-pack400 | .595 / .405 / .508 / .407 | .615 / .511 / .600 / .433 | .694 / .605 / .779 / .652 | .242 / .187 / .317 / .101 | .998 / .941 / .925 / .788 | .947 / .900 / .925 / .765 |
| sym750-doc | .587 / .389 / .481 / .391 | .606 / .490 / .579 / .409 | .661 / .573 / .804 / .622 | .273 / .207 / .258 / .144 | .988 / .926 / .912 / .785 | .960 / .931 / .950 / .783 |
| sym750-narrow | .599 / .411 / .506 / .407 | .619 / .510 / .575 / .434 | .685 / .594 / .804 / .652 | .242 / .182 / .271 / .107 | .988 / .926 / .912 / .787 | .960 / .931 / .950 / .783 |
| semble500 | .610 / .381 / .483 / .309 | .567 / .462 / .592 / .300 | .666 / .495 / .637 / .365 | .192 / .101 / .183 / .035 | .954 / .866 / .875 / .593 | .901 / .864 / .938 / .525 |
| final | .605 / .439 / .506 / .411 | .626 / .517 / .600 / .409 | .740 / .664 / .804 / .558 | .228 / .174 / .258 / .157 | .988 / .927 / .912 / .787 | .963 / .931 / .950 / .780 |
| final-pack200 | .598 / .424 / .506 / .407 | .624 / .515 / .600 / .434 | .743 / .667 / .804 / .558 | .236 / .175 / .246 / .134 | .988 / .926 / .912 / .787 | .960 / .931 / .950 / .783 |

Direct paired comparisons (95% bootstrap CI over the 240 queries):

| from → to | Δ span NDCG@10 | Δ r100L | Δ cov5 |
| --- | --- | --- | --- |
| `semble500` → `max750` (same returned lines, 51 and 53) | +0.055 (+0.021, +0.089) | +0.046 (+0.005, +0.088) | +0.162 (+0.116, +0.211) |
| `header-none` → `base` (signatures) | +0.016 (-0.006, +0.040) | +0.009 (-0.017, +0.037) | +0.014 (-0.010, +0.040) |
| `base` → `header-sym` (`kind name`) | +0.016 (-0.001, +0.035) | +0.034 (+0.006, +0.064) | +0.032 (+0.009, +0.058) |
| `header-none` → `header-sym` | +0.032 (+0.006, +0.061) | +0.043 (+0.011, +0.076) | +0.046 (+0.017, +0.078) |
| `entity-pure` → `final-pack200` | +0.020 (-0.013, +0.052) | +0.091 (+0.046, +0.136) | -0.117 (-0.168, -0.066) |
| `final` → `final-pack200` | -0.002 (-0.011, +0.007) | -0.002 (-0.015, +0.010) | +0.000 (-0.017, +0.017) |
| zvec-grep 0.3.1 → `final-pack200` | +0.038 (+0.000, +0.077) | +0.113 (+0.067, +0.158) | |

Public dev split (41 repositories, file NDCG@10):

| variant | all | architecture | semantic | symbol | chunks |
| --- | ---: | ---: | ---: | ---: | ---: |
| `semble` | .8661 | .825 | .859 | .954 | 106,812 |
| `semble500` | .8640 | .819 | .858 | .955 | 156,667 |
| `entity-pure` | .8579 | .802 | .859 | .944 | 102,653 |
| `base` | .8629 | .827 | .856 | .943 | 137,020 |
| `pack-all` | .8620 | .827 | .857 | .936 | 89,193 |
| `max750` | .8659 | .819 | .866 | .939 | 158,345 |
| `max1500` | .8613 | .820 | .860 | .932 | 115,875 |
| `header-sym` | .8682 | .824 | .865 | .949 | 137,020 |
| `sym500` | .8684 | .821 | .863 | .962 | 202,118 |
| `sym750` | .8683 | .818 | .866 | .956 | 158,345 |
| `sym750-pack0` = `final` (no markdown here) | .8658 | .820 | .862 | .951 | 176,598 |

## What the numbers say

1. **Boundaries matter, small size alone does not help.** Cutting semble's chunks to 500 bytes lowers span NDCG (.551 to .528).
   Symbol boundaries at the same number of returned lines give .583.
2. **Size: 750 bytes is the best point.** `r100L` rises from .574 (2500) through .608, .624 to .664 (750), then falls to .642 (500).
   Bigger chunks buy `cov5` (more of the answer in the top 5) with lines: 122 at 2500, 53 at 750, 38 at 500.
   500 bytes cuts too many functions: `cov5` drops to .42.
3. **The header with `kind name` is the cheapest gain**, mostly in `symbol` (span NDCG .82 to .93). Part of it comes from semble's
   definition regex, which knows `function NAME` but not `const NAME = () =>`; the header makes such definitions visible.
   neo-grep should store kind and name as fields and score them directly. The doc comment in the header adds nothing.
4. **Whole entities (zvec-grep's design) return the most complete answer but cost the most lines**: `cov5` .634 at 153
   lines, `r100L` .579. They are the worst variant on the dev split (.858). Split, but keep the unit small.
5. **Joining tiny definitions makes no measurable difference from 0 to 400 bytes.** Joining up to 200 saves 10% of the chunks.
   Ignoring symbols when joining (`pack-all`) costs 25 more lines for the same score.
6. **Comment blocks as their own chunks: rejected** (.571 to .548 and .561; `docs` does not improve). A doc comment belongs to its definition.
7. **Markdown: by heading, not by tree** (docs span NDCG .605 vs .515), and 500 bytes beats 1000 and 2000
   (.684, .605, .572). It returns less of a section (docs `cov5` .56 vs .73).
8. **Data files: indentation blocks and tree-sitter are equal** (.571 vs .568). Use indentation: one function covers yaml, json,
   toml, xml and unknown formats without a grammar.
9. **The file filter**: 302 more files (json, files without an extension) add +0.002 (CI ±0.008). They cost little and make four
   more `cross-lang-misc` targets reachable.
10. **Chunking does not fix `nl-code`** (span NDCG .14 to .21 in all symbol-aware variants, .10 to .15 with semble's chunks). That is the vocabulary gap of 010; it needs a better
    model or query expansion. `final-pack200` still misses 54 of 240 queries (semble-wide: 60), 22 of them in the right file.

## Recommendation for neo-grep

`final-pack200`. Work on whole lines; a chunk is `(path, start_line, end_line, kind, name, header)`, chunks of a
file never overlap and cover every non-blank line.

Parameters, in bytes of UTF-8 text including newlines: `MAX = 750`, `MD_MAX = 500`, `PACK = 200`.

**Code** (a tree-sitter grammar exists):

1. *Flatten.* Walk from the root with an explicit stack. `rows(node)` = start row to end row; if the end column is 0 and the node
   spans more than one row, the end row is one less.
   - A comment or attribute node (`*comment*`, `attribute_item`, `attribute_list`, `annotation`, `decorator`) is a *comment* segment.
   - A node whose rows hold at most `MAX` bytes, or without children, is one segment. It carries `(kind, name)` if it is a definition.
   - A bigger node is replaced by its children (named and anonymous). If it is a definition, first push a new scope
     `(parent scope, signature, kind, name)` and emit its first row as an *opener* segment that belongs to the parent scope.
     If wrapper and inner definition start on the same row, push one scope only.
2. *Definitions.* Node-kind tables `FUNCTION`, `TYPE`, `VALUE`, `WRAPPER` in `chunker.py` cover the languages of the two sets. Functions, methods,
   classes, interfaces, structs, enums, traits, impls, type aliases, modules, SQL `create_*`, GraphQL type definitions. Value
   declarations (`const`, `static`, `let`, properties) are definitions at module and class level; inside a function only when they
   span 3 or more rows. A value whose first 400 bytes contain `=>` or `function` has kind `function`. A wrapper (`export_statement`,
   `decorated_definition`, `template_declaration`) takes the kind and name of what it wraps. Elixir: `call` nodes with `def*`.
3. *Fill.* Non-blank rows that no segment covers become plain segments.
4. *Glue*, left to right:
   - a segment that starts on a row of the previous one is merged into it;
   - a segment of only closers (`)`, `]`, `}`, `;`, `,`, `>`, `end`, `fi`, `done`, `esac`) joins the previous one;
   - a comment segment joins the segment that starts on the next row, if together they hold at most 1.5 × max(`MAX`, size of that segment).
     There is no separate comment chunk.
5. *Pack*, left to right, only neighbours of the same scope (an opener also counts as a neighbour of its own body):
   - plain + plain, or opener + plain body statements: join while the rows hold at most `MAX`;
   - any pair where a definition is involved: join while at most `PACK`;
   - an opener never joins the chunk before it;
   - a segment above 1.5 × `MAX` that the tree could not split is cut at line ends into windows of `MAX`.
6. *Header*, indexed but not returned as lines: the signatures of the enclosing scopes, outermost first, one per line, leaving
   out a signature whose first 60 characters are in the first 13 rows of the chunk; then `kind name` of the chunk's own definition. A signature
   = the rows from the start of the definition, attributes skipped, until a row ends with `{`, `=>`, `=` or `:` or the parentheses
   balance; at most 9 rows, cut to 160 characters.

**Markdown** (no parser): a new chunk at every ATX heading outside a code fence; a heading with no text under it stays with the
next section; header = parent headings joined with ` > `. Once a section holds more than 0.6 × `MD_MAX`, cut it at the next blank line outside a
fence; later parts get the section's own heading in the header as well. Sections are never joined with each other.

**Data and everything without a grammar**: blocks of rows that start at the smallest indent; a block above `MAX` is opened one
level deeper and its first row (120 characters) is added to the header; neighbours with the same header are joined up to `MAX`.

**Files**: every tracked text file, hidden ones included; skip NUL bytes in the first 8 KB, files over 1 MB, lock files, `.svg`, `.ndjson`, `.snap`,
`.map`, `*.min.*`. Vendored trees (`.repos/`) are a ranking or scope question, not a chunker one.

**Cost against semble's chunker on t3code**: 297,571 chunks instead of 194,243 (30 per file instead of 20), 14% more indexed text because
of the headers. With one 256-byte int8 vector per chunk that is 76 MB instead of 50 MB.

## Limits

- 30 variants were compared on the same 240 queries and the winner was picked there, so +0.055 is optimistic. What supports the
  choice: size and header show a trend over several variants, and the public dev split does not object. The differences between
  `final`, `final-pack200`, `sym750` and `sym750-pack0` are noise. The test split of the public set was not touched.
- `final-pack200` itself was not run on the dev split. That split has no markdown, so `sym750` (.8683) is the same configuration there.
- The result holds for semble's scoring (no length normalisation in the sparse model, mean-pooled static embeddings, 0.3 decay per further chunk
  of a file). BM25 with length normalisation can prefer another size: repeat `max500`, `max750`, `max1000` and `pack0`, `pack200` once neo-grep's ranking stands.
  zvec-grep's problem with one-line entities does not appear here, which shows that it depends on the ranking.
- Not tried: returning a bigger range than the matched chunk (the enclosing definition up to N lines), merging neighbouring hits
  of one function, overlapping windows. The first two are the obvious way to win back `cov5`.
- Build times in the result files come from a loaded shared machine and a Python chunker: do not compare them.
- The node-kind tables were checked for coverage in all languages of the two sets, but names and kinds were only read by eye in TypeScript, Kotlin and Rust.
