
| cold build, wall: median (min to max) of 3 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 3.21 s (2.94 s to 3.33 s) | 1.69 s (1.68 s to 1.88 s) | 1.44 s (1.38 s to 1.60 s) |
| semble | 13.9 s (13.0 s to 15.1 s) | 8.69 s (8.64 s to 10.0 s) | 6.75 s (6.08 s to 7.69 s) |
| semble, all content | 13.0 s (12.7 s to 13.8 s) | 8.41 s (8.30 s to 8.56 s) | 7.56 s (6.68 s to 7.62 s) |
| zvec-grep | 143.0 s (142.9 s to 145.0 s) | 86.0 s (84.8 s to 86.5 s) | 75.6 s (73.6 s to 82.6 s) |

| cold build, cpu: median (min to max) of 3 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 21.6 s (20.1 s to 22.4 s) | 12.2 s (12.2 s to 12.8 s) | 9.26 s (8.95 s to 10.3 s) |
| semble | 29.7 s (29.3 s to 31.7 s) | 19.4 s (19.2 s to 20.9 s) | 14.8 s (13.7 s to 16.3 s) |
| semble, all content | 28.7 s (28.5 s to 30.9 s) | 19.3 s (19.2 s to 19.7 s) | 16.4 s (15.2 s to 17.0 s) |
| zvec-grep | 335.7 s (330.5 s to 336.3 s) | 192.3 s (186.6 s to 192.5 s) | 164.5 s (162.1 s to 183.5 s) |

| cold build, rss: median (min to max) of 3 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 340 MB (332 MB to 341 MB) | 206 MB (204 MB to 208 MB) | 264 MB (256 MB to 268 MB) |
| semble | 2,601 MB (2,593 MB to 2,606 MB) | 1,818 MB (1,810 MB to 1,821 MB) | 1,196 MB (1,196 MB to 1,196 MB) |
| semble, all content | 2,664 MB (2,655 MB to 2,664 MB) | 1,883 MB (1,883 MB to 1,885 MB) | 1,452 MB (1,448 MB to 1,453 MB) |
| zvec-grep | 2,084 MB (2,047 MB to 2,086 MB) | 1,807 MB (1,784 MB to 1,822 MB) | 1,759 MB (1,745 MB to 1,761 MB) |

| index on disk | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 72 MB | 45 MB | 45 MB |
| semble | 535 MB | 361 MB | 225 MB |
| semble, all content | 546 MB | 373 MB | 278 MB |
| zvec-grep | 1,053 MB | 669 MB | 614 MB |

| warm query, one process: wall, median (p95) of 150 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 6.4 ms (9.2 ms) | 6.1 ms (8.4 ms) | 5.8 ms (8.3 ms) |
| semble | 1.87 s (2.04 s) | 1.44 s (1.62 s) | 1.26 s (1.35 s) |
| semble, all content | 1.89 s (2.11 s) | 1.51 s (1.70 s) | 1.37 s (1.51 s) |
| zvec-grep | 834 ms (918 ms) | 747 ms (821 ms) | 741 ms (834 ms) |

| `ng` minus the other, wall | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| semble | -1,868.4 [-1,881.3, -1,838.3], 30 of 30, won | -1,436.5 [-1,451.1, -1,419.0], 30 of 30, won | -1,252.2 [-1,264.9, -1,240.4], 30 of 30, won |
| semble, all content | -1,888.3 [-1,911.7, -1,870.8], 30 of 30, won | -1,500.8 [-1,519.1, -1,483.3], 30 of 30, won | -1,364.7 [-1,371.5, -1,353.5], 30 of 30, won |
| zvec-grep | -827.1 [-830.7, -822.3], 30 of 30, won | -741.2 [-749.5, -736.8], 30 of 30, won | -735.1 [-744.4, -727.2], 30 of 30, won |

| warm query, one process: cpu, median (p95) of 150 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 21.9 ms (27.2 ms) | 21.8 ms (27.5 ms) | 20.4 ms (26.1 ms) |
| semble | 3.24 s (3.42 s) | 2.82 s (2.97 s) | 2.63 s (2.71 s) |
| semble, all content | 3.28 s (3.47 s) | 2.88 s (3.04 s) | 2.74 s (2.86 s) |
| zvec-grep | 927 ms (1.01 s) | 839 ms (920 ms) | 832 ms (940 ms) |

| `ng` minus the other, cpu | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| semble | -3,223.0 [-3,243.4, -3,206.9], 30 of 30, won | -2,794.2 [-2,807.1, -2,780.0], 30 of 30, won | -2,612.5 [-2,619.5, -2,603.4], 30 of 30, won |
| semble, all content | -3,255.6 [-3,276.7, -3,237.9], 30 of 30, won | -2,856.3 [-2,870.5, -2,838.1], 30 of 30, won | -2,721.9 [-2,732.4, -2,717.9], 30 of 30, won |
| zvec-grep | -905.1 [-911.6, -899.7], 30 of 30, won | -817.6 [-824.6, -814.1], 30 of 30, won | -811.6 [-820.0, -804.4], 30 of 30, won |

| warm query, one process: rss, median (p95) of 150 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 33 MB (38 MB) | 32 MB (37 MB) | 33 MB (38 MB) |
| semble | 926 MB (927 MB) | 651 MB (652 MB) | 454 MB (455 MB) |
| semble, all content | 944 MB (945 MB) | 671 MB (671 MB) | 530 MB (532 MB) |
| zvec-grep | 641 MB (669 MB) | 574 MB (596 MB) | 564 MB (580 MB) |

| `ng` minus the other, rss | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| semble | -893.1 [-894.4, -892.3], 30 of 30, won | -619.2 [-620.5, -618.4], 30 of 30, won | -420.8 [-421.7, -419.9], 30 of 30, won |
| semble, all content | -911.2 [-912.5, -910.3], 30 of 30, won | -638.5 [-639.8, -637.7], 30 of 30, won | -497.3 [-498.3, -496.5], 30 of 30, won |
| zvec-grep | -607.6 [-613.7, -598.2], 30 of 30, won | -541.9 [-549.5, -535.2], 30 of 30, won | -531.0 [-534.4, -526.1], 30 of 30, won |

| no pause, 150 calls: wall, median (p95) | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 2.9 ms (6.7 ms) | 2.7 ms (11.7 ms) | 2.5 ms (5.6 ms) |
| `ng search`, one process each | 7.8 ms (15.9 ms) | 7.3 ms (21.6 ms) | 7.5 ms (27.3 ms) |
| resident semble | 18.3 ms (137 ms) | 7.1 ms (87.8 ms) | 4.8 ms (53.7 ms) |
| resident semble, all content | 13.2 ms (112 ms) | 8.3 ms (89.6 ms) | 6.5 ms (56.8 ms) |
| zvec-grep daemon | 27.2 ms (57.0 ms) | 23.1 ms (49.4 ms) | 33.4 ms (422 ms) |

| CPU per call, mean | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 17.1 ms | 18.0 ms | 16.1 ms |
| `ng search`, one process each | 28.2 ms | 27.6 ms | 32.8 ms |
| resident semble | 369 ms | 203 ms | 104 ms |
| resident semble, all content | 356 ms | 210 ms | 130 ms |
| zvec-grep daemon | 40.5 ms | 36.0 ms | 129 ms |

| difference of the medians, ms | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` minus resident semble | -15.4 [-68.8, -8.5], 30 of 30, won | -4.4 [-7.1, -3.4], 30 of 30, won | -2.3 [-3.0, -2.0], 29 of 30, won |
| `ng mcp` minus resident semble, all content | -10.3 [-60.2, -7.1], 30 of 30, won | -5.6 [-11.2, -4.2], 29 of 30, won | -4.0 [-4.8, -3.5], 30 of 30, won |
| `ng mcp` minus zvec-grep daemon | -24.3 [-26.6, -21.8], 30 of 30, won | -20.4 [-21.2, -19.1], 30 of 30, won | -30.9 [-67.4, -26.6], 30 of 30, won |
| `ng search`, one process each minus resident semble | -10.5 [-63.6, -3.7], 25 of 30, won | +0.2 [-2.6, +1.2], 11 of 30, tie | +2.6 [+1.8, +3.2], 6 of 30, lost |
| `ng search`, one process each minus resident semble, all content | -5.4 [-55.3, -2.2], 25 of 30, won | -1.0 [-6.6, +0.5], 14 of 30, tie | +1.0 [+0.0, +1.7], 11 of 30, lost |
| `ng search`, one process each minus zvec-grep daemon | -19.4 [-21.8, -16.8], 30 of 30, won | -15.8 [-16.6, -14.6], 30 of 30, won | -25.9 [-62.5, -21.4], 30 of 30, won |

| one second of pause before every call, 60 calls: wall, median (p95) | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 16.1 ms (28.7 ms) | 14.4 ms (21.5 ms) | 7.1 ms (23.1 ms) |
| `ng search`, one process each | 25.7 ms (77.0 ms) | 26.1 ms (101 ms) | 23.8 ms (98.6 ms) |
| resident semble | 32.8 ms (150 ms) | 26.4 ms (110 ms) | 19.4 ms (79.3 ms) |
| resident semble, all content | 35.0 ms (154 ms) | 27.0 ms (126 ms) | 26.6 ms (93.2 ms) |
| zvec-grep daemon | 62.9 ms (247 ms) | 63.9 ms (259 ms) | 159 ms (369 ms) |

| CPU per call, mean | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 72.0 ms | 52.5 ms | 47.3 ms |
| `ng search`, one process each | 81.0 ms | 94.7 ms | 75.2 ms |
| resident semble | 413 ms | 286 ms | 179 ms |
| resident semble, all content | 415 ms | 289 ms | 214 ms |
| zvec-grep daemon | 129 ms | 117 ms | 256 ms |

| difference of the medians, ms | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` minus resident semble | -16.7 [-82.5, -12.3], 27 of 30, won | -12.1 [-17.7, -8.9], 29 of 30, won | -12.3 [-17.7, -1.7], 23 of 30, won |
| `ng mcp` minus resident semble, all content | -18.9 [-82.6, -11.0], 27 of 30, won | -12.7 [-19.9, -9.5], 29 of 30, won | -19.5 [-23.4, -7.9], 28 of 30, won |
| `ng mcp` minus zvec-grep daemon | -46.7 [-58.8, -38.9], 29 of 30, won | -49.5 [-55.1, -39.8], 30 of 30, won | -151.5 [-167.8, -140.9], 30 of 30, won |
| `ng search`, one process each minus resident semble | -7.1 [-72.8, -1.3], 23 of 30, won | -0.3 [-5.2, +9.5], 15 of 30, tie | +4.4 [-2.7, +9.5], 10 of 30, tie |
| `ng search`, one process each minus resident semble, all content | -9.3 [-71.8, -1.1], 20 of 30, won | -0.9 [-7.3, +8.4], 15 of 30, tie | -2.9 [-8.0, +2.6], 15 of 30, tie |
| `ng search`, one process each minus zvec-grep daemon | -37.2 [-49.8, -27.3], 28 of 30, won | -37.8 [-42.3, -23.2], 25 of 30, won | -134.9 [-155.9, -126.8], 30 of 30, won |

| RSS between calls (anonymous), peak | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 40 MB (26 MB), 41 MB | 28 MB (14 MB), 29 MB | 37 MB (21 MB), 37 MB |
| resident semble | 758 MB (731 MB), 918 MB | 583 MB (550 MB), 644 MB | 440 MB (414 MB), 447 MB |
| resident semble, all content | 769 MB (742 MB), 937 MB | 585 MB (552 MB), 663 MB | 491 MB (464 MB), 520 MB |
| zvec-grep daemon | 918 MB (495 MB), 1,041 MB | 770 MB (432 MB), 835 MB | 1,128 MB (1,082 MB), 1,348 MB |

| `ng mcp` after 1,100 calls: RSS, peak | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 51 MB, 53 MB | 49 MB, 51 MB | 48 MB, 50 MB |

| after an edit: median (min to max), shows it | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp`, first call | 26.4 ms (16.1 ms to 40.6 ms), 10 of 10 | 27.6 ms (9.2 ms to 46.7 ms), 10 of 10 | 25.2 ms (12.0 ms to 27.1 ms), 10 of 10 |
| `ng search`, first process | 26.6 ms (16.4 ms to 279 ms), 10 of 10 | 39.4 ms (12.9 ms to 86.2 ms), 10 of 10 | 33.5 ms (22.4 ms to 86.3 ms), 10 of 10 |
| resident semble, as it is | 31.7 ms (18.2 ms to 48.5 ms), 0 of 10 | 21.9 ms (10.2 ms to 30.0 ms), 0 of 10 | 15.8 ms (7.1 ms to 43.1 ms), 0 of 10 |
| resident semble, index loaded again | 3.55 s (3.08 s to 4.48 s), 10 of 10 | 2.38 s (2.05 s to 4.43 s), 10 of 10 | 1.84 s (1.72 s to 2.87 s), 10 of 10 |
| the same, all content | 3.09 s (2.84 s to 3.27 s), 10 of 10 | 2.52 s (2.27 s to 3.11 s), 10 of 10 | 2.13 s (1.94 s to 2.29 s), 10 of 10 |

| after an edit, commands and the daemon of zvec-grep | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| ng | 19.1 ms (11.9 ms to 162 ms), 10 of 10 | 24.6 ms (14.1 ms to 63.4 ms), 10 of 10 | 14.3 ms (10.1 ms to 33.9 ms), 10 of 10 |
| semble | 4.33 s (4.07 s to 5.43 s), 10 of 10 | 3.79 s (3.05 s to 4.21 s), 10 of 10 | 2.53 s (2.37 s to 2.92 s), 10 of 10 |
| semble-all | 4.37 s (3.79 s to 4.88 s), 10 of 10 | 3.54 s (3.29 s to 4.07 s), 10 of 10 | 2.76 s (2.50 s to 3.14 s), 10 of 10 |
| zvec | 957 ms (800 ms to 1.20 s), 0 of 10 | 877 ms (819 ms to 1.27 s), 0 of 10 | 776 ms (720 ms to 850 ms), 0 of 10 |
| zvec --refresh wait | 12.4 s (11.6 s to 14.0 s), 5 of 10 | 10.0 s (8.86 s to 12.2 s), 5 of 10 | 8.90 s (8.46 s to 11.4 s), 5 of 10 |
| zvec-server | 31.3 ms (28.5 ms to 44.2 ms), 0 of 5 | 33.3 ms (24.9 ms to 57.9 ms), 0 of 5 | 113 ms (25.8 ms to 148 ms), 0 of 5 |
| zvec-server --refresh wait | 11.5 s (10.8 s to 13.8 s), 5 of 5 | 8.70 s (8.49 s to 9.52 s), 5 of 5 | 9.41 s (8.32 s to 10.6 s), 0 of 5 |

| the daemon shows it after, s | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| zvec-grep daemon | 12.1, 12.0, 10.6, 13.5, 12.7 | 9.1, 9.0, 8.6, 8.3, 8.4 | 8.5, 7.8, 7.4, 7.7, 7.8 |
