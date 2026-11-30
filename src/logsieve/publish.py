"""Fill result tokens and rebuild the summary, the report PDF, and the slides.

The Markdown sources keep tokens such as ``{{RESULT:sa_dc3_20mb_median_s}}``.
This module substitutes the strings in ``metrics.json`` and writes the files
a reader opens. A missing key is left as the token, so a short run does not
invent a number for a size it did not measure.

Chart tokens look like ``{{RESULT:chart:e1_sa_build_time}}``. They become an
image when that PNG exists, and they stay as tokens otherwise.
"""

from __future__ import annotations

import re
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt

_TOKEN = re.compile(r"\{\{RESULT:([^{}]+)\}\}")

TITLE = "LogSieve: Week 15 Draft Report"
AUTHOR = "Omar Vasquez"

NAVY = RGBColor(0x1B, 0x3A, 0x4B)
TEAL = RGBColor(0x2F, 0x6F, 0x7E)
GOLD = RGBColor(0xB0, 0x86, 0x2C)
INK = RGBColor(0x1F, 0x29, 0x33)
MUTED = RGBColor(0x5C, 0x6B, 0x73)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
PAPER = RGBColor(0xF4, 0xF7, 0xF8)

CSS = """
@page {
  size: letter;
  margin: 1in;
  @bottom-center {
    content: counter(page);
    font-family: "Liberation Serif", "DejaVu Serif", serif;
    font-size: 11pt;
    color: #222;
  }
}
html, body {
  font-family: "Liberation Serif", "DejaVu Serif", serif;
  font-size: 11pt;
  line-height: 1.35;
  color: #111;
}
h1 { font-size: 16pt; line-height: 1.25; margin: 0.7em 0 0.3em; }
h2 { font-size: 13.5pt; line-height: 1.25; margin: 0.9em 0 0.3em; }
h3 { font-size: 12pt; margin: 0.7em 0 0.2em; }
p { margin: 0 0 0.55em; }
.title-page { page-break-after: always; }
.title-page h1 { font-size: 20pt; margin-top: 1.2in; }
.meta { margin-top: 0.35in; line-height: 1.45; }
table { border-collapse: collapse; width: 100%; margin: 0.4em 0 0.8em; font-size: 9.5pt; line-height: 1.25; }
th, td { border: 1px solid #333; padding: 3px 5px; vertical-align: top; text-align: left; }
th { background: #f3f3f3; }
.caption { font-size: 10.5pt; margin: 0.15em 0 0.8em; }
img.figure { width: 5.6in; height: auto; }
.center { text-align: center; }
code { font-family: "Liberation Mono", "DejaVu Sans Mono", monospace; font-size: 10pt; }
a { color: #111; text-decoration: none; }
"""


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


def build_pdf(markdown_text: str, target: Path, base_url: Path) -> None:
    """Render Markdown to ``target`` and set the PDF author."""

    import markdown
    from weasyprint import HTML

    body = markdown.markdown(
        markdown_text,
        extensions=["tables", "fenced_code", "sane_lists"],
        output_format="html5",
    )
    html = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>%s</title>
<meta name="author" content="%s">
<style>%s</style>
</head>
<body>
%s
</body>
</html>
""" % (TITLE, AUTHOR, CSS, body)
    target.parent.mkdir(parents=True, exist_ok=True)
    document = HTML(string=html, base_url=str(base_url)).render()
    document.metadata.title = TITLE
    document.metadata.authors = [AUTHOR]
    document.metadata.creator = AUTHOR
    document.metadata.producer = AUTHOR
    document.write_pdf(str(target))
    _scrub_pdf(target)


def _scrub_pdf(path: Path) -> None:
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

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    def value(key: str) -> str:
        if key in metrics and metrics[key] != "":
            return str(metrics[key])
        return "{{RESULT:%s}}" % key

    def add_slide():
        slide = prs.slides.add_slide(blank)
        fill = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height
        )
        fill.fill.solid()
        fill.fill.fore_color.rgb = PAPER
        fill.line.fill.background()
        bar = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.18), prs.slide_height
        )
        bar.fill.solid()
        bar.fill.fore_color.rgb = NAVY
        bar.line.fill.background()
        return slide

    def add_text(
        slide,
        left,
        top,
        width,
        height,
        text,
        size,
        bold=False,
        color=INK,
        align=PP_ALIGN.LEFT,
    ):
        box = slide.shapes.add_textbox(left, top, width, height)
        frame = box.text_frame
        frame.word_wrap = True
        paragraph = frame.paragraphs[0]
        paragraph.alignment = align
        run = paragraph.add_run()
        run.text = text
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = color
        run.font.name = "Calibri"
        return frame

    def add_bullets(slide, left, top, width, height, lines, size=20):
        box = slide.shapes.add_textbox(left, top, width, height)
        frame = box.text_frame
        frame.word_wrap = True
        for index, line in enumerate(lines):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            paragraph.alignment = PP_ALIGN.LEFT
            paragraph.space_after = Pt(8)
            run = paragraph.add_run()
            run.text = line
            run.font.size = Pt(size)
            run.font.color.rgb = INK
            run.font.name = "Calibri"
        return frame

    def footer(slide, number: int):
        add_text(
            slide,
            Inches(0.45),
            Inches(7.08),
            Inches(10.5),
            Inches(0.32),
            "LogSieve  |  CSC 5300  |  Omar Vasquez  |  Week 15 draft",
            12,
            color=MUTED,
        )
        add_text(
            slide,
            Inches(12.2),
            Inches(7.08),
            Inches(0.8),
            Inches(0.32),
            str(number),
            12,
            color=MUTED,
            align=PP_ALIGN.RIGHT,
        )

    def header(slide, title: str):
        add_text(
            slide,
            Inches(0.5),
            Inches(0.28),
            Inches(12.2),
            Inches(0.55),
            title,
            30,
            bold=True,
            color=NAVY,
        )
        rule = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0.5), Inches(0.95), Inches(2.2), Emu(28000)
        )
        rule.fill.solid()
        rule.fill.fore_color.rgb = GOLD
        rule.line.fill.background()

    def chart_or_token(slide, token: str, left, top, width, height):
        name = token.split(":")[-1]
        path = chart_dir / ("%s.png" % name)
        if path.is_file():
            slide.shapes.add_picture(str(path), left, top, width=width, height=height)
            return
        shape = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = WHITE
        shape.line.color.rgb = TEAL
        add_text(
            slide,
            left + Inches(0.3),
            top + Inches(0.35),
            width - Inches(0.6),
            height - Inches(0.5),
            "Chart is written by the measurement run.\n{{RESULT:%s}}" % token,
            18,
            color=MUTED,
        )

    # 1. Title
    slide = add_slide()
    band = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, Inches(7.5)
    )
    band.fill.solid()
    band.fill.fore_color.rgb = NAVY
    band.line.fill.background()
    add_text(
        slide,
        Inches(0.8),
        Inches(1.5),
        Inches(11.5),
        Inches(0.4),
        "CSC 5300  -  ADVANCED ALGORITHMS",
        16,
        color=GOLD,
    )
    add_text(
        slide,
        Inches(0.8),
        Inches(2.05),
        Inches(11.5),
        Inches(1.1),
        "LogSieve",
        60,
        bold=True,
        color=WHITE,
    )
    add_text(
        slide,
        Inches(0.8),
        Inches(3.3),
        Inches(11),
        Inches(1.0),
        "A compressed full text index for security log search",
        26,
        color=WHITE,
    )
    add_text(
        slide,
        Inches(0.8),
        Inches(5.1),
        Inches(11),
        Inches(1.3),
        "Omar Vasquez\nDr. Moody Amakobe\nConcordia University Texas\nWeek 15 draft",
        18,
        color=RGBColor(0xD5, 0xDE, 0xE2),
    )

    # 2. Problem
    slide = add_slide()
    header(slide, "Problem and motivation")
    add_bullets(
        slide,
        Inches(0.55),
        Inches(1.3),
        Inches(12.2),
        Inches(5.4),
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

    # 3. Questions
    slide = add_slide()
    header(slide, "Questions I am measuring")
    add_bullets(
        slide,
        Inches(0.55),
        Inches(1.3),
        Inches(12.2),
        Inches(5.4),
        [
            "1. How does FM-index count time compare with a scan and with a plain suffix array as the log grows?",
            "2. How much space does the compressed index save against a suffix array, once real bytes are counted?",
            "3. How does the suffix array sample rate trade locate speed for memory?",
            "4. When is one pass of Aho-Corasick the better tool for a watch list, and when does the index win?",
        ],
        size=22,
    )
    footer(slide, 3)

    # 4. Architecture
    slide = add_slide()
    header(slide, "High level architecture")
    add_bullets(
        slide,
        Inches(0.55),
        Inches(1.25),
        Inches(7.3),
        Inches(5.5),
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
    add_text(
        slide,
        Inches(8.1),
        Inches(1.5),
        Inches(4.6),
        Inches(4.8),
        "Log file\n    |\n    v\nIngest + sentinel\n    |\n    v\nSuffix array\n    |\n    v\nBWT + wavelet tree\n    |\n    v\nCount, then locate\n    |\n    v\nLine number",
        18,
        color=NAVY,
    )
    footer(slide, 4)

    # 5. SA and BWT
    slide = add_slide()
    header(slide, "Key algorithms: suffix array and BWT")
    add_bullets(
        slide,
        Inches(0.55),
        Inches(1.3),
        Inches(12.2),
        Inches(5.4),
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

    # 6. FM-index
    slide = add_slide()
    header(slide, "Key algorithms: the FM-index")
    add_bullets(
        slide,
        Inches(0.55),
        Inches(1.3),
        Inches(12.2),
        Inches(5.4),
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

    # 7. Controls
    slide = add_slide()
    header(slide, "Controls: scans, the sketch, and blocks")
    add_bullets(
        slide,
        Inches(0.55),
        Inches(1.3),
        Inches(12.2),
        Inches(5.4),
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

    # 8. Week 14
    slide = add_slide()
    header(slide, "Early results from the Week 14 run")
    add_bullets(
        slide,
        Inches(0.55),
        Inches(1.25),
        Inches(12.2),
        Inches(5.5),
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

    # 9. Week 15 preview
    slide = add_slide()
    header(slide, "Week 15 measurement preview")
    add_bullets(
        slide,
        Inches(0.45),
        Inches(1.15),
        Inches(6.3),
        Inches(5.6),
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
    chart_or_token(
        slide,
        "chart:e1_sa_build_time",
        Inches(6.9),
        Inches(1.25),
        Inches(6.0),
        Inches(5.3),
    )
    footer(slide, 9)

    # 10. What is measured
    slide = add_slide()
    header(slide, "What the full run records")
    add_bullets(
        slide,
        Inches(0.55),
        Inches(1.3),
        Inches(12.2),
        Inches(5.4),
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

    # 11. Roadmap
    slide = add_slide()
    header(slide, "Roadmap to the final version")
    add_bullets(
        slide,
        Inches(0.55),
        Inches(1.3),
        Inches(12.2),
        Inches(5.4),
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

    # 12. Questions
    slide = add_slide()
    header(slide, "Questions")
    add_text(
        slide,
        Inches(0.55),
        Inches(1.6),
        Inches(12),
        Inches(1.2),
        "I can walk through backward search, the sample rate tradeoff, or the Week 14 table.",
        26,
        color=NAVY,
    )
    add_bullets(
        slide,
        Inches(0.55),
        Inches(3.2),
        Inches(12),
        Inches(3.2),
        [
            "The chart on the preview slide and the tokens in the report stay blank until the full command runs on this PC.",
            "The command is scripts/run_week15.py. It rewrites the tables, the charts, the summary, this deck, and the report PDF.",
            "Same seed, same input, same index. The times still have a spread, and the tables keep that spread.",
        ],
        size=20,
    )
    footer(slide, 12)

    target.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(target))
