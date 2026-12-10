<div class="title-page">

<h1>LogSieve: A Compressed Full Text Index for Fast Security Log Search</h1>

<p class="meta">
Omar Vasquez<br>
CSC 5300 Advanced Algorithms<br>
Dr. Moody Amakobe<br>
Concordia University Texas<br>
Final technical report, Fall 2026<br>
https://github.com/ovasquez-devenv/csc5300-capstone-compressed-log-search
</p>

<p>For this project I set out to build a compressed full text index for searching security logs, measure it honestly against the standard string algorithms, and write down what the measurements actually showed. This is the final report on that work. Every number in it comes from my Windows 11 PC, both the Week 14 run and the Week 15 run, and the Week 15 run used Python 3.14.7.</p>

## Abstract

When I search security logs, I am usually looking for an exact piece of a line, such as part of an address or an error code, and a normal word index cannot find those pieces. The usual fallback is a full scan, which rereads the whole log every time. LogSieve is a compressed full text index I built to answer those questions from an index instead. It builds the suffix array in three ways: prefix doubling, radix doubling, and the linear time skew algorithm, also called DC3 (difference cover modulo 3). It then stores the Burrows-Wheeler Transform of the log in a wavelet tree, which gives a Ferragina-Manzini index (FM-index) that answers count and locate queries by backward search. To keep the comparison honest, I kept a naive scan, Knuth-Morris-Pratt, str.find, binary search on the suffix array, and Aho-Corasick in the program as controls. I ran every test on my Windows 11 PC on prefixes of the Loghub OpenSSH log from about 1 MB to 20 MB, with seed 5300 and five trials after one warmup, and I only kept a timing after its answer matched the naive scan.

The results did not all go the way the textbook bounds suggest. On the 20 MB prefix, the simple doubling builder finished in a median of 32.932 seconds, while radix took 88.967 seconds and DC3 took 115.8 seconds, so the linear time builders lose in this Python program. Counting a pattern took 138 microseconds with the FM-index, 12 microseconds with the suffix array, and 8,700 microseconds (0.0087 seconds) with str.find. The FM-index used 59,386,947 bytes, compared with 80,000,012 bytes for the int32 suffix array. Two results surprised me. Locate got faster as the sample got sparser, dropping from 0.0681 seconds at k = 4 to 0.0169 seconds at k = 64. And a single large block took 56.955 seconds to answer a query that 20 smaller indexes answered in 1.72 seconds.

</div>

<div class="pagebreak"></div>

## 1. Introduction and motivation

A lot of my workday starts with a simple question about a log. Did this address show up? Did this user fail a password? Is this short token from our watch list anywhere in yesterday's log? Each answer has to be exact, because a near miss sends me chasing the wrong server. What makes these questions hard is that the strings I care about are usually pieces of a line, like part of an address or part of an error code, and a normal search index built on whole words simply cannot see them.

So most of the time I fall back on a full scan. A scan always works, but it reads the whole file every time, and the next question means reading all of it again. Since logs only grow, every scan gets a little slower than the last one. The good news is that logs repeat themselves constantly. The same service name, the same month, and the same failure message show up over and over with a different address dropped in, and that kind of repetition is exactly what a compressed index is designed to take advantage of.

That is the reason LogSieve exists. I wanted to build the index once and then answer every question from it, instead of rereading the log each time. I kept the goals practical. It has to run on one normal machine with 8 to 16 GB of random access memory (RAM). The build is allowed to take a few seconds, since a log is searched far more often than it is written. Every match has to be exact, and the index has to tell me which line matched, not just how many times, because when I investigate something I read lines, not counts. Finally, it has to stay in Python so I can explain every part of it, test it, and run it again.

Those goals turned into four research questions.

Question 1. How does a Ferragina-Manzini index (FM-index) count time compare with a full scan and with a plain suffix array as the log grows?

Question 2. How much space does the compressed index save against a plain suffix array on repetitive logs, once Python's real memory use is counted?

Question 3. How does the suffix array sample rate trade locate speed for memory?

Question 4. When is one pass of Aho-Corasick over the raw text the better tool, and when does the index win, for a watch list of many patterns?

Week 14 answered those questions on prefixes of up to 50,000 lines. Week 15 is the full build. It adds a linear time suffix array builder with a radix doubling builder beside it, runs locate and the sample rate curve on longer prefixes, grows the watch list to 500 patterns, gives the Count-Min sketch its own list of heavy keys, and adds a block index for a log too big for one array. Section 2 starts with where these ideas come from, Sections 3 through 6 pin down the problem, the design, and the way I ran the tests, Section 7 shows what the runs measured, and Sections 8 and 9 are my read of what it all means.

## 2. Related work and literature review

Every index in this project gets judged against the online string algorithms I implemented earlier in the course, so that is where the literature starts. Knuth, Morris, and Pratt (1977) build a failure function so a pattern of length m is found in a text of length n in O(n + m) time after an O(m) preprocess. For each pattern position, the failure function remembers the longest proper prefix that is also a suffix, so on a mismatch the matcher jumps ahead by that amount instead of sliding over one character and starting again. Amakobe (2026, sec. 10.3) presents it as the basic fast scan. I wrote it as a pure Python loop, and that detail matters later. The naive scan and `str.find` do their skipping in C, so when Knuth-Morris-Pratt (KMP) looks slow on my PC, part of that is the interpreter, and I do not blame the 1977 algorithm for it.

Aho and Corasick (1975) take the same failure idea and stretch it from one pattern to a whole set. The patterns go into a trie, and a breadth first pass adds a failure link from each node to the longest proper suffix of its path that is also a prefix of some pattern. Output links carry the identifiers of the patterns that end at a node or at one of its failure nodes. The result is one automaton that reads the text once and reports every pattern that occurs, in O(n + total pattern length + hits) time. That is exactly the shape of a watch list, as long as I am willing to reread the log every time the list runs. It is also why Aho-Corasick is the right control for question 4. An index can be fast on each pattern and still lose to a single pass over the text if the list only runs once.

Once the same text is going to be queried over and over, the natural move is to index its suffixes. Manber and Myers (1993) introduced the suffix array and showed that binary search on it answers a substring query in O(m log n) character comparisons once the array exists. The array itself is just the start positions, sorted by the suffix that begins at each one. Two binary searches find the half open range of rows whose suffixes start with the pattern, so the count is the width of that range and the locate list is the positions inside it. Amakobe (2026, sec. 10.5) treats the suffix array as the practical full text structure of the string chapter. One way to build it is prefix doubling, where each pass sorts the suffixes by a pair of ranks covering twice as many characters as the pass before. With a comparison sort for the pairs, one pass is O(n log n) and the whole build is O(n log squared n). That was my Week 14 builder, and the measurements in section 7 show that it eats most of the build time.

Swapping the comparison sort for a counting sort inside each pass removes that extra log factor. The ranks are integers in a known range, so a stable counting sort of the pairs is O(n + R) for a rank range of size R. There are still O(log n) passes, which makes the build O(n log n). I call this builder radix doubling. It is the same algorithm as prefix doubling with a different sort underneath, and the tests check it against the comparison sort builder. In the Week 15 run I timed both on the same prefixes, so the constant factors are measured instead of assumed.

Doubling is not the only road, though. Kärkkäinen, Sanders, and Burkhardt (2006) gave a linear time construction called the skew algorithm, also known as DC3 (difference cover modulo 3). The trick is to sort only the suffixes whose start is not a multiple of three first. The algorithm names the triples that begin at those positions and recurses if the names are not unique yet, on a string with about two thirds as many positions. The remaining third, the positions that are multiples of three, is then sorted by the first character and the already known rank of the next sample. Merging the two sorted lists only needs a constant time comparison, because a mod 1 sample and a mod 0 suffix differ by one character plus a sample rank, and a mod 2 sample differs by two characters plus a sample rank. The recurrence T(n) = T(2n/3) + O(n) solves to O(n). I implemented that control flow with 0 reserved as a padding symbol smaller than every byte, and with a direct sort below a short base length. My Week 14 plan named DC3 as the replacement if doubling stayed the bottleneck, and doubling did stay the bottleneck. As Section 7 shows, though, the linear bound did not win on constants in this Python program, and doubling was faster.

The compressed indexes look at the same suffixes through a different representation. Burrows and Wheeler (1994) reorder a string so that characters with similar contexts end up next to each other. Row i of the transform holds the character just before the i-th suffix in lexicographic order. The result, the Burrows-Wheeler Transform (BWT), is still a permutation of the original and can be undone. The inverse I use is the last to first mapping, LF(i) = C[c] + rank(c, i), where c is the symbol at row i and C[c] counts the symbols strictly smaller than c. Each LF step moves to the row of the suffix that starts one character earlier, so walking it n times rebuilds the whole text. I keep that inverse so a round trip test fails loudly if the transform is ever wrong. Building the transform from a suffix array is O(n).

What makes the BWT useful for search is the result by Ferragina and Manzini (2000) that the BWT plus a rank structure supports backward search. The pattern is matched from its last character toward its first, and the search keeps a half open range of suffix array rows the whole time. Each character moves that range with one C lookup and two rank calls, and if the range ever becomes empty, the pattern is not in the text. The cost of a count depends on the pattern length times the cost of rank, not on how many hits there are. That structure is the FM-index. Locate needs a way back to text positions, and that is where a sample of the suffix array comes in. With sample rate k, the walk from a matching row to a sampled row takes at most k steps, so one occurrence costs O(k log sigma) when rank is O(log sigma), and occ occurrences cost O(occ times k log sigma). Extract uses the same walk to rebuild a slice of the text. The search path never needs extract, since the original lines are kept for display, but the tests use it.

Navarro and Mäkinen (2007) survey this whole family and place the FM-index next to the compressed suffix array and the LZ based indexes. I used that survey as a map of what not to build. A compressed suffix array would answer the same questions with a different set of samples and a different rank structure, but I stayed with the FM-index because backward search is short enough to explain on a whiteboard and because the wavelet tree was already my Week 13 structure. Ferragina, González, Navarro, and Venturini (2009) then asked what happens when the theory is actually implemented and timed, using the Pizza and Chili corpus as a shared benchmark. Their answer is the same lesson this project kept teaching me. The asymptotics do not pick the winner, the constants do, and the constants depend on the text and on the language. Gog, Beller, Moffat, and Petri (2014) describe the Succinct Data Structure Library, the engineering answer in C++, where the bit vectors and wavelet trees plug together and the constants finally look like the papers. What was missing for me was a small Python program that measures the same structure on security logs, with the scans and the suffix array right beside it, and that records the seed, the machine, and the variance. That is the gap LogSieve fills.

The rank structure I use is the wavelet tree. Grossi, Gupta, and Vitter (2003) introduced it as a way to turn rank on a large alphabet into rank on bit vectors. Amakobe (2026, sec. 12.5.2 and sec. 12.5.3) covers both the succinct bit vector and the wavelet tree. A bit vector with a rank directory answers "how many 1 bits sit before this position" in essentially constant time, with a short scan inside one block. I store the count of 1 bits at the start of every 512 bit block, which is the layout from section 12.5.2. A wavelet tree stacks those bit vectors into a balanced tree on byte values, where each node sends a symbol left or right, so a character rank walks O(log sigma) nodes and building the tree is O(n log sigma). A node whose symbols are all equal collapses into a leaf, so a run of one character does not grow a useless chain of bit vectors. The tree is shaped by byte values rather than by frequency, so the repetition in the log does not shrink it the way a compressed BWT coder would. Select is a binary search on rank. It is implemented and tested, but the FM-index hot path only uses rank.

Industry already relies on the same idea in two places I care about. Langmead, Trapnell, Pop, and Salzberg (2009) built Bowtie, a short DNA aligner, on the FM-index, because a genome is a long repetitive string and the reads are short exact or nearly exact queries. Amakobe (2026, sec. 10.7) points to genomics as an application of string indexes. A log is a different string, but the shape of the problem is the same: one long reference, lots of short queries, and a memory budget. Bowtie also shows the practical cost of locate. A count is cheap, but reporting every hit position is not, unless the suffix array is sampled densely or the hits are few, and that is why question 3 is a curve instead of a single number. Harwood (2020) describes the Elasticsearch wildcard field, which exists because people search for strings inside strings in operational data, and a normal inverted index misses a leading wildcard. I am measuring the textbook structure on that kind of text, not trying to replace a production search engine.

A second, smaller thread is the streaming summary. Cormode and Muthukrishnan (2005) introduced the Count-Min sketch, a small table of counters that never underestimates a frequency and stays within a stated error with high probability. An update touches one counter in each row, and a query returns the smallest of those counters. With width about e / epsilon and depth about ln(1 / delta), the estimate is at most the true count plus epsilon times the stream length, with probability at least 1 minus delta. Amakobe (2026, sec. 13.4.2) places the sketch in the chapter on algorithms that get one pass over data too big to keep. I use a fixed hash, Fowler-Noll-Vo (FNV-1a), with multipliers drawn from a seeded generator, so the table does not depend on Python's randomized `hash`. My Week 14 sketch had a blind spot. I only queried it on keys taken from an exact counter, which measures the error but cannot tell me which keys are heavy unless I already know the key set. Week 15 fixes that by keeping a candidate list during the stream. A key is remembered when its estimate reaches a fraction of the updates seen so far, and the list is capped. The estimate still never drops below the true count, but the list can miss a heavy key that got trimmed, and it can hold on to a key whose estimate is inflated by collisions. I measure both, as recall and as overestimate.

The logs themselves come from Loghub. Zhu, He, He, Liu, and Lyu (2023) collected system logs for log analytics research and published them on Zenodo. The OpenSSH log is the one I index, and it suits this project well. It is repetitive, it is full of the failure sentences an analyst would actually type, and its 2,000 line sample is small enough to commit, so the tests run without a download. A second Loghub system log gives the space table another real sample. I do not redistribute the big archives. Instead, `data/README.md` records the checksums and the line counts, including the off by one between Loghub's table and a line reader on files that do not end with a newline.

Put all of that together and the gap is easy to see. The compressed index literature is deep, and the C++ engineering is real, but most published timings are on general text corpora and genomes, in languages where a bit vector is a few words of memory and a rank is a handful of instructions. What I am after is a correct, rerunnable measurement of the constants on security logs, with the variance written down. Table 1 lists the bounds I am coding toward, and Section 7 shows what the program actually measured, first on the Week 14 prefixes and then in the Week 15 run.

Table 1. Complexity of the methods I compare. These are the bounds from the papers and from Amakobe, not the timings in section 7.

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

Before comparing anything, I needed the input and the output to mean the same thing for every method. The input is a log file read as bytes. Line endings are stripped, the lines are joined with a single newline, and one sentinel byte that may not occur in the file is appended. From there, a byte position turns into a line number by binary search on the line start offsets. A search returns the count of occurrences and, when locate is requested, the 1 based line number and the line text of each hit.

A pattern is an exact byte string, and matches are allowed to overlap. I define an empty pattern as one hit at every position, sentinel included, so the tests follow a single rule, and a pattern longer than the text simply returns a count of zero. A file that contains the sentinel byte is rejected at ingest, because otherwise the end marker would be ambiguous.

Six methods compete on those terms: the naive scan, Knuth-Morris-Pratt, a `str.find` loop, binary search on the suffix array, Aho-Corasick for a set of patterns, and the FM-index. The Count-Min sketch is not really a search competitor, since it estimates which addresses show up most often while the log is being read. The block index is the same FM-index cut into pieces as a fallback for space, and it has to return exactly the same positions as one index on the whole text.

The constraints come straight from the goals in Section 1. The index has to build and fit on one normal machine with 8 to 16 GB of RAM, in plain Python with numpy, so anyone can run it again and read every line. Every answer has to match the naive scan exactly. The performance goals follow from how logs are actually used. A count should not slow down as the log grows, the index should be smaller than a plain int32 suffix array, and the build should take seconds or minutes rather than hours, because a log is written once and searched many times.

Stated formally, the text T has length n over an alphabet of size sigma, and the pattern P has length m. count(P) is the number of positions i where the m bytes of T starting at i equal P, and locate(P) is the list of those positions, each mapped to its line number and line text. With those definitions, the four questions from Section 1 become measurements of count time, index bytes, locate time against the sample rate, and the total time to answer a list of patterns.

## 4. Algorithms and data structures

Week 14 spent almost all of its build time inside the suffix array, so that is where Week 15 put most of its effort, with three builders in the program instead of one. Prefix doubling stays the default for the FM-index, so the Week 14 path does not change, and the experiment times all three builders on exactly the same bytes.

Prefix doubling sorts the suffixes by a pair of ranks, and I sort each pair with `numpy.lexsort`. The ranks start out as the byte values. After each pass, a suffix's new rank is the number of distinct pairs to its left. The loop stops once every suffix has a unique rank, or after ceil(log2 n) passes, so a text without a sentinel cannot loop forever. Identical suffixes keep a deterministic order until a later pass splits them.

Radix doubling keeps the same rank update and only changes how the pairs get sorted, using two stable counting sorts, first on the second key and then on the first. One detail needed care. A suffix that runs off the end of the doubled window gets a second rank of -1 so that it sorts first, which means the keys can be negative, so I shift by the minimum key to make the counting sort indexes start at zero.

DC3 follows the skew algorithm closely. Symbols are shifted up by one so that 0 is strictly smaller than every byte, and three padding zeros sit past the end of the text. That padding is what makes a shorter suffix sort before a longer one that has it as a prefix, which matches an ordinary byte string comparison. The sample positions are the ones not divisible by three. When the length modulo three is one, the empty suffix at n joins the sample and is then skipped by the merge, which is the paper's way of keeping the sample counts aligned. Three counting passes sort the triples. If the names of those triples are unique, that order is already the sample suffix order, and if they are not, the algorithm recurses on a string about two thirds as long. Once the sample suffixes are in order, the mod 0 positions are sorted stably by their first character in the order of the following sample, and the merge compares a sample suffix with a mod 0 suffix using one or two characters and one sample rank. Texts of eight bytes or fewer go to a direct sort, where the padding arithmetic is not worth the recursion.

Everything after the suffix array carries over from Week 14. The BWT, the C table, the wavelet tree, and backward search are unchanged, so count is O(m log sigma) and locate is O(m log sigma + occ times k log sigma). The samples are stored as four int32 arrays, sorted so membership is a binary search, rather than as a Python dict.

The block index exists for the day a log is too big for one array. It cuts the text into owned ranges of `block_bytes` and indexes `overlap` extra bytes past each range. A hit only counts when its start falls inside the owned range, and the extra bytes are there so a pattern that crosses a boundary still sits inside one block's text, as long as the pattern is at most `overlap + 1` bytes. When there is more than one block, a longer pattern goes to the naive scan, while a single block that covers the whole text never needs that fallback. The tests check the block index against the scan, including a pattern that crosses a boundary and a pattern too long for the overlap.

The other new Week 15 structure is the sketch's candidate list. On each update, the sketch queries itself, and if the estimate is at least `phi` times the updates so far, it stores the key. If the list grows past `max_candidates`, the smaller estimates are dropped, with ties broken on the key bytes. `candidates()` returns the remembered keys with a fresh estimate, sorted by that estimate. The max overestimate is still measured against the exact counter, which looks at every exact key, while the recall of the exact top keys inside the candidate list does not hand the sketch the rest of the key set.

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

None of these pieces came out of nowhere, and most of them lean on earlier parts of the course. The doubling builders are sorting problems, and moving from a comparison sort to a counting sort is the same idea that separates comparison sorting from integer sorting. DC3 is divide and conquer with its cost set by a recurrence, which Appendix B works out along with the other bounds in Table 2. The rank directory and the wavelet tree are the succinct structures from Amakobe (2026, sec. 12.5.2 and sec. 12.5.3), the sketch is the randomized streaming summary from Amakobe (2026, sec. 13.4.2), and the evaluation follows the engineering method in Amakobe (2026, sec. 14.3). For anyone who wants to watch backward search move one step at a time, Appendix C walks through a small example by hand.

## 5. System architecture

Figure 1 follows a search from a Loghub file all the way to a line number. It is the same figure I used in the proposal, because the Week 15 code adds the two suffix array builders and the block index along that same path without adding a new stage.

<p class="center"><img class="figure" src="docs/figures/architecture.png" alt="LogSieve architecture diagram"></p>
<p class="caption">Figure 1. LogSieve architecture. Ingest, the index, the query facade, and the evaluation harness.</p>

The package is still called `logsieve`, and Week 15 adds three directories next to it so the new pieces have a home without breaking any Week 14 imports. `src/algorithms/` holds DC3, radix doubling, and the block index. `src/data_structures/` holds the Count-Min sketch with its candidate list. `src/utils/` holds the config loader, the timing helper, and the logging setup. `src/main.py` is a thin entry point that calls the same command line as `python -m logsieve`.

It helps to follow one question through the layers. The data layer is Loghub, and ingest normalizes the lines, appends the sentinel, and builds the line offset table. The index layer builds a suffix array, derives the BWT, builds a wavelet tree, and keeps every suffix array entry whose text position is a multiple of the sample rate, plus the last position, and then the full suffix array is dropped. When an analyst string comes in, the facade in the query layer runs backward search and then the line table, while the benchmarks either run a baseline on the same string or update the sketch. Around all of that, the evaluation layer drives both sides with a seeded workload, writes the comma separated values (CSV) files and `environment.json`, and draws the charts.

All of the settings live in `analysis/config.yaml`. It names the dataset paths, the size targets, the suffix array algorithms, the pattern lengths, the sample rates, the watch list sizes, the sketch widths, the block sizes, the seed, the trial count, and the hardware the full run is aimed at. Separately, the pipeline records the machine it actually ran on. Those two records are not the same thing, and I did not want the report to pretend they are.

Logging uses the standard library logger. A build logs the file, the line count, the byte count, and the phase times, and the experiment logs each size as it starts, so during a long run I can always see where it is.

Memory was the constraint I worried about most, and three decisions keep the system inside its budget. Every large array is a numpy int32 array rather than a Python list, which matters a lot, since a Python list of the same positions costs about nine times as much in the Week 14 space table. The full suffix array is dropped as soon as the samples exist, so what stays in memory is the wavelet, the C table, the samples, and the retained BWT. And when one index would still be too large, the block index splits the text and keeps every answer exact through the overlap rule from Section 4.

## 6. Experimental setup

I planned the experiments the way Amakobe (2026, sec. 14.3) recommends, which means I fixed the question, the competitors, the inputs, the correctness oracle, and the statistics before collecting a single number. Writing those choices down is what lets someone read the results in Section 7 and repeat them.

The oracle is the naive scan. A timing only counts after the method agrees with that scan on the workload for that prefix, because a fast wrong answer is worse than useless when I am chasing an incident. For statistics I report the mean, the sample standard deviation, the median, the minimum, the maximum, and the interquartile range, over five trials after one warmup on the full run. The garbage collector is turned off during each timed call and run once before the trials, and wall time comes from `time.perf_counter`. The seed is 5300, and both the pattern draws and the sketch multipliers use it.

The text for the full run is the OpenSSH log from Loghub, unpacked from the Zenodo archive, and the size targets are prefixes of about 1, 2, 5, 10, and 20 MB. If that file is missing, the harness falls back to the committed 2,000 line sample and records the actual byte count next to the label, so a short file never gets reported as a 20 MB prefix. The Week 14 prefixes, which this report still cites, were 2,000, 10,000, and 50,000 lines.

Two runs feed this report, and both happened on the same PC. For the Week 14 run, `results/environment.json` records the machine behind every number in this paragraph. I ran the harness on my Windows 11 PC at commit `b256467a0834afc261c2eda2dabeece74c9efb43`, and the file marks the working tree as dirty at the start of the run. The interpreter is CPython 3.14.7, the platform string is Windows-11-10.0.26200-SP0, and the processor string is "AMD64 Family 26 Model 104 Stepping 0, AuthenticAMD", with 12 logical central processing units (CPUs) and numpy 2.5.5. The file does not record a RAM total. Those prefixes stop at 50,000 lines, the seed is 5300, and each timed call was repeated five times after one warmup.

For Week 15, I ran the command from the config file, and it wrote the raw rows, the processed tables, and the charts under the results and analysis folders. That run used seed {{RESULT:seed}}, a trial count of {{RESULT:repeats}}, a warmup count of {{RESULT:warmup}}, and the log at {{RESULT:dataset_path}}. The machine is again my Windows 11 PC, with Python {{RESULT:python_version}}, {{RESULT:cpu_count}} logical CPUs, processor "{{RESULT:processor}}", and numpy {{RESULT:numpy_version}}.

The full run is driven by `analysis/config.yaml`. It times the three suffix array builders at the five size targets and then the FM-index phases. Count queries use random patterns of length 4, 8, 16, 32, and 64, plus five analyst strings and one absent string. Locate runs at sample rates 4, 8, 16, 32, and 64 on the 5 MB target, and the watch lists have 10, 50, 100, and 500 patterns on the 1 MB and 5 MB targets. The sketch uses widths 64, 256, 1024, and 4096 at depth 4 on the 20 MB target, and the block index uses block sizes of 256 KB, 1 MB, and 4 MB plus one block for the whole 5 MB prefix. To keep the run practical, I set three caps. The naive scan and KMP stop at the 5 MB target, the KMP watch lists stop at 50 patterns, and the Python list space row stops near 6 MB. Each capped case is a pure Python loop that would only time the interpreter again, and I point out each cap again where it shows up in Section 7.

Because the workload comes from a seeded generator, a rerun with seed 5300 draws the same patterns and the same sketch multipliers. Any difference between two runs is then timing noise rather than a different experiment, which is why every table puts the spread next to the median and why Section 7.3 looks at that spread directly.

## 7. Results and evaluation

I ran the experiments in two rounds, and the results read best in that order. The Week 14 run comes first, and I cite it as preliminary, followed by the Week 15 run on the same Windows 11 PC. Each timed series reports the mean, the sample standard deviation, the median, the minimum, and the maximum. After the individual tables, Sections 7.3 and 7.4 step back to look at how much the trials moved and at how the index compares with the baselines once the build cost is counted.

### 7.1 Week 14 preliminary run

The Week 14 text is the OpenSSH log, cut into three prefixes of 223,218 bytes, 1,098,049 bytes, and 5,561,038 bytes, sentinel included.

Table 3. FM-index build, five trials, Week 14. Times are seconds. The standard deviation is the sample standard deviation. IQR is the interquartile range.

| Lines | Text bytes | Mean total | standard deviation | Median total | IQR (interquartile range) | Median suffix array |
| --- | --- | --- | --- | --- | --- | --- |
| 2,000 | 223,218 | 0.178 | 0.00140 | 0.178 | 0.00173 | 0.146 |
| 10,000 | 1,098,049 | 1.130 | 0.0794 | 1.101 | 0.0811 | 0.950 |
| 50,000 | 5,561,038 | 7.948 | 0.205 | 7.855 | 0.329 | 7.106 |

Table 3 makes the bottleneck obvious, because the suffix array column is most of the total. On the largest prefix, the BWT median is only 0.0339 seconds, the wavelet median is 0.251 seconds, and the sample construction median is 0.453 seconds. Fitting log median total build time against log text bytes across the three sizes gives a slope of 1.179. That is a bit above linear, which fits a doubling sort paying an extra log factor, although three points are not enough to prove the asymptotics.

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

The wavelet stores 6.61 bits per character on that text and 6.02 bits per character on a synthetic control of the same length, even though the log uses 73 distinct bytes and the synthetic text uses only 41. The comparison that matters in practice, though, is the FM-index at 16,296,974 bytes against the int32 suffix array at 22,244,152 bytes and the Python list at 200,197,424 bytes.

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

Keep in mind that this order is the median across 13 workload patterns, and individual patterns do not always follow it. On the long slice that starts "hd[24486]", `str.find` has a median of 0.536 milliseconds while the FM-index count has 0.700 milliseconds. On "Invalid user", the naive scan (0.523 milliseconds) beats `str.find` (1.957 milliseconds). KMP comes in slowest because it is a pure Python loop over every byte, so I treat that gap as an implementation effect rather than a property of the algorithm.

<p class="center"><img class="figure" src="results/e3_latency_vs_size.png" alt="Week 14 count latency against size"></p>
<p class="caption">Figure 4. Week 14 count latency against the number of lines, for a random pattern of length 8.</p>

Speed per query only matters if the build pays for itself, so I also worked out a break even point against `str.find` from the median build and the median of medians. At 2,000 lines it is blank, because the FM-index count is slower than `str.find` there. At 10,000 lines the build pays for itself after 3,741 count queries, and at 50,000 lines after 4,237 queries.

Locate tells a different story than count. For the pattern "error", with 47 hits on the 2,000 line prefix, locate gets slower as the sample rate grows and the samples shrink. At k = 4 the median locate is 2.38 milliseconds with 892,896 bytes of samples, and at k = 64 it is 14.4 milliseconds with 55,824 bytes. Hold on to that shape, because the 5 MB curve in section 7.2 does not match it.

<p class="center"><img class="figure" src="results/e4_sample_tradeoff.png" alt="Week 14 sample rate tradeoff"></p>
<p class="caption">Figure 5. Week 14 median locate time for "error" and sample bytes against the sample rate, on the 2,000 line prefix.</p>

Watch lists are where the build cost really shows up. With many patterns on the 2,000 line prefix, repeated FM-index counts are the fastest query, but Aho-Corasick is the fastest way to answer once. At 100 patterns the Aho-Corasick median is 0.0335 seconds and the repeated FM-index counts take 0.00731 seconds, but the build median is 0.178 seconds, so for a single batch the automaton is cheaper. The 500 pattern point is in section 7.2.

<p class="center"><img class="figure" src="results/e5_many_patterns.png" alt="Week 14 watch list"></p>
<p class="caption">Figure 6. Week 14 watch list time on the 2,000 line prefix.</p>

The Count-Min sketch ran on the 50,000 line prefix, where it saw 124 distinct Internet Protocol version 4 (IPv4) addresses and 47,320 updates. The exact counter takes 13,912 bytes. A width 64, depth 4 sketch takes only 2,048 bytes, but its worst overestimate is 4,827 counts. Going to width 1,024 costs 32,768 bytes, more than the exact counter, and the worst overestimate is still 379, so on this address set the exact counter is simply the better default.

<p class="center"><img class="figure" src="results/e6_sketch_error.png" alt="Week 14 sketch error"></p>
<p class="caption">Figure 7. Week 14 Count-Min max overestimate against sketch width.</p>

### 7.2 Week 15 full run

The Week 15 run reaches much further. The 20 MB target is the shortest prefix that reaches about 20 MB, which in this run was {{RESULT:sa_doubling_20mb_actual_bytes}} bytes ({{RESULT:size_20mb_lines}} lines, status: {{RESULT:size_20mb_status}}). The 1 MB target used {{RESULT:sa_doubling_1mb_actual_bytes}} bytes.

Table 6. Suffix array build at the 1 MB and 20 MB targets. Times are seconds. The full grid, including 2, 5, and 10 MB, is `analysis/tables/sa_build.md`.

| Builder | Target | Actual bytes | Median | Mean | standard deviation | Min | Max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Doubling | 1 MB | {{RESULT:sa_doubling_1mb_actual_bytes}} | {{RESULT:s3:sa_doubling_1mb_median_s}} | {{RESULT:s3:sa_doubling_1mb_mean_s}} | {{RESULT:s3:sa_doubling_1mb_std_s}} | {{RESULT:s3:sa_doubling_1mb_min_s}} | {{RESULT:s3:sa_doubling_1mb_max_s}} |
| Radix | 1 MB | {{RESULT:sa_radix_1mb_actual_bytes}} | {{RESULT:s3:sa_radix_1mb_median_s}} | {{RESULT:s3:sa_radix_1mb_mean_s}} | {{RESULT:s3:sa_radix_1mb_std_s}} | {{RESULT:s3:sa_radix_1mb_min_s}} | {{RESULT:s3:sa_radix_1mb_max_s}} |
| DC3 | 1 MB | {{RESULT:sa_dc3_1mb_actual_bytes}} | {{RESULT:s3:sa_dc3_1mb_median_s}} | {{RESULT:s3:sa_dc3_1mb_mean_s}} | {{RESULT:s3:sa_dc3_1mb_std_s}} | {{RESULT:s3:sa_dc3_1mb_min_s}} | {{RESULT:s3:sa_dc3_1mb_max_s}} |
| Doubling | 20 MB | {{RESULT:sa_doubling_20mb_actual_bytes}} | {{RESULT:s3:sa_doubling_20mb_median_s}} | {{RESULT:s3:sa_doubling_20mb_mean_s}} | {{RESULT:s3:sa_doubling_20mb_std_s}} | {{RESULT:s3:sa_doubling_20mb_min_s}} | {{RESULT:s3:sa_doubling_20mb_max_s}} |
| Radix | 20 MB | {{RESULT:sa_radix_20mb_actual_bytes}} | {{RESULT:s3:sa_radix_20mb_median_s}} | {{RESULT:s3:sa_radix_20mb_mean_s}} | {{RESULT:s3:sa_radix_20mb_std_s}} | {{RESULT:s3:sa_radix_20mb_min_s}} | {{RESULT:s3:sa_radix_20mb_max_s}} |
| DC3 | 20 MB | {{RESULT:sa_dc3_20mb_actual_bytes}} | {{RESULT:s3:sa_dc3_20mb_median_s}} | {{RESULT:s3:sa_dc3_20mb_mean_s}} | {{RESULT:s3:sa_dc3_20mb_std_s}} | {{RESULT:s3:sa_dc3_20mb_min_s}} | {{RESULT:s3:sa_dc3_20mb_max_s}} |

The log log slope of median build time against text bytes is {{RESULT:sa_doubling_loglog_slope}} for doubling, {{RESULT:sa_radix_loglog_slope}} for radix, and {{RESULT:sa_dc3_loglog_slope}} for DC3, and the FM-index total, which still uses doubling inside, has slope {{RESULT:fm_loglog_slope}}. A slope near 1 is linear, and a slope near 1.2 matches the Week 14 doubling fit. What matters most for the rest of the report is the plain ranking, and doubling is the fastest of the three builders at 20 MB.

{{RESULT:chart:e1_sa_build_time}}
<p class="caption">Figure 8. Median suffix array build time against text bytes. Error bars are the sample standard deviation. The chart file is `analysis/charts/e1_sa_build_time.png`.</p>

{{RESULT:chart:e1_fm_phases}}
<p class="caption">Figure 9. FM-index build time by phase. The suffix array phase is still most of the build.</p>

Space is where the compressed index earns its name. At the 20 MB target, the text is {{RESULT:space_20mb_text_bytes}} bytes, the int32 suffix array is {{RESULT:space_20mb_sa_numpy_bytes}} bytes, the Python list is {{RESULT:space_20mb_sa_python_bytes}}, the FM-index is {{RESULT:space_20mb_fm_bytes}} bytes, and the wavelet uses {{RESULT:space_20mb_bits_per_char}} bits per character. I only measure the Python list when the text is at most about 6 MB, because the point of that row is the object overhead, and the Week 14 row already shows it at 5.5 MB. A cell that says "not measured" means the cap skipped it.

{{RESULT:chart:e2_space}}
<p class="caption">Figure 10. Space of the text, the int32 suffix array, and the FM-index across the Week 15 prefixes.</p>

Table 7 shows count time at 20 MB for the focus pattern. I report it in microseconds so a small standard deviation does not get rounded to 0.000000 seconds. The naive scan and KMP stop at the 5 MB cap, because a pure Python scan of every pattern at 20 MB would dominate the run without changing the comparison. Figure 11 still shows how every timed method scales, including those scans on the smaller prefixes.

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

The locate curve is where Week 15 surprised me. It uses the pattern "{{RESULT:locate_pattern}}" with {{RESULT:locate_hits}} hits, on {{RESULT:locate_text_bytes}} bytes (label {{RESULT:locate_label}}). The timer calls locate only, since the index for each k is already built, and the warmup call is left out. At k = 4 the median is {{RESULT:locate_k4_median_s}} (mean {{RESULT:locate_k4_mean_s}}, standard deviation {{RESULT:locate_k4_std_s}}, min {{RESULT:locate_k4_min_s}}, max {{RESULT:locate_k4_max_s}}) with {{RESULT:locate_k4_sample_bytes}} bytes of samples. At k = 64 the median is {{RESULT:locate_k64_median_s}} (standard deviation {{RESULT:locate_k64_std_s}}) with {{RESULT:locate_k64_sample_bytes}} bytes of samples. So at 5 MB, locate got faster as k grew, which is the opposite of the Week 14 curve. I did not expect that, and I have not isolated the cause.

{{RESULT:chart:e4_sample_tradeoff}}
<p class="caption">Figure 13. Locate time and sample bytes against the sample rate k.</p>

The watch list of 500 patterns on the 5 MB label shows the build tradeoff at full size. The Aho-Corasick median is {{RESULT:watch_5mb_aho_500_median_s}} (standard deviation {{RESULT:watch_5mb_aho_500_std_s}}), and the repeated FM-index median is {{RESULT:watch_5mb_fm_500_median_s}} (standard deviation {{RESULT:watch_5mb_fm_500_std_s}}). KMP is capped at 50 patterns in the full config, because 500 pure Python scans of a multi megabyte text would only time the interpreter again, so its 50 pattern median on that label is {{RESULT:watch_5mb_kmp_50_median_s}} (standard deviation {{RESULT:watch_5mb_kmp_50_std_s}}). Figure 14 shows that 5 MB list only.

{{RESULT:chart:e5_watch}}
<p class="caption">Figure 14. Watch list time against the number of patterns on the 5 MB prefix.</p>

The sketch ran on label {{RESULT:sketch_label}}, where it saw {{RESULT:sketch_distinct}} distinct addresses and {{RESULT:sketch_updates}} updates, against an exact counter of {{RESULT:sketch_exact_bytes}} bytes. At width 64, the max overestimate is {{RESULT:sketch_w64_max_overestimate}}, the mean overestimate is {{RESULT:sketch_w64_mean_overestimate}}, and the table is {{RESULT:sketch_w64_bytes}} bytes, yet the candidate list still recalls {{RESULT:sketch_w64_recall}} of the exact top {{RESULT:sketch_top_k}} keys ({{RESULT:sketch_w64_candidates}} keys remembered). At width 1024 the max overestimate drops to {{RESULT:sketch_w1024_max_overestimate}} and the recall is {{RESULT:sketch_w1024_recall}}.

{{RESULT:chart:e6_sketch}}
<p class="caption">Figure 15. Count-Min max overestimate and top key recall against sketch width.</p>

The block index gave the strangest result of the run. On label {{RESULT:block_label}} the text is {{RESULT:block_text_bytes}} bytes, with overlap {{RESULT:block_overlap}}. I timed the count query rather than the build, and count locates every hit so that a copy sitting in the overlap of the next block is not counted twice. With one block, that means locating every "Failed password" hit in the whole prefix, and that query took {{RESULT:block_single_query_median_s}}. Split into {{RESULT:block_small_blocks}} indexes of {{RESULT:block_small_bytes}} bytes each, the same query took {{RESULT:block_small_query_median_s}}. I come back to that gap in section 8. On the build side, the small split median was {{RESULT:block_small_build_median_s}} (standard deviation {{RESULT:block_small_build_std_s}}), and the single block median was {{RESULT:block_single_build_median_s}} (standard deviation {{RESULT:block_single_build_std_s}}).

{{RESULT:chart:e8_blocks}}
<p class="caption">Figure 16. Block index build time and query time against block size. The rightmost point is one block for the whole prefix.</p>

### 7.3 Run to run spread

Medians are useful, but they hide how much the five trials moved, and I wanted to see that directly. Figure 17 divides the sample standard deviation of each suffix array build by its mean, and Table 8 lists the same values. Across the fifteen builder and size pairs, that coefficient of variation runs from {{RESULT:cv_min_pct}} percent to {{RESULT:cv_max_pct}} percent of the mean. The spread is widest on the 1 MB target, where doubling moved {{RESULT:cv_doubling_1mb_pct}} percent and DC3 moved {{RESULT:cv_dc3_1mb_pct}} percent, and it generally shrinks on the larger prefixes, with doubling at {{RESULT:cv_doubling_20mb_pct}} percent on the 20 MB target. That makes sense to me, since a build that takes a second or two is more exposed to whatever else the PC happens to be doing in that moment.

{{RESULT:chart:e9_build_variance}}
<p class="caption">Figure 17. Coefficient of variation of the suffix array build, by builder and size target. The chart file is `analysis/charts/e9_build_variance.png`.</p>

Table 8. Mean, sample standard deviation, and coefficient of variation of each suffix array build, five trials.

{{RESULT:table:build_variance}}

What never changed was the ordering of the builders. At every size, the gap between doubling and the next builder is several standard deviations wide, so five trials are plenty for that claim. They are not enough to separate two methods whose times sit within a few microseconds of each other, which is why the count comparisons in this report lean on the median rather than the mean.

### 7.4 Comparison with the baselines

Count time on its own flatters the index, because it ignores what the build cost. To account for that, Table 9 divides the median FM-index build time at each size by the time the index saves on each query, which is the workload median of the baseline minus the workload median of the FM-index. The result is the number of count queries it takes before building the index was worth it. Every input to that division is a median from Section 7.2, so the table adds arithmetic, not new measurements.

Table 9. Break even query counts for the FM-index build against `str.find` and the naive scan. The naive scan stops at the 5 MB cap.

{{RESULT:table:breakeven}}

Against `str.find`, the build pays for itself after {{RESULT:breakeven_find_1mb_queries}} queries at 1 MB and {{RESULT:breakeven_find_20mb_queries}} queries at 20 MB. That number stays in the thousands at every size instead of growing with the log, because the build and the scan both grow roughly in step with the text while the FM-index count does not. Against the naive scan the payoff comes much sooner, after {{RESULT:breakeven_naive_5mb_queries}} queries at 5 MB. Thinking about my own job, that means the index is worth building for a log that gets searched thousands of times, like a shared log that many people or many scheduled checks query, and it is not worth building to answer one question.

{{RESULT:chart:e11_breakeven}}
<p class="caption">Figure 18. Count queries needed to repay the FM-index build, against text bytes. The chart file is `analysis/charts/e11_breakeven.png`.</p>

Figure 19 puts every count method side by side at the 5 MB target, the largest prefix where all five ran. The suffix array is fastest, the FM-index comes next, and `str.find`, the naive scan, and KMP follow in that order at the workload median, which is the same order as the Week 14 median in Table 5. The focus pattern bars, with their error bars, show the same ranking, so the order at this size does not hinge on one lucky pattern.

{{RESULT:chart:e10_count_methods}}
<p class="caption">Figure 19. Count time by method at the 5 MB prefix, focus pattern median with the sample standard deviation as the error bar, beside the workload median. The chart file is `analysis/charts/e10_count_methods.png`.</p>

## 8. Discussion

The biggest lesson of the project is that the language decided more than the bounds did. Doubling sorts its pairs with numpy, so the heavy work happens in C, while radix doubling and DC3 do their counting in Python loops. That is why doubling's median of 32.932 seconds at 20 MB beat radix at 88.967 seconds and DC3 at 115.8 seconds, even though DC3 is the linear algorithm on paper. Space pulls in the other direction. The FM-index is 59,386,947 bytes at 20 MB, against 80,000,012 bytes for the int32 suffix array, which is the compression I was after, but the smaller index is also the slower count, at 138 microseconds against 12 microseconds. The watch list makes the same point once the index exists. Repeated FM-index counts of 500 patterns took 0.0458 seconds while one Aho-Corasick pass took 1.228 seconds, so the index wins on the query, and the automaton is what I want when I have not paid for the build.

A few details sit behind those numbers. The suffix array is still most of the build. On the Week 14 prefix it took 7.106 of the 7.855 seconds of the FM-index build, so whichever builder I pick is the build I pay for. Memory in Python is also a separate bill from the bit count in the paper. An int32 suffix array costs 4 bytes per position, while the same positions stored as a Python list came to 200,197,424 bytes on that prefix. That is why I stopped measuring the list near 6 MB and why the 20 MB row says "not measured". I also keep the raw BWT array, because locate reads the current character from it.

The block numbers come from that same count, which locates every hit. One block walks every "Failed password" hit in the {{RESULT:block_text_bytes}} byte prefix and took {{RESULT:block_single_query_median_s}}, while {{RESULT:block_small_blocks}} smaller indexes did the same work in {{RESULT:block_small_query_median_s}}. I expected some difference, since rank on a big wavelet is slower than rank on a small one, but nothing close to a gap this large.

The sketch has a tradeoff of its own. On the {{RESULT:sketch_label}} prefix it saw {{RESULT:sketch_updates}} updates, and the worst overestimate at width 64 is {{RESULT:sketch_w64_max_overestimate}} counts, about {{RESULT:sketch_over_pct}} of those updates. The table behind that estimate is only {{RESULT:sketch_w64_bytes}} bytes, set against an exact counter of {{RESULT:sketch_exact_bytes}} bytes, and it still recalled {{RESULT:sketch_w64_recall}} of the heavy keys.

### 8.1 Strengths

The strongest result is the one I built the project for. Once the index exists, a count costs microseconds whether the prefix is 1 MB or 20 MB, while `str.find` keeps growing with the text, and the FM-index is smaller than the int32 suffix array at every size. The second strength is that the numbers can be trusted as far as they go. Every timing was kept only after the method agreed with the naive scan, the workload is seeded, the machine is recorded next to the results, and one command rebuilds every table, chart, and page from the saved run. The third is coverage. Three builders, five count methods, a watch list, a sketch, and a block index were all measured on the same bytes, so the comparisons in Section 7.4 are like for like.

### 8.2 Weaknesses

Some results broke the story I was hoping to tell, and I am keeping every one of them. The clearest one from Week 15 is the linear time builder. DC3 was the slowest of the three builders at every size target, the opposite of what its bound promises, for the reason this discussion opened with. The rest go back to Week 14.

KMP is the slowest count in Table 5, even slower than the naive scan, but the algorithm is not to blame. The naive scan and `str.find` skip in C, while KMP walks every byte in Python.

The median order is also not every pattern's order. `str.find` beats the FM-index on the long slice that starts "hd[24486]", and the naive scan beats `str.find` on "Invalid user". Any single headline number is the median across the workload, and the per pattern rows are in the CSV files.

I also hoped the wavelet would shrink on the repetitive log the way a compressed coder would, and it did not. It stores 6.61 bits per character on the log and 6.02 on a random control with a smaller alphabet, because the tree follows byte values. Repetition that a move to front coder would eat up still costs a bit in this tree.

A wide sketch can also be larger than the exact counter and still overestimate. Width 1024 took 32,768 bytes against an exact counter of 13,912 bytes, with a worst overestimate of 379, so on this address set the exact counter is the better default.

Finally, locate on a rare pattern turned out to be a different question from count. The Week 14 locate curve gets slower as the sample gets sparser, but the Week 15 curve at 5 MB went the other way. I checked the timer, and it calls locate only, but I still have not isolated the cause.

### 8.3 Limitations and threats to validity

Amakobe (2026, sec. 15.5) lays out the main threats to an experiment like this one, and each has a concrete form here. For internal validity, the collector is off during timed calls and there is a warmup, but the CPU frequency is not pinned and the file cache is warm after the first build. External validity stops at one PC, one family of logs, and prefixes that end where the config ends. For construct validity, count latency is not locate latency, and space in bytes is not space in theoretical bits. For conclusion validity, five trials show the spread but cannot support a fine claim about two methods whose times sit within a few microseconds, which is why I lean on the median and the standard deviation, so one slow trial does not get to write the sentence.

The scope has limits of its own, too. The index only supports exact matching, so a pattern with a typo or a wildcard is outside what it can answer. It is also static, which means a log that is still growing has to be rebuilt to include its new lines. And the largest prefix is 20 MB, small next to a production log, so the scaling claims here are about the trend across these five sizes and not a promise about much larger files.

### 8.4 Future work

If I had more time, I would try three things, in this order. First, suffix array induced sorting (SA-IS) is the next builder I would test against doubling. Second, a Huffman shaped wavelet would finally let the repetition in the log shrink the index. Third, a run with a pinned CPU and a cold file cache would tighten the spread in Section 7.3. None of them is needed to answer the four questions, but each would sharpen the answers.

Putting this in front of real analysts would take more than speed. The index would need to be saved to disk per file or per day, updated while a log is still being written, searchable across many files at once, and protected by access control, because it holds the same sensitive lines as the log it was built from.

## 9. Conclusion

So what did the four questions come down to? The first asked whether the suffix array stays the fastest count as the log grows, and it does, at 12 microseconds on the 20 MB prefix, with the FM-index at 138 microseconds and str.find at 8,700 microseconds (0.0087 seconds). The second asked whether the FM-index saves space, and it does, 59,386,947 bytes against 80,000,012 for the int32 suffix array, with the slower count as the price. The third asked whether locate gets slower as k grows. I expected it to, because it did on the 2,000 line prefix, but at 5 MB it fell from 0.0681 seconds at k = 4 to 0.0169 seconds at k = 64, and I have not isolated the cause. The fourth was the watch list, where the FM-index query of 500 patterns (0.0458 seconds) beat one Aho-Corasick pass (1.228 seconds). The index wins when the text will be searched again, and the automaton wins when I only need to walk the log once.

Taken together, the project answered the question I started with. Building the index once is worth it for a log that will be searched many times, the compressed index really is smaller, and the constants, not the bounds, decided the rest. The lessons I am taking back to my own work are to measure before trusting an asymptotic bound, to write the variance down next to every median, and to keep the results that did not go the way I expected, because those taught me the most about how the code actually runs.

## References

The BibTeX entries for every reference below are in `docs/references.bib`.

Aho, Alfred V., and Margaret J. Corasick. 1975. "Efficient String Matching: An Aid to Bibliographic Search." Communications of the ACM 18 (6): 333 to 340. https://doi.org/10.1145/360825.360855

Amakobe, Moody. 2026. Advanced Computational Algorithms: Concepts, Complexity, and Applied Projects. 2nd ed. Global Data Science Institute.

Burrows, Michael, and David J. Wheeler. 1994. "A Block-sorting Lossless Data Compression Algorithm." SRC Research Report 124. Digital Equipment Corporation, Systems Research Center, Palo Alto, CA. https://www.cl.cam.ac.uk/teaching/0304/DSAlgs/SRC-124.pdf

Cormode, Graham, and S. Muthukrishnan. 2005. "An Improved Data Stream Summary: The Count-Min Sketch and Its Applications." Journal of Algorithms 55 (1): 58 to 75. https://doi.org/10.1016/j.jalgor.2003.12.001

Ferragina, Paolo, Rodrigo González, Gonzalo Navarro, and Rossano Venturini. 2009. "Compressed Text Indexes: From Theory to Practice." ACM Journal of Experimental Algorithmics 13. https://doi.org/10.1145/1412228.1455268

Ferragina, Paolo, and Giovanni Manzini. 2000. "Opportunistic Data Structures with Applications." In Proceedings of the 41st Annual Symposium on Foundations of Computer Science, 390 to 398. IEEE. https://doi.org/10.1109/SFCS.2000.892127

Gog, Simon, Timo Beller, Alistair Moffat, and Matthias Petri. 2014. "From Theory to Practice: Plug and Play with Succinct Data Structures." In Experimental Algorithms (SEA 2014), Lecture Notes in Computer Science 8504, 326 to 337. Springer. https://doi.org/10.1007/978-3-319-07959-2_28

Grossi, Roberto, Ankur Gupta, and Jeffrey Scott Vitter. 2003. "High-Order Entropy-Compressed Text Indexes." In Proceedings of the Fourteenth Annual ACM-SIAM Symposium on Discrete Algorithms, 841 to 850. Society for Industrial and Applied Mathematics.

Harwood, Mark. 2020. "Find Strings Within Strings Faster with the New Elasticsearch Wildcard Field." Elastic Blog, 18 August 2020. https://www.elastic.co/blog/find-strings-within-strings-faster-with-the-new-elasticsearch-wildcard-field

Kärkkäinen, Juha, Peter Sanders, and Stefan Burkhardt. 2006. "Linear Work Suffix Array Construction." Journal of the ACM 53 (6): 918 to 936. https://doi.org/10.1145/1217856.1217858

Knuth, Donald E., James H. Morris, Jr., and Vaughan R. Pratt. 1977. "Fast Pattern Matching in Strings." SIAM Journal on Computing 6 (2): 323 to 350. https://doi.org/10.1137/0206024

Langmead, Ben, Cole Trapnell, Mihai Pop, and Steven L. Salzberg. 2009. "Ultrafast and Memory-Efficient Alignment of Short DNA Sequences to the Human Genome." Genome Biology 10 (3): R25. https://doi.org/10.1186/gb-2009-10-3-r25

Manber, Udi, and Gene Myers. 1993. "Suffix Arrays: A New Method for On-Line String Searches." SIAM Journal on Computing 22 (5): 935 to 948. https://doi.org/10.1137/0222058

Navarro, Gonzalo, and Veli Mäkinen. 2007. "Compressed Full-Text Indexes." ACM Computing Surveys 39 (1): Article 2. https://doi.org/10.1145/1216370.1216372

Zhu, Jieming, Shilin He, Pinjia He, Jinyang Liu, and Michael R. Lyu. 2023. "Loghub: A Large Collection of System Log Datasets for AI-driven Log Analytics." In 2023 IEEE 34th International Symposium on Software Reliability Engineering, 355 to 366. IEEE. https://doi.org/10.1109/ISSRE59848.2023.00071

## Appendix A. Additional tables

These are the processed tables the Week 15 run saved under `analysis/tables`, copied here so every number behind the figures in Section 7 sits in one place. Times are seconds unless a column says otherwise, and each row is five trials after one warmup with seed 5300.

Table A1. Suffix array build time by builder and size target.

{{RESULT:table:sa_build}}

Table A2. FM-index build time by phase and size target.

{{RESULT:table:fm_phases}}

Table A3. Count time for the focus pattern by method and size target, with the workload median in the last column.

{{RESULT:table:count_latency}}

Table A4. Space by size target. Python list rows above the cap of about 6 MB are not measured.

{{RESULT:table:space}}

Table A5. Locate time against the sample rate k on the 5 MB target.

{{RESULT:table:sample_rate}}

Table A6. Count-Min sketch on the 20 MB target, depth 4.

{{RESULT:table:sketch}}

Table A7. Block index on the 5 MB target, overlap 128 bytes.

{{RESULT:table:blocks}}

## Appendix B. Derivations

B.1 The DC3 recurrence. One level of DC3 sorts the sample positions, which are about two thirds of the text, by recursing on a string of that length, and then does linear work to name triples, sort the remaining third, and merge. With c standing for the constant in that linear work, the cost is T(n) = T(2n/3) + cn. Unrolling the recurrence gives cn times the sum 1 + 2/3 + (2/3)^2 + and so on, and that geometric series adds up to at most 3. So T(n) is at most 3cn, which is O(n).

B.2 The doubling bounds. After pass j, every suffix is ranked by its first 2^j characters. Once 2^j reaches n, every rank is distinct, so the loop runs at most ceil(log2 n) passes. A comparison sort of n rank pairs is O(n log n) per pass, which makes the whole build O(n log squared n). A stable counting sort of the same pairs is O(n + R), where the rank range R is at most n plus one, so each pass is O(n) and the build is O(n log n). That is the only difference between prefix doubling and radix doubling.

B.3 Why backward search is correct. Suppose the rows from sp up to but not including ep are exactly the suffixes that start with the last part of the pattern, X. The suffixes that start with cX are the suffixes that start with c and whose next suffix starts with X. The LF map keeps the relative order of rows that share a character, so those rows begin at C[c] plus the number of c symbols in the BWT before row sp, and end at C[c] plus the number of c symbols before row ep. That is one C lookup and two rank calls per character, so a pattern of length m costs O(m log sigma) with a wavelet rank, and the count is ep minus sp at the end, however many hits there are.

B.4 The locate bound. The samples keep every suffix array entry whose text position is a multiple of k, plus the last position. One LF step moves from the row of a suffix to the row of the suffix that starts one character earlier. Walking left from any position reaches a multiple of k within k minus 1 steps, so one hit costs at most k rank calls, which is O(k log sigma), and occ hits cost O(occ times k log sigma). That is the bound the sample rate experiment tests.

B.5 The Count-Min guarantee. Take width w = ceil(e / epsilon) and depth d = ceil(ln(1 / delta)), with N updates in the stream. In one row, the counter for a key holds its true count plus the counts of the other keys that hash to the same cell. The expected extra amount is at most N / w, which is at most epsilon N / e. By Markov's inequality, the chance that the extra amount in one row exceeds epsilon N is at most 1 / e. The rows use independent hash multipliers, so the chance that every row exceeds it is at most e^(negative d), which is at most delta. The minimum across rows therefore stays within epsilon N of the true count with probability at least 1 minus delta, and it can never fall below the true count, because every counter only adds.

## Appendix C. Worked example of backward search

Take the text "banana#", where # stands in for the sentinel and sorts before every letter. Sorting the seven suffixes gives the suffix array 6, 5, 3, 1, 0, 4, 2, which is the order #, a#, ana#, anana#, banana#, na#, nana#. The BWT takes the character just before each of those suffixes, which spells "annb#aa". The C table counts the symbols smaller than each character, so C[#] is 0, C[a] is 1, C[b] is 4, and C[n] is 5.

Now count the pattern "ana" from the right. The last character is a, so the starting range is every row that begins with a, rows 1 up to 4. The next character to the left is n. The new start is C[n] plus the number of n symbols in the BWT before row 1, which is 5 plus 0, and the new end is C[n] plus the number of n symbols before row 4, which is 5 plus 2. The range is rows 5 up to 7, the suffixes na# and nana#. The last step is a again. The start becomes C[a] plus the number of a symbols before row 5, which is 1 plus 1, and the end becomes C[a] plus the number of a symbols before row 7, which is 1 plus 3. The final range is rows 2 up to 4, so the count is 2. Rows 2 and 3 hold the suffix array entries 3 and 1, and those are exactly the two places "ana" starts in "banana". The search never looked at the text itself, only at the BWT, the C table, and rank.

## Appendix D. Reproducing the results

Everything in this report can be rebuilt on a Windows PC from the repository root in PowerShell. These are the commands I use, one per line.

python -m venv .venv

./.venv/Scripts/python.exe -m pip install -r requirements.txt

./.venv/Scripts/python.exe -m pip install -e .

./.venv/Scripts/python.exe -m pytest -v

./.venv/Scripts/python.exe scripts/download_data.py

./.venv/Scripts/python.exe scripts/run_week15.py

The last command reruns the full measurement, which takes a while at 20 MB. To rebuild only the summary, this PDF, and the slides from the saved numbers, without timing anything again, run ./.venv/Scripts/python.exe scripts/run_week15.py --publish-only instead. A different machine will give different seconds, so a rerun should be compared on its own medians and spread, not against the exact values printed here.
