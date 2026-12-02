# LogSieve Week 15 results

This file is filled from `results/raw/metrics.json`. The Week 14 numbers below are from my Windows 11 PC and stay as they are. The Week 15 numbers are from that same PC.

Seed {{RESULT:seed}}. Trials {{RESULT:repeats}}. Warmup {{RESULT:warmup}}. Scale {{RESULT:scale}}.

Dataset: {{RESULT:dataset_path}}.

Machine recorded by the run: my Windows 11 PC, {{RESULT:os_platform}}, Python {{RESULT:python_version}}, {{RESULT:cpu_count}} logical CPUs, processor "{{RESULT:processor}}", numpy {{RESULT:numpy_version}}.

## Week 14, preliminary

On the 50,000 line OpenSSH prefix (5,561,038 bytes) the Ferragina-Manzini index (FM-index) build median is 7.855 seconds. The mean is 7.948 seconds, the standard deviation is 0.205 seconds, and the interquartile range (IQR) is 0.329 seconds. Five trials, seed 5300, CPython 3.14.7. The count median across the workload is 0.0092 ms for the suffix array, 0.103 ms for the FM-index, 1.957 ms for `str.find`, 30.44 ms for the naive scan, and 236.6 ms for Knuth-Morris-Pratt (KMP). The FM-index is 16,296,974 bytes. The int32 suffix array is 22,244,152 bytes. The Python list of that array is 200,197,424 bytes.

## Suffix array build

The 20 MB target used {{RESULT:sa_doubling_20mb_actual_bytes}} bytes ({{RESULT:size_20mb_status}}).

| Builder | Median (s) | Mean (s) | standard deviation (s) | Min (s) | Max (s) |
| --- | --- | --- | --- | --- | --- |
| Doubling | {{RESULT:sa_doubling_20mb_median_s}} | {{RESULT:sa_doubling_20mb_mean_s}} | {{RESULT:sa_doubling_20mb_std_s}} | {{RESULT:sa_doubling_20mb_min_s}} | {{RESULT:sa_doubling_20mb_max_s}} |
| Radix | {{RESULT:sa_radix_20mb_median_s}} | {{RESULT:sa_radix_20mb_mean_s}} | {{RESULT:sa_radix_20mb_std_s}} | {{RESULT:sa_radix_20mb_min_s}} | {{RESULT:sa_radix_20mb_max_s}} |
| DC3 (difference cover modulo 3) | {{RESULT:sa_dc3_20mb_median_s}} | {{RESULT:sa_dc3_20mb_mean_s}} | {{RESULT:sa_dc3_20mb_std_s}} | {{RESULT:sa_dc3_20mb_min_s}} | {{RESULT:sa_dc3_20mb_max_s}} |

Log log slopes: doubling {{RESULT:sa_doubling_loglog_slope}}, radix {{RESULT:sa_radix_loglog_slope}}, DC3 {{RESULT:sa_dc3_loglog_slope}}, FM-index total {{RESULT:fm_loglog_slope}}.

At 20 MB, doubling was the fastest suffix array build. The median was not recorded seconds for doubling, not recorded seconds for radix, and not recorded seconds for DC3 (difference cover modulo 3). The linear bound does not win in this Python program. At 20 MB the workload median count was not recorded seconds for the Ferragina-Manzini index (FM-index), not recorded seconds for the suffix array, and not recorded seconds for str.find. On 500 patterns, Aho-Corasick took not recorded seconds and repeated FM-index counts took not recorded seconds. The Count-Min sketch at width 64 had recall not recorded, a max overestimate of not recorded, and a table of not recorded bytes. The exact counter was not recorded bytes. At 20 MB the FM-index was not recorded bytes and the int32 suffix array was not recorded bytes. At 5 MB the locate time fell as k grew (not recorded s at k = 4, not recorded s at k = 64), the opposite of the Week 14 curve. I did not expect this and I have not isolated the cause. The block query timer calls count on the block index. That method locates every hit. It does not include the build, and it does not build a Python list of the suffix array. One block took not recorded seconds. The smaller split (not recorded blocks) took not recorded seconds. I did not expect the single block to be slower.

{{RESULT:chart:e1_sa_build_time}}

{{RESULT:chart:e1_fm_phases}}

## Space

At 20 MB the text is {{RESULT:space_20mb_text_bytes}} bytes, the int32 suffix array is {{RESULT:space_20mb_sa_numpy_bytes}} bytes, the Python list is {{RESULT:space_20mb_sa_python_bytes}}, and the FM-index is {{RESULT:space_20mb_fm_bytes}} bytes ({{RESULT:space_20mb_bits_per_char}} wavelet bits per character).

{{RESULT:chart:e2_space}}

## Count, locate, watch list, sketch, blocks

FM-index workload median at 20 MB: {{RESULT:count_fm_20mb_workload_median_s}} seconds. Suffix array: {{RESULT:count_sa_20mb_workload_median_s}} seconds. `str.find`: {{RESULT:count_find_20mb_workload_median_s}} seconds.

{{RESULT:chart:e3_count_vs_size}}

{{RESULT:chart:e3_count_vs_length}}

Locate pattern "{{RESULT:locate_pattern}}" ({{RESULT:locate_hits}} hits) at k = 16: median {{RESULT:locate_k16_median_s}} seconds, standard deviation {{RESULT:locate_k16_std_s}}, sample bytes {{RESULT:locate_k16_sample_bytes}}.

At 5 MB the locate time fell as k grew ({{RESULT:locate_k4_median_s}} s at k = 4, {{RESULT:locate_k64_median_s}} s at k = 64), the opposite of the Week 14 curve. I did not expect this and I have not isolated the cause.

{{RESULT:chart:e4_sample_tradeoff}}

Watch list, 5 MB label, 500 patterns: Aho-Corasick median {{RESULT:watch_5mb_aho_500_median_s}} seconds (standard deviation {{RESULT:watch_5mb_aho_500_std_s}}), FM-index median {{RESULT:watch_5mb_fm_500_median_s}} seconds (standard deviation {{RESULT:watch_5mb_fm_500_std_s}}).

{{RESULT:chart:e5_watch}}

Sketch width 64: max overestimate {{RESULT:sketch_w64_max_overestimate}}, recall {{RESULT:sketch_w64_recall}}, table bytes {{RESULT:sketch_w64_bytes}}. Exact counter {{RESULT:sketch_exact_bytes}} bytes, {{RESULT:sketch_distinct}} distinct addresses, {{RESULT:sketch_updates}} updates, mean overestimate {{RESULT:sketch_w64_mean_overestimate}}.

{{RESULT:chart:e6_sketch}}

Smallest block build median {{RESULT:block_small_build_median_s}} seconds (standard deviation {{RESULT:block_small_build_std_s}}). One block for the whole prefix: build median {{RESULT:block_single_build_median_s}} seconds (standard deviation {{RESULT:block_single_build_std_s}}). Query median for the smaller split: {{RESULT:block_small_query_median_s}} seconds. Query median for one block: {{RESULT:block_single_query_median_s}} seconds.

{{RESULT:chart:e8_blocks}}

The CSV files and the Markdown tables with every row are in `analysis/tables/` and `results/processed/`. Raw trials are in `results/raw/trials.csv`.
