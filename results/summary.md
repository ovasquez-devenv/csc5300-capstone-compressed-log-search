# LogSieve Week 15 results

The Week 14 numbers below are from my Windows 11 PC and stay as they are. The Week 15 numbers are from the same PC, Python 3.14.7.

Seed {{RESULT:seed}}. Trials {{RESULT:repeats}}. Warmup {{RESULT:warmup}}. Scale {{RESULT:scale}}.

Dataset: {{RESULT:dataset_path}}.

Machine recorded by the run: my Windows 11 PC, {{RESULT:os_platform}}, Python {{RESULT:python_version}}, {{RESULT:cpu_count}} logical CPUs, processor "{{RESULT:processor}}", numpy {{RESULT:numpy_version}}.

## Week 14, preliminary

On the 50,000 line OpenSSH prefix (5,561,038 bytes) the Ferragina-Manzini index (FM-index) build median is 7.855 seconds. The mean is 7.948 seconds, the standard deviation is 0.205 seconds, and the interquartile range (IQR) is 0.329 seconds. Five trials, seed 5300, CPython 3.14.7. The count median across the workload is 0.0092 ms for the suffix array, 0.103 ms for the FM-index, 1.957 ms for `str.find`, 30.44 ms for the naive scan, and 236.6 ms for Knuth-Morris-Pratt (KMP). The FM-index is 16,296,974 bytes. The int32 suffix array is 22,244,152 bytes. The Python list of that array is 200,197,424 bytes.

## Suffix array build

The 20 MB target used {{RESULT:sa_doubling_20mb_actual_bytes}} bytes ({{RESULT:size_20mb_status}}).

| Builder | Median (s) | Mean (s) | standard deviation (s) | Min (s) | Max (s) |
| --- | --- | --- | --- | --- | --- |
| Doubling | {{RESULT:s3:sa_doubling_20mb_median_s}} | {{RESULT:s3:sa_doubling_20mb_mean_s}} | {{RESULT:s3:sa_doubling_20mb_std_s}} | {{RESULT:s3:sa_doubling_20mb_min_s}} | {{RESULT:s3:sa_doubling_20mb_max_s}} |
| Radix | {{RESULT:s3:sa_radix_20mb_median_s}} | {{RESULT:s3:sa_radix_20mb_mean_s}} | {{RESULT:s3:sa_radix_20mb_std_s}} | {{RESULT:s3:sa_radix_20mb_min_s}} | {{RESULT:s3:sa_radix_20mb_max_s}} |
| DC3 (difference cover modulo 3) | {{RESULT:s3:sa_dc3_20mb_median_s}} | {{RESULT:s3:sa_dc3_20mb_mean_s}} | {{RESULT:s3:sa_dc3_20mb_std_s}} | {{RESULT:s3:sa_dc3_20mb_min_s}} | {{RESULT:s3:sa_dc3_20mb_max_s}} |

Log log slopes: doubling {{RESULT:sa_doubling_loglog_slope}}, radix {{RESULT:sa_radix_loglog_slope}}, DC3 {{RESULT:sa_dc3_loglog_slope}}, FM-index total {{RESULT:fm_loglog_slope}}.

Doubling sorts pairs with numpy, so the heavy work is in C, while radix doubling and DC3 do their counting in Python loops. That is why doubling's median of not recorded at 20 MB beat radix at not recorded and DC3 at not recorded, even though DC3 is the linear algorithm on paper. The space side of the choice goes the other way. The FM-index is not recorded bytes at 20 MB, against not recorded bytes for the int32 suffix array, which is the compression I wanted, but that smaller index is the slower count (not recorded against not recorded). The watch list makes the same point once the index exists: repeated FM-index counts of 500 patterns took not recorded, and one Aho-Corasick pass took not recorded, so the index wins on the query and the automaton is what I want when I have not paid for the build.

{{RESULT:chart:e1_sa_build_time}}

{{RESULT:chart:e1_fm_phases}}

## Space

At 20 MB the text is {{RESULT:space_20mb_text_bytes}} bytes, the int32 suffix array is {{RESULT:space_20mb_sa_numpy_bytes}} bytes, the Python list is {{RESULT:space_20mb_sa_python_bytes}}, and the FM-index is {{RESULT:space_20mb_fm_bytes}} bytes ({{RESULT:space_20mb_bits_per_char}} wavelet bits per character).

{{RESULT:chart:e2_space}}

## Count, locate, watch list, sketch, blocks

On the 20 MB prefix the workload median count is {{RESULT:cp:count_fm_20mb_workload_median_s}} for the FM-index, {{RESULT:cp:count_sa_20mb_workload_median_s}} for the suffix array, and {{RESULT:cp:count_find_20mb_workload_median_s}} for `str.find`.

{{RESULT:chart:e3_count_vs_size}}

{{RESULT:chart:e3_count_vs_length}}

Locate for "{{RESULT:locate_pattern}}" ({{RESULT:locate_hits}} hits) at k = 16 has a median of {{RESULT:locate_k16_median_s}} (standard deviation {{RESULT:locate_k16_std_s}}) and the samples are {{RESULT:locate_k16_sample_bytes}} bytes.

At 5 MB that locate time fell as k grew, from {{RESULT:locate_k4_median_s}} at k = 4 to {{RESULT:locate_k64_median_s}} at k = 64, which is the opposite of the Week 14 curve. I did not expect this and I have not isolated the cause.

{{RESULT:chart:e4_sample_tradeoff}}

On the 5 MB watch list, 500 patterns, one Aho-Corasick pass took {{RESULT:watch_5mb_aho_500_median_s}} (standard deviation {{RESULT:watch_5mb_aho_500_std_s}}) and repeated FM-index counts took {{RESULT:watch_5mb_fm_500_median_s}} (standard deviation {{RESULT:watch_5mb_fm_500_std_s}}).

{{RESULT:chart:e5_watch}}

Sketch width 64: max overestimate {{RESULT:sketch_w64_max_overestimate}}, recall {{RESULT:sketch_w64_recall}}, table bytes {{RESULT:sketch_w64_bytes}}. Exact counter {{RESULT:sketch_exact_bytes}} bytes, {{RESULT:sketch_distinct}} distinct addresses, {{RESULT:sketch_updates}} updates, mean overestimate {{RESULT:sketch_w64_mean_overestimate}}.

{{RESULT:chart:e6_sketch}}

Count on the block index locates every hit so an overlap copy is dropped. One block locates every hit of the first analyst pattern in the whole prefix and took {{RESULT:block_single_query_median_s}}, while the smaller split took {{RESULT:block_small_query_median_s}}. The small-split build median was {{RESULT:block_small_build_median_s}} (standard deviation {{RESULT:block_small_build_std_s}}) and the one-block build median was {{RESULT:block_single_build_median_s}} (standard deviation {{RESULT:block_single_build_std_s}}). The gap on the query was more than I expected.

{{RESULT:chart:e8_blocks}}

The CSV files and the Markdown tables with every row are in `analysis/tables/` and `results/processed/`. Raw trials are in `results/raw/trials.csv`.
