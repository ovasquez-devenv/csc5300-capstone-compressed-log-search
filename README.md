# LogSieve

LogSieve is a compressed full text index for security log search. I built it for CSC 5300, Advanced Algorithms, with Dr. Moody Amakobe at Concordia University Texas. The repository root is the final project folder.

The index is a Ferragina-Manzini index (FM-index). It stores the Burrows-Wheeler Transform (BWT) of the log in a wavelet tree so a count query is a short backward search, and it keeps a sampled suffix array so a locate query can walk back to a text position. Week 15 adds two more suffix array builders next to the Week 14 prefix doubling sort: a radix doubling sort and the linear time DC3 (difference cover modulo 3, the skew algorithm). A block index splits a long text into several FM-indexes when one index is too big. I compare counts with a plain suffix array, with Knuth-Morris-Pratt (KMP), with Aho-Corasick for a watch list of many patterns, and with a naive scan. A Count-Min sketch estimates which addresses show up most often and keeps a candidate list of the heavy ones. That sketch is not on the search path.

The Week 14 launch is the proposal, the first prototype, and the first benchmark. Week 15 is the full implementation, the tests, and the measurement pipeline. The final submission is the polished report, the final slides, and the recorded talk. The public repository is https://github.com/ovasquez-devenv/csc5300-capstone-compressed-log-search. The license is MIT, so the instructor can clone the repository and run it.

## Final submission

- `docs/final_report.pdf` is the final technical report. Its source is `docs/final_report.md`, and the BibTeX references are in `docs/references.bib`.
- `slides/final_presentation.pptx` is the final deck, 15 slides plus a Questions slide.
- `results/` holds the raw rows (`results/raw/`), the processed CSV and Markdown tables (`results/processed/`), twelve plots (`results/plots/`), and the interpretation in `results/summary.md`.
- `src/` is the code, `tests/` is the pytest suite, and `analysis/config.yaml` is the experiment config.
- The earlier submissions stay where they were: `docs/proposal.pdf`, `docs/final_report_draft.pdf`, and `slides/draft_presentation.pptx`.

## Install

I run this on my Windows 11 PC with Python 3.14.7, the regular python.org interpreter. You need Python 3.11 or newer. From the repository root in PowerShell, I make a virtual environment and call that interpreter by path. That avoids the execution policy check that `Activate.ps1` runs into.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -e .
```

The same `.\.venv\Scripts\python.exe -m` prefix works for pytest, the command line, and the notebook. I run this project on Windows. The Week 15 report PDF uses matplotlib. The slides are written as a zip of Office XML. Neither step needs python-pptx.

## Dependencies

The code needs Python 3.11 or newer. I use Python 3.14.7. The packages are listed in `requirements.txt` and `pyproject.toml`.

- numpy, for the suffix array, the BWT, and the packed bit vectors
- matplotlib, for the charts and the report PDF
- pandas, for the notebook tables
- PyYAML, for `analysis/config.yaml`
- Markdown and pypdf, for the report source and the PDF metadata
- pytest, for the test suite
- nbformat, nbclient, jupyter, and nbconvert, only for `analysis/experiments.ipynb`

The slides are written with the standard library, so python-pptx is not needed.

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

That run is the fast set: the Week 14 unit tests plus the correctness tests in `tests\test_correctness.py`, the edge cases in `tests\test_edge_cases.py`, the runtime, memory, and scalability checks in `tests\test_performance.py` and `tests\test_scalability.py`, and the final submission checks in `tests\test_final_submission.py`. Counts are checked against a direct scan. The three suffix array builders are checked against a direct sort.

The heavy cases are marked so the default run stays short.

```powershell
.\.venv\Scripts\python.exe -m pytest -v -m "stress or slow" -o addopts=
```

`stress` covers `tests\test_stress.py` and the longer random suffix array check: worst case inputs (a run of one byte and a periodic text), a log shaped text of about 1 MB through every builder, 300 seeded random patterns against the scan, and a 500 pattern watch list. `slow` is the smoke scale of the Week 15 pipeline, including the PDF and the slides, written to a temporary directory.

## Benchmarks

There are two benchmark commands. The Week 14 harness is the first look, and the Week 15 command is the full measurement that the final report uses. Both use seed 5300 and five trials after one warmup, and both keep a timing only after the count agrees with the naive scan.

### Week 14 benchmark

The Week 14 harness times builds and count queries, records space, and writes charts. The default sizes are prefixes of 2,000, 10,000, and 50,000 lines. It repeats each timed call 5 times after one warmup, with the garbage collector turned off during the timed section. The seed is 5300. Every count is checked against the naive scan before a timing is kept.

```powershell
.\.venv\Scripts\python.exe -m logsieve bench
```

`--quick` is a small smoke test of the same code. Pass `--out` (or `--output-dir`) to write somewhere other than `results\`. If `data\raw\SSH.tar.gz` is already there and `data\raw\SSH.log` is not, the bench unpacks the archive itself. If neither file is present it uses the committed 2,000 line sample.

The Week 14 numbers in this repository are from my Windows 11 PC, recorded in `results\environment.json`: CPython 3.14.7, 12 logical CPUs, processor string "AMD64 Family 26 Model 104 Stepping 0, AuthenticAMD", numpy 2.5.5. That file does not record a random access memory (RAM) total. On that run the 50,000 line OpenSSH prefix builds in a median of 7.855 seconds (mean 7.948 seconds, standard deviation 0.205 seconds, interquartile range 0.329 seconds). An FM-index count on that prefix is faster than the scans at the median across patterns, and slower than suffix array binary search. The tables are in `analysis\week14_report.md` and in `docs\proposal.pdf`.

### Week 15 measurement

One command regenerates the raw rows, the processed tables, the charts, `results\summary.md`, the draft and final report PDFs, and both slide decks. The report source `docs\final_report_draft.md` keeps the `{{RESULT:...}}` tokens so the PDF can be rebuilt. The command fills those tokens from the run. It does not invent a number for a size it did not measure.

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

If `results\raw\metrics.json` and `analysis\charts` are already written, this command only fills the summary, the PDFs, and the slides, and copies the plots and tables under `results\`. It does not time anything again.

```powershell
.\.venv\Scripts\python.exe scripts\run_week15.py --publish-only
```

The full measurement times doubling, radix, and DC3 at five sizes, five trials plus one warmup, then the FM-index phases, the count queries, the sample rate curve, the watch list, the sketch, and the block index. If `data\raw\SSH.log` is missing, the command uses the 2,000 line sample and the size labels record the real byte count. The run writes nine charts. There is no `e7` file. The block chart is `e8_blocks.png`. Publishing then draws three more charts from the saved tables, without timing anything: `e9_build_variance.png` (the run to run spread of each build), `e10_count_methods.png` (every count method at 5 MB), and `e11_breakeven.png` (how many queries repay the build). That makes twelve plots.

## Expected outputs

After the full command, these files are written or refreshed:

- `results\raw\trials.csv`, `environment.json`, `metrics.json`: one row per timed trial, the machine, and the flat metrics the documents read
- `results\processed\` and `analysis\tables\`: CSV and Markdown tables with the mean, sample standard deviation, median, minimum, and maximum, plus `breakeven` and `build_variance`
- `analysis\charts\` and `results\plots\`: the twelve PNG figures
- `results\summary.md`: the written interpretation of the run
- `docs\final_report.pdf` and `slides\final_presentation.pptx`: the final report and deck
- `docs\final_report_draft.pdf` and `slides\draft_presentation.pptx`: the Week 15 versions, kept as submitted

`pytest -v` should end with every test passing and the stress and slow tests deselected. On my PC the 20 MB suffix array build takes about half a minute with doubling and up to about two minutes with DC3, so the full measurement takes a while. Seconds will differ on another machine, but the seed draws the same patterns, so the counts and the order of the methods should match.

`analysis\experiments.ipynb` loads the Week 14 CSVs and, after the command above, the Week 15 tables and charts. It does not rerun the benchmark unless you set the flag at the top.

## Data

The logs are from Loghub (Zhu et al. 2023), Zenodo record 8196385. The 2,000 line OpenSSH sample is committed in `data\sample\`, so the tests and the demo run without a download. The full OpenSSH log, `SSH.log`, is about 73 MB unpacked and is not committed. The download script fetches `SSH.tar.gz` into `data\raw\` and checks it against the published checksums. The benchmarks unpack `SSH.log` from that archive the first time they need it and then read prefixes of `data\raw\SSH.log`. If that file is missing, the benchmarks fall back to the sample and record the real byte count. Sample files, archive sizes, and checksums are described in `data\README.md`.

```powershell
.\.venv\Scripts\python.exe scripts\download_data.py
```

## Layout

`src\logsieve\` is the package. `src\algorithms\` holds DC3, radix doubling, and the block index. `src\data_structures\` holds the sketch that keeps a candidate list. `src\utils\` holds config, timing, and logging. `src\main.py` is the thin entry point. `docs\final_report.md` is the source of the final PDF and `docs\final_report_draft.md` is the source of the draft PDF. Both decks are built by `src\logsieve\publish.py` and `src\logsieve\final.py`. `analysis\config.yaml` is the experiment config. `analysis\week14_report.md` is the Week 14 technical report.

The code is formatted with Black and isort (profile black). Public functions use type hints and Google style docstrings.

## AI disclosure

I used AI to help me format this documentation.
