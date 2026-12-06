"""Structure checks for the standard library .pptx writer.

PowerPoint is strict about parts that other readers ignore, so these tests
look at the package layout: required parts, relationships, content types,
and the slide size attribute.
"""

from __future__ import annotations

import posixpath
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from logsieve.office_pptx import Deck, fit_in_frame, png_pixel_size

_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
_CT = "{http://schemas.openxmlformats.org/package/2006/content-types}"


def _save_deck(tmp_path: Path) -> Path:
    from PIL import Image

    image = tmp_path / "chart.png"
    Image.new("RGB", (8, 5), "white").save(image)
    deck = Deck()
    first = deck.add_slide()
    first.rect(0, 0, 13.333, 7.5, "F4F7F8")
    first.text(0.5, 0.3, 9, 0.6, "Title", size=30, bold=True)
    second = deck.add_slide()
    second.bullets(0.5, 1.2, 6, 4, ["one", "two"], size=18)
    second.picture(str(image), 7, 1.2, 5, 3)
    out = tmp_path / "deck.pptx"
    deck.save(out)
    return out


def test_slide_size_uses_only_values_the_schema_allows(tmp_path: Path):
    with zipfile.ZipFile(_save_deck(tmp_path)) as bundle:
        root = ElementTree.fromstring(bundle.read("ppt/presentation.xml"))
    size = root.find(_P + "sldSz")
    assert size.get("cx") == "12192000"
    assert size.get("cy") == "6858000"
    assert size.get("type") is None


def test_package_has_the_parts_powerpoint_expects(tmp_path: Path):
    with zipfile.ZipFile(_save_deck(tmp_path)) as bundle:
        names = set(bundle.namelist())
        master = ElementTree.fromstring(
            bundle.read("ppt/slideMasters/slideMaster1.xml")
        )
        rels = ElementTree.fromstring(bundle.read("ppt/_rels/presentation.xml.rels"))
    for part in ("presProps", "viewProps", "tableStyles"):
        assert "ppt/%s.xml" % part in names
    assert master.find(_P + "txStyles") is not None
    kinds = {rel.get("Type").rsplit("/", 1)[-1] for rel in rels}
    assert {"slideMaster", "slide", "presProps", "viewProps", "theme"} <= kinds
    assert "tableStyles" in kinds


def test_every_relationship_target_and_content_type_resolves(tmp_path: Path):
    with zipfile.ZipFile(_save_deck(tmp_path)) as bundle:
        names = set(bundle.namelist())
        types = ElementTree.fromstring(bundle.read("[Content_Types].xml"))
        overrides = {e.get("PartName") for e in types if e.tag == _CT + "Override"}
        defaults = {e.get("Extension") for e in types if e.tag == _CT + "Default"}
        for name in names:
            if name == "[Content_Types].xml":
                continue
            assert "/" + name in overrides or name.rsplit(".", 1)[-1] in defaults
            if name.endswith((".xml", ".rels")):
                ElementTree.fromstring(bundle.read(name))
        for part in overrides:
            assert part.lstrip("/") in names
        for name in names:
            if not name.endswith(".rels"):
                continue
            base = posixpath.dirname(posixpath.dirname(name))
            for rel in ElementTree.fromstring(bundle.read(name)):
                target = posixpath.normpath(posixpath.join(base, rel.get("Target")))
                assert target in names
        first = bundle.namelist()[0]
    assert first == "[Content_Types].xml"


_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_EMU = 914400


def _png(path: Path, width: int, height: int) -> None:
    from PIL import Image

    Image.new("RGB", (width, height), "white").save(path)


def test_png_pixel_size_reads_the_ihdr_header(tmp_path: Path):
    path = tmp_path / "wide.png"
    _png(path, 16, 8)
    assert png_pixel_size(path.read_bytes()) == (16, 8)


def test_picture_fits_inside_the_frame_and_keeps_its_shape(tmp_path: Path):
    image = tmp_path / "wide.png"
    _png(image, 16, 8)
    assert fit_in_frame(1, 1, 4, 4, 16, 8) == (1.0, 2.0, 4.0, 2.0)
    deck = Deck()
    slide = deck.add_slide()
    slide.text(0.5, 0.3, 9, 0.6, "Title", size=30, bold=True)
    slide.picture(str(image), 1, 1, 4, 4)
    out = tmp_path / "fit.pptx"
    deck.save(out)
    with zipfile.ZipFile(out) as bundle:
        root = ElementTree.fromstring(bundle.read("ppt/slides/slide1.xml"))
        text = root.find(".//" + _A + "t")
        off = root.find(".//" + _P + "pic/" + _P + "spPr/" + _A + "xfrm/" + _A + "off")
        ext = root.find(".//" + _P + "pic/" + _P + "spPr/" + _A + "xfrm/" + _A + "ext")
    assert text is not None and text.text == "Title"
    assert off.get("x") == str(int(round(1.0 * _EMU)))
    assert off.get("y") == str(int(round(2.0 * _EMU)))
    assert ext.get("cx") == str(int(round(4.0 * _EMU)))
    assert ext.get("cy") == str(int(round(2.0 * _EMU)))
