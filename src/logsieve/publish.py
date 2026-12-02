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
import textwrap
from pathlib import Path

from logsieve.office_pptx import Deck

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
        if key in metrics and metrics[key] != "":
            return str(metrics[key])
        return match.group(0)

    return _TOKEN.sub(replace, template)


def publish(
    repo: Path, output_root: Path, metrics: dict[str, str], chart_dir: Path
) -> dict[str, str]:
    """Write the summary, the PDF, and the slides under ``output_root``.

    Templates are always read from ``repo``. Outputs go under ``output_root``,
    which is the repository itself for a normal run.
    """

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
    return {
        "summary_md": str(summary_path),
        "report_pdf": str(pdf_path),
        "slides": str(slides_path),
    }


def _plain_html(text: str) -> str:
    """Turn the small amount of HTML in the report source into Markdown lines."""

    def image(match: re.Match) -> str:
        tag = match.group(0)
        src = match.group(1)
        alt_match = _HTML_ALT.search(tag)
        alt = alt_match.group(1) if alt_match else "figure"
        return "\n![%s](%s)\n" % (alt, src)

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


def build_pdf(markdown_text: str, target: Path, base_url: Path) -> None:
    """Render the filled report Markdown to a PDF with matplotlib.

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
            char_w = size * 0.48 / 72.0
            cols = max(24, int(width / char_w))
            lines: list[str] = []
            for piece in text.split("\n"):
                cleaned = piece.replace("`", "")
                lines.extend(
                    textwrap.wrap(
                        cleaned,
                        width=cols,
                        break_long_words=False,
                        break_on_hyphens=False,
                    )
                    or [""]
                )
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
            draw_w = width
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
            char_cols = max(4, int(col_w / (size * 0.45 / 72.0)))

            def wrapped(cells: list[str]) -> list[list[str]]:
                padded = list(cells) + [""] * (cols - len(cells))
                return [
                    textwrap.wrap(
                        cell.replace("`", ""),
                        width=char_cols,
                        break_long_words=False,
                        break_on_hyphens=False,
                    )
                    or [""]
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
        info["Title"] = TITLE
        info["Author"] = AUTHOR
        info["Creator"] = AUTHOR
        pages.start(pdf)
        for block in _blocks(markdown_text):
            kind = block["kind"]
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
    _stamp_pdf(target)


def _stamp_pdf(path: Path) -> None:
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
            "/Title": TITLE,
            "/Author": AUTHOR,
            "/Creator": AUTHOR,
            "/Producer": AUTHOR,
        }
    )
    with path.open("wb") as handle:
        writer.write(handle)


def build_slides(target: Path, metrics: dict[str, str], chart_dir: Path) -> None:
    """Write the 12 slide Week 15 draft.

    Numeric claims that are not from the Week 14 run stay as tokens until
    ``metrics`` has them. A chart is embedded when its PNG is present.
    """

    deck = Deck()

    def value(key: str) -> str:
        if key in metrics and metrics[key] != "":
            return str(metrics[key])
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
            "LogSieve  |  CSC 5300  |  Omar Vasquez  |  Week 15 draft",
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
        "CSC 5300  -  ADVANCED ALGORITHMS",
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
        "Omar Vasquez\nDr. Moody Amakobe\nConcordia University Texas\nWeek 15 draft",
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
            "A lot of the day is logs. The questions are exact.",
            "Did this address show up? Did this user fail a password? Is this short token anywhere in yesterday's record?",
            "The strings are pieces of a line, not whole words an inverted index would have stored.",
            "A full scan answers the question, and it rereads the file for the next question.",
            "LogSieve builds an index once, then counts and locates those pieces without scanning the log again.",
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
            "1. How does FM-index count time compare with a scan and with a plain suffix array as the log grows?",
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
            "Ingest joins the lines and appends one sentinel byte.",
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
            "Prefix doubling (Manber and Myers; Amakobe section 10.5) is the Week 14 builder. One pass is a comparison sort, so the build is O(n log squared n).",
            "Radix doubling uses a counting sort on each rank. There are O(log n) passes, so the build is O(n log n).",
            "DC3 (Kärkkäinen, Sanders, and Burkhardt, 2006) sorts suffixes in linear time by recursing on two of every three positions.",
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
            "Ferragina and Manzini count a pattern from the right. Each step is a rank on the BWT.",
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
            "The naive scan, Knuth-Morris-Pratt (Amakobe section 10.3), str.find, and Aho-Corasick answer the same count.",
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
            "These numbers are from my Windows 11 PC (ODIS_LLC), CPython 3.14.7, seed 5300, five trials.",
            "On the 50,000 line OpenSSH prefix (5,561,038 bytes) the FM-index build median is 7.855 seconds. The mean is 7.948 seconds, the standard deviation is 0.205 seconds, and the interquartile range is 0.329 seconds.",
            "Count, median across the workload: suffix array 0.0092 ms, FM-index 0.103 ms, str.find 1.957 ms, naive scan 30.44 ms, KMP 236.6 ms.",
            "Space on that prefix: FM-index 16,296,974 bytes, int32 suffix array 22,244,152 bytes, Python list of the same array 200,197,424 bytes.",
            "That order is the median across patterns. It is not the order of every pattern. KMP's time is partly the interpreter.",
        ],
        size=18,
    )
    footer(slide, 8)

    slide = add_slide()
    header(slide, "Week 15 measurement preview")
    slide.bullets(
        0.45,
        1.15,
        6.3,
        5.6,
        [
            "Doubling at 20 MB, median %s s (std %s)."
            % (value("sa_doubling_20mb_median_s"), value("sa_doubling_20mb_std_s")),
            "Radix at 20 MB, median %s s (std %s)."
            % (value("sa_radix_20mb_median_s"), value("sa_radix_20mb_std_s")),
            "DC3 at 20 MB, median %s s (std %s)."
            % (value("sa_dc3_20mb_median_s"), value("sa_dc3_20mb_std_s")),
            "Log-log slopes: doubling %s, radix %s, DC3 %s."
            % (
                value("sa_doubling_loglog_slope"),
                value("sa_radix_loglog_slope"),
                value("sa_dc3_loglog_slope"),
            ),
            "Actual bytes at the 20 MB target: %s."
            % value("sa_doubling_20mb_actual_bytes"),
        ],
        size=16,
    )
    chart_or_token(slide, "chart:e1_sa_build_time", 6.9, 1.25, 6.0, 5.3)
    footer(slide, 9)

    slide = add_slide()
    header(slide, "What the full run records")
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.4,
        [
            "Prefixes near 1, 2, 5, 10, and 20 MB of the OpenSSH log, five trials after one warmup, seed 5300.",
            "Every timed series stores the mean, the sample standard deviation, the median, the minimum, and the maximum.",
            "Sample rates 4, 8, 16, 32, and 64 on the 5 MB target. Watch lists through 500 patterns. Sketch widths 64, 256, 1024, and 4096.",
            "Block sizes 256 KB, 1 MB, and 4 MB, plus one block for the whole prefix.",
            "Counts are checked against the scan before a timing is kept. The machine is written to results/raw/environment.json.",
        ],
        size=20,
    )
    footer(slide, 10)

    slide = add_slide()
    header(slide, "Roadmap to the final version")
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.4,
        [
            "Week 16 writes the threats to validity against the numbers this run fills in (Amakobe section 15.5 and section 15.7).",
            "Internal: the CPU is not pinned, the file cache is warm, and KMP is a Python loop while str.find is C.",
            "External: one PC and one family of logs. A different machine means regenerating the CSV files.",
            "If a 20 MB build runs out of patience, the config cap and the log will say where it stopped. I will not guess that point.",
            "A Huffman shaped wavelet and SA-IS are later options. They are not in this draft.",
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
        "I can walk through backward search, the sample rate tradeoff, or the Week 14 table.",
        size=26,
        color=NAVY,
    )
    slide.bullets(
        0.55,
        3.2,
        12,
        3.2,
        [
            "The chart on the preview slide and the tokens in the report stay blank until the full command runs on this PC.",
            "If the tables are already written, scripts/run_week15.py --publish-only rebuilds this deck and the report without timing again.",
            "Same seed, same input, same index. The times still have a spread, and the tables keep that spread.",
        ],
        size=20,
    )
    footer(slide, 12)

    deck.save(target)
