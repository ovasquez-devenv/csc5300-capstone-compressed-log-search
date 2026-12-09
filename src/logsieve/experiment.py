"""Week 15 measurement run.

One call reads the YAML config, times the suffix array builders, the
FM-index, the scans, the sample rate curve, the watch list, the Count-Min
sketch, and the block index, and writes the raw rows, the summary tables,
the charts, and a flat metrics file. The publish step then fills
``{{RESULT:...}}`` tokens in the summary, the report PDF, and the slides.

The seed fixes the pattern draws and the sketch hashes. The same seed and
the same input produce the same index and the same workload. Times still
move a little from run to run, which is why every timed series keeps the
mean, the sample standard deviation, the median, the minimum, and the
maximum.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import random
import sys
import tarfile
from pathlib import Path

import numpy as np

from algorithms.block_index import BlockFMIndex
from data_structures.heavy_hitters import CandidateCountMin
from logsieve.baselines import (
    AhoCorasick,
    find_count,
    kmp_count,
    naive_count,
    naive_search,
)
from logsieve.bench import capture_environment, repo_root
from logsieve.charts import (
    chart_blocks,
    chart_count_vs_length,
    chart_count_vs_size,
    chart_fm_phases,
    chart_sa_build,
    chart_sample_rate,
    chart_sketch,
    chart_space,
    chart_watch,
)
from logsieve.fm_index import FMIndex
from logsieve.ingest import SENTINEL, log_from_lines
from logsieve.sketch import exact_ip_counts, ipv4_addresses
from logsieve.suffix_array import (
    build_suffix_array_named,
    suffix_array_count,
    suffix_array_search,
)
from utils.config import load_config
from utils.logging_setup import configure_logging
from utils.timing import repeat_times, summarize_times

logger = logging.getLogger(__name__)

_TRIAL_FIELDS = [
    "experiment",
    "method",
    "label",
    "text_bytes",
    "pattern",
    "pattern_len",
    "sample_rate",
    "trial",
    "seconds",
    "matches",
    "seed",
    "note",
]


def fmt_seconds(value: float) -> str:
    """Format a time without scientific notation."""

    if value >= 100:
        return "%.1f" % value
    if value >= 1:
        return "%.3f" % value
    if value >= 0.001:
        return "%.4f" % value
    return "%.6f" % value


def fmt_int(value: float | int) -> str:
    """Round to an integer and add thousands separators."""
    return "{:,}".format(int(round(float(value))))


def fmt_ratio(value: float) -> str:
    """Four decimal places, for ratios and bits per character."""
    return "%.4f" % value


def _write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    columns = fields or list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in columns})


def _md_table(headers: list[str], rows: list[list[object]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines) + "\n"


def _stats_cells(stats: dict[str, float]) -> list[str]:
    return [
        fmt_seconds(stats["median_seconds"]),
        fmt_seconds(stats["mean_seconds"]),
        fmt_seconds(stats["std_seconds"]),
        fmt_seconds(stats["min_seconds"]),
        fmt_seconds(stats["max_seconds"]),
    ]


def _put_time(metrics: dict[str, str], prefix: str, stats: dict[str, float]) -> None:
    metrics[prefix + "_median_s"] = fmt_seconds(stats["median_seconds"])
    metrics[prefix + "_mean_s"] = fmt_seconds(stats["mean_seconds"])
    metrics[prefix + "_std_s"] = fmt_seconds(stats["std_seconds"])
    metrics[prefix + "_min_s"] = fmt_seconds(stats["min_seconds"])
    metrics[prefix + "_max_s"] = fmt_seconds(stats["max_seconds"])


def _resolve_openssh(root: Path, dataset: dict) -> Path:
    raw = root / dataset["openssh"]
    sample = root / dataset["openssh_sample"]
    archive = raw.parent / "SSH.tar.gz"
    if raw.is_file():
        return raw
    if archive.is_file():
        logger.info("extracting %s", archive)
        with tarfile.open(archive, "r:gz") as bundle:
            bundle.extract(raw.name, path=raw.parent)
        if raw.is_file():
            return raw
    logger.info("full OpenSSH log is not present, using %s", sample)
    return sample


def _read_prefix(path: Path, target_bytes: int) -> list[bytes]:
    """Read the shortest line prefix whose joined text reaches ``target_bytes``."""

    lines: list[bytes] = []
    body = 0
    with path.open("rb") as handle:
        for raw in handle:
            if raw.endswith(b"\n"):
                raw = raw[:-1]
            if raw.endswith(b"\r"):
                raw = raw[:-1]
            if SENTINEL in raw:
                raise ValueError("sentinel byte found in %s" % path)
            lines.append(raw)
            body += len(raw) + 1
            if body >= target_bytes:
                break
    if not lines:
        raise ValueError("no lines in %s" % path)
    return lines


def _workload(
    body: bytes, lines: list[bytes], lengths: list[int], seed: int, run: dict
):
    rng = random.Random(seed)
    patterns: list[tuple[str, bytes]] = []
    absent = str(run.get("absent_pattern", "zzqxvnotpresent")).encode("utf-8")
    patterns.append(("absent", absent))
    for text in run.get("analyst_patterns", []):
        patterns.append(("analyst", str(text).encode("utf-8")))
    addresses: list[bytes] = []
    for line in lines:
        addresses.extend(ipv4_addresses(line))
        if addresses:
            break
    if addresses:
        patterns.append(("ip", addresses[0]))
        parts = addresses[0].split(b".")
        if len(parts) == 4:
            patterns.append(("ip", b".".join(parts[:3]) + b"."))
    n = len(body)
    for length in lengths:
        if length <= 0 or length > n:
            continue
        start = rng.randrange(0, n - length + 1)
        patterns.append(("random", body[start : start + length]))
    seen: set[bytes] = set()
    unique: list[tuple[str, bytes]] = []
    for kind, pattern in patterns:
        if pattern not in seen:
            seen.add(pattern)
            unique.append((kind, pattern))
    return unique


def _check_counts(
    text: bytes, index: FMIndex, sa: np.ndarray, patterns, check_kmp: bool
) -> None:
    for _kind, pattern in patterns:
        expected = naive_count(text, pattern)
        if index.count(pattern) != expected:
            raise AssertionError("FM count disagrees with the scan for %r" % (pattern,))
        if suffix_array_count(text, sa, pattern) != expected:
            raise AssertionError("suffix array count disagrees for %r" % (pattern,))
        if find_count(text, pattern) != expected:
            raise AssertionError("str.find count disagrees for %r" % (pattern,))
        if check_kmp and kmp_count(text, pattern) != expected:
            raise AssertionError("KMP count disagrees for %r" % (pattern,))
        if expected <= 30:
            scanned = naive_search(text, pattern)
            if index.locate(pattern) != scanned:
                raise AssertionError("FM locate disagrees for %r" % (pattern,))
            if suffix_array_search(text, sa, pattern) != scanned:
                raise AssertionError(
                    "suffix array locate disagrees for %r" % (pattern,)
                )


def _python_list_bytes(values: np.ndarray) -> int:
    listed = values.tolist()
    total = sys.getsizeof(listed)
    for item in listed:
        total += sys.getsizeof(item)
    return total


def _slope(points: list[tuple[int, float]]) -> str:
    usable = [(size, seconds) for size, seconds in points if size > 0 and seconds > 0]
    if len(usable) < 2:
        return "not enough points"
    sizes = np.log(np.array([item[0] for item in usable], dtype=float))
    times = np.log(np.array([item[1] for item in usable], dtype=float))
    slope, _intercept = np.polyfit(sizes, times, 1)
    return fmt_ratio(float(slope))


def _label_index(labels: list[str], label: str) -> int:
    if label not in labels:
        return len(labels)
    return labels.index(label)


def _append_trials(
    rows,
    experiment,
    method,
    label,
    text_bytes,
    pattern,
    sample_rate,
    seed,
    times,
    matches,
    note="",
):
    for trial, seconds in enumerate(times, start=1):
        rows.append(
            {
                "experiment": experiment,
                "method": method,
                "label": label,
                "text_bytes": text_bytes,
                "pattern": (
                    pattern.decode("utf-8", errors="backslashreplace")
                    if isinstance(pattern, bytes)
                    else pattern
                ),
                "pattern_len": (
                    len(pattern) if isinstance(pattern, (bytes, bytearray)) else ""
                ),
                "sample_rate": sample_rate,
                "trial": trial,
                "seconds": "%.6f" % seconds,
                "matches": matches,
                "seed": seed,
                "note": note,
            }
        )


def _time_builder(text: bytes, algorithm: str, repeats: int, warmup: int):
    holder: dict = {}

    def build() -> None:
        holder["sa"] = build_suffix_array_named(text, algorithm)

    times = repeat_times(build, repeats, warmup)
    return times, holder["sa"]


def run_week15(
    config_path: str | Path = "analysis/config.yaml",
    scale: str | None = None,
    output_root: str | Path | None = None,
    build_docs: bool = True,
) -> dict:
    """Run the configured scale and write the measurement files.

    Args:
        config_path: YAML config. Relative to the repository root when it
            is not absolute.
        scale: ``full`` or ``smoke``. The config default is used otherwise.
        output_root: Directory that receives ``results/``, ``analysis/``,
            ``docs/``, and ``slides/``. The repository root is the default.
        build_docs: When True, also rewrite the summary, the report PDF,
            and the slides from the templates.

    Returns:
        Paths and the metric map. Times are strings, already formatted.
    """

    root = repo_root()
    config_file = Path(config_path)
    if not config_file.is_absolute():
        config_file = root / config_file
    cfg = load_config(config_file, scale=scale)
    run = cfg["run"]
    seed = int(cfg["seed"])
    warmup = int(cfg["warmup"])
    repeats = int(run["repeats"])
    out = Path(output_root) if output_root else root
    if not out.is_absolute():
        out = root / out
    raw_dir = out / "results" / "raw"
    processed_dir = out / "results" / "processed"
    table_dir = out / "analysis" / "tables"
    chart_dir = out / "analysis" / "charts"
    for directory in (raw_dir, processed_dir, table_dir, chart_dir):
        directory.mkdir(parents=True, exist_ok=True)

    source = _resolve_openssh(root, cfg["dataset"])
    env = capture_environment(root, seed, repeats, quick=(cfg["scale"] == "smoke"))
    env["scale"] = cfg["scale"]
    env["config"] = str(config_file)
    env["openssh_source"] = str(source)
    env["intended_hardware"] = cfg["hardware"]
    env["warmup"] = warmup
    logger.info(
        "Week 15 scale %s source %s repeats %d warmup %d seed %d",
        cfg["scale"],
        source,
        repeats,
        warmup,
        seed,
    )

    labels = [item["label"] for item in run["targets"]]
    prefixes = []
    seen: dict[int, str] = {}
    for item in run["targets"]:
        lines = _read_prefix(source, int(item["bytes"]))
        log = log_from_lines(lines, source=str(source))
        nbytes = len(log.text)
        entry = {
            "label": item["label"],
            "target_bytes": int(item["bytes"]),
            "log": log,
            "copy_from": None,
        }
        if nbytes in seen and nbytes < int(item["bytes"]):
            entry["copy_from"] = seen[nbytes]
            logger.info(
                "label %s is the same %d byte prefix as %s",
                item["label"],
                nbytes,
                seen[nbytes],
            )
        else:
            seen[nbytes] = item["label"]
        prefixes.append(entry)

    algorithms = list(run.get("sa_algorithms", ["doubling", "radix", "dc3"]))
    fm_algorithm = str(run.get("fm_algorithm", "doubling"))
    lengths = [int(value) for value in run.get("pattern_lengths", [8])]
    scan_cap = _label_index(labels, str(run.get("scan_max_label", labels[-1])))
    list_cap = int(run.get("python_list_max_bytes", 6000000))
    trials: list[dict] = []
    measured: dict[str, dict] = {}

    for entry in prefixes:
        label = entry["label"]
        if entry["copy_from"] is not None:
            measured[label] = {
                "copied_from": entry["copy_from"],
                "text_bytes": len(entry["log"].text),
                "lines": entry["log"].line_count,
            }
            continue
        log = entry["log"]
        text = log.text
        nbytes = len(text)
        logger.info("size %s: %d lines, %d bytes", label, log.line_count, nbytes)
        workload = _workload(log.body, list(log.lines), lengths, seed + nbytes, run)
        sa_stats: dict[str, dict] = {}
        kept_sa = None
        for algorithm in algorithms:
            logger.info("timing suffix array %s on %s", algorithm, label)
            times, sa = _time_builder(text, algorithm, repeats, warmup)
            sa_stats[algorithm] = summarize_times(times)
            _append_trials(
                trials, "sa_build", algorithm, label, nbytes, b"", "", seed, times, 0
            )
            if algorithm == "doubling":
                kept_sa = sa
        if kept_sa is None:
            kept_sa = build_suffix_array_named(text, "doubling")

        logger.info("timing FM-index (%s) on %s", fm_algorithm, label)
        phase_samples, index = _collect_phases(text, fm_algorithm, repeats, warmup)
        phase = {
            name: summarize_times(samples) for name, samples in phase_samples.items()
        }
        for name, samples in phase_samples.items():
            _append_trials(
                trials, "fm_build", name, label, nbytes, b"", 16, seed, samples, 0
            )

        check_kmp = _label_index(labels, label) <= scan_cap
        _check_counts(text, index, kept_sa, workload, check_kmp)
        logger.info("counts match the scan on %s (%d patterns)", label, len(workload))

        parts = index.component_bytes()
        space = {
            "text_bytes": nbytes,
            "lines": log.line_count,
            "sa_numpy_bytes": int(kept_sa.nbytes),
            "sa_python_bytes": (
                _python_list_bytes(kept_sa) if nbytes <= list_cap else None
            ),
            "fm_index_bytes": parts["fm_index_bytes"],
            "fm_without_raw_bwt_bytes": parts["fm_without_raw_bwt_bytes"],
            "wavelet_bits": parts["wavelet_bits"],
            "bits_per_char": (parts["wavelet_bits"] / nbytes) if nbytes else 0.0,
            "sample_bytes": parts["sample_bytes"],
            "distinct_symbols": int(
                len(np.unique(np.frombuffer(text, dtype=np.uint8)))
            ),
        }

        count_methods = {
            "fm": lambda pattern, index=index: index.count(pattern),
            "sa": lambda pattern, text=text, sa=kept_sa: suffix_array_count(
                text, sa, pattern
            ),
            "find": lambda pattern, text=text: find_count(text, pattern),
        }
        if check_kmp:
            count_methods["naive"] = lambda pattern, text=text: naive_count(
                text, pattern
            )
            count_methods["kmp"] = lambda pattern, text=text: kmp_count(text, pattern)

        per_method: dict[str, dict] = {}
        length_rows: list[dict] = []
        focus_length = lengths[0]
        for kind, pattern in workload:
            matches = index.count(pattern)
            for method, fn in count_methods.items():

                def run_one(fn=fn, pattern=pattern):
                    return fn(pattern)

                samples = repeat_times(run_one, repeats, warmup)
                _append_trials(
                    trials,
                    "count",
                    method,
                    label,
                    nbytes,
                    pattern,
                    16,
                    seed,
                    samples,
                    matches,
                    note=kind,
                )
                stats = summarize_times(samples)
                per_method.setdefault(method, []).append(
                    {
                        "kind": kind,
                        "pattern": pattern,
                        "pattern_len": len(pattern),
                        "matches": matches,
                        "stats": stats,
                    }
                )
                if kind == "random":
                    length_rows.append(
                        {
                            "method": method,
                            "label": label,
                            "text_bytes": nbytes,
                            "pattern_len": len(pattern),
                            "median_seconds": stats["median_seconds"],
                            "std_seconds": stats["std_seconds"],
                            "mean_seconds": stats["mean_seconds"],
                            "min_seconds": stats["min_seconds"],
                            "max_seconds": stats["max_seconds"],
                        }
                    )
        measured[label] = {
            "copied_from": None,
            "text": text,
            "body": log.body,
            "line_list": list(log.lines),
            "text_bytes": nbytes,
            "lines": log.line_count,
            "sa": sa_stats,
            "fm": phase,
            "space": space,
            "counts": per_method,
            "length_rows": length_rows,
            "focus_length": focus_length,
            "workload": workload,
        }
        logger.info("finished %s", label)

    metrics: dict[str, str] = {
        "seed": str(seed),
        "repeats": str(repeats),
        "warmup": str(warmup),
        "scale": cfg["scale"],
        "dataset_path": str(source),
        "python_version": env.get("python_version") or "",
        "os_platform": env.get("os") or "",
        "processor": env.get("processor") or "",
        "cpu_count": str(env.get("cpu_count") or ""),
        "hostname": env.get("hostname") or "",
        "numpy_version": env.get("numpy") or "",
    }
    sa_table = []
    fm_table = []
    space_table = []
    count_table = []
    length_table = []
    chart_sa = []
    chart_fm = []
    space_points = []
    chart_count = []
    chart_length = []

    for entry in prefixes:
        label = entry["label"]
        blob = measured[label]
        if blob.get("copied_from"):
            source_blob = measured[blob["copied_from"]]
            # Share the measured rows. actual byte counts stay honest.
            blob = source_blob
            status = "same prefix as %s" % entry["copy_from"]
        else:
            status = "ok"
        metrics["size_%s_actual_bytes" % label] = fmt_int(blob["text_bytes"])
        metrics["size_%s_lines" % label] = fmt_int(blob["lines"])
        metrics["size_%s_status" % label] = status
        for algorithm, stats in blob["sa"].items():
            prefix = "sa_%s_%s" % (algorithm, label)
            _put_time(metrics, prefix, stats)
            metrics[prefix + "_actual_bytes"] = fmt_int(blob["text_bytes"])
            sa_table.append(
                {
                    "algorithm": algorithm,
                    "label": label,
                    "text_bytes": blob["text_bytes"],
                    "status": status,
                    **stats,
                }
            )
            if status == "ok":
                chart_sa.append(
                    {
                        "algorithm": algorithm,
                        "text_bytes": blob["text_bytes"],
                        "median_seconds": stats["median_seconds"],
                        "std_seconds": stats["std_seconds"],
                    }
                )
        for phase_name, stats in blob["fm"].items():
            _put_time(metrics, "fm_%s_%s" % (phase_name, label), stats)
            fm_table.append(
                {
                    "phase": phase_name,
                    "label": label,
                    "text_bytes": blob["text_bytes"],
                    "status": status,
                    **stats,
                }
            )
            if status == "ok":
                chart_fm.append(
                    {
                        "phase": phase_name,
                        "text_bytes": blob["text_bytes"],
                        "median_seconds": stats["median_seconds"],
                        "std_seconds": stats["std_seconds"],
                    }
                )
        space = blob["space"]
        metrics["space_%s_text_bytes" % label] = fmt_int(space["text_bytes"])
        metrics["space_%s_sa_numpy_bytes" % label] = fmt_int(space["sa_numpy_bytes"])
        if space["sa_python_bytes"] is None:
            metrics["space_%s_sa_python_bytes" % label] = "not measured"
        else:
            metrics["space_%s_sa_python_bytes" % label] = fmt_int(
                space["sa_python_bytes"]
            )
        metrics["space_%s_fm_bytes" % label] = fmt_int(space["fm_index_bytes"])
        metrics["space_%s_fm_without_bwt_bytes" % label] = fmt_int(
            space["fm_without_raw_bwt_bytes"]
        )
        metrics["space_%s_bits_per_char" % label] = fmt_ratio(space["bits_per_char"])
        metrics["space_%s_sample_bytes" % label] = fmt_int(space["sample_bytes"])
        space_table.append({"label": label, "status": status, **space})
        if status == "ok":
            space_points.append(
                {
                    "label": label,
                    "text_bytes": space["text_bytes"],
                    "sa_numpy_bytes": space["sa_numpy_bytes"],
                    "fm_index_bytes": space["fm_index_bytes"],
                }
            )
        for method, pattern_rows in blob["counts"].items():
            medians = [row["stats"]["median_seconds"] for row in pattern_rows]
            workload_median = float(np.median(medians)) if medians else 0.0
            metrics["count_%s_%s_workload_median_s" % (method, label)] = fmt_seconds(
                workload_median
            )
            focus = None
            for row in pattern_rows:
                if (
                    row["kind"] == "random"
                    and row["pattern_len"] == blob["focus_length"]
                ):
                    focus = row
                    break
            if focus is None and pattern_rows:
                focus = pattern_rows[0]
            if focus is not None:
                _put_time(metrics, "count_%s_%s" % (method, label), focus["stats"])
                count_table.append(
                    {
                        "method": method,
                        "label": label,
                        "text_bytes": blob["text_bytes"],
                        "pattern_len": focus["pattern_len"],
                        "matches": focus["matches"],
                        "workload_median_seconds": workload_median,
                        **focus["stats"],
                    }
                )
                if status == "ok":
                    chart_count.append(
                        {
                            "method": method,
                            "text_bytes": blob["text_bytes"],
                            "workload_median_seconds": workload_median,
                        }
                    )
        if status == "ok":
            length_table.extend(blob["length_rows"])

    for algorithm in algorithms:
        points = [
            (row["text_bytes"], row["median_seconds"])
            for row in sa_table
            if row["algorithm"] == algorithm and row["status"] == "ok"
        ]
        # One point per byte size.
        unique = {}
        for size, seconds in points:
            unique[size] = seconds
        metrics["sa_%s_loglog_slope" % algorithm] = _slope(list(unique.items()))
    fm_points = [
        (row["text_bytes"], row["median_seconds"])
        for row in fm_table
        if row["phase"] == "total" and row["status"] == "ok"
    ]
    unique_fm = {size: seconds for size, seconds in fm_points}
    metrics["fm_loglog_slope"] = _slope(list(unique_fm.items()))

    # Charts that need a single text use the largest measured label that
    # matches the config, falling back to the last real prefix.
    real_labels = [
        entry["label"]
        for entry in prefixes
        if measured[entry["label"]].get("copied_from") is None
    ]
    # measured entries that were copied still have copied_from on the stub,
    # but the loop above replaced the local name only. Look up the stub.
    real_labels = []
    for entry in prefixes:
        stub = measured[entry["label"]]
        if stub.get("copied_from"):
            continue
        real_labels.append(entry["label"])

    def blob_for(label: str) -> dict:
        stub = measured[label]
        if stub.get("copied_from"):
            return measured[stub["copied_from"]]
        return stub

    sample_label = str(run.get("sample_rate_label", real_labels[-1]))
    if sample_label not in measured:
        sample_label = real_labels[-1]
    sample_rows, sample_metrics = _sample_rate_experiment(
        blob_for(sample_label),
        sample_label,
        run,
        seed,
        repeats,
        warmup,
        fm_algorithm,
        trials,
    )
    metrics.update(sample_metrics)

    watch_rows = []
    for watch_label in run.get("watch_labels", [real_labels[0]]):
        if watch_label not in measured:
            continue
        watch_rows.extend(
            _watch_experiment(
                blob_for(watch_label),
                watch_label,
                run,
                seed,
                repeats,
                warmup,
                fm_algorithm,
                trials,
                metrics,
            )
        )

    sketch_label = str(run.get("sketch_label", real_labels[-1]))
    if sketch_label not in measured:
        sketch_label = real_labels[-1]
    sketch_rows = _sketch_experiment(
        blob_for(sketch_label), sketch_label, run, seed, metrics
    )

    block_label = str(run.get("block_label", real_labels[-1]))
    if block_label not in measured:
        block_label = real_labels[-1]
    block_rows = _block_experiment(
        blob_for(block_label),
        block_label,
        run,
        seed,
        repeats,
        warmup,
        fm_algorithm,
        trials,
        metrics,
    )

    synthetic_rows = _synthetic_space(prefixes, measured, run, seed, cfg["dataset"])
    if synthetic_rows:
        _write_csv(processed_dir / "synthetic_space.csv", synthetic_rows)
        _write_csv(table_dir / "synthetic_space.csv", synthetic_rows)

    # Length chart: the largest real label that has random patterns.
    if length_table:
        largest = max(row["text_bytes"] for row in length_table)
        chart_length = [row for row in length_table if row["text_bytes"] == largest]

    chart_paths = []
    writers = [
        ("e1_sa_build_time.png", chart_sa_build, chart_sa),
        ("e1_fm_phases.png", chart_fm_phases, chart_fm),
        ("e2_space.png", chart_space, space_points),
        ("e3_count_vs_size.png", chart_count_vs_size, chart_count),
        ("e3_count_vs_length.png", chart_count_vs_length, chart_length),
        ("e4_sample_tradeoff.png", chart_sample_rate, sample_rows),
        ("e5_watch.png", chart_watch, watch_rows),
        ("e6_sketch.png", chart_sketch, sketch_rows),
        ("e8_blocks.png", chart_blocks, block_rows),
    ]
    for name, fn, rows in writers:
        written = fn(chart_dir / name, rows, seed, repeats)
        if written:
            chart_paths.append(written)
            metrics["chart_" + name[:-4]] = name

    _write_csv(raw_dir / "trials.csv", trials, _TRIAL_FIELDS)
    _write_csv(processed_dir / "sa_build.csv", sa_table)
    _write_csv(processed_dir / "fm_phases.csv", fm_table)
    _write_csv(processed_dir / "space.csv", space_table)
    _write_csv(processed_dir / "count_latency.csv", count_table)
    _write_csv(processed_dir / "count_by_length.csv", length_table)
    _write_csv(processed_dir / "sample_rate.csv", sample_rows)
    _write_csv(processed_dir / "watch.csv", watch_rows)
    _write_csv(processed_dir / "sketch.csv", sketch_rows)
    _write_csv(processed_dir / "blocks.csv", block_rows)
    for name, rows in (
        ("sa_build.csv", sa_table),
        ("fm_phases.csv", fm_table),
        ("space.csv", space_table),
        ("count_latency.csv", count_table),
        ("count_by_length.csv", length_table),
        ("sample_rate.csv", sample_rows),
        ("watch.csv", watch_rows),
        ("sketch.csv", sketch_rows),
        ("blocks.csv", block_rows),
    ):
        _write_csv(table_dir / name, rows)

    _write_markdown_tables(
        table_dir,
        sa_table,
        fm_table,
        space_table,
        count_table,
        sample_rows,
        watch_rows,
        sketch_rows,
        block_rows,
    )
    env["loglog_slopes"] = {
        key: metrics[key] for key in metrics if key.endswith("_loglog_slope")
    }
    (raw_dir / "environment.json").write_text(
        json.dumps(env, indent=2) + "\n", encoding="utf-8"
    )
    (raw_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2) + "\n", encoding="utf-8"
    )

    summary_md = None
    report_pdf = None
    slides = None
    if build_docs:
        from logsieve.publish import publish

        published = publish(root, out, metrics, chart_dir)
        summary_md = published["summary_md"]
        report_pdf = published["report_pdf"]
        slides = published["slides"]

    logger.info("wrote Week 15 results under %s", out)
    return {
        "scale": cfg["scale"],
        "dataset": str(source),
        "metrics_json": str(raw_dir / "metrics.json"),
        "summary_md": summary_md,
        "report_pdf": report_pdf,
        "slides": slides,
        "charts": chart_paths,
        "metrics": metrics,
        "output_root": str(out),
    }


def _collect_phases(text: bytes, algorithm: str, repeats: int, warmup: int):
    """Time full FM builds and return the phase samples plus the last index.

    The phase numbers come from ``FMIndex.timings``. The collector is off
    during the series, matching ``repeat_times``.
    """

    import gc

    gc.collect()
    gc.disable()
    try:
        for _ in range(warmup):
            FMIndex(text, sample_rate=16, sa_algorithm=algorithm)
        phases = {
            name: [] for name in ("suffix_array", "bwt", "wavelet", "samples", "total")
        }
        index = None
        for _ in range(repeats):
            index = FMIndex(text, sample_rate=16, sa_algorithm=algorithm)
            phases["suffix_array"].append(index.timings.suffix_array)
            phases["bwt"].append(index.timings.bwt)
            phases["wavelet"].append(index.timings.wavelet)
            phases["samples"].append(index.timings.samples)
            phases["total"].append(index.timings.total)
        if index is None:
            raise RuntimeError("FM timing produced no index")
        return phases, index
    finally:
        gc.enable()


def _sample_rate_experiment(
    blob, label, run, seed, repeats, warmup, fm_algorithm, trials
):
    """Locate time and sample bytes for each configured sample rate."""

    text = blob["text"]
    workload = blob["workload"]
    rates = [int(value) for value in run.get("sample_rates", [4, 16])]
    hit_cap = int(run.get("locate_max_hits", 80))
    probe = FMIndex(text, sample_rate=min(rates), sa_algorithm=fm_algorithm)
    chosen = workload[-1][1]
    best_hits = -1
    for _kind, pattern in workload:
        hits = probe.count(pattern)
        if 0 < hits <= hit_cap and hits > best_hits:
            chosen = pattern
            best_hits = hits
    if best_hits < 0:
        chosen = workload[0][1]
        best_hits = probe.count(chosen)
    rows = []
    metrics = {
        "locate_label": label,
        "locate_pattern": chosen.decode("utf-8", errors="backslashreplace"),
        "locate_hits": str(best_hits),
        "locate_text_bytes": fmt_int(len(text)),
    }
    logger.info("sample rate curve on %s, pattern hits %d", label, best_hits)
    for rate in rates:
        holder: dict = {}

        def build(rate=rate) -> None:
            holder["index"] = FMIndex(text, sample_rate=rate, sa_algorithm=fm_algorithm)

        repeat_times(build, 1, 0)
        index = holder["index"]
        matches = index.count(chosen)

        def locate(index=index, pattern=chosen):
            return index.locate(pattern)

        samples = repeat_times(locate, repeats, warmup)
        stats = summarize_times(samples)
        parts = index.component_bytes()
        _append_trials(
            trials,
            "locate",
            "fm_locate",
            label,
            len(text),
            chosen,
            rate,
            seed,
            samples,
            matches,
        )
        rows.append(
            {
                "label": label,
                "text_bytes": len(text),
                "sample_rate": rate,
                "matches": matches,
                "sample_bytes": parts["sample_bytes"],
                "pattern": chosen.decode("utf-8", errors="backslashreplace"),
                **stats,
            }
        )
        _put_time(metrics, "locate_k%d" % rate, stats)
        metrics["locate_k%d_sample_bytes" % rate] = fmt_int(parts["sample_bytes"])
    return rows, metrics


def _watch_experiment(
    blob, label, run, seed, repeats, warmup, fm_algorithm, trials, metrics
):
    """Time one Aho-Corasick pass against repeated FM-index and KMP counts."""

    text = blob["text"]
    body = blob["body"]
    widths = [int(value) for value in run.get("watch_sizes", [10])]
    kmp_cap = int(run.get("kmp_watch_max_patterns", 50))
    rng = random.Random(seed + 99 + len(text))
    pool: list[bytes] = []
    target = max(widths) if widths else 0
    attempts = 0
    while len(pool) < target and len(body) >= 2 and attempts < max(100, target * 40):
        attempts += 1
        length = 8 if len(body) >= 8 else max(1, len(body) // 2)
        start = rng.randrange(0, len(body) - length + 1)
        piece = body[start : start + length]
        if piece and piece not in pool:
            pool.append(piece)
    if len(pool) < target:
        logger.info("watch list on %s stopped at %d patterns", label, len(pool))
    index = FMIndex(text, sample_rate=16, sa_algorithm=fm_algorithm)
    rows = []
    metrics["watch_label"] = label
    metrics["watch_text_bytes"] = fmt_int(len(text))
    logger.info("watch list on %s, up to %d patterns", label, len(pool))
    for width in widths:
        if width > len(pool):
            continue
        patterns = pool[:width]
        auto = AhoCorasick(patterns)
        jobs = [
            ("aho", lambda auto=auto, text=text: auto.search(text)),
            (
                "fm",
                lambda patterns=patterns, index=index: sum(
                    index.count(pattern) for pattern in patterns
                ),
            ),
        ]
        if width <= kmp_cap:
            jobs.append(
                (
                    "kmp",
                    lambda patterns=patterns, text=text: sum(
                        kmp_count(text, pattern) for pattern in patterns
                    ),
                )
            )
        for method, fn in jobs:
            samples = repeat_times(fn, repeats, warmup)
            stats = summarize_times(samples)
            _append_trials(
                trials,
                "watch",
                method,
                label,
                len(text),
                ("%d patterns" % width).encode("ascii"),
                16,
                seed,
                samples,
                width,
            )
            rows.append(
                {
                    "label": label,
                    "text_bytes": len(text),
                    "method": method,
                    "patterns": width,
                    **stats,
                }
            )
            _put_time(metrics, "watch_%s_%s_%d" % (label, method, width), stats)
    return rows


def _sketch_experiment(blob, label, run, seed, metrics):
    """Stream addresses into a sketch that keeps its own candidate list."""

    lines = blob["line_list"]
    exact = exact_ip_counts(lines)
    top_k = int(run.get("sketch_top_k", 10))
    top = [key for key, _count in exact.most_common(top_k)]
    exact_bytes = sys.getsizeof(exact)
    for key, value in exact.items():
        exact_bytes += sys.getsizeof(key) + sys.getsizeof(value)
    widths = [int(value) for value in run.get("sketch_widths", [64, 256])]
    depth = int(run.get("sketch_depth", 4))
    phi = float(run.get("sketch_phi", 0.001))
    cap = int(run.get("sketch_max_candidates", 256))
    rows = []
    metrics["sketch_label"] = label
    metrics["sketch_distinct"] = str(len(exact))
    metrics["sketch_exact_bytes"] = fmt_int(exact_bytes)
    metrics["sketch_top_k"] = str(top_k)
    logger.info("sketch on %s, %d distinct addresses", label, len(exact))
    for width in widths:
        sketch = CandidateCountMin(
            width,
            depth=depth,
            seed=seed,
            max_candidates=cap,
            phi=phi,
        )
        for line in lines:
            for address in ipv4_addresses(line):
                sketch.update(address)
        if exact:
            errors = [sketch.query(address) - exact[address] for address in exact]
            max_error = int(max(errors))
            mean_error = float(sum(errors) / len(errors))
        else:
            max_error = 0
            mean_error = 0.0
        remembered = {key for key, _estimate in sketch.candidates()}
        recall = (sum(1 for key in top if key in remembered) / len(top)) if top else 0.0
        rows.append(
            {
                "label": label,
                "width": width,
                "depth": depth,
                "distinct_ips": len(exact),
                "total_updates": sketch.total,
                "max_overestimate": max_error,
                "mean_overestimate": mean_error,
                "sketch_bytes": sketch.nbytes(),
                "candidate_bytes": sketch.candidate_bytes(),
                "candidates": len(remembered),
                "recall": recall,
                "exact_counter_bytes": exact_bytes,
                "seed": seed,
            }
        )
        metrics["sketch_w%d_max_overestimate" % width] = str(max_error)
        metrics["sketch_w%d_mean_overestimate" % width] = fmt_ratio(mean_error)
        metrics["sketch_w%d_bytes" % width] = fmt_int(sketch.nbytes())
        metrics["sketch_w%d_recall" % width] = fmt_ratio(recall)
        metrics["sketch_w%d_candidates" % width] = str(len(remembered))
    if rows:
        metrics["sketch_updates"] = str(rows[0]["total_updates"])
    else:
        metrics["sketch_updates"] = "0"
    return rows


def _block_experiment(
    blob, label, run, seed, repeats, warmup, fm_algorithm, trials, metrics
):
    """Time a block index at several block sizes, including one block for the whole text."""

    text = blob["text"]
    overlap = int(run.get("block_overlap", 128))
    sizes = [int(value) for value in run.get("block_bytes", [4096])]
    if len(text) not in sizes:
        sizes.append(len(text))
    workload = blob["workload"]
    rows = []
    metrics["block_label"] = label
    metrics["block_text_bytes"] = fmt_int(len(text))
    metrics["block_overlap"] = str(overlap)
    logger.info("block index on %s, sizes %s", label, sizes)
    reference = FMIndex(text, sample_rate=16, sa_algorithm=fm_algorithm)
    for block_bytes in sizes:
        holder: dict = {}

        def build(block_bytes=block_bytes) -> None:
            holder["index"] = BlockFMIndex(
                text,
                block_bytes=block_bytes,
                overlap=overlap,
                sample_rate=16,
                sa_algorithm=fm_algorithm,
            )

        samples = repeat_times(build, repeats, warmup)
        index = holder["index"]
        checked = 0
        for kind, pattern in workload:
            expected = reference.count(pattern)
            if expected > 40 and kind != "absent":
                continue
            if index.count(pattern) != expected:
                raise AssertionError(
                    "block count disagrees at block_bytes %d for %r"
                    % (block_bytes, pattern)
                )
            checked += 1
        if checked == 0 and workload:
            pattern = workload[0][1]
            if index.count(pattern) != reference.count(pattern):
                raise AssertionError(
                    "block count disagrees at block_bytes %d for %r"
                    % (block_bytes, pattern)
                )
        pattern = workload[0][1]
        for kind, candidate in workload:
            if kind == "analyst":
                pattern = candidate
                break

        def query(index=index, pattern=pattern):
            return index.count(pattern)

        query_times = repeat_times(query, repeats, warmup)
        build_stats = summarize_times(samples)
        query_stats = summarize_times(query_times)
        _append_trials(
            trials,
            "blocks",
            "build",
            label,
            len(text),
            b"",
            block_bytes,
            seed,
            samples,
            len(index.blocks),
        )
        rows.append(
            {
                "label": label,
                "text_bytes": len(text),
                "block_bytes": block_bytes,
                "blocks": len(index.blocks),
                "overlap": overlap,
                "build_median_seconds": build_stats["median_seconds"],
                "build_mean_seconds": build_stats["mean_seconds"],
                "build_std_seconds": build_stats["std_seconds"],
                "build_min_seconds": build_stats["min_seconds"],
                "build_max_seconds": build_stats["max_seconds"],
                "query_median_seconds": query_stats["median_seconds"],
                "index_bytes": index.index_bytes(),
            }
        )
        _put_time(metrics, "block_%d_build" % block_bytes, build_stats)
        metrics["block_%d_query_median_s" % block_bytes] = fmt_seconds(
            query_stats["median_seconds"]
        )
        metrics["block_%d_index_bytes" % block_bytes] = fmt_int(index.index_bytes())
        metrics["block_%d_blocks" % block_bytes] = str(len(index.blocks))
        if block_bytes == len(text):
            _put_time(metrics, "block_single_build", build_stats)
            metrics["block_single_query_median_s"] = fmt_seconds(
                query_stats["median_seconds"]
            )
            metrics["block_single_index_bytes"] = fmt_int(index.index_bytes())
        if block_bytes == sizes[0]:
            _put_time(metrics, "block_small_build", build_stats)
            metrics["block_small_query_median_s"] = fmt_seconds(
                query_stats["median_seconds"]
            )
            metrics["block_small_bytes"] = fmt_int(block_bytes)
            metrics["block_small_blocks"] = str(len(index.blocks))
    return rows


def _synthetic_space(prefixes, measured, run, seed, dataset):
    """Space of a random control with the same body length as selected prefixes."""

    alphabet = str(
        dataset.get("synthetic_alphabet", "abcdefghijklmnopqrstuvwxyz0123456789 .:/")
    ).encode("ascii")
    wanted = set(run.get("synthetic_labels", []))
    rows = []
    for entry in prefixes:
        if entry["label"] not in wanted or entry["copy_from"]:
            continue
        blob = measured[entry["label"]]
        n_body = len(blob["body"])
        rng = random.Random(seed + 17)
        body = bytes(alphabet[rng.randrange(len(alphabet))] for _ in range(n_body))
        log = log_from_lines([body], source="synthetic")
        sa = build_suffix_array_named(log.text, "doubling")
        index = FMIndex(log.text, sample_rate=16, sa_algorithm="doubling")
        parts = index.component_bytes()
        n = len(log.text)
        rows.append(
            {
                "label": entry["label"],
                "dataset": "synthetic",
                "text_bytes": n,
                "sa_numpy_bytes": int(sa.nbytes),
                "fm_index_bytes": parts["fm_index_bytes"],
                "bits_per_char": (parts["wavelet_bits"] / n) if n else 0.0,
                "distinct_symbols": int(
                    len(np.unique(np.frombuffer(log.text, dtype=np.uint8)))
                ),
            }
        )
    return rows


def publish_saved(output_root: str | Path | None = None) -> dict:
    """Fill the summary, the PDF, and the slides from ``metrics.json``.

    This does not time anything. The saved metrics and the chart PNGs are
    read from ``output_root``. The report source is read from the repository.

    Raises:
        FileNotFoundError: If ``results/raw/metrics.json`` is not there yet.
        ValueError: If that file is not a JSON object.
    """

    root = repo_root()
    out = Path(output_root) if output_root else root
    if not out.is_absolute():
        out = root / out
    metrics_path = out / "results" / "raw" / "metrics.json"
    if not metrics_path.is_file():
        raise FileNotFoundError(
            "no saved metrics at %s. Run the measurement before --publish-only."
            % metrics_path
        )
    loaded = json.loads(metrics_path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError("metrics.json must be a JSON object")
    metrics = {
        str(key): "" if value is None else str(value) for key, value in loaded.items()
    }
    from logsieve.publish import publish

    return publish(root, out, metrics, out / "analysis" / "charts")


def main(argv: list[str] | None = None) -> int:
    """Command line for ``scripts/run_week15.py``."""

    parser = argparse.ArgumentParser(prog="run_week15")
    parser.add_argument("--config", default="analysis/config.yaml")
    parser.add_argument("--scale", choices=("full", "smoke"), default=None)
    parser.add_argument("--output-root", default=None)
    parser.add_argument("--skip-docs", action="store_true")
    parser.add_argument(
        "--publish-only",
        action="store_true",
        help="fill the summary, PDF, and slides from results/raw/metrics.json without timing",
    )
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)
    configure_logging(verbose=args.verbose)
    if args.publish_only:
        try:
            published = publish_saved(output_root=args.output_root)
        except (FileNotFoundError, ValueError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print("wrote %s" % published["summary_md"])
        print("wrote %s" % published["report_pdf"])
        print("wrote %s" % published["slides"])
        for key in ("final_report_pdf", "final_slides"):
            if key in published:
                print("wrote %s" % published[key])
        return 0
    summary = run_week15(
        config_path=args.config,
        scale=args.scale,
        output_root=args.output_root,
        build_docs=not args.skip_docs,
    )
    print("scale: %s" % summary["scale"])
    print("dataset: %s" % summary["dataset"])
    print("wrote %s" % summary["metrics_json"])
    if summary.get("summary_md"):
        print("wrote %s" % summary["summary_md"])
    if summary.get("report_pdf"):
        print("wrote %s" % summary["report_pdf"])
    if summary.get("slides"):
        print("wrote %s" % summary["slides"])
    return 0


def _write_markdown_tables(
    table_dir,
    sa_table,
    fm_table,
    space_table,
    count_table,
    sample_rows,
    watch_rows,
    sketch_rows,
    block_rows,
) -> None:
    """Write the Markdown companions of the CSV tables."""

    def dump(name: str, headers: list[str], rows: list[list[object]]) -> None:
        (table_dir / name).write_text(_md_table(headers, rows), encoding="utf-8")

    dump(
        "sa_build.md",
        [
            "Algorithm",
            "Label",
            "Bytes",
            "Median s",
            "Mean s",
            "Std s",
            "Min s",
            "Max s",
        ],
        [
            [
                row["algorithm"],
                row["label"],
                fmt_int(row["text_bytes"]),
                *_stats_cells(row),
            ]
            for row in sa_table
        ],
    )
    dump(
        "fm_phases.md",
        ["Phase", "Label", "Bytes", "Median s", "Mean s", "Std s", "Min s", "Max s"],
        [
            [row["phase"], row["label"], fmt_int(row["text_bytes"]), *_stats_cells(row)]
            for row in fm_table
        ],
    )
    dump(
        "space.md",
        [
            "Label",
            "Text bytes",
            "Suffix array int32",
            "Python list",
            "FM-index",
            "Bits per char",
        ],
        [
            [
                row["label"],
                fmt_int(row["text_bytes"]),
                fmt_int(row["sa_numpy_bytes"]),
                (
                    "not measured"
                    if row["sa_python_bytes"] is None
                    else fmt_int(row["sa_python_bytes"])
                ),
                fmt_int(row["fm_index_bytes"]),
                fmt_ratio(row["bits_per_char"]),
            ]
            for row in space_table
        ],
    )
    dump(
        "count_latency.md",
        [
            "Method",
            "Label",
            "Bytes",
            "Pattern length",
            "Hits",
            "Median s",
            "Mean s",
            "Std s",
            "Min s",
            "Max s",
            "Workload median s",
        ],
        [
            [
                row["method"],
                row["label"],
                fmt_int(row["text_bytes"]),
                row["pattern_len"],
                row["matches"],
                *_stats_cells(row),
                fmt_seconds(row["workload_median_seconds"]),
            ]
            for row in count_table
        ],
    )
    dump(
        "sample_rate.md",
        ["k", "Hits", "Sample bytes", "Median s", "Mean s", "Std s", "Min s", "Max s"],
        [
            [
                row["sample_rate"],
                row["matches"],
                fmt_int(row["sample_bytes"]),
                *_stats_cells(row),
            ]
            for row in sample_rows
        ],
    )
    dump(
        "watch.md",
        ["Method", "Patterns", "Median s", "Mean s", "Std s", "Min s", "Max s"],
        [[row["method"], row["patterns"], *_stats_cells(row)] for row in watch_rows],
    )
    dump(
        "sketch.md",
        [
            "Width",
            "Sketch bytes",
            "Exact bytes",
            "Max overestimate",
            "Mean overestimate",
            "Candidates",
            "Top-k recall",
        ],
        [
            [
                row["width"],
                fmt_int(row["sketch_bytes"]),
                fmt_int(row["exact_counter_bytes"]),
                row["max_overestimate"],
                fmt_ratio(row["mean_overestimate"]),
                row["candidates"],
                fmt_ratio(row["recall"]),
            ]
            for row in sketch_rows
        ],
    )
    dump(
        "blocks.md",
        [
            "Block bytes",
            "Blocks",
            "Build median s",
            "Build mean s",
            "Build std s",
            "Build min s",
            "Build max s",
            "Query median s",
            "Index bytes",
        ],
        [
            [
                fmt_int(row["block_bytes"]),
                row["blocks"],
                fmt_seconds(row["build_median_seconds"]),
                fmt_seconds(row["build_mean_seconds"]),
                fmt_seconds(row["build_std_seconds"]),
                fmt_seconds(row["build_min_seconds"]),
                fmt_seconds(row["build_max_seconds"]),
                fmt_seconds(row["query_median_seconds"]),
                fmt_int(row["index_bytes"]),
            ]
            for row in block_rows
        ],
    )


if __name__ == "__main__":
    raise SystemExit(main())
