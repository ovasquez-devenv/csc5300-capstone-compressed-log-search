<div class="title-page">

<h1>LogSieve: A Compressed Full Text Index for Fast Security Log Search</h1>

<p class="meta">
Omar Vasquez<br>
CSC 5300 Advanced Algorithms<br>
Dr. Moody Amakobe<br>
Concordia University Texas<br>
Week 15 report<br>
https://github.com/ovasquez-devenv/csc5300-capstone-compressed-log-search
</p>

<p>The assignment is to build a compressed full text index for security log search, measure it against the standard string algorithms, and write down what the measurements show. This is the Week 15 report. Every number in it, from Week 14 and from Week 15, comes from my Windows 11 PC, and the Week 15 run used Python 3.14.7.</p>

</div>

## Executive summary

{{RESULT:prose_exec}}

## 1. Introduction and motivation

A lot of my workday starts with a simple question about a log. Did this address show up? Did this user fail a password? Is this short token from our watch list anywhere in yesterday's log? Each answer has to be exact, because a near miss points me at the wrong thing. The tricky part is that these strings are usually pieces of a line, like part of an address or part of an error code, so a normal search index built on whole words cannot find them.

So most of the time the answer comes from a full scan. A scan works, but it reads the whole file every time, and the next question means reading it all over again. Logs keep growing, so every scan gets a little slower. What makes logs interesting is that they repeat themselves a lot. The same service name, the same month, and the same failure message show up over and over with a different address dropped in. That repetition is exactly what a compressed index is good at.

That is why I built LogSieve. The idea is to build the index once and then answer every question from the index instead of rereading the log. I kept the goals practical. It has to run on one normal machine with 8 to 16 GB of random access memory (RAM). The build can take a few seconds, because a log gets searched many more times than it gets written. Every match has to be exact, and the index has to say which line matched, not just how many times, because an analyst reads lines. It also has to stay in Python so I can explain it, test it, and run it again.

Those goals lead to four research questions.

Question 1. How does a Ferragina-Manzini index (FM-index) count time compare with a full scan and with a plain suffix array as the log grows?

Question 2. How much space does the compressed index save against a plain suffix array on repetitive logs, once Python's real memory use is counted?

Question 3. How does the suffix array sample rate trade locate speed for memory?

Question 4. When is one pass of Aho-Corasick over the raw text the better tool, and when does the index win, for a watch list of many patterns?

Week 14 answered those questions on prefixes up to 50,000 lines. Week 15 is the full build. It adds a linear time suffix array with a radix doubling builder next to it, locate and the sample rate curve on longer prefixes, a watch list of 500 patterns, a Count-Min sketch that keeps its own list of heavy keys, and a block index for a log too big for one array. Section 6 shows what that run measured, and Section 7 reads those numbers against the four questions.

## 2. Literature review

The online string algorithms are the ones I already implemented earlier in the course, and they are the right place to start because every index in this project is judged against them. Knuth, Morris, and Pratt (1977) build a failure function so a pattern of length m is found in a text of length n in O(n + m) time after an O(m) preprocess. The failure function stores, for each pattern position, the longest proper prefix that is also a suffix. On a mismatch the matcher jumps by that value instead of sliding one character and starting over. Amakobe (2026, sec. 10.3) presents that algorithm as the basic fast scan. I implemented it as a pure Python loop, and that choice matters later. The naive scan and `str.find` do their skipping in C, so a slow Knuth-Morris-Pratt (KMP) time on this machine is partly the interpreter, and I do not treat that gap as a property of the 1977 algorithm.

Aho and Corasick (1975) extend the same failure idea from one pattern to a set. The patterns are inserted into a trie. A breadth first pass then adds a failure link from each node to the longest proper suffix of the path that is also a prefix of some pattern. Output links carry the pattern identifiers that end at a node or at a failure node. One automaton then reads the text once and reports every pattern that occurs, in O(n + total pattern length + hits) time. That is the right shape for a watch list, as long as I am willing to reread the log whenever the list is run. It is also the right control for question 4, because an index that is fast per pattern can still lose to one pass over the text when the list is run only once.

When the same text will be queried many times, the usual move is an index of the suffixes. Manber and Myers (1993) introduced the suffix array and showed how binary search on it answers a substring query in O(m log n) character comparisons after the array exists. The array is a permutation of the start positions, sorted by the suffix at each position. Two binary searches find the half open range of rows whose suffixes start with the pattern. The count is the width of that range, and the locate list is the positions in the range. Amakobe (2026, sec. 10.5) uses the suffix array as the practical full text structure in the string chapter. Construction can be done by prefix doubling, where each pass sorts suffixes by a pair of ranks that cover twice as many characters as the pass before. If the pair sort is a comparison sort, one pass is O(n log n) and the whole build is O(n log squared n). That is the Week 14 builder, and the measurements in section 6 say it is most of the build time.

A counting sort inside each doubling pass removes the extra log factor from the pair sort. Ranks are integers in a known range, so a stable counting sort of a pair is O(n + R) for a rank range of size R. There are still O(log n) passes, so the build is O(n log n). I call that builder radix doubling, and it is the same algorithm as prefix doubling with a different sort. The tests check it against the comparison sort builder, and the Week 15 run times them on the same prefixes so the constant factors are measured rather than assumed.

Doubling is not the only way to build the array. Kärkkäinen, Sanders, and Burkhardt (2006) gave a linear time construction, the skew algorithm, also called DC3 (difference cover modulo 3). The idea is to sort the suffixes whose start is not a multiple of three, name the triples that begin at those positions, and recurse if the names are not yet unique. The recursive string has about two thirds as many positions. The remaining third, the positions that are multiples of three, is then sorted by the first character and the already known rank of the next sample. A merge of the two sorted lists uses a constant time comparison, because a mod 1 sample and a mod 0 suffix differ by one character plus a sample rank, and a mod 2 sample differs by two characters plus a sample rank. The recurrence T(n) = T(2n/3) + O(n) solves to O(n). I implemented that control flow, with 0 reserved as a padding symbol smaller than every byte, and with a direct sort below a short base length. The Week 14 plan named this algorithm as the replacement if doubling stayed the bottleneck, and doubling did stay the bottleneck. Section 6 gives the measured times, and in this Python program the linear bound did not win on constants. Doubling was faster.

The compressed indexes start from a different representation of the same suffixes. Burrows and Wheeler (1994) reorder a string so that characters with similar contexts sit together. The character at row i of the transform is the character just before the i-th suffix in lexicographic order. The reordered string, the Burrows-Wheeler Transform (BWT), is still a permutation of the original and can be inverted. The inverse I use is the last to first mapping: LF(i) = C[c] + rank(c, i), where c is the symbol at row i and C[c] counts symbols strictly smaller than c. One step of LF moves to the row of the suffix that starts one character earlier, so walking it n times rebuilds the text. I keep that inverse so a round trip test can fail loudly if the transform is wrong. Building the transform from a suffix array is O(n).

Ferragina and Manzini (2000) showed that the BWT plus a rank structure supports backward search. A pattern is matched from the right, and the search keeps a half open range of suffix array rows. Each character moves that range with one C lookup and two rank calls, and if the range becomes empty the pattern does not occur. Count is proportional to the pattern length times the cost of rank, and it does not depend on how many hits there are. That structure is the FM-index. Locate needs a way back to text positions, which is where a sample of the suffix array comes in. With sample rate k, the walk from a match row to a sampled row is at most k steps, so one occurrence is O(k log sigma) when rank is O(log sigma), and occ occurrences are O(occ times k log sigma). Extract uses the same walk to rebuild a slice of the text. The search path does not need extract, because the original lines are kept for display, but the tests use it.

Navarro and Mäkinen (2007) survey this family and put the FM-index next to the compressed suffix array and the LZ based indexes. The survey is the map I used to decide what not to build. A compressed suffix array would answer the same questions with a different set of samples and a different rank structure. I stayed with the FM-index because backward search is short enough to explain on a board, and because the wavelet tree was already the Week 13 structure. Ferragina, González, Navarro, and Venturini (2009) then asked what happens when the theory is implemented and measured, using the Pizza and Chili corpus as a shared benchmark. Their point, and the point of this project, is that the asymptotics do not pick the winner. The constants do, and the constants depend on the text and on the language. Gog, Beller, Moffat, and Petri (2014) describe the Succinct Data Structure Library, which is the engineering answer in C++: plug the bit vectors and the wavelet trees together and the constants finally look like the papers. Matching that library on speed is a different project. A small Python program that measures the same structure on security logs, with the scans and the suffix array beside it, and that records the seed, the machine, and the variance, is the gap this project fills.

The wavelet tree is the rank structure I use. Grossi, Gupta, and Vitter introduced it as a way to reduce rank on a large alphabet to rank on bit vectors. Amakobe (2026, sec. 12.5.2 and sec. 12.5.3) covers the succinct bit vector and the wavelet tree. A bit vector with a rank directory answers "how many 1 bits sit before this position" in essentially constant time, with a short scan of one block. I sample the 1-bit count at the start of every 512 bit block, which is the layout from section 12.5.2. A wavelet tree stacks those bit vectors. A balanced tree on byte values sends a symbol left or right at each node, and a character rank walks O(log sigma) nodes. Building the tree is O(n log sigma). A node whose symbols are all equal collapses to a leaf, so a run of one character does not get a useless chain of bit vectors. The tree is shaped by byte values and is not a Huffman shaped wavelet, so repetition in the log does not shrink it the way a compressed BWT coder would. Select is binary search on rank. It is implemented and tested, but the FM-index hot path uses rank, not select.

Industry already uses the same idea in two places I care about. Langmead, Trapnell, Pop, and Salzberg (2009) built Bowtie, a short DNA aligner, on the FM-index, because a genome is a long repetitive string and the reads are short exact or nearly exact queries. Amakobe (2026, sec. 10.7) points at genomics as an application of string indexes. Logs are a different string, and the shape of the problem is the same: a long reference, many short queries, and a memory budget. Bowtie also shows the practical cost of locate: a count is cheap, but reporting every hit position is not, unless the suffix array is sampled densely or the hits are few. That is why question 3 is a curve and not a single number. Harwood (2020) describes the Elasticsearch wildcard field, which exists because people search for strings inside strings in operational data, and a normal inverted index misses a leading wildcard. This project measures the textbook structure on that kind of text, and it does not try to replace a production search engine.

A second, smaller thread is the streaming summary. Cormode and Muthukrishnan (2005) introduced the Count-Min sketch: a small table of counters that never underestimates a frequency and that stays within a stated error with high probability. An update touches one counter in each row, and a query returns the minimum of those counters. With width about e / epsilon and depth about ln(1 / delta), the estimate is at most the true count plus epsilon times the stream length, with probability at least 1 - delta. Amakobe (2026, sec. 13.4.2) puts that sketch in the chapter on algorithms that must run in one pass over data that will not fit. I use a fixed hash, Fowler-Noll-Vo (FNV-1a), and multipliers drawn from a seeded generator, so the table does not depend on Python's randomized `hash`. The Week 14 sketch was only queried on keys taken from an exact counter. That measures the error, but it does not answer "which keys are heavy" unless I already have the key set. Week 15 addresses that by keeping a candidate list during the stream. A key is remembered when its estimate reaches a fraction of the updates seen so far, and the list is capped. The estimate still never goes below the true count, but the list can miss a heavy key that was trimmed, and it can keep a key whose estimate is inflated by collisions. Both of those are measured as recall and as overestimate.

The logs themselves are from Loghub. Zhu, He, He, Liu, and Lyu (2023) collected system logs for log analytics research and published them on Zenodo. The OpenSSH log is the one I index. It is repetitive, it has the failure sentences an analyst would type, and the 2,000 line sample is small enough to commit so the tests run without a download. A second Loghub system log is another real sample for the space table. I am not redistributing the big archives. `data/README.md` records the checksums and the line counts, including the off by one between Loghub's table and a line reader on files that do not end with a newline.

With that background in place, the gap is easy to state. The compressed index literature is deep, and the engineering in C++ is real. Most of the published timings are on general text corpora and on genomes, in languages where a bit vector is a few words of memory and a rank is a handful of instructions. The contribution I am aiming at is a correct, rerunnable measurement of the constants on security logs, with the variance written down. Table 1 is the bound I am coding toward. Section 6 is what the program actually measured, first on the Week 14 prefixes and then in the Week 15 run.

Table 1. Complexity of the methods I compare. These are the bounds from the papers and from Amakobe, not the timings in section 6.

| Method | Count or scan time | Extra space | Locate | When it reads the text |
| --- | --- | --- | --- | --- |
| Naive scan | O(n m) worst case | O(1) | yes | every query |
| KMP | O(n + m) | O(m) | yes | every query |
| Aho-Corasick | O(n + patterns + hits) | the automaton | yes | one pass for many patterns |
| Suffix array, doubling | O(m log n) after an O(n log squared n) build | O(n) words | yes | once, at build |
| Suffix array, radix doubling | O(m log n) after an O(n log n) build | O(n) words | yes | once, at build |
| Suffix array, DC3 | O(m log n) after an O(n) build | O(n) words | yes | once, at build |
| FM-index | O(m log sigma) | about n log sigma bits, plus samples | yes, with sample rate k | once, at build |
| Block FM-index | the FM-index cost, times the number of blocks, or one scan if the pattern is longer than the overlap | one index per block | yes | once per block, at build |
| Count-Min sketch | O(depth) per update or query | O((1/epsilon) log(1/delta)) counters, plus the candidate list | no | one pass, no index |

## 3. Problem definition

The input is a log file, read as bytes. Line endings are stripped, the lines are joined with a single newline, and one sentinel byte that is not allowed to occur in the file is appended. From there, a byte position becomes a line number by binary search on the line start offsets. The output of a search is the count of occurrences and, when locate is asked for, the 1 based line number and the line text of each hit.

A pattern is an exact byte string, and matches may overlap. An empty pattern is defined as one hit at every position, including the sentinel, so the tests have a single rule, and a pattern longer than the text returns a count of zero. A file that contains the sentinel byte is rejected at ingest, because the end marker would be ambiguous.

The competitors are the naive scan, Knuth-Morris-Pratt, a `str.find` loop, binary search on the suffix array, Aho-Corasick for a set of patterns, and the FM-index. The Count-Min sketch is not a search competitor, since it estimates which addresses appear most often while the log is read. The block index is the same FM-index cut into pieces, as a fallback for space, and it must return the same positions as one index on the whole text.

The oracle is the naive scan, and a timing is kept only after the method agrees with that scan on the workload for that prefix. The statistics are the mean, the sample standard deviation, the median, the minimum, the maximum, and the interquartile range, over five trials after one warmup on the full run. The garbage collector is disabled during a timed call and run once before the trials. The seed is 5300, and both the pattern draws and the sketch multipliers use it. Wall time is `time.perf_counter`.

The text for the full run is the OpenSSH log from Loghub, unpacked from the Zenodo archive. The size targets are prefixes of about 1, 2, 5, 10, and 20 MB. If that file is missing, the harness uses the committed 2,000 line sample and records the actual byte count next to the label, so a short file is not reported as a 20 MB prefix. The Week 14 prefixes, which this draft still cites, were 2,000, 10,000, and 50,000 lines.

## 4. Initial system architecture

Figure 1 is the path from a Loghub file to a line number, and it is the same figure I used in the proposal. The Week 15 code adds the two suffix array builders and the block index on that same path, without adding a new stage.

<p class="center"><img class="figure" src="docs/figures/architecture.png" alt="LogSieve architecture diagram"></p>
<p class="caption">Figure 1. LogSieve architecture. Ingest, the index, the query facade, and the evaluation harness.</p>

The package is still `logsieve`, and Week 15 adds three directories next to it so the new pieces have a home without breaking the Week 14 imports. `src/algorithms/` holds DC3, radix doubling, and the block index. `src/data_structures/` holds the Count-Min sketch that keeps a candidate list. `src/utils/` holds the config loader, the timing helper, and the logging setup. `src/main.py` is a thin entry point that calls the same command line as `python -m logsieve`.

Here is what each layer does. The data layer is Loghub, and ingest normalizes lines, appends the sentinel, and builds the line offset table. The index layer then builds a suffix array, derives the BWT, builds a wavelet tree, and keeps every suffix array entry whose text position is a multiple of the sample rate, plus the last position. The full suffix array is dropped after the samples exist. The query layer starts at an analyst string, and the facade either runs backward search and then the line table, or the benchmarks run a baseline, or they update the sketch. The evaluation layer drives both sides with a seeded workload, writes the comma-separated values (CSV) files and `environment.json`, and draws the charts.

Configuration is `analysis/config.yaml`. It names the dataset paths, the size targets, the suffix array algorithms, the pattern lengths, the sample rates, the watch list sizes, the sketch widths, the block sizes, the seed, the trial count, and the hardware the full run is aimed at. The pipeline separately records the machine it actually used. Those two records are not the same thing, and I do not want the report to pretend they are.

Logging uses the standard library logger. A build logs the file, the line count, the byte count, and the phase times, and the experiment logs each size as it starts, so a long run shows where it is.

## 5. Algorithms and methods

The suffix array is the piece Week 14 spent almost all of its build time on, so Week 15 puts three builders in the program. The default for the FM-index remains prefix doubling, so the Week 14 path is unchanged, and the experiment times all three on the same bytes.

Prefix doubling sorts suffixes by a pair of ranks, and I sort each pair with `numpy.lexsort`. Ranks start as the byte values. After a pass, a new rank is the number of distinct pairs to the left of that suffix. The loop stops when every suffix has a unique rank, or after ceil(log2 n) passes so a text with no sentinel cannot loop. Identical suffixes stay in a deterministic order until a later pass splits them.

Radix doubling uses the same rank update, and only the pair sort changes. It is two stable counting sorts, second key then first key. The keys can be negative because a suffix that runs off the end of the doubled window gets a second rank of -1, which sorts first, so shifting by the minimum key makes the counting sort indexes start at zero.

DC3 follows the skew algorithm. Symbols are shifted by one so that 0 is strictly smaller than every byte, and three padding zeros sit past the end of the text. That padding is what makes a shorter suffix sort before a longer one that has it as a prefix, which is the same order as an ordinary byte string comparison. Sample positions are the ones not divisible by three. When the length modulo three is one, the empty suffix at n is included in the sample and then skipped by the merge, which is the paper's way of keeping the sample counts aligned. Triples are sorted by three counting passes. If the names of those triples are unique, that order is the sample suffix order. If they are not, the algorithm recurses on a string of about two thirds the length. Once the sample suffixes are ordered, the mod 0 positions are sorted by their first character, stably, in the order of the following sample, and the merge compares a sample suffix with a mod 0 suffix using one or two characters and one sample rank. A direct sort handles texts at or below eight bytes, where the padding arithmetic is not worth the recursion.

The BWT, the C table, the wavelet tree, and backward search are unchanged from Week 14, so count is O(m log sigma) and locate is O(m log sigma + occ times k log sigma). The samples are four int32 arrays, sorted so membership is a binary search, rather than a Python dict.

The block index cuts the text into owned ranges of `block_bytes` and indexes `overlap` extra bytes past each range. A hit is reported only when its start falls in the owned range, and the extra bytes exist so a pattern that crosses the boundary is still inside the block's text, as long as the pattern is at most `overlap + 1` bytes. A longer pattern, when there is more than one block, is answered by the naive scan, and one block that covers the whole text does not need that fallback. The tests check the block index against the scan, including a pattern that crosses a boundary and a pattern that is too long for the overlap.

The sketch's candidate list is the other Week 15 structure. On each update the sketch queries itself, and if the estimate is at least `phi` times the updates so far, the key is stored. If the list grows past `max_candidates`, the smaller estimates are dropped, and ties break on the key bytes. `candidates()` returns the remembered keys with a fresh estimate, sorted by that estimate. The Week 15 run reports the max overestimate against the exact counter, which still looks at every exact key, and the recall of the exact top keys inside the candidate list, which does not hand the sketch the rest of the key set.

Table 2. Bounds I implement. Sigma is the alphabet size, k is the sample rate, and occ is the number of hits.

| Piece | Time | Space |
| --- | --- | --- |
| Suffix array, prefix doubling | O(n log squared n) | O(n) words during the build |
| Suffix array, radix doubling | O(n log n) | O(n) words during the build |
| Suffix array, DC3 | O(n) | O(n) words during the build |
| BWT from the suffix array | O(n) | n bytes |
| Wavelet rank | O(log sigma) | O(n log sigma) bits, plus the rank directory |
| FM-index count | O(m log sigma) | the wavelet, the C table, the samples |
| FM-index locate | O(m log sigma + occ k log sigma) | n/k samples |
| Block FM-index | FM-index cost per block, or one scan if the pattern is longer than the overlap | one index per block |
| Naive scan | O(n m) worst case | O(1) extra |
| KMP | O(n + m) | O(m) |
| Aho-Corasick | O(n + total pattern length + hits) | the automaton |
| Count-Min sketch | O(depth) per update or query | the counter table, plus the candidate list |

## 6. Preliminary results

The plan follows Amakobe (2026, sec. 14.3): before collecting numbers I fixed the question, the competitors, the inputs, the correctness oracle, and the statistics. This section has two layers. The first is the Week 14 run, which I cite as preliminary, and the second is the Week 15 run on the same Windows 11 PC. Each timed series reports the mean, the sample standard deviation, the median, the minimum, and the maximum.

### 6.1 Week 14, preliminary

The machine that produced every number in this subsection is the one recorded in `results/environment.json`. I ran the harness on my Windows 11 PC at commit `b256467a0834afc261c2eda2dabeece74c9efb43`. The file marks the working tree as dirty at the start of the run. The interpreter is CPython 3.14.7, the platform string is Windows-11-10.0.26200-SP0, and the processor string is "AMD64 Family 26 Model 104 Stepping 0, AuthenticAMD", with 12 logical central processing units (CPUs). numpy is 2.5.5. The file does not record a RAM total. The prefixes stop at 50,000 lines, the seed is 5300, and each timed call was repeated five times after one warmup.

The text is the OpenSSH log, and the three prefixes are 223,218 bytes, 1,098,049 bytes, and 5,561,038 bytes, sentinel included.

Table 3. FM-index build, five trials, Week 14. Times are seconds. The standard deviation is the sample standard deviation. IQR is the interquartile range.

| Lines | Text bytes | Mean total | standard deviation | Median total | IQR (interquartile range) | Median suffix array |
| --- | --- | --- | --- | --- | --- | --- |
| 2,000 | 223,218 | 0.178 | 0.00140 | 0.178 | 0.00173 | 0.146 |
| 10,000 | 1,098,049 | 1.130 | 0.0794 | 1.101 | 0.0811 | 0.950 |
| 50,000 | 5,561,038 | 7.948 | 0.205 | 7.855 | 0.329 | 7.106 |

Table 3 shows that the suffix array column is most of the total. On the largest prefix the BWT median is 0.0339 seconds, the wavelet median is 0.251 seconds, and the sample construction median is 0.453 seconds. The fitted slope of log median total build time against log text bytes, across these three sizes, is 1.179. That is a bit above linear, which fits a doubling sort that pays an extra log factor, and three points do not prove the asymptotics.

<p class="center"><img class="figure" src="results/e1_build_time.png" alt="Week 14 build time by phase"></p>
<p class="caption">Figure 2. Week 14 median build time by phase against text bytes, both axes on a log scale.</p>

Table 4. Space on the 50,000 line OpenSSH prefix, sample rate 16, Week 14. Bytes are measured allocations.

| Piece | Bytes |
| --- | --- |
| Text, with sentinel | 5,561,038 |
| Suffix array, numpy int32 | 22,244,152 |
| Suffix array, Python list of ints | 200,197,424 |
| Packed wavelet bits | 4,597,296 |
| Rank directory | 575,536 |
| Suffix array samples | 5,561,056 |
| Retained BWT array | 5,561,038 |
| FM-index, pieces above plus the C table | 16,296,974 |
| FM-index without the retained BWT | 10,735,936 |

The wavelet stores 6.61 bits per character on that text and 6.02 bits per character on a synthetic control of the same length. The log uses 73 distinct bytes and the synthetic text uses 41. The comparison that matters in practice is the FM-index at 16,296,974 bytes, the int32 suffix array at 22,244,152 bytes, and the Python list at 200,197,424 bytes.

<p class="center"><img class="figure" src="results/e2_space.png" alt="Week 14 space comparison"></p>
<p class="caption">Figure 3. Week 14 space of the text, the int32 suffix array, and the FM-index.</p>

Table 5. Count latency at 50,000 lines, Week 14. Each entry is the median, across the workload patterns, of the per pattern median over five trials.

| Method | Milliseconds |
| --- | --- |
| Suffix array binary search | 0.0092 |
| FM-index count | 0.103 |
| str.find loop | 1.957 |
| Naive scan | 30.44 |
| KMP | 236.6 |

That order is the median across 13 workload patterns, and it is not the order for every pattern. On the long slice that starts "hd[24486]", `str.find` has a median of 0.536 milliseconds and the FM-index count has 0.700 milliseconds. On "Invalid user" the naive scan (0.523 milliseconds) beats `str.find` (1.957 milliseconds). KMP is slowest because it is a pure Python loop over every byte, so I treat that gap as an implementation effect.

<p class="center"><img class="figure" src="results/e3_latency_vs_size.png" alt="Week 14 count latency against size"></p>
<p class="caption">Figure 4. Week 14 count latency against the number of lines, for a random pattern of length 8.</p>

Break even against `str.find`, using the median build and the median of medians, is blank at 2,000 lines because the FM-index count is slower than `str.find` there. At 10,000 lines the build pays for itself after 3,741 count queries, and at 50,000 lines the figure is 4,237 queries.

Locate, for the pattern "error" with 47 hits on the 2,000 line prefix, rises as the sample rate grows and the samples shrink. At k = 4 the median locate is 2.38 milliseconds and the samples are 892,896 bytes. At k = 64 the median locate is 14.4 milliseconds and the samples are 55,824 bytes. The 5 MB curve in section 6.2 does not match this shape.

<p class="center"><img class="figure" src="results/e4_sample_tradeoff.png" alt="Week 14 sample rate tradeoff"></p>
<p class="caption">Figure 5. Week 14 median locate time for "error" and sample bytes against the sample rate, on the 2,000 line prefix.</p>

For many patterns on the 2,000 line prefix, repeated FM-index counts are the fastest query and Aho-Corasick is the fastest way to answer once. At 100 patterns the Aho-Corasick median is 0.0335 seconds and the repeated FM-index counts are 0.00731 seconds, but the build median is 0.178 seconds, so one batch is cheaper with the automaton. The 500 pattern point is in section 6.2.

<p class="center"><img class="figure" src="results/e5_many_patterns.png" alt="Week 14 watch list"></p>
<p class="caption">Figure 6. Week 14 watch list time on the 2,000 line prefix.</p>

The Count-Min sketch, on the 50,000 line prefix, saw 124 distinct Internet Protocol version 4 (IPv4) addresses and 47,320 updates. The exact counter occupies 13,912 bytes. A width 64, depth 4 sketch occupies 2,048 bytes, but its worst overestimate is 4,827 counts. A width 1,024 sketch occupies 32,768 bytes, which is more than the exact counter, and the worst overestimate is still 379, so on this address set the exact counter is the better default.

<p class="center"><img class="figure" src="results/e6_sketch_error.png" alt="Week 14 sketch error"></p>
<p class="caption">Figure 7. Week 14 Count-Min max overestimate against sketch width.</p>

### 6.2 Week 15, filled by the measurement run

I ran the Week 15 command from the config file, and it wrote the raw rows, the processed tables, and the charts under the results and analysis folders. The seed for that run is {{RESULT:seed}}, the trial count is {{RESULT:repeats}}, the warmup count is {{RESULT:warmup}}, and the log is {{RESULT:dataset_path}}. The machine is my Windows 11 PC, Python {{RESULT:python_version}}, {{RESULT:cpu_count}} logical CPUs, processor "{{RESULT:processor}}", numpy {{RESULT:numpy_version}}.

The 20 MB target is the shortest prefix that reaches about 20 MB. This run used {{RESULT:sa_doubling_20mb_actual_bytes}} bytes ({{RESULT:size_20mb_lines}} lines, status: {{RESULT:size_20mb_status}}). The 1 MB target used {{RESULT:sa_doubling_1mb_actual_bytes}} bytes.

Table 6. Suffix array build at the 1 MB and 20 MB targets. Times are seconds. The full grid, including 2, 5, and 10 MB, is `analysis/tables/sa_build.md`.

| Builder | Target | Actual bytes | Median | Mean | standard deviation | Min | Max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Doubling | 1 MB | {{RESULT:sa_doubling_1mb_actual_bytes}} | {{RESULT:s3:sa_doubling_1mb_median_s}} | {{RESULT:s3:sa_doubling_1mb_mean_s}} | {{RESULT:s3:sa_doubling_1mb_std_s}} | {{RESULT:s3:sa_doubling_1mb_min_s}} | {{RESULT:s3:sa_doubling_1mb_max_s}} |
| Radix | 1 MB | {{RESULT:sa_radix_1mb_actual_bytes}} | {{RESULT:s3:sa_radix_1mb_median_s}} | {{RESULT:s3:sa_radix_1mb_mean_s}} | {{RESULT:s3:sa_radix_1mb_std_s}} | {{RESULT:s3:sa_radix_1mb_min_s}} | {{RESULT:s3:sa_radix_1mb_max_s}} |
| DC3 | 1 MB | {{RESULT:sa_dc3_1mb_actual_bytes}} | {{RESULT:s3:sa_dc3_1mb_median_s}} | {{RESULT:s3:sa_dc3_1mb_mean_s}} | {{RESULT:s3:sa_dc3_1mb_std_s}} | {{RESULT:s3:sa_dc3_1mb_min_s}} | {{RESULT:s3:sa_dc3_1mb_max_s}} |
| Doubling | 20 MB | {{RESULT:sa_doubling_20mb_actual_bytes}} | {{RESULT:s3:sa_doubling_20mb_median_s}} | {{RESULT:s3:sa_doubling_20mb_mean_s}} | {{RESULT:s3:sa_doubling_20mb_std_s}} | {{RESULT:s3:sa_doubling_20mb_min_s}} | {{RESULT:s3:sa_doubling_20mb_max_s}} |
| Radix | 20 MB | {{RESULT:sa_radix_20mb_actual_bytes}} | {{RESULT:s3:sa_radix_20mb_median_s}} | {{RESULT:s3:sa_radix_20mb_mean_s}} | {{RESULT:s3:sa_radix_20mb_std_s}} | {{RESULT:s3:sa_radix_20mb_min_s}} | {{RESULT:s3:sa_radix_20mb_max_s}} |
| DC3 | 20 MB | {{RESULT:sa_dc3_20mb_actual_bytes}} | {{RESULT:s3:sa_dc3_20mb_median_s}} | {{RESULT:s3:sa_dc3_20mb_mean_s}} | {{RESULT:s3:sa_dc3_20mb_std_s}} | {{RESULT:s3:sa_dc3_20mb_min_s}} | {{RESULT:s3:sa_dc3_20mb_max_s}} |

The log log slope of median build time against text bytes is {{RESULT:sa_doubling_loglog_slope}} for doubling, {{RESULT:sa_radix_loglog_slope}} for radix, and {{RESULT:sa_dc3_loglog_slope}} for DC3. The FM-index total, which still uses doubling inside the index, has slope {{RESULT:fm_loglog_slope}}. A slope near 1 is linear, and a slope near 1.2 matches the Week 14 doubling fit. Doubling is the fastest of the three builders at 20 MB.

{{RESULT:chart:e1_sa_build_time}}
<p class="caption">Figure 8. Median suffix array build time against text bytes. Error bars are the sample standard deviation. The chart file is `analysis/charts/e1_sa_build_time.png`.</p>

{{RESULT:chart:e1_fm_phases}}
<p class="caption">Figure 9. FM-index build time by phase. The suffix array phase is still most of the build.</p>

Space at the 20 MB target: text {{RESULT:space_20mb_text_bytes}} bytes, int32 suffix array {{RESULT:space_20mb_sa_numpy_bytes}} bytes, Python list {{RESULT:space_20mb_sa_python_bytes}}, FM-index {{RESULT:space_20mb_fm_bytes}} bytes, wavelet bits per character {{RESULT:space_20mb_bits_per_char}}. The Python list is measured only when the text is at most about 6 MB, because the point of that row is the object overhead and the Week 14 row already shows it at 5.5 MB. A cell that says "not measured" means the cap skipped it.

{{RESULT:chart:e2_space}}
<p class="caption">Figure 10. Space of the text, the int32 suffix array, and the FM-index across the Week 15 prefixes.</p>

Table 7 is the count time at 20 MB for the focus pattern, in microseconds, so a small standard deviation is not rounded to 0.000000 seconds. The naive scan and KMP stop at the 5 MB cap, because a pure Python scan of every pattern at 20 MB does not change the comparison and it dominates the run. Figure 11 shows how the timed methods scale, including those scans on the smaller prefixes.

Table 7. Count time at 20 MB. The focus pattern is one random slice. The workload median is the median across patterns. Times are microseconds with one decimal, or nanoseconds when a microsecond would still read 0.0.

| Method | Median | Mean | standard deviation | Min | Max | Workload median |
| --- | --- | --- | --- | --- | --- | --- |
| FM-index | {{RESULT:us:count_fm_20mb_median_s}} | {{RESULT:us:count_fm_20mb_mean_s}} | {{RESULT:us:count_fm_20mb_std_s}} | {{RESULT:us:count_fm_20mb_min_s}} | {{RESULT:us:count_fm_20mb_max_s}} | {{RESULT:us:count_fm_20mb_workload_median_s}} |
| Suffix array | {{RESULT:us:count_sa_20mb_median_s}} | {{RESULT:us:count_sa_20mb_mean_s}} | {{RESULT:us:count_sa_20mb_std_s}} | {{RESULT:us:count_sa_20mb_min_s}} | {{RESULT:us:count_sa_20mb_max_s}} | {{RESULT:us:count_sa_20mb_workload_median_s}} |
| str.find | {{RESULT:us:count_find_20mb_median_s}} | {{RESULT:us:count_find_20mb_mean_s}} | {{RESULT:us:count_find_20mb_std_s}} | {{RESULT:us:count_find_20mb_min_s}} | {{RESULT:us:count_find_20mb_max_s}} | {{RESULT:us:count_find_20mb_workload_median_s}} |

{{RESULT:chart:e3_count_vs_size}}
<p class="caption">Figure 11. Workload median count time against text bytes.</p>

{{RESULT:chart:e3_count_vs_length}}
<p class="caption">Figure 12. Median count time against pattern length at the largest timed prefix. Error bars are the sample standard deviation.</p>

Locate on the sample rate curve uses the pattern "{{RESULT:locate_pattern}}" with {{RESULT:locate_hits}} hits, on {{RESULT:locate_text_bytes}} bytes (label {{RESULT:locate_label}}). The timer calls locate only, because the index for that k is already built, and the warmup call is not included. At k = 4 the median is {{RESULT:locate_k4_median_s}} (mean {{RESULT:locate_k4_mean_s}}, standard deviation {{RESULT:locate_k4_std_s}}, min {{RESULT:locate_k4_min_s}}, max {{RESULT:locate_k4_max_s}}) and the samples are {{RESULT:locate_k4_sample_bytes}} bytes. At k = 64 the median is {{RESULT:locate_k64_median_s}} (standard deviation {{RESULT:locate_k64_std_s}}) and the samples are {{RESULT:locate_k64_sample_bytes}} bytes. At 5 MB the locate time fell as k grew ({{RESULT:locate_k4_median_s}} at k = 4, {{RESULT:locate_k64_median_s}} at k = 64), which is the opposite of the Week 14 curve. I did not expect this, and I have not isolated the cause.

{{RESULT:chart:e4_sample_tradeoff}}
<p class="caption">Figure 13. Locate time and sample bytes against the sample rate k.</p>

For the watch list of 500 patterns on the 5 MB label, the Aho-Corasick median is {{RESULT:watch_5mb_aho_500_median_s}} (standard deviation {{RESULT:watch_5mb_aho_500_std_s}}) and the repeated FM-index median is {{RESULT:watch_5mb_fm_500_median_s}} (standard deviation {{RESULT:watch_5mb_fm_500_std_s}}). KMP is capped at 50 patterns in the full config, because 500 pure Python scans of a multi megabyte text would time the interpreter again, so its 50 pattern median on that label is {{RESULT:watch_5mb_kmp_50_median_s}} (standard deviation {{RESULT:watch_5mb_kmp_50_std_s}}). Figure 14 is that 5 MB list only.

{{RESULT:chart:e5_watch}}
<p class="caption">Figure 14. Watch list time against the number of patterns on the 5 MB prefix.</p>

The sketch on label {{RESULT:sketch_label}} saw {{RESULT:sketch_distinct}} distinct addresses and {{RESULT:sketch_updates}} updates, and the exact counter is {{RESULT:sketch_exact_bytes}} bytes. At width 64 the max overestimate is {{RESULT:sketch_w64_max_overestimate}}, the mean overestimate is {{RESULT:sketch_w64_mean_overestimate}}, the table is {{RESULT:sketch_w64_bytes}} bytes, and the candidate list recalls {{RESULT:sketch_w64_recall}} of the exact top {{RESULT:sketch_top_k}} keys ({{RESULT:sketch_w64_candidates}} keys remembered). At width 1024 the max overestimate is {{RESULT:sketch_w1024_max_overestimate}} and the recall is {{RESULT:sketch_w1024_recall}}.

{{RESULT:chart:e6_sketch}}
<p class="caption">Figure 15. Count-Min max overestimate and top key recall against sketch width.</p>

The block index on label {{RESULT:block_label}} is {{RESULT:block_text_bytes}} bytes, with overlap {{RESULT:block_overlap}}. The query I timed is count, not the build, and count locates every hit so that a copy sitting in the overlap of the next block is not counted twice. With one block, that means locating every "Failed password" hit in the whole prefix, and that query took {{RESULT:block_single_query_median_s}}. The smaller split is {{RESULT:block_small_blocks}} indexes of {{RESULT:block_small_bytes}} bytes each, and the same query took {{RESULT:block_small_query_median_s}}. I come back to that gap in section 7. The small-split build median was {{RESULT:block_small_build_median_s}} (standard deviation {{RESULT:block_small_build_std_s}}), and the one-block build median was {{RESULT:block_single_build_median_s}} (standard deviation {{RESULT:block_single_build_std_s}}).

{{RESULT:chart:e8_blocks}}
<p class="caption">Figure 16. Block index build time and query time against block size. The rightmost point is one block for the whole prefix.</p>

## 7. Discussion

{{RESULT:prose_discussion}}

A few details sit behind those numbers. The suffix array is still most of the build. On the Week 14 prefix it was 7.106 of the 7.855 second FM-index build, so the builder I pick is the build I pay for. Memory in Python is a separate bill from the bit count in the paper, because an int32 suffix array is 4 bytes per position while the same positions stored as a Python list were 200,197,424 bytes on that prefix. That is why I stopped measuring the list near 6 MB and why the 20 MB row says "not measured". I also keep the raw BWT array, because locate reads the current character from it.

The block numbers come from that same locate-based count. One block walks every "Failed password" hit in the {{RESULT:block_text_bytes}} byte prefix and took {{RESULT:block_single_query_median_s}}, while {{RESULT:block_small_blocks}} smaller indexes did it in {{RESULT:block_small_query_median_s}}. I expected some difference, because a big wavelet rank is slower than a small one, but not a gap this large.

On the {{RESULT:sketch_label}} prefix the sketch saw {{RESULT:sketch_updates}} updates, and the worst overestimate at width 64 is {{RESULT:sketch_w64_max_overestimate}} counts, about {{RESULT:sketch_over_pct}} of those updates. The table that produced that estimate is {{RESULT:sketch_w64_bytes}} bytes, set against an exact counter of {{RESULT:sketch_exact_bytes}} bytes, and it recalled {{RESULT:sketch_w64_recall}} of the heavy keys.

## 8. Early failure cases

A few results from Week 14 are failures of a story I would have liked, and I am keeping them.

KMP is the slowest count in Table 5, slower than the naive scan, but the algorithm is not the reason. The naive scan and `str.find` skip in C, while KMP walks every byte in Python. A course implementation that hides that would be a worse writeup.

The median order is not every pattern's order: `str.find` beats the FM-index on the long slice that starts "hd[24486]", and the naive scan beats `str.find` on "Invalid user". A single headline number is the median across the workload, and the per pattern rows are in the CSV files.

The wavelet does not get smaller on the repetitive log than on a random control of a smaller alphabet, in the way a compressed coder would. It stores 6.61 bits per character on the log and 6.02 on the control, because the tree follows byte values. Repetition that a move to front coder would eat is still a bit in this tree.

A wide sketch can be larger than the exact counter and still overestimate. Width 1024 was 32,768 bytes against an exact counter of 13,912 bytes, with a worst overestimate of 379, so on this address set the exact counter is the better default.

Locate on a rare pattern is a different question from count. The Week 14 locate curve gets slower as the sample gets sparser, but the Week 15 curve at 5 MB went the other way. I checked the timer, and it calls locate only. I still have not isolated the cause.

## 9. Future work

Week 16 brings the final report, the threats to validity written against the numbers in section 6.2, the slides, the demo, and the reproducibility checklist in Amakobe (2026, sec. 15.7). I am already trying to meet the checklist in section 14.7 as well: a license, a README that says how to install and how to test, tests that pass, and the environment recorded next to the results.

I already know the main threats, from Amakobe (2026, sec. 15.5), and they are specific here. Internal validity: the collector is off during timed calls, and there is a warmup, but the CPU frequency is not pinned and the file cache is warm after the first build. External validity: one PC, one family of logs, and prefixes that stop where the config stops. Construct validity: count latency is not locate latency, and space in bytes is not space in theoretical bits. Conclusion validity: five trials show the spread, but they are not enough to make a fine claim about two methods whose times sit within a few microseconds, which is why I use the median and the standard deviation, so one slow trial does not write the sentence.

A Huffman shaped wavelet, suffix array induced sorting (SA-IS), and a pinned CPU are later work, since none of them is required to answer the four questions on the prefixes this project can build.

## Conclusion

{{RESULT:prose_conclusion}}

## References

Aho, Alfred V., and Margaret J. Corasick. 1975. "Efficient String Matching: An Aid to Bibliographic Search." Communications of the ACM 18 (6): 333 to 340. https://doi.org/10.1145/360825.360855

Amakobe, Moody. 2026. Advanced Computational Algorithms: Concepts, Complexity, and Applied Projects. 2nd ed. Global Data Science Institute.

Burrows, Michael, and David J. Wheeler. 1994. "A Block-sorting Lossless Data Compression Algorithm." SRC Research Report 124. Digital Equipment Corporation, Systems Research Center, Palo Alto, CA. https://www.cl.cam.ac.uk/teaching/0304/DSAlgs/SRC-124.pdf

Cormode, Graham, and S. Muthukrishnan. 2005. "An Improved Data Stream Summary: The Count-Min Sketch and Its Applications." Journal of Algorithms 55 (1): 58 to 75. https://doi.org/10.1016/j.jalgor.2003.12.001

Ferragina, Paolo, Rodrigo González, Gonzalo Navarro, and Rossano Venturini. 2009. "Compressed Text Indexes: From Theory to Practice." ACM Journal of Experimental Algorithmics 13. https://doi.org/10.1145/1412228.1455268

Ferragina, Paolo, and Giovanni Manzini. 2000. "Opportunistic Data Structures with Applications." In Proceedings of the 41st Annual Symposium on Foundations of Computer Science, 390 to 398. IEEE. https://doi.org/10.1109/SFCS.2000.892127

Gog, Simon, Timo Beller, Alistair Moffat, and Matthias Petri. 2014. "From Theory to Practice: Plug and Play with Succinct Data Structures." In Experimental Algorithms (SEA 2014), Lecture Notes in Computer Science 8504, 326 to 337. Springer. https://doi.org/10.1007/978-3-319-07959-2_28

Harwood, Mark. 2020. "Find Strings Within Strings Faster with the New Elasticsearch Wildcard Field." Elastic Blog, 18 August 2020. https://www.elastic.co/blog/find-strings-within-strings-faster-with-the-new-elasticsearch-wildcard-field

Kärkkäinen, Juha, Peter Sanders, and Stefan Burkhardt. 2006. "Linear Work Suffix Array Construction." Journal of the ACM 53 (6): 918 to 936. https://doi.org/10.1145/1217856.1217858

Knuth, Donald E., James H. Morris, Jr., and Vaughan R. Pratt. 1977. "Fast Pattern Matching in Strings." SIAM Journal on Computing 6 (2): 323 to 350. https://doi.org/10.1137/0206024

Langmead, Ben, Cole Trapnell, Mihai Pop, and Steven L. Salzberg. 2009. "Ultrafast and Memory-Efficient Alignment of Short DNA Sequences to the Human Genome." Genome Biology 10 (3): R25. https://doi.org/10.1186/gb-2009-10-3-r25

Manber, Udi, and Gene Myers. 1993. "Suffix Arrays: A New Method for On-Line String Searches." SIAM Journal on Computing 22 (5): 935 to 948. https://doi.org/10.1137/0222058

Navarro, Gonzalo, and Veli Mäkinen. 2007. "Compressed Full-Text Indexes." ACM Computing Surveys 39 (1): Article 2. https://doi.org/10.1145/1216370.1216372

Zhu, Jieming, Shilin He, Pinjia He, Jinyang Liu, and Michael R. Lyu. 2023. "Loghub: A Large Collection of System Log Datasets for AI-driven Log Analytics." In 2023 IEEE 34th International Symposium on Software Reliability Engineering, 355 to 366. IEEE. https://doi.org/10.1109/ISSRE59848.2023.00071
