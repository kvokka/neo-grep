
| cold build, wall: median (min to max) of 3 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 2.67 s (2.65 s to 2.86 s) | 1.60 s (1.60 s to 1.65 s) | 1.38 s (1.35 s to 1.42 s) |
| semble | 12.1 s (11.9 s to 13.1 s) | 8.16 s (8.12 s to 8.34 s) | 6.39 s (5.68 s to 6.90 s) |
| semble, all content | 12.1 s (12.0 s to 12.2 s) | 8.00 s (7.80 s to 8.55 s) | 6.92 s (6.75 s to 8.51 s) |
| zvec-grep | 132.9 s (132.7 s to 133.7 s) | 80.0 s (79.8 s to 80.1 s) | 76.3 s (73.6 s to 80.3 s) |

| cold build, cpu: median (min to max) of 3 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 18.9 s (18.9 s to 19.4 s) | 11.6 s (11.5 s to 11.7 s) | 9.07 s (8.74 s to 9.38 s) |
| semble | 27.0 s (26.9 s to 29.0 s) | 18.6 s (18.5 s to 19.0 s) | 13.7 s (12.7 s to 14.6 s) |
| semble, all content | 27.0 s (27.0 s to 27.0 s) | 18.6 s (18.4 s to 19.2 s) | 15.9 s (15.3 s to 18.9 s) |
| zvec-grep | 312.4 s (312.3 s to 315.6 s) | 180.0 s (179.9 s to 181.8 s) | 167.8 s (161.8 s to 172.7 s) |

| cold build, rss: median (min to max) of 3 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 340 MB (329 MB to 341 MB) | 205 MB (201 MB to 206 MB) | 255 MB (253 MB to 266 MB) |
| semble | 2,603 MB (2,598 MB to 2,607 MB) | 1,820 MB (1,819 MB to 1,822 MB) | 1,195 MB (1,194 MB to 1,195 MB) |
| semble, all content | 2,659 MB (2,652 MB to 2,662 MB) | 1,884 MB (1,882 MB to 1,885 MB) | 1,451 MB (1,451 MB to 1,452 MB) |
| zvec-grep | 2,082 MB (2,074 MB to 2,118 MB) | 1,824 MB (1,818 MB to 1,829 MB) | 1,778 MB (1,743 MB to 1,781 MB) |

| index on disk | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 72 MB | 45 MB | 45 MB |
| semble | 535 MB | 361 MB | 225 MB |
| semble, all content | 546 MB | 373 MB | 278 MB |
| zvec-grep | 1,053 MB | 669 MB | 614 MB |

| warm query, one process: wall, median (p95) of 150 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 6.0 ms (8.9 ms) | 5.5 ms (7.6 ms) | 5.9 ms (11.7 ms) |
| semble | 1.88 s (2.05 s) | 1.37 s (1.52 s) | 1.31 s (1.44 s) |
| semble, all content | 1.88 s (2.07 s) | 1.43 s (1.54 s) | 1.39 s (1.61 s) |
| zvec-grep | 821 ms (905 ms) | 723 ms (797 ms) | 743 ms (866 ms) |

| `ng` minus the other, wall | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| semble | -1,875.0 [-1,892.7, -1,856.3], 30 of 30, won | -1,363.8 [-1,377.2, -1,352.1], 30 of 30, won | -1,301.3 [-1,314.6, -1,286.1], 30 of 30, won |
| semble, all content | -1,878.5 [-1,900.2, -1,853.8], 30 of 30, won | -1,421.8 [-1,438.7, -1,408.0], 30 of 30, won | -1,385.7 [-1,406.1, -1,363.5], 30 of 30, won |
| zvec-grep | -815.1 [-818.5, -812.6], 30 of 30, won | -717.1 [-720.0, -714.4], 30 of 30, won | -737.4 [-750.7, -732.9], 30 of 30, won |

| warm query, one process: cpu, median (p95) of 150 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 21.5 ms (26.4 ms) | 19.9 ms (24.0 ms) | 21.1 ms (33.1 ms) |
| semble | 3.26 s (3.42 s) | 2.74 s (2.86 s) | 2.67 s (2.79 s) |
| semble, all content | 3.26 s (3.42 s) | 2.80 s (2.91 s) | 2.76 s (2.96 s) |
| zvec-grep | 914 ms (1.00 s) | 813 ms (887 ms) | 835 ms (976 ms) |

| `ng` minus the other, cpu | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| semble | -3,238.2 [-3,265.9, -3,212.8], 30 of 30, won | -2,719.9 [-2,739.4, -2,710.7], 30 of 30, won | -2,647.0 [-2,666.5, -2,634.4], 30 of 30, won |
| semble, all content | -3,237.5 [-3,262.4, -3,219.5], 30 of 30, won | -2,782.0 [-2,792.2, -2,772.7], 30 of 30, won | -2,736.6 [-2,764.2, -2,720.2], 30 of 30, won |
| zvec-grep | -892.2 [-895.4, -888.9], 30 of 30, won | -793.2 [-797.2, -791.1], 30 of 30, won | -814.1 [-825.3, -810.6], 30 of 30, won |

| warm query, one process: rss, median (p95) of 150 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 32 MB (37 MB) | 32 MB (36 MB) | 31 MB (37 MB) |
| semble | 926 MB (927 MB) | 651 MB (652 MB) | 454 MB (455 MB) |
| semble, all content | 944 MB (945 MB) | 671 MB (671 MB) | 532 MB (533 MB) |
| zvec-grep | 633 MB (660 MB) | 577 MB (604 MB) | 577 MB (591 MB) |

| `ng` minus the other, rss | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| semble | -894.4 [-895.3, -893.6], 30 of 30, won | -619.7 [-620.3, -618.9], 30 of 30, won | -423.4 [-424.3, -422.1], 30 of 30, won |
| semble, all content | -912.4 [-913.3, -911.6], 30 of 30, won | -639.0 [-639.7, -638.2], 30 of 30, won | -501.3 [-502.1, -500.0], 30 of 30, won |
| zvec-grep | -601.0 [-605.6, -591.5], 30 of 30, won | -545.7 [-551.8, -538.5], 30 of 30, won | -546.4 [-552.3, -540.5], 30 of 30, won |

| no pause, 150 calls: wall, median (p95) | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 2.7 ms (5.0 ms) | 2.5 ms (4.1 ms) | 2.6 ms (6.4 ms) |
| `ng search`, one process each | 7.7 ms (17.7 ms) | 7.1 ms (18.4 ms) | 7.8 ms (24.2 ms) |
| resident semble | 11.6 ms (104 ms) | 8.1 ms (78.4 ms) | 6.9 ms (75.9 ms) |
| resident semble, all content | 11.2 ms (113 ms) | 6.9 ms (78.6 ms) | 6.9 ms (90.0 ms) |
| zvec-grep daemon | 25.6 ms (54.1 ms) | 21.6 ms (42.1 ms) | 35.3 ms (454 ms) |

| CPU per call, mean | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 15.1 ms | 15.6 ms | 15.5 ms |
| `ng search`, one process each | 27.9 ms | 26.8 ms | 30.1 ms |
| resident semble | 345 ms | 193 ms | 168 ms |
| resident semble, all content | 346 ms | 195 ms | 197 ms |
| zvec-grep daemon | 38.9 ms | 28.8 ms | 146 ms |

| difference of the medians, ms | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` minus resident semble | -8.9 [-59.6, -6.5], 30 of 30, won | -5.6 [-11.1, -4.0], 29 of 30, won | -4.2 [-6.4, -3.1], 30 of 30, won |
| `ng mcp` minus resident semble, all content | -8.5 [-60.4, -5.8], 30 of 30, won | -4.4 [-8.1, -3.7], 30 of 30, won | -4.3 [-7.2, -3.3], 30 of 30, won |
| `ng mcp` minus zvec-grep daemon | -22.9 [-24.5, -21.3], 30 of 30, won | -19.1 [-20.3, -17.7], 30 of 30, won | -32.7 [-70.3, -29.2], 30 of 30, won |
| `ng search`, one process each minus resident semble | -3.8 [-54.4, -1.6], 23 of 30, won | -1.0 [-6.6, +0.6], 15 of 30, tie | +0.9 [-1.3, +2.3], 9 of 30, tie |
| `ng search`, one process each minus resident semble, all content | -3.5 [-55.4, -0.9], 23 of 30, won | +0.2 [-3.6, +1.1], 17 of 30, tie | +0.8 [-2.0, +2.0], 9 of 30, tie |
| `ng search`, one process each minus zvec-grep daemon | -17.8 [-19.7, -16.2], 30 of 30, won | -14.5 [-15.7, -13.0], 30 of 30, won | -27.6 [-65.2, -23.8], 30 of 30, won |

| one second of pause before every call, 60 calls: wall, median (p95) | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 15.8 ms (20.6 ms) | 16.8 ms (22.8 ms) | 14.8 ms (25.3 ms) |
| `ng search`, one process each | 28.6 ms (91.3 ms) | 24.4 ms (56.4 ms) | 27.1 ms (151 ms) |
| resident semble | 36.8 ms (141 ms) | 25.0 ms (117 ms) | 21.1 ms (103 ms) |
| resident semble, all content | 33.1 ms (144 ms) | 26.4 ms (110 ms) | 26.5 ms (122 ms) |
| zvec-grep daemon | 75.4 ms (157 ms) | 59.6 ms (229 ms) | 160 ms (245 ms) |

| CPU per call, mean | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 61.5 ms | 59.8 ms | 51.8 ms |
| `ng search`, one process each | 92.9 ms | 75.1 ms | 100 ms |
| resident semble | 427 ms | 268 ms | 235 ms |
| resident semble, all content | 418 ms | 280 ms | 263 ms |
| zvec-grep daemon | 112 ms | 98.3 ms | 259 ms |

| difference of the medians, ms | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` minus resident semble | -21.0 [-80.9, -15.1], 30 of 30, won | -8.2 [-18.0, -6.0], 28 of 30, won | -6.2 [-17.3, -3.3], 24 of 30, won |
| `ng mcp` minus resident semble, all content | -17.3 [-76.0, -13.9], 30 of 30, won | -9.5 [-19.3, -7.4], 28 of 30, won | -11.6 [-20.3, -8.9], 29 of 30, won |
| `ng mcp` minus zvec-grep daemon | -59.6 [-63.9, -52.5], 30 of 30, won | -42.7 [-50.0, -37.5], 30 of 30, won | -144.8 [-155.4, -137.3], 30 of 30, won |
| `ng search`, one process each minus resident semble | -8.2 [-68.5, -0.4], 22 of 30, won | -0.6 [-7.1, +2.0], 16 of 30, tie | +6.1 [-3.0, +11.2], 11 of 30, tie |
| `ng search`, one process each minus resident semble, all content | -4.5 [-62.9, +1.1], 18 of 30, tie | -2.0 [-7.3, +0.3], 15 of 30, tie | +0.7 [-4.3, +5.3], 13 of 30, tie |
| `ng search`, one process each minus zvec-grep daemon | -46.8 [-52.2, -37.1], 29 of 30, won | -35.2 [-39.5, -29.2], 30 of 30, won | -132.5 [-142.8, -122.1], 30 of 30, won |

| RSS between calls (anonymous), peak | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 39 MB (26 MB), 39 MB | 25 MB (12 MB), 25 MB | 32 MB (19 MB), 34 MB |
| resident semble | 759 MB (734 MB), 919 MB | 579 MB (551 MB), 644 MB | 440 MB (413 MB), 447 MB |
| resident semble, all content | 767 MB (742 MB), 937 MB | 579 MB (551 MB), 663 MB | 479 MB (452 MB), 521 MB |
| zvec-grep daemon | 1,022 MB (557 MB), 1,131 MB | 744 MB (435 MB), 833 MB | 1,137 MB (1,090 MB), 1,354 MB |

| `ng mcp` after 1,100 calls: RSS, peak | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 47 MB, 49 MB | 45 MB, 47 MB | 48 MB, 50 MB |

| after an edit: median (min to max), shows it | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp`, first call | 29.0 ms (11.2 ms to 165 ms), 10 of 10 | 25.8 ms (21.0 ms to 28.9 ms), 10 of 10 | 24.2 ms (8.2 ms to 31.5 ms), 10 of 10 |
| `ng search`, first process | 41.0 ms (12.2 ms to 134 ms), 10 of 10 | 30.7 ms (10.5 ms to 93.5 ms), 10 of 10 | 36.0 ms (13.0 ms to 52.5 ms), 10 of 10 |
| resident semble, as it is | 24.1 ms (14.3 ms to 37.7 ms), 0 of 10 | 21.6 ms (5.7 ms to 54.6 ms), 0 of 10 | 23.2 ms (4.0 ms to 30.9 ms), 0 of 10 |
| resident semble, index loaded again | 3.14 s (2.64 s to 4.46 s), 10 of 10 | 2.44 s (2.22 s to 3.58 s), 10 of 10 | 1.87 s (1.69 s to 2.37 s), 10 of 10 |
| the same, all content | 2.93 s (2.51 s to 3.49 s), 10 of 10 | 2.51 s (2.30 s to 2.78 s), 10 of 10 | 2.21 s (1.93 s to 2.33 s), 10 of 10 |

| after an edit, commands and the daemon of zvec-grep | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| ng | 13.6 ms (11.8 ms to 155 ms), 10 of 10 | 16.3 ms (10.4 ms to 53.8 ms), 10 of 10 | 12.3 ms (9.5 ms to 40.1 ms), 10 of 10 |
| semble | 4.43 s (3.83 s to 4.76 s), 10 of 10 | 3.27 s (2.86 s to 3.99 s), 10 of 10 | 2.56 s (2.11 s to 3.44 s), 10 of 10 |
| semble-all | 4.28 s (3.83 s to 4.69 s), 10 of 10 | 3.19 s (2.93 s to 4.09 s), 10 of 10 | 2.88 s (2.67 s to 3.19 s), 10 of 10 |
| zvec | 858 ms (835 ms to 1.09 s), 0 of 10 | 769 ms (724 ms to 985 ms), 0 of 10 | 757 ms (723 ms to 837 ms), 0 of 10 |
| zvec --refresh wait | 12.0 s (11.3 s to 13.3 s), 5 of 10 | 9.25 s (8.73 s to 10.7 s), 5 of 10 | 9.23 s (8.31 s to 10.4 s), 5 of 10 |
| zvec-server | 28.7 ms (25.0 ms to 41.0 ms), 0 of 5 | 25.3 ms (24.8 ms to 30.3 ms), 0 of 5 | 134 ms (26.8 ms to 210 ms), 0 of 5 |
| zvec-server --refresh wait | 10.9 s (10.1 s to 11.2 s), 5 of 5 | 8.14 s (8.00 s to 8.77 s), 5 of 5 | 9.42 s (8.41 s to 10.2 s), 0 of 5 |

| the daemon shows it after, s | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| zvec-grep daemon | 10.2, 10.4, 10.1, 10.0, 10.2 | 9.3, 7.9, 7.5, 8.1, 7.7 | 7.9, 8.4, 7.9, 8.7, 8.2 |
