"""Fill result tokens and rebuild the summary, the report PDF, and the slides.

The Markdown sources keep tokens such as ``{{RESULT:sa_dc3_20mb_median_s}}``.
This module substitutes the strings in ``metrics.json`` and writes the files
a reader opens. A missing key is left as the token, so a short run does not
invent a number for a size it did not measure.

Chart tokens look like ``{{RESULT:chart:e1_sa_build_time}}``. They become an
image when that PNG exists, and they stay as tokens otherwise.

The PDF is drawn with matplotlib, which is the same library that writes the
charts. The slides are a zip of Office XML from ``office_pptx``. Neither
step imports python-pptx, lxml, or WeasyPrint.
"""

from __future__ import annotations

import re
from pathlib import Path

from logsieve.office_pptx import Deck, fit_in_frame, png_pixel_size

_TOKEN = re.compile(r"\{\{RESULT:([^{}]+)\}\}")
_IMG = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
_HTML_IMG = re.compile(
    r"<img\b[^>]*\bsrc=\"([^\"]+)\"[^>]*>",
    re.IGNORECASE,
)
_HTML_ALT = re.compile(r"\balt=\"([^\"]*)\"", re.IGNORECASE)

TITLE = "LogSieve: Week 15 Draft Report"
AUTHOR = "Omar Vasquez"

NAVY = "1B3A4B"
TEAL = "2F6F7E"
GOLD = "B0862C"
INK = "1F2933"
MUTED = "5C6B73"
WHITE = "FFFFFF"
PAPER = "F4F7F8"
PALE = "D5DEE2"


_PLAIN_KEYS = {
    "seed",
    "repeats",
    "warmup",
    "scale",
    "locate_pattern",
    "locate_label",
    "sketch_label",
    "block_label",
    "processor",
    "os_platform",
    "python_version",
    "numpy_version",
}


def _parse_number(value: str):
    cleaned = str(value).replace(",", "").strip()
    if cleaned == "":
        return None
    try:
        if any(mark in cleaned for mark in ".eE"):
            return float(cleaned)
        return int(cleaned)
    except ValueError:
        return None


def _sensible_number(number: float) -> str:
    if abs(number - round(number)) < 1e-6:
        return "{:,}".format(int(round(number)))
    text = "{:,.4f}".format(number).rstrip("0").rstrip(".")
    return text


def format_microseconds(raw: str) -> str:
    """Convert stored seconds into microseconds with one decimal.

    If that would still read 0.0, use nanoseconds with one decimal. The
    saved metrics only keep six digits after the decimal point in seconds,
    so a value stored as 0 is 0.0 nanoseconds here.
    """

    number = _parse_number(raw)
    if number is None:
        return str(raw)
    micros = float(number) * 1000000.0
    if abs(round(micros, 1)) < 0.05:
        nanos = float(number) * 1000000000.0
        return "{:,.1f} ns".format(nanos)
    return "{:,.1f}".format(micros)


def format_seconds_3(raw: str) -> str:
    """Three decimal places, for the suffix array build table."""

    number = _parse_number(raw)
    if number is None:
        return str(raw)
    return "{:,.3f}".format(float(number))


def format_duration(raw: str) -> str:
    """A time phrase that does not round a small value down to 0 seconds.

    Anything under 0.001 seconds is written in microseconds, using the
    digits that are still in the saved string.
    """

    number = _parse_number(raw)
    if number is None:
        return str(raw)
    seconds = float(number)
    if abs(seconds) < 0.001:
        micros = seconds * 1000000.0
        if abs(micros) < 0.05:
            nanos = seconds * 1000000000.0
            return "{:,.1f} nanoseconds".format(nanos)
        if abs(micros - round(micros)) < 0.05:
            return "{:,.0f} microseconds".format(micros)
        return "{:,.1f} microseconds".format(micros)
    if abs(seconds) >= 1000:
        return "{:,.3f} seconds".format(seconds)
    text = "{:.4f}".format(abs(seconds)).rstrip("0").rstrip(".")
    if seconds < 0:
        text = "-" + text
    return text + " seconds"


def format_count_phrase(raw: str) -> str:
    """Workload count time, in microseconds, with seconds beside a larger value."""

    number = _parse_number(raw)
    if number is None:
        return str(raw)
    seconds = float(number)
    micros = seconds * 1000000.0
    if abs(micros - round(micros)) < 0.05:
        micro_text = "{:,.0f}".format(micros)
    else:
        micro_text = "{:,.1f}".format(micros)
    if abs(seconds) < 0.001:
        return "%s microseconds" % micro_text
    seconds_text = "{:.4f}".format(abs(seconds)).rstrip("0").rstrip(".")
    return "%s microseconds (%s seconds)" % (micro_text, seconds_text)


def format_metric(key: str, value: str) -> str:
    """Format one saved metric for the report.

    Byte counts and large integers get thousands separators. A mean
    overestimate such as 2217.5000 drops the extra zeros. The dataset
    path is always the repository-relative log, and the hostname is not
    printed.
    """

    if key == "dataset_path" or key.endswith("_dataset_path"):
        return "data/raw/SSH.log, relative to the repository root"
    if key == "hostname":
        return ""
    if (
        key.startswith("prose_")
        or key in _PLAIN_KEYS
        or key.endswith("_status")
        or key.endswith("_pct")
    ):
        return str(value)
    if "recall" in key:
        number = _parse_number(value)
        if number is None:
            return str(value)
        if abs(float(number) - round(float(number))) < 1e-9:
            return "%.1f" % float(number)
        return _sensible_number(float(number))
    if (
        "mean_overestimate" in key
        or key.endswith("_loglog_slope")
        or "bits_per_char" in key
    ):
        number = _parse_number(value)
        if number is None:
            return str(value)
        return _sensible_number(float(number))
    if key.endswith("_s"):
        return format_duration(value)
    number = _parse_number(value)
    if number is None:
        return str(value)
    if isinstance(number, float) and abs(number - round(number)) > 1e-6:
        return _sensible_number(number)
    if abs(float(number)) >= 1000:
        return "{:,}".format(int(round(float(number))))
    if isinstance(number, int):
        return str(number)
    return _sensible_number(float(number))


def _metric(metrics: dict[str, str], key: str) -> str:
    raw = metrics.get(key, "")
    if raw == "":
        return "not recorded"
    return format_metric(key, str(raw))


def _count_phrase(metrics: dict[str, str], key: str) -> str:
    raw = metrics.get(key, "")
    if raw == "":
        return "not recorded"
    return format_count_phrase(str(raw))


def _overestimate_percent(metrics: dict[str, str]) -> str:
    """Max overestimate as a percent of the updates, from the saved metrics."""

    over = _parse_number(str(metrics.get("sketch_w64_max_overestimate", "")))
    updates = _parse_number(str(metrics.get("sketch_updates", "")))
    if over is None or updates is None or float(updates) == 0:
        return "not recorded"
    return "%.0f percent" % (100.0 * float(over) / float(updates))


def narrative_metrics(metrics: dict[str, str]) -> dict[str, str]:
    """Sentences whose numbers come from the saved metrics.

    The three sections do different jobs. The executive summary is short.
    The discussion explains the trade. The conclusion answers the four
    questions in order.
    """

    doubling = _metric(metrics, "sa_doubling_20mb_median_s")
    radix = _metric(metrics, "sa_radix_20mb_median_s")
    dc3 = _metric(metrics, "sa_dc3_20mb_median_s")
    fm_count = _count_phrase(metrics, "count_fm_20mb_workload_median_s")
    sa_count = _count_phrase(metrics, "count_sa_20mb_workload_median_s")
    find_count = _count_phrase(metrics, "count_find_20mb_workload_median_s")
    aho = _metric(metrics, "watch_5mb_aho_500_median_s")
    fm_watch = _metric(metrics, "watch_5mb_fm_500_median_s")
    fm_bytes = _metric(metrics, "space_20mb_fm_bytes")
    sa_bytes = _metric(metrics, "space_20mb_sa_numpy_bytes")
    k4 = _metric(metrics, "locate_k4_median_s")
    k64 = _metric(metrics, "locate_k64_median_s")
    one_q = _metric(metrics, "block_single_query_median_s")
    many_q = _metric(metrics, "block_small_query_median_s")
    many_n = _metric(metrics, "block_small_blocks")
    prose_exec = (
        "On the 20 MB prefix, doubling built the suffix array in a median of %s, "
        "ahead of radix at %s and DC3 (difference cover modulo 3) at %s, so the "
        "linear-time builders do not win in this Python program. A count on that "
        "same prefix is %s for the Ferragina-Manzini index (FM-index), %s for the "
        "suffix array, and %s for str.find, and the index takes %s bytes against "
        "%s for the int32 suffix array. Two results surprised me: locate got "
        "faster as the sample got sparser (%s at k = 4, %s at k = 64), and one "
        "block took %s to answer a query that %s smaller indexes finished in %s."
        % (
            doubling,
            radix,
            dc3,
            fm_count,
            sa_count,
            find_count,
            fm_bytes,
            sa_bytes,
            k4,
            k64,
            one_q,
            many_n,
            many_q,
        )
    )
    prose_discussion = (
        "Doubling sorts pairs with numpy, so the heavy work is in C, while radix "
        "doubling and DC3 do their counting in Python loops. That is why doubling's "
        "median of %s at 20 MB beat radix at %s and DC3 at %s, even though DC3 is "
        "the linear algorithm on paper. The space side of the choice goes the other "
        "way. The FM-index is %s bytes at 20 MB, against %s bytes for the int32 "
        "suffix array, which is the compression I wanted, but that smaller index "
        "is the slower count (%s against %s). The watch list makes the same point "
        "once the index exists: repeated FM-index counts of 500 patterns took %s, "
        "and one Aho-Corasick pass took %s, so the index wins on the query and the "
        "automaton is what I want when I have not paid for the build."
        % (
            doubling,
            radix,
            dc3,
            fm_bytes,
            sa_bytes,
            fm_count,
            sa_count,
            fm_watch,
            aho,
        )
    )
    prose_conclusion = (
        "The first question was whether the suffix array stays the fastest count "
        "as the log grows, and it does, at %s on the 20 MB prefix, then the "
        "FM-index at %s, then str.find at %s. The second question was whether the "
        "FM-index saves space, and it does, %s bytes against %s for the int32 "
        "suffix array, with the slower count as the price. The third question was "
        "whether locate gets slower as k grows. I expected that, because it did "
        "on the 2,000 line prefix, but at 5 MB it fell from %s at k = 4 to %s at "
        "k = 64, and I have not isolated the cause. The fourth question was the "
        "watch list. The FM-index query of 500 patterns (%s) beat one Aho-Corasick "
        "pass (%s), so the index wins when the text will be searched again and the "
        "automaton wins when I only walk the log once."
        % (
            sa_count,
            fm_count,
            find_count,
            fm_bytes,
            sa_bytes,
            k4,
            k64,
            fm_watch,
            aho,
        )
    )
    return {
        "prose_exec": prose_exec,
        "prose_discussion": prose_discussion,
        "prose_conclusion": prose_conclusion,
        "sketch_over_pct": _overestimate_percent(metrics),
    }


def fill_text(
    template: str,
    metrics: dict[str, str],
    chart_dir: Path | None,
    image_prefix: str,
    image_mode: str,
) -> str:
    """Replace ``{{RESULT:...}}`` tokens.

    Args:
        template: Source text containing tokens.
        metrics: Flat map of token name to already formatted text.
        chart_dir: Directory of PNG charts. Missing files leave the token.
        image_prefix: Path prefix written into the image link.
        image_mode: ``html`` for the report, ``markdown`` for the summary.
    """

    def replace(match: re.Match) -> str:
        key = match.group(1)
        if key.startswith("chart:"):
            name = key.split(":", 1)[1]
            if chart_dir is not None and (chart_dir / ("%s.png" % name)).is_file():
                src = "%s/%s.png" % (image_prefix.rstrip("/"), name)
                if image_mode == "markdown":
                    return "![%s](%s)" % (name, src)
                return (
                    '<p class="center"><img class="figure" src="%s" alt="%s"></p>'
                    % (src, name)
                )
            return match.group(0)
        if key.startswith("us:"):
            raw_key = key[3:]
            if raw_key not in metrics or metrics[raw_key] == "":
                return match.group(0)
            return format_microseconds(str(metrics[raw_key]))
        if key.startswith("s3:"):
            raw_key = key[3:]
            if raw_key not in metrics or metrics[raw_key] == "":
                return match.group(0)
            return format_seconds_3(str(metrics[raw_key]))
        if key.startswith("cp:"):
            raw_key = key[3:]
            if raw_key not in metrics or metrics[raw_key] == "":
                return match.group(0)
            return format_count_phrase(str(metrics[raw_key]))
        if key in metrics and metrics[key] != "":
            return format_metric(key, str(metrics[key]))
        return match.group(0)

    return _TOKEN.sub(replace, template)


def _refresh_watch_chart(output_root: Path, metrics: dict[str, str]) -> None:
    """Redraw the watch-list chart from the saved CSV, without timing.

    The caption is the 5 MB list. If that label is in the file, only those
    rows are plotted, so KMP is not a vertical line between two prefixes.
    """

    csv_path = output_root / "results" / "processed" / "watch.csv"
    if not csv_path.is_file():
        return
    import csv

    from logsieve.charts import chart_watch

    with csv_path.open(encoding="utf-8", newline="") as handle:
        loaded = list(csv.DictReader(handle))
    parsed = []
    for row in loaded:
        if not row.get("patterns"):
            continue
        parsed.append(
            {
                "label": row.get("label", ""),
                "method": row.get("method", ""),
                "patterns": int(float(row["patterns"])),
                "median_seconds": float(row["median_seconds"]),
                "std_seconds": float(row.get("std_seconds") or 0),
            }
        )
    labels = {row["label"] for row in parsed}
    if "5mb" in labels:
        parsed = [row for row in parsed if row["label"] == "5mb"]
    if not parsed:
        return
    seed_text = str(metrics.get("seed", "5300")).replace(",", "")
    repeat_text = str(metrics.get("repeats", "5")).replace(",", "")
    try:
        seed = int(float(seed_text))
        repeats = int(float(repeat_text))
    except ValueError:
        seed, repeats = 5300, 5
    chart_watch(
        output_root / "analysis" / "charts" / "e5_watch.png",
        parsed,
        seed,
        repeats,
    )


def _refresh_sketch_chart(output_root: Path, metrics: dict[str, str]) -> None:
    """Redraw the Count-Min chart from the saved CSV, without timing."""

    csv_path = output_root / "results" / "processed" / "sketch.csv"
    if not csv_path.is_file():
        csv_path = output_root / "analysis" / "tables" / "sketch.csv"
    if not csv_path.is_file():
        return
    import csv

    from logsieve.charts import chart_sketch

    with csv_path.open(encoding="utf-8", newline="") as handle:
        loaded = list(csv.DictReader(handle))
    parsed = []
    for row in loaded:
        if not row.get("width"):
            continue
        parsed.append(
            {
                "width": int(float(row["width"])),
                "max_overestimate": float(row["max_overestimate"]),
                "recall": float(row["recall"]),
            }
        )
    if not parsed:
        return
    seed_text = str(metrics.get("seed", "5300")).replace(",", "")
    repeat_text = str(metrics.get("repeats", "5")).replace(",", "")
    try:
        seed = int(float(seed_text))
        repeats = int(float(repeat_text))
    except ValueError:
        seed, repeats = 5300, 5
    chart_sketch(
        output_root / "analysis" / "charts" / "e6_sketch.png",
        parsed,
        seed,
        repeats,
    )


def _refresh_sample_chart(output_root: Path, metrics: dict[str, str]) -> None:
    """Redraw the sample rate chart from the saved CSV, without timing."""

    csv_path = output_root / "results" / "processed" / "sample_rate.csv"
    if not csv_path.is_file():
        csv_path = output_root / "analysis" / "tables" / "sample_rate.csv"
    if not csv_path.is_file():
        return
    import csv

    from logsieve.charts import chart_sample_rate

    with csv_path.open(encoding="utf-8", newline="") as handle:
        loaded = list(csv.DictReader(handle))
    parsed = []
    for row in loaded:
        if not row.get("sample_rate"):
            continue
        parsed.append(
            {
                "sample_rate": int(float(row["sample_rate"])),
                "median_seconds": float(row["median_seconds"]),
                "std_seconds": float(row["std_seconds"]),
                "sample_bytes": int(float(row["sample_bytes"])),
                "matches": row.get("matches", ""),
            }
        )
    if not parsed:
        return
    seed_text = str(metrics.get("seed", "5300")).replace(",", "")
    repeat_text = str(metrics.get("repeats", "5")).replace(",", "")
    try:
        seed = int(float(seed_text))
        repeats = int(float(repeat_text))
    except ValueError:
        seed, repeats = 5300, 5
    chart_sample_rate(
        output_root / "analysis" / "charts" / "e4_sample_tradeoff.png",
        parsed,
        seed,
        repeats,
    )


def publish(
    repo: Path, output_root: Path, metrics: dict[str, str], chart_dir: Path
) -> dict[str, str]:
    """Write the summary, the PDF, and the slides under ``output_root``.

    Templates are always read from ``repo``. Outputs go under ``output_root``,
    which is the repository itself for a normal run.
    """

    metrics = dict(metrics)
    metrics.update(narrative_metrics(metrics))
    _refresh_watch_chart(output_root, metrics)
    _refresh_sketch_chart(output_root, metrics)
    _refresh_sample_chart(output_root, metrics)

    # Derived numbers and the three extra charts only re-plot saved tables.
    from logsieve.final import derived_metrics, draw_extra_charts, write_derived_tables

    tables_dir = output_root / "analysis" / "tables"
    if tables_dir.is_dir():
        write_derived_tables(tables_dir)
        seed_text = str(metrics.get("seed", "5300")).replace(",", "")
        repeat_text = str(metrics.get("repeats", "5")).replace(",", "")
        try:
            draw_extra_charts(
                output_root, int(float(seed_text)), int(float(repeat_text))
            )
        except ValueError:
            draw_extra_charts(output_root, 5300, 5)
        metrics.update(derived_metrics(tables_dir))
    summary_template = (repo / "analysis" / "templates" / "summary.md").read_text(
        encoding="utf-8"
    )
    report_template = (repo / "docs" / "final_report_draft.md").read_text(
        encoding="utf-8"
    )
    summary = fill_text(
        summary_template,
        metrics,
        chart_dir,
        image_prefix="../analysis/charts",
        image_mode="markdown",
    )
    summary_path = output_root / "results" / "summary.md"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(summary, encoding="utf-8")

    report = fill_text(
        report_template,
        metrics,
        chart_dir,
        image_prefix="analysis/charts",
        image_mode="html",
    )
    pdf_path = output_root / "docs" / "final_report_draft.pdf"
    build_pdf(report, pdf_path, output_root)

    slides_path = output_root / "slides" / "draft_presentation.pptx"
    build_slides(slides_path, metrics, chart_dir)
    written = {
        "summary_md": str(summary_path),
        "report_pdf": str(pdf_path),
        "slides": str(slides_path),
    }

    # The final submission files are built from the same saved numbers.
    from logsieve.final import publish_final

    written.update(publish_final(repo, output_root, metrics, chart_dir))
    return written


def _text_width_in(text: str, size: float, fontname: str, weight: str) -> float:
    """Width of ``text`` in inches, from the matplotlib font."""

    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath

    if text == "":
        return 0.0
    prop = FontProperties(family=fontname, size=size, weight=weight)
    path = TextPath((0, 0), text, size=size, prop=prop)
    if path.vertices.size == 0:
        return 0.0
    return float(path.vertices[:, 0].max() - path.vertices[:, 0].min()) / 72.0


def _wrap_long_token(
    token: str,
    max_width_in: float,
    size: float,
    fontname: str,
    weight: str,
) -> list[str]:
    """Break a URL or a path without inserting spaces inside it."""

    parts = re.split(r"(?<=[/._-])", token)
    lines: list[str] = []
    current = ""
    for part in parts:
        if part == "":
            continue
        trial = current + part
        if current and _text_width_in(trial, size, fontname, weight) <= max_width_in:
            current = trial
            continue
        if current:
            lines.append(current)
            current = ""
        if _text_width_in(part, size, fontname, weight) <= max_width_in:
            current = part
            continue
        chunk = ""
        for char in part:
            nxt = chunk + char
            if chunk and _text_width_in(nxt, size, fontname, weight) > max_width_in:
                lines.append(chunk)
                chunk = char
            else:
                chunk = nxt
        current = chunk
    if current:
        lines.append(current)
    return lines


def wrap_to_width(
    text: str,
    max_width_in: float,
    size: float,
    fontname: str,
    weight: str,
) -> list[str]:
    """Wrap ``text`` so each line is no wider than ``max_width_in`` inches."""

    cleaned = text.replace("`", "")
    if cleaned == "":
        return [""]
    lines: list[str] = []
    for paragraph in cleaned.split("\n"):
        if paragraph == "":
            lines.append("")
            continue
        current = ""
        for word in paragraph.split(" "):
            if word == "":
                continue
            long_token = _text_width_in(word, size, fontname, weight) > max_width_in
            if long_token:
                if current:
                    lines.append(current)
                    current = ""
                lines.extend(
                    _wrap_long_token(word, max_width_in, size, fontname, weight)
                )
                continue
            trial = word if current == "" else current + " " + word
            if _text_width_in(trial, size, fontname, weight) <= max_width_in:
                current = trial
                continue
            if current:
                lines.append(current)
            if _text_width_in(word, size, fontname, weight) <= max_width_in:
                current = word
                continue
            lines.extend(_wrap_long_token(word, max_width_in, size, fontname, weight))
            current = ""
        if current:
            lines.append(current)
    return lines or [""]


def _plain_html(text: str) -> str:
    """Turn the small amount of HTML in the report source into Markdown lines."""

    def image(match: re.Match) -> str:
        tag = match.group(0)
        src = match.group(1)
        alt_match = _HTML_ALT.search(tag)
        alt = alt_match.group(1) if alt_match else "figure"
        return "\n![%s](%s)\n" % (alt, src)

    text = re.sub(
        r'<div class="pagebreak">\s*</div>',
        "\n@@PAGEBREAK@@\n",
        text,
        flags=re.IGNORECASE,
    )
    text = _HTML_IMG.sub(image, text)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<h1[^>]*>", "\n# ", text, flags=re.IGNORECASE)
    text = re.sub(r"</h1>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<h2[^>]*>", "\n## ", text, flags=re.IGNORECASE)
    text = re.sub(r"</h2>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<h3[^>]*>", "\n### ", text, flags=re.IGNORECASE)
    text = re.sub(r"</h3>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</p>", "\n\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<code>(.*?)</code>", r"`\1`", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", "", text)
    return text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")


def _blocks(markdown_text: str) -> list[dict]:
    """Split the report into headings, paragraphs, tables, and images."""

    lines = _plain_html(markdown_text).replace("\r\n", "\n").split("\n")
    blocks: list[dict] = []
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            index += 1
            continue
        if line == "@@PAGEBREAK@@":
            blocks.append({"kind": "pagebreak"})
            index += 1
            continue
        image = _IMG.search(line)
        if image and line.startswith("!["):
            blocks.append(
                {"kind": "image", "alt": image.group(1), "src": image.group(2).strip()}
            )
            index += 1
            continue
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            blocks.append(
                {"kind": "heading", "level": level, "text": line[level:].strip()}
            )
            index += 1
            continue
        if line.startswith("|"):
            rows = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                raw = lines[index].strip().strip("|")
                cells = [cell.strip() for cell in raw.split("|")]
                if not all(set(cell) <= set("-: ") and cell for cell in cells):
                    rows.append(cells)
                index += 1
            if rows:
                blocks.append({"kind": "table", "header": rows[0], "rows": rows[1:]})
            continue
        paragraph = [line]
        index += 1
        while index < len(lines):
            nxt = lines[index].strip()
            if (
                not nxt
                or nxt.startswith("#")
                or nxt.startswith("|")
                or nxt.startswith("![")
            ):
                break
            paragraph.append(nxt)
            index += 1
        blocks.append({"kind": "paragraph", "text": " ".join(paragraph)})
    return blocks


def build_pdf(
    markdown_text: str,
    target: Path,
    base_url: Path,
    title: str = TITLE,
    image_scale: float = 1.0,
) -> None:
    """Render the filled report Markdown to a PDF with matplotlib.

    A line ``<div class="pagebreak"></div>`` starts a new page. ``title`` is
    written into the PDF metadata. ``image_scale`` is the share of the text
    width a figure may use, so a longer report can keep its charts smaller.

    matplotlib is the same library that draws the charts, so this step does
    not load another native library. Missing images are named in the text
    instead of aborting the file.
    """

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.image as mpimg
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    page_w, page_h = 8.5, 11.0
    left, right, top, bottom = 0.7, 0.7, 0.65, 0.6
    width = page_w - left - right

    class _Pages:
        def __init__(self) -> None:
            self.pdf = None
            self.fig = None
            self.ax = None
            self.y = 0.0
            self.number = 0

        def start(self, pdf) -> None:
            self.pdf = pdf
            self._new()

        def _new(self) -> None:
            if self.fig is not None:
                self.ax.text(
                    page_w / 2,
                    0.32,
                    str(self.number),
                    ha="center",
                    va="center",
                    fontsize=10,
                    color="#222222",
                    fontname="DejaVu Serif",
                )
                self.pdf.savefig(self.fig)
                plt.close(self.fig)
            self.number += 1
            self.fig = plt.figure(figsize=(page_w, page_h))
            self.ax = self.fig.add_axes((0, 0, 1, 1))
            self.ax.set_xlim(0, page_w)
            self.ax.set_ylim(0, page_h)
            self.ax.axis("off")
            self.y = page_h - top

        def finish(self) -> None:
            if self.fig is not None:
                self.ax.text(
                    page_w / 2,
                    0.32,
                    str(self.number),
                    ha="center",
                    va="center",
                    fontsize=10,
                    color="#222222",
                    fontname="DejaVu Serif",
                )
                self.pdf.savefig(self.fig)
                plt.close(self.fig)
                self.fig = None

        def ensure(self, height: float) -> None:
            if self.y - height < bottom:
                self._new()

        def write(
            self,
            text: str,
            size: float,
            weight: str = "normal",
            color: str = "#111111",
            font: str = "DejaVu Serif",
            gap: float = 0.08,
        ) -> None:
            lines = wrap_to_width(text, width - 0.12, size, font, weight)
            line_h = size * 1.35 / 72.0
            for line in lines:
                self.ensure(line_h)
                self.ax.text(
                    left,
                    self.y,
                    line,
                    ha="left",
                    va="top",
                    fontsize=size,
                    fontweight=weight,
                    color=color,
                    fontname=font,
                )
                self.y -= line_h
            self.y -= gap

        def image(self, src: str, alt: str) -> None:
            path = Path(src)
            if not path.is_absolute():
                path = base_url / src
            if not path.is_file():
                self.write("[%s]" % alt, 10, color="#444444")
                return
            image = mpimg.imread(path)
            aspect = image.shape[0] / max(1, image.shape[1])
            draw_w = width * image_scale
            draw_h = draw_w * aspect
            max_h = page_h - top - bottom - 0.3
            if draw_h > max_h:
                draw_h = max_h
                draw_w = draw_h / aspect
            self.ensure(draw_h + 0.05)
            x0 = left + (width - draw_w) / 2
            self.ax.imshow(
                image,
                extent=(x0, x0 + draw_w, self.y - draw_h, self.y),
                aspect="auto",
                interpolation="hanning",
                zorder=1,
            )
            self.ax.set_xlim(0, page_w)
            self.ax.set_ylim(0, page_h)
            self.y -= draw_h + 0.1

        def table(self, header: list[str], rows: list[list[str]]) -> None:
            cols = max(len(header), max((len(row) for row in rows), default=0))
            if cols == 0:
                return
            size = 8 if cols <= 6 else 6.5
            col_w = width / cols

            def wrapped(cells: list[str]) -> list[list[str]]:
                padded = list(cells) + [""] * (cols - len(cells))
                inner = max(0.3, col_w - 0.08)
                return [
                    wrap_to_width(
                        cell,
                        inner,
                        size,
                        "DejaVu Sans",
                        "normal",
                    )
                    for cell in padded[:cols]
                ]

            def paint(cells: list[str], header_row: bool) -> None:
                wrapped_cells = wrapped(cells)
                nlines = max(len(cell) for cell in wrapped_cells)
                line_h = size * 1.25 / 72.0
                row_h = nlines * line_h + 0.06
                self.ensure(row_h)
                top_y = self.y
                bottom_y = self.y - row_h
                for col, lines in enumerate(wrapped_cells):
                    x = left + col * col_w
                    if header_row:
                        self.ax.add_patch(
                            plt.Rectangle(
                                (x, bottom_y),
                                col_w,
                                row_h,
                                facecolor="#f3f3f3",
                                edgecolor="#333333",
                                linewidth=0.4,
                                zorder=0,
                            )
                        )
                    else:
                        self.ax.add_patch(
                            plt.Rectangle(
                                (x, bottom_y),
                                col_w,
                                row_h,
                                facecolor="white",
                                edgecolor="#333333",
                                linewidth=0.4,
                                zorder=0,
                            )
                        )
                    for line_i, line in enumerate(lines):
                        self.ax.text(
                            x + 0.03,
                            top_y - 0.03 - line_i * line_h,
                            line,
                            ha="left",
                            va="top",
                            fontsize=size,
                            fontweight="bold" if header_row else "normal",
                            color="#111111",
                            fontname="DejaVu Sans",
                            zorder=2,
                        )
                self.y = bottom_y

            paint(header, True)
            for row in rows:
                if self.y - 0.3 < bottom:
                    self._new()
                    paint(header, True)
                paint(row, False)
            self.y -= 0.12

    pages = _Pages()
    target.parent.mkdir(parents=True, exist_ok=True)
    with PdfPages(str(target)) as pdf:
        info = pdf.infodict()
        info["Title"] = title
        info["Author"] = AUTHOR
        info["Creator"] = AUTHOR
        pages.start(pdf)
        for block in _blocks(markdown_text):
            kind = block["kind"]
            if kind == "pagebreak":
                pages._new()
                continue
            if kind == "heading":
                size = {1: 16, 2: 13.5}.get(block["level"], 12)
                pages.write(block["text"], size, weight="bold", gap=0.1)
            elif kind == "image":
                pages.image(block["src"], block["alt"] or "figure")
            elif kind == "table":
                pages.table(block["header"], block["rows"])
            else:
                text = block["text"]
                if text.lower().startswith("figure ") or text.lower().startswith(
                    "table "
                ):
                    pages.write(text, 10, gap=0.12)
                else:
                    pages.write(text, 11, gap=0.1)
        pages.finish()
    _stamp_pdf(target, title)


def _stamp_pdf(path: Path, title: str = TITLE) -> None:
    """Set the PDF author with pypdf when that pure-Python package is installed."""

    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        return
    reader = PdfReader(str(path))
    writer = PdfWriter()
    writer.append(reader)
    writer.add_metadata(
        {
            "/Title": title,
            "/Author": AUTHOR,
            "/Creator": AUTHOR,
            "/Producer": AUTHOR,
        }
    )
    with path.open("wb") as handle:
        writer.write(handle)


def build_slides(target: Path, metrics: dict[str, str], chart_dir: Path) -> None:
    """Write the 12 slide Week 15 report.

    Numeric claims that are not from the Week 14 run stay as tokens until
    ``metrics`` has them. A chart is embedded when its PNG is present.
    """

    deck = Deck()

    def value(key: str) -> str:
        if key in metrics and metrics[key] != "":
            return format_metric(key, str(metrics[key]))
        return "{{RESULT:%s}}" % key

    def add_slide():
        slide = deck.add_slide()
        slide.rect(0, 0, 13.333, 7.5, PAPER)
        slide.rect(0, 0, 0.18, 7.5, NAVY)
        return slide

    def footer(slide, number: int) -> None:
        slide.text(
            0.45,
            7.08,
            10.5,
            0.32,
            "LogSieve  |  CSC 5300  |  Omar Vasquez  |  Week 15 report",
            size=12,
            color=MUTED,
        )
        slide.text(
            12.2,
            7.08,
            0.8,
            0.32,
            str(number),
            size=12,
            color=MUTED,
            align="right",
        )

    def header(slide, title: str) -> None:
        slide.text(0.5, 0.28, 12.2, 0.55, title, size=30, bold=True, color=NAVY)
        slide.rect(0.5, 0.95, 2.2, 0.03, GOLD)

    def chart_or_token(slide, token: str, x, y, w, h) -> None:
        name = token.split(":")[-1]
        path = chart_dir / ("%s.png" % name)
        if path.is_file():
            x, y, w, h = fit_in_frame(x, y, w, h, *png_pixel_size(path.read_bytes()))
            slide.picture(str(path), x, y, w, h)
            return
        slide.rect(x, y, w, h, WHITE, line=TEAL, rounded=True)
        slide.text(
            x + 0.3,
            y + 0.35,
            w - 0.6,
            h - 0.5,
            "Chart is written by the measurement run.\n{{RESULT:%s}}" % token,
            size=18,
            color=MUTED,
        )

    slide = deck.add_slide()
    slide.rect(0, 0, 13.333, 7.5, NAVY)
    slide.text(
        0.8,
        1.5,
        11.5,
        0.4,
        "CSC 5300 Advanced Algorithms",
        size=16,
        color=GOLD,
    )
    slide.text(0.8, 2.05, 11.5, 1.1, "LogSieve", size=54, bold=True, color=WHITE)
    slide.text(
        0.8,
        3.3,
        11,
        1.0,
        "A compressed full text index for security log search",
        size=26,
        color=WHITE,
    )
    slide.text(
        0.8,
        5.1,
        11,
        1.3,
        "Omar Vasquez\nDr. Moody Amakobe\nConcordia University Texas\nWeek 15 report",
        size=18,
        color=PALE,
    )

    slide = add_slide()
    header(slide, "Problem and motivation")
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.4,
        [
            "A big part of my day at work is searching logs for exact answers to questions like these:",
            "Did this address show up? Did this user fail a password? Is this short token anywhere in yesterday's log?",
            "Those strings are usually pieces of a line, so an index built on whole words cannot find them.",
            "That leaves a full scan, which works, but it rereads the whole file every time I ask a new question.",
            "LogSieve fixes that by building the index once, so every question after that is answered from the index instead of the log.",
        ],
        size=22,
    )
    footer(slide, 2)

    slide = add_slide()
    header(slide, "Questions I am measuring")
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.4,
        [
            "To see whether building the index once is worth it, I measured four things.",
            "1. How does Ferragina-Manzini index (FM-index) count time compare with a scan and with a plain suffix array as the log grows?",
            "2. How much space does the compressed index save against a suffix array, once real bytes are counted?",
            "3. How does the suffix array sample rate trade locate speed for memory?",
            "4. When is one pass of Aho-Corasick the better tool for a watch list, and when does the index win?",
        ],
        size=22,
    )
    footer(slide, 3)

    slide = add_slide()
    header(slide, "High level architecture")
    slide.bullets(
        0.55,
        1.25,
        7.3,
        5.5,
        [
            "Here is how LogSieve turns a log file into something it can search. Ingest joins the lines and appends one sentinel byte.",
            "A suffix array is built by doubling, by radix doubling, or by DC3.",
            "The Burrows-Wheeler Transform is stored in a wavelet tree.",
            "Backward search counts. A sampled suffix array locates.",
            "The line table turns a byte offset into a line number.",
            "Scans, Aho-Corasick, and a Count-Min sketch stay in the program as controls.",
        ],
        size=20,
    )
    slide.text(
        8.1,
        1.5,
        4.6,
        4.8,
        "Log file\n    |\n    v\nIngest + sentinel\n    |\n    v\nSuffix array\n    |\n    v\nBWT + wavelet tree\n    |\n    v\nCount, then locate\n    |\n    v\nLine number",
        size=18,
        color=NAVY,
    )
    footer(slide, 4)

    slide = add_slide()
    header(slide, "Key algorithms: suffix array and BWT")
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.4,
        [
            "Everything starts with the suffix array, and I built it three ways. Prefix doubling (Manber and Myers; Amakobe section 10.5) is the Week 14 builder. One pass is a comparison sort, so the build is O(n log squared n).",
            "Radix doubling uses a counting sort on each rank. There are O(log n) passes, so the build is O(n log n).",
            "DC3 (difference cover modulo 3; Kärkkäinen, Sanders, and Burkhardt, 2006) sorts suffixes in linear time by recursing on two of every three positions.",
            "The Burrows-Wheeler Transform is one pass over the suffix array. The inverse is the LF map, kept so a round trip test can fail loudly.",
            "Tests check all three builders against a direct sort of the suffixes.",
        ],
        size=20,
    )
    footer(slide, 5)

    slide = add_slide()
    header(slide, "Key algorithms: the FM-index")
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.4,
        [
            "The suffix array is too big to keep, so the FM-index replaces it. Ferragina and Manzini count a pattern from the right. Each step is a rank on the BWT.",
            "The wavelet tree answers that rank in O(log sigma). A pattern of length m therefore counts in O(m log sigma).",
            "Locate walks the LF map until it hits a sampled suffix array row. With sample rate k, one hit is O(k log sigma).",
            "The rank directory samples the 1-bit count every 512 bits (Amakobe section 12.5.2 and section 12.5.3).",
            "The full suffix array is dropped after the samples are taken. Count does not need it.",
        ],
        size=20,
    )
    footer(slide, 6)

    slide = add_slide()
    header(slide, "Controls: scans, the sketch, and blocks")
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.4,
        [
            "To know whether the index is really faster, I kept the tools it replaces as controls. The naive scan, Knuth-Morris-Pratt (KMP; Amakobe section 10.3), str.find, and Aho-Corasick answer the same count.",
            "Aho-Corasick reads the text once for a whole watch list. That is the right comparison when there is no index yet.",
            "The Count-Min sketch (Amakobe section 13.4.2) estimates address frequencies. It now keeps a candidate list while the stream is read.",
            "A block index splits a long text into FM-indexes with an overlap, for the case where one index does not fit.",
            "A pattern longer than the overlap is answered by a scan, so the block index stays exact.",
        ],
        size=20,
    )
    footer(slide, 7)

    slide = add_slide()
    header(slide, "Early results from the Week 14 run")
    slide.bullets(
        0.55,
        1.25,
        12.2,
        5.5,
        [
            "The Week 14 run was a first look on a smaller prefix. These numbers are from my Windows 11 PC, CPython 3.14.7, seed 5300, five trials.",
            "On the 50,000 line OpenSSH prefix (5,561,038 bytes) the FM-index build median is 7.855 seconds. The mean is 7.948 seconds, the standard deviation is 0.205 seconds, and the interquartile range (IQR) is 0.329 seconds.",
            "Count, median across the workload: suffix array 0.0092 ms, FM-index 0.103 ms, str.find 1.957 ms, naive scan 30.44 ms, KMP 236.6 ms.",
            "Space on that prefix: FM-index 16,296,974 bytes, int32 suffix array 22,244,152 bytes, Python list of the same array 200,197,424 bytes.",
            "That order is the median across patterns. It is not the order of every pattern. KMP's time is partly the interpreter.",
        ],
        size=18,
    )
    footer(slide, 8)

    slide = add_slide()
    header(slide, "What the full run recorded")
    slide.bullets(
        0.55,
        1.2,
        6.3,
        5.5,
        [
            "After that first look, the full run scaled up to the whole test plan. It used prefixes near 1, 2, 5, 10, and 20 MB of the OpenSSH log, five trials after one warmup, seed 5300.",
            "Every timed series stores the mean, the sample standard deviation, the median, the minimum, and the maximum.",
            "Sample rates 4, 8, 16, 32, and 64 on the 5 MB target. Watch lists through 500 patterns. Sketch widths 64, 256, 1024, and 4096.",
            "Block sizes 256 KB, 1 MB, and 4 MB, plus one block for the whole prefix.",
            "Counts were checked against the scan before a timing was kept.",
        ],
        size=16,
    )
    chart_or_token(slide, "chart:e2_space", 6.9, 1.2, 6.0, 5.4)
    footer(slide, 9)

    slide = add_slide()
    header(slide, "Week 15 results")

    def count_value(key: str) -> str:
        if key in metrics and metrics[key] != "":
            return format_count_phrase(str(metrics[key]))
        return "{{RESULT:%s}}" % key

    slide.bullets(
        0.4,
        1.15,
        6.3,
        5.6,
        [
            "At 20 MB, doubling built the suffix array in %s, radix in %s, and DC3 in %s, so doubling was fastest."
            % (
                value("sa_doubling_20mb_median_s"),
                value("sa_radix_20mb_median_s"),
                value("sa_dc3_20mb_median_s"),
            ),
            "Counting at 20 MB took %s with the FM-index, %s with the suffix array, and %s with str.find."
            % (
                count_value("count_fm_20mb_workload_median_s"),
                count_value("count_sa_20mb_workload_median_s"),
                count_value("count_find_20mb_workload_median_s"),
            ),
            "For space at 20 MB, the FM-index used %s bytes against %s bytes for the int32 suffix array."
            % (value("space_20mb_fm_bytes"), value("space_20mb_sa_numpy_bytes")),
            "Locate at 5 MB fell from %s at k = 4 to %s at k = 64, which I did not expect."
            % (value("locate_k4_median_s"), value("locate_k64_median_s")),
            "For a 500 pattern watch list, Aho-Corasick took %s and the FM-index took %s."
            % (
                value("watch_5mb_aho_500_median_s"),
                value("watch_5mb_fm_500_median_s"),
            ),
            "One block answered a query in %s, and the smaller split took %s."
            % (
                value("block_single_query_median_s"),
                value("block_small_query_median_s"),
            ),
        ],
        size=14,
    )
    chart_or_token(slide, "chart:e1_sa_build_time", 6.9, 1.15, 6.0, 2.7)
    chart_or_token(slide, "chart:e3_count_vs_size", 6.9, 4.0, 6.0, 2.55)
    footer(slide, 10)

    slide = add_slide()
    header(slide, "Roadmap to the final version")
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.4,
        [
            "These results lead into Week 16, where I write the threats to validity against these numbers (Amakobe section 15.5 and section 15.7).",
            "Internal: the central processing unit (CPU) is not pinned, the file cache is warm, and KMP is a Python loop while str.find is C.",
            "External: one PC and one family of logs. A different machine means regenerating the comma-separated values (CSV) files.",
            "A Huffman shaped wavelet and suffix array induced sorting (SA-IS) are later options. They are not in this report.",
        ],
        size=20,
    )
    footer(slide, 11)

    slide = add_slide()
    header(slide, "Questions")
    slide.text(
        0.55,
        1.6,
        12,
        1.2,
        "I can walk through backward search, the sample rate tradeoff, or the Week 15 results.",
        size=26,
        color=NAVY,
    )
    slide.bullets(
        0.55,
        2.9,
        6.2,
        2.2,
        [
            "Same seed, same input, same index. The times still have a spread, and the tables keep that spread.",
        ],
        size=18,
    )
    chart_or_token(slide, "chart:e5_watch", 6.9, 2.8, 5.9, 3.8)
    footer(slide, 12)

    deck.save(target)
