# LogSieve Week 15 results

The Week 14 numbers below are from my Windows 11 PC and stay as they are. The Week 15 numbers are from the same PC, Python 3.14.7.

Seed 5300. Trials 5. Warmup 1. Scale full.

Dataset: data/raw/SSH.log, relative to the repository root.

Machine recorded by the run: my Windows 11 PC, Windows-11-10.0.26200-SP0, Python 3.14.7, 12 logical CPUs, processor "AMD64 Family 26 Model 104 Stepping 0, AuthenticAMD", numpy 2.5.5.

## Week 14, preliminary

On the 50,000 line OpenSSH prefix (5,561,038 bytes) the Ferragina-Manzini index (FM-index) build median is 7.855 seconds. The mean is 7.948 seconds, the standard deviation is 0.205 seconds, and the interquartile range (IQR) is 0.329 seconds. Five trials, seed 5300, CPython 3.14.7. The count median across the workload is 0.0092 ms for the suffix array, 0.103 ms for the FM-index, 1.957 ms for `str.find`, 30.44 ms for the naive scan, and 236.6 ms for Knuth-Morris-Pratt (KMP). The FM-index is 16,296,974 bytes. The int32 suffix array is 22,244,152 bytes. The Python list of that array is 200,197,424 bytes.

## Suffix array build

The 20 MB target used 20,000,003 bytes (ok).

| Builder | Median (s) | Mean (s) | standard deviation (s) | Min (s) | Max (s) |
| --- | --- | --- | --- | --- | --- |
| Doubling | 32.932 | 33.510 | 2.719 | 30.414 | 37.561 |
| Radix | 88.967 | 91.606 | 6.508 | 84.277 | 99.494 |
| DC3 (difference cover modulo 3) | 115.800 | 114.700 | 6.070 | 107.900 | 121.400 |

Log log slopes: doubling 1.1495, radix 0.9649, DC3 0.9804, FM-index total 1.1851.

Doubling sorts pairs with numpy, so the heavy work is in C, while radix doubling and DC3 do their counting in Python loops. That is why doubling's median of 32.932 seconds at 20 MB beat radix at 88.967 seconds and DC3 at 115.8 seconds, even though DC3 is the linear algorithm on paper. The space side of the choice goes the other way. The FM-index is 59,386,947 bytes at 20 MB, against 80,000,012 bytes for the int32 suffix array, which is the compression I wanted, but that smaller index is the slower count (138 microseconds against 12 microseconds). The watch list makes the same point once the index exists: repeated FM-index counts of 500 patterns took 0.0458 seconds, and one Aho-Corasick pass took 1.228 seconds, so the index wins on the query and the automaton is what I want when I have not paid for the build.

![e1_sa_build_time](../analysis/charts/e1_sa_build_time.png)

![e1_fm_phases](../analysis/charts/e1_fm_phases.png)

## Space

At 20 MB the text is 20,000,003 bytes, the int32 suffix array is 80,000,012 bytes, the Python list is not measured, and the FM-index is 59,386,947 bytes (6.892 wavelet bits per character).

![e2_space](../analysis/charts/e2_space.png)

## Count, locate, watch list, sketch, blocks

On the 20 MB prefix the workload median count is 138 microseconds for the FM-index, 12 microseconds for the suffix array, and 8,700 microseconds (0.0087 seconds) for `str.find`.

![e3_count_vs_size](../analysis/charts/e3_count_vs_size.png)

![e3_count_vs_length](../analysis/charts/e3_count_vs_length.png)

Locate for "Accepted" (12 hits) at k = 16 has a median of 0.0568 seconds (standard deviation 723 microseconds) and the samples are 5,000,096 bytes.

At 5 MB that locate time fell as k grew, from 0.0681 seconds at k = 4 to 0.0169 seconds at k = 64, which is the opposite of the Week 14 curve. I did not expect this and I have not isolated the cause.

![e4_sample_tradeoff](../analysis/charts/e4_sample_tradeoff.png)

On the 5 MB watch list, 500 patterns, one Aho-Corasick pass took 1.228 seconds (standard deviation 0.0151 seconds) and repeated FM-index counts took 0.0458 seconds (standard deviation 900 microseconds).

![e5_watch](../analysis/charts/e5_watch.png)

Sketch width 64: max overestimate 43,627, recall 1.0, table bytes 2,048. Exact counter 54,270 bytes, 480 distinct addresses, 172,606 updates, mean overestimate 2,217.5.

![e6_sketch](../analysis/charts/e6_sketch.png)

Count on the block index locates every hit so an overlap copy is dropped. One block locates every hit of the first analyst pattern in the whole prefix and took 56.955 seconds, while the smaller split took 1.72 seconds. The small-split build median was 4.705 seconds (standard deviation 0.0162 seconds) and the one-block build median was 7.825 seconds (standard deviation 0.0479 seconds). The gap on the query was more than I expected.

![e8_blocks](../analysis/charts/e8_blocks.png)

## Spread between trials and break even

The five trials did not land on the same second. Dividing each suffix array build's sample standard deviation by its mean gives a coefficient of variation from 2.8 percent to 20.4 percent. The spread was widest on the short 1 MB builds and smaller on the larger prefixes, with doubling at 8.1 percent on the 20 MB target. The order of the three builders never changed at any size.

![e9_build_variance](../analysis/charts/e9_build_variance.png)

Counting the build changes the story a little. Dividing the median FM-index build by the time it saves on each query, the index repays its build against `str.find` after 5,878 queries at 1 MB and 4,343 queries at 20 MB, and against the naive scan after 228 queries at 5 MB. That is arithmetic on the medians above, not a new measurement. The index pays off for a log that will be searched thousands of times, not for one question.

![e11_breakeven](../analysis/charts/e11_breakeven.png)

![e10_count_methods](../analysis/charts/e10_count_methods.png)

All twelve plots are also copied to `results/plots/`. The CSV files and the Markdown tables with every row are in `analysis/tables/` and `results/processed/`. Raw trials are in `results/raw/trials.csv`.
