# LogSieve

LogSieve is a compressed full text index for security log search. I built it for CSC 5300, Advanced Algorithms, with Dr. Moody Amakobe at Concordia University Texas. The repository root is the final project folder.

The index is a Ferragina-Manzini index (FM-index). It stores the Burrows-Wheeler Transform (BWT) of the log in a wavelet tree so a count query is a short backward search, and it keeps a sampled suffix array so a locate query can walk back to a text position. Week 15 adds two more suffix array builders next to the Week 14 prefix doubling sort: a radix doubling sort and the linear time DC3 (skew) algorithm. A block index splits a long text into several FM-indexes when one index is too big. I compare counts with a plain suffix array, with Knuth-Morris-Pratt (KMP), with Aho-Corasick for a watch list of many patterns, and with a naive scan. A Count-Min sketch estimates which addresses show up most often and keeps a candidate list of the heavy ones. That sketch is not on the search path.

The Week 14 launch is the proposal, the first prototype, and the first benchmark. Week 15 is this full implementation, the tests, and the measurement pipeline. Week 16 is the final writeup and the demo. The public repository is https://github.com/ovasquez-devenv/csc5300-capstone-compressed-log-search. The proposal is `docs/proposal.pdf`. The Week 15 draft report is `docs/final_report_draft.pdf`, and its source is `docs/final_report_draft.md`. The license is MIT, so the instructor can clone the repository and run it.

## Install

I run this on my Windows 11 PC with Python 3.14.7, the regular python.org interpreter. You need Python 3.11 or newer. From the repository root in PowerShell, I make a virtual environment and call that interpreter by path. That avoids the execution policy check that `Activate.ps1` runs into.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -e .
```

The same `.\.venv\Scripts\python.exe -m` prefix works for pytest, the command line, and the notebook. The Week 15 report PDF uses matplotlib. The slides are written as a zip of Office XML. Neither step needs python-pptx.

On macOS or Linux, from the repository root:

```bash
python -m pip install -r requirements.txt
python -m pip install -e .
```

## Run

Build an index and then search it. The index is pickled under `.logsieve/`, which git ignores. The default suffix array is prefix doubling. `--sa-algorithm` can be `doubling`, `radix`, or `dc3`.

```powershell
.\.venv\Scripts\python.exe -m logsieve build data\sample\OpenSSH_2k.log
.\.venv\Scripts\python.exe -m logsieve search "Failed password"
.\.venv\Scripts\python.exe -m logsieve --verbose search "Invalid user"
.\.venv\Scripts\python.exe -m logsieve build data\sample\OpenSSH_2k.log --sa-algorithm dc3
```

`python src\main.py` calls the same command line.

```powershell
.\.venv\Scripts\python.exe src\main.py build data\sample\OpenSSH_2k.log
```

`examples\quick_demo.py` builds the OpenSSH sample and runs five queries: "Failed password", "Invalid user", "authentication failure", an address from that file, and "Accepted".

```powershell
.\.venv\Scripts\python.exe examples\quick_demo.py
```

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

That run is the fast set: the Week 14 unit tests plus `tests\test_correctness.py`, `tests\test_edge_cases.py`, and the small cases in `tests\test_performance.py`. Counts are checked against a direct scan. The three suffix array builders are checked against a direct sort.

The heavy cases are marked so the default run stays short.

```powershell
.\.venv\Scripts\python.exe -m pytest -v -m "stress or slow" -o addopts=
```

`stress` is a longer random suffix array check. `slow` is the smoke scale of the Week 15 pipeline, including the PDF and the slides, written to a temporary directory.

## Week 14 benchmark

The Week 14 harness times builds and count queries, records space, and writes charts. The default sizes are prefixes of 2,000, 10,000, and 50,000 lines. It repeats each timed call 5 times after one warmup, with the garbage collector turned off during the timed section. The seed is 5300. Every count is checked against the naive scan before a timing is kept.

```powershell
.\.venv\Scripts\python.exe -m logsieve bench
```

`--quick` is a small smoke test of the same code. Pass `--out` (or `--output-dir`) to write somewhere other than `results\`. If `data\raw\SSH.tar.gz` is already there and `data\raw\SSH.log` is not, the bench unpacks the archive itself. If neither file is present it uses the committed 2,000 line sample.

The Week 14 numbers in this repository are from my Windows 11 PC, hostname ODIS_LLC, recorded in `results\environment.json`: CPython 3.14.7, 12 logical CPUs, processor string "AMD64 Family 26 Model 104 Stepping 0, AuthenticAMD", numpy 2.5.5. That file does not record a RAM total. On that run the 50,000 line OpenSSH prefix builds in a median of 7.855 seconds (mean 7.948 seconds, standard deviation 0.205 seconds, interquartile range 0.329 seconds). An FM-index count on that prefix is faster than the scans at the median across patterns, and slower than suffix array binary search. The tables are in `analysis\week14_report.md` and in `docs\proposal.pdf`.

## Week 15 measurement

One command regenerates the raw rows, the processed tables, the charts, `results\summary.md`, the report PDF, and the slides. The report source `docs\final_report_draft.md` keeps the `{{RESULT:...}}` tokens so the PDF can be rebuilt. The command fills those tokens from the run. It does not invent a number for a size it did not measure.

The PDF is drawn with matplotlib. The slides are a zip of Office XML written by the standard library. Publishing does not import python-pptx.

Download the OpenSSH log first if you want the 1 MB to 20 MB prefixes. The checksums are in `data\README.md`.

```powershell
.\.venv\Scripts\python.exe scripts\download_data.py
.\.venv\Scripts\python.exe scripts\run_week15.py
```

The config is `analysis\config.yaml`. It sets the dataset paths, the size targets (about 1, 2, 5, 10, and 20 MB), the three suffix array builders, the pattern lengths, the sample rates, the watch list sizes through 500 patterns, the sketch widths, the block sizes, the seed (5300), five trials after one warmup, and the hardware this run is aimed at. The pipeline also writes the machine it actually used to `results\raw\environment.json`.

A short check of the same code, on a few kilobytes instead of 20 MB:

```powershell
.\.venv\Scripts\python.exe scripts\run_week15.py --scale smoke
```

Do not treat the smoke numbers as the measurement. The full command is the one that fills the 20 MB cells.

If `results\raw\metrics.json` and `analysis\charts` are already written, this command only fills the summary, the PDF, and the slides. It does not time anything again.

```powershell
.\.venv\Scripts\python.exe scripts\run_week15.py --publish-only
```

The full measurement times doubling, radix, and DC3 at five sizes, five trials plus one warmup, then the FM-index phases, the count queries, the sample rate curve, the watch list, the sketch, and the block index. At 5,561,038 bytes the Week 14 FM-index build median is 7.855 seconds, and the suffix array is 7.106 seconds of that. Most of a fresh full run is the suffix array comparison at 10 MB and 20 MB. I expect about 40 to 70 minutes on this PC when `data\raw\SSH.log` is present. If that file is missing, the command uses the 2,000 line sample, finishes much faster, and the size labels record the real byte count instead of pretending the prefix was 20 MB. The run writes nine charts. There is no `e7` file. The block chart is `e8_blocks.png`. Nine figures is the set the assignment asked for (at least six to eight).

Outputs:

- `results\raw\trials.csv`, `environment.json`, `metrics.json`
- `results\processed\` and `analysis\tables\` (CSV and Markdown, with mean, sample standard deviation, median, minimum, and maximum)
- `analysis\charts\` (the PNG figures)
- `results\summary.md`
- `docs\final_report_draft.pdf`
- `slides\draft_presentation.pptx`

`analysis\experiments.ipynb` loads the Week 14 CSVs and, after the command above, the Week 15 tables and charts. It does not rerun the benchmark unless you set the flag at the top.

## Data

Sample files and checksums are described in `data\README.md`.

```powershell
.\.venv\Scripts\python.exe scripts\download_data.py
```

## Layout

`src\logsieve\` is the package. `src\algorithms\` holds DC3, radix doubling, and the block index. `src\data_structures\` holds the sketch that keeps a candidate list. `src\utils\` holds config, timing, and logging. `src\main.py` is the thin entry point. `docs\final_report_draft.md` is the source of the draft PDF. `slides\draft_presentation.pptx` is built by `src\logsieve\publish.py`. `analysis\config.yaml` is the experiment config. `analysis\week14_report.md` is the Week 14 technical report.

The code is formatted with Black and isort. Public functions use type hints and docstrings.

## AI disclosure

I used AI to help me format this documentation.
