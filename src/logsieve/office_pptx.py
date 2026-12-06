"""Write a .pptx file with the standard library.

A PowerPoint file is a zip of XML parts. This writer builds those parts
directly, so publishing the slides does not import python-pptx or lxml.
Coordinates passed to ``Slide`` are inches. The slide size is widescreen
(13.333 by 7.5 inches).
"""

from __future__ import annotations

import struct
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

_EMU = 914400
_SLIDE_CX = 12192000
_SLIDE_CY = 6858000

_NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
_NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"
_TYPE_SLIDE = "application/vnd.openxmlformats-officedocument.presentationml.slide+xml"
_TYPE_LAYOUT = (
    "application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"
)
_TYPE_MASTER = (
    "application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"
)
_TYPE_THEME = "application/vnd.openxmlformats-officedocument.theme+xml"
_TYPE_PRES = (
    "application/vnd.openxmlformats-officedocument."
    "presentationml.presentation.main+xml"
)
_REL_SLIDE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide"
_REL_LAYOUT = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout"
)
_REL_MASTER = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster"
)
_REL_THEME = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme"
_REL_PRES_PROPS = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/presProps"
)
_REL_VIEW_PROPS = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/viewProps"
)
_REL_TABLE_STYLES = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/tableStyles"
)
_TYPE_PRES_PROPS = (
    "application/vnd.openxmlformats-officedocument.presentationml.presProps+xml"
)
_TYPE_VIEW_PROPS = (
    "application/vnd.openxmlformats-officedocument.presentationml.viewProps+xml"
)
_TYPE_TABLE_STYLES = (
    "application/vnd.openxmlformats-officedocument.presentationml.tableStyles+xml"
)
_REL_IMAGE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"


def _emu(inches: float) -> int:
    return int(round(inches * _EMU))


def _xml(text: str) -> str:
    return escape(text, {"'": "&apos;", '"': "&quot;"})


def png_pixel_size(data: bytes) -> tuple[int, int]:
    """Return the width and height from a PNG IHDR chunk."""

    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise ValueError("not a PNG image")
    width, height = struct.unpack(">II", data[16:24])
    if width < 1 or height < 1:
        raise ValueError("PNG has no width or height")
    return width, height


def fit_in_frame(
    x: float,
    y: float,
    w: float,
    h: float,
    pixel_width: int,
    pixel_height: int,
) -> tuple[float, float, float, float]:
    """Fit ``pixel_width`` by ``pixel_height`` inside the frame, centered."""

    scale = min(w / pixel_width, h / pixel_height)
    width = pixel_width * scale
    height = pixel_height * scale
    return x + (w - width) / 2, y + (h - height) / 2, width, height


def _fitted_picture(shape: dict, data: bytes) -> dict:
    width, height = png_pixel_size(data)
    x, y, w, h = fit_in_frame(
        shape["x"], shape["y"], shape["w"], shape["h"], width, height
    )
    placed = dict(shape)
    placed.update(x=x, y=y, w=w, h=h)
    return placed


class Slide:
    """One slide: rectangles, text boxes, and pictures, in paint order."""

    def __init__(self) -> None:
        self.shapes: list[dict] = []

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: str,
        line: str | None = None,
        rounded: bool = False,
    ) -> None:
        self.shapes.append(
            {
                "kind": "rect",
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "fill": fill,
                "line": line,
                "rounded": rounded,
            }
        )

    def text(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        text: str,
        size: float = 18,
        bold: bool = False,
        color: str = "1F2933",
        align: str = "left",
    ) -> None:
        self.shapes.append(
            {
                "kind": "text",
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "lines": text.split("\n"),
                "size": size,
                "bold": bold,
                "color": color,
                "align": align,
                "gap": 0,
            }
        )

    def bullets(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        lines: list[str],
        size: float = 20,
        color: str = "1F2933",
    ) -> None:
        self.shapes.append(
            {
                "kind": "text",
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "lines": lines,
                "size": size,
                "bold": False,
                "color": color,
                "align": "left",
                "gap": 8,
            }
        )

    def picture(self, path: str, x: float, y: float, w: float, h: float) -> None:
        self.shapes.append(
            {"kind": "picture", "path": path, "x": x, "y": y, "w": w, "h": h}
        )


class Deck:
    """A widescreen deck saved as ``.pptx``."""

    def __init__(self) -> None:
        self.slides: list[Slide] = []

    def add_slide(self) -> Slide:
        slide = Slide()
        self.slides.append(slide)
        return slide

    def save(self, path: str | Path) -> None:
        write_pptx(Path(path), self.slides)


def write_pptx(path: Path, slides: list[Slide]) -> None:
    """Zip ``slides`` into a PowerPoint file."""

    if not slides:
        raise ValueError("a deck needs at least one slide")
    path.parent.mkdir(parents=True, exist_ok=True)
    media: list[tuple[str, bytes]] = []
    slide_xml: list[str] = []
    slide_rels: list[str] = []
    image_index = 1
    for slide in slides:
        xml, rels, new_media, image_index = _slide_parts(slide, image_index)
        slide_xml.append(xml)
        slide_rels.append(rels)
        media.extend(new_media)

    parts: dict[str, str | bytes] = {
        "[Content_Types].xml": _content_types(len(slides)),
        "_rels/.rels": _root_rels(),
        "docProps/core.xml": _core_props(),
        "docProps/app.xml": _app_props(len(slides)),
        "ppt/presentation.xml": _presentation(len(slides)),
        "ppt/_rels/presentation.xml.rels": _presentation_rels(len(slides)),
        "ppt/presProps.xml": _PRES_PROPS,
        "ppt/viewProps.xml": _VIEW_PROPS,
        "ppt/tableStyles.xml": _TABLE_STYLES,
        "ppt/theme/theme1.xml": _THEME,
        "ppt/slideMasters/slideMaster1.xml": _MASTER,
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": _MASTER_RELS,
        "ppt/slideLayouts/slideLayout1.xml": _LAYOUT,
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": _LAYOUT_RELS,
    }
    for index, xml in enumerate(slide_xml, start=1):
        parts["ppt/slides/slide%d.xml" % index] = xml
        parts["ppt/slides/_rels/slide%d.xml.rels" % index] = slide_rels[index - 1]
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for name, payload in parts.items():
            data = payload.encode("utf-8") if isinstance(payload, str) else payload
            bundle.writestr(name, data)
        for name, payload in media:
            bundle.writestr(name, payload)


def _slide_parts(
    slide: Slide, image_index: int
) -> tuple[str, str, list[tuple[str, bytes]], int]:
    shape_id = 2
    body: list[str] = []
    rels = [
        '<Relationship Id="rId1" Type="%s" Target="../slideLayouts/slideLayout1.xml"/>'
        % _REL_LAYOUT
    ]
    media: list[tuple[str, bytes]] = []
    rel_id = 2
    for shape in slide.shapes:
        if shape["kind"] == "picture":
            raw = Path(shape["path"]).read_bytes()
            placed = _fitted_picture(shape, raw)
            media_name = "image%d.png" % image_index
            media.append(("ppt/media/" + media_name, raw))
            rels.append(
                '<Relationship Id="rId%d" Type="%s" Target="../media/%s"/>'
                % (rel_id, _REL_IMAGE, media_name)
            )
            body.append(_picture_xml(shape_id, placed, "rId%d" % rel_id))
            image_index += 1
            rel_id += 1
        elif shape["kind"] == "rect":
            body.append(_rect_xml(shape_id, shape))
        else:
            body.append(_text_xml(shape_id, shape))
        shape_id += 1
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'showMasterSp="0">'
        "<p:cSld><p:spTree>"
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/>'
        "<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>"
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        + "".join(body)
        + "</p:spTree></p:cSld>"
        "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>"
    )
    rel_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="%s">%s</Relationships>' % (_NS_REL, "".join(rels))
    )
    return xml, rel_xml, media, image_index


def _xfrm(shape: dict) -> str:
    return '<a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>' % (
        _emu(shape["x"]),
        _emu(shape["y"]),
        _emu(shape["w"]),
        _emu(shape["h"]),
    )


def _rect_xml(shape_id: int, shape: dict) -> str:
    preset = "roundRect" if shape["rounded"] else "rect"
    if shape["line"]:
        line = (
            '<a:ln w="12700"><a:solidFill><a:srgbClr val="%s"/></a:solidFill></a:ln>'
            % shape["line"]
        )
    else:
        line = "<a:ln><a:noFill/></a:ln>"
    return (
        '<p:sp><p:nvSpPr><p:cNvPr id="%d" name="Rect%d"/>'
        "<p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>%s"
        '<a:prstGeom prst="%s"><a:avLst/></a:prstGeom>'
        '<a:solidFill><a:srgbClr val="%s"/></a:solidFill>%s'
        "</p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p/></p:txBody></p:sp>"
        % (shape_id, shape_id, _xfrm(shape), preset, shape["fill"], line)
    )


def _align(name: str) -> str:
    return {"left": "l", "center": "ctr", "right": "r"}.get(name, "l")


def _text_xml(shape_id: int, shape: dict) -> str:
    size = int(round(shape["size"] * 100))
    bold = ' b="1"' if shape["bold"] else ""
    align = _align(shape["align"])
    gap = int(round(shape["gap"] * 100))
    paragraphs = []
    for line in shape["lines"]:
        space = ""
        if gap:
            space = '<a:spcAft><a:spcPts val="%d"/></a:spcAft>' % gap
        paragraphs.append(
            '<a:p><a:pPr algn="%s">%s</a:pPr>'
            '<a:r><a:rPr lang="en-US" sz="%d" dirty="0"%s>'
            '<a:solidFill><a:srgbClr val="%s"/></a:solidFill>'
            '<a:latin typeface="Calibri"/><a:ea typeface="Calibri"/>'
            '<a:cs typeface="Calibri"/></a:rPr><a:t>%s</a:t></a:r>'
            '<a:endParaRPr lang="en-US" sz="%d"/></a:p>'
            % (align, space, size, bold, shape["color"], _xml(line), size)
        )
    return (
        '<p:sp><p:nvSpPr><p:cNvPr id="%d" name="Text%d"/>'
        '<p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
        '<p:spPr>%s<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/>'
        "<a:ln><a:noFill/></a:ln></p:spPr>"
        '<p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" '
        'anchor="t"/><a:lstStyle/>%s</p:txBody></p:sp>'
        % (shape_id, shape_id, _xfrm(shape), "".join(paragraphs))
    )


def _picture_xml(shape_id: int, shape: dict, rel: str) -> str:
    return (
        '<p:pic><p:nvPicPr><p:cNvPr id="%d" name="Picture%d"/>'
        '<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr>'
        '<p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="%s"/>'
        "<a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr>%s"
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>'
        % (shape_id, shape_id, rel, _xfrm(shape))
    )


def _content_types(slide_count: int) -> str:
    overrides = [
        '<Override PartName="/ppt/presentation.xml" ContentType="%s"/>' % _TYPE_PRES,
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="%s"/>'
        % _TYPE_MASTER,
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="%s"/>'
        % _TYPE_LAYOUT,
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="%s"/>' % _TYPE_THEME,
        '<Override PartName="/ppt/presProps.xml" ContentType="%s"/>' % _TYPE_PRES_PROPS,
        '<Override PartName="/ppt/viewProps.xml" ContentType="%s"/>' % _TYPE_VIEW_PROPS,
        '<Override PartName="/ppt/tableStyles.xml" ContentType="%s"/>'
        % _TYPE_TABLE_STYLES,
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>',
    ]
    for index in range(1, slide_count + 1):
        overrides.append(
            '<Override PartName="/ppt/slides/slide%d.xml" ContentType="%s"/>'
            % (index, _TYPE_SLIDE)
        )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="%s">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        "%s</Types>" % (_NS_CT, "".join(overrides))
    )


def _root_rels() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="%s">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
        "</Relationships>" % _NS_REL
    )


def _presentation(slide_count: int) -> str:
    ids = []
    for index in range(slide_count):
        ids.append('<p:sldId id="%d" r:id="rId%d"/>' % (256 + index, index + 2))
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'saveSubsetFonts="1">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        "<p:sldIdLst>%s</p:sldIdLst>"
        '<p:sldSz cx="%d" cy="%d"/>'
        '<p:notesSz cx="6858000" cy="9144000"/>'
        "</p:presentation>" % ("".join(ids), _SLIDE_CX, _SLIDE_CY)
    )


def _presentation_rels(slide_count: int) -> str:
    rels = [
        '<Relationship Id="rId1" Type="%s" Target="slideMasters/slideMaster1.xml"/>'
        % _REL_MASTER
    ]
    for index in range(1, slide_count + 1):
        rels.append(
            '<Relationship Id="rId%d" Type="%s" Target="slides/slide%d.xml"/>'
            % (index + 1, _REL_SLIDE, index)
        )
    base = slide_count + 2
    rels.append(
        '<Relationship Id="rId%d" Type="%s" Target="presProps.xml"/>'
        % (base, _REL_PRES_PROPS)
    )
    rels.append(
        '<Relationship Id="rId%d" Type="%s" Target="viewProps.xml"/>'
        % (base + 1, _REL_VIEW_PROPS)
    )
    rels.append(
        '<Relationship Id="rId%d" Type="%s" Target="theme/theme1.xml"/>'
        % (base + 2, _REL_THEME)
    )
    rels.append(
        '<Relationship Id="rId%d" Type="%s" Target="tableStyles.xml"/>'
        % (base + 3, _REL_TABLE_STYLES)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="%s">%s</Relationships>' % (_NS_REL, "".join(rels))
    )


def _core_props() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:dcmitype="http://purl.org/dc/dcmitype/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        "<dc:title>LogSieve Week 15 report</dc:title>"
        "<dc:creator>Omar Vasquez</dc:creator>"
        "<cp:lastModifiedBy>Omar Vasquez</cp:lastModifiedBy>"
        "</cp:coreProperties>"
    )


def _app_props(slide_count: int) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        "<Application>LogSieve</Application>"
        "<Slides>%d</Slides>"
        "<Company>Concordia University Texas</Company>"
        "</Properties>" % slide_count
    )


def _text_styles() -> str:
    """Master text styles: title, body, and other, nine levels each."""

    run = (
        '<a:defRPr sz="%d" kern="1200"><a:solidFill><a:schemeClr val="tx1"/>'
        '</a:solidFill><a:latin typeface="+%s-lt"/><a:ea typeface="+%s-ea"/>'
        '<a:cs typeface="+%s-cs"/></a:defRPr>'
    )
    flags = 'defTabSz="457200" rtl="0" eaLnBrk="1" latinLnBrk="0" hangingPunct="1"'
    title = (
        '<a:lvl1pPr algn="ctr" %s><a:spcBef><a:spcPct val="0"/></a:spcBef>'
        "<a:buNone/>%s</a:lvl1pPr>" % (flags, run % (4400, "mj", "mj", "mj"))
    )
    body_levels = [
        (342900, -342900, 3200, "\u2022"),
        (742950, -285750, 2800, "\u2013"),
        (1143000, -228600, 2400, "\u2022"),
        (1600200, -228600, 2000, "\u2013"),
        (2057400, -228600, 2000, "\u00bb"),
        (2514600, -228600, 2000, "\u2022"),
        (2971800, -228600, 2000, "\u2022"),
        (3429000, -228600, 2000, "\u2022"),
        (3886200, -228600, 2000, "\u2022"),
    ]
    body = []
    for level, (left, indent, size, bullet) in enumerate(body_levels, start=1):
        body.append(
            '<a:lvl%dpPr marL="%d" indent="%d" algn="l" %s>'
            '<a:spcBef><a:spcPct val="20000"/></a:spcBef>'
            '<a:buFont typeface="Arial"/><a:buChar char="%s"/>%s</a:lvl%dpPr>'
            % (
                level,
                left,
                indent,
                flags,
                bullet,
                run % (size, "mn", "mn", "mn"),
                level,
            )
        )
    other = ['<a:defPPr><a:defRPr lang="en-US"/></a:defPPr>']
    for level in range(1, 10):
        other.append(
            '<a:lvl%dpPr marL="%d" algn="l" %s>%s</a:lvl%dpPr>'
            % (
                level,
                (level - 1) * 457200,
                flags,
                run % (1800, "mn", "mn", "mn"),
                level,
            )
        )
    return (
        "<p:txStyles><p:titleStyle>%s</p:titleStyle><p:bodyStyle>%s</p:bodyStyle>"
        "<p:otherStyle>%s</p:otherStyle></p:txStyles>"
        % (title, "".join(body), "".join(other))
    )


_MASTER_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="%s">'
    '<Relationship Id="rId1" Type="%s" Target="../slideLayouts/slideLayout1.xml"/>'
    '<Relationship Id="rId2" Type="%s" Target="../theme/theme1.xml"/>'
    "</Relationships>" % (_NS_REL, _REL_LAYOUT, _REL_THEME)
)

_LAYOUT_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="%s">'
    '<Relationship Id="rId1" Type="%s" Target="../slideMasters/slideMaster1.xml"/>'
    "</Relationships>" % (_NS_REL, _REL_MASTER)
)

_LAYOUT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1">
  <p:cSld name="Blank"><p:spTree>
    <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
    <p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>
  </p:spTree></p:cSld>
  <p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sldLayout>
"""

_MASTER = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:cSld><p:spTree>
    <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
    <p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>
  </p:spTree></p:cSld>
  <p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>
  <p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>
  %s
</p:sldMaster>
""" % _text_styles()

_THEME = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="LogSieve">
  <a:themeElements>
    <a:clrScheme name="LogSieve">
      <a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1>
      <a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>
      <a:dk2><a:srgbClr val="1B3A4B"/></a:dk2>
      <a:lt2><a:srgbClr val="F4F7F8"/></a:lt2>
      <a:accent1><a:srgbClr val="2F6F7E"/></a:accent1>
      <a:accent2><a:srgbClr val="B0862C"/></a:accent2>
      <a:accent3><a:srgbClr val="8C4A3A"/></a:accent3>
      <a:accent4><a:srgbClr val="4D6A4B"/></a:accent4>
      <a:accent5><a:srgbClr val="5C6B73"/></a:accent5>
      <a:accent6><a:srgbClr val="1F2933"/></a:accent6>
      <a:hlink><a:srgbClr val="2F6F7E"/></a:hlink>
      <a:folHlink><a:srgbClr val="B0862C"/></a:folHlink>
    </a:clrScheme>
    <a:fontScheme name="LogSieve">
      <a:majorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>
      <a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont>
    </a:fontScheme>
    <a:fmtScheme name="LogSieve"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:gradFill rotWithShape="1"><a:gsLst><a:gs pos="0"><a:schemeClr val="phClr"><a:tint val="50000"/><a:satMod val="300000"/></a:schemeClr></a:gs><a:gs pos="35000"><a:schemeClr val="phClr"><a:tint val="37000"/><a:satMod val="300000"/></a:schemeClr></a:gs><a:gs pos="100000"><a:schemeClr val="phClr"><a:tint val="15000"/><a:satMod val="350000"/></a:schemeClr></a:gs></a:gsLst><a:lin ang="16200000" scaled="1"/></a:gradFill><a:gradFill rotWithShape="1"><a:gsLst><a:gs pos="0"><a:schemeClr val="phClr"><a:tint val="100000"/><a:shade val="100000"/><a:satMod val="130000"/></a:schemeClr></a:gs><a:gs pos="100000"><a:schemeClr val="phClr"><a:tint val="50000"/><a:shade val="100000"/><a:satMod val="350000"/></a:schemeClr></a:gs></a:gsLst><a:lin ang="16200000" scaled="0"/></a:gradFill></a:fillStyleLst><a:lnStyleLst><a:ln w="9525" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"><a:shade val="95000"/><a:satMod val="105000"/></a:schemeClr></a:solidFill><a:prstDash val="solid"/></a:ln><a:ln w="25400" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln><a:ln w="38100" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln></a:lnStyleLst><a:effectStyleLst><a:effectStyle><a:effectLst><a:outerShdw blurRad="40000" dist="20000" dir="5400000" rotWithShape="0"><a:srgbClr val="000000"><a:alpha val="38000"/></a:srgbClr></a:outerShdw></a:effectLst></a:effectStyle><a:effectStyle><a:effectLst><a:outerShdw blurRad="40000" dist="23000" dir="5400000" rotWithShape="0"><a:srgbClr val="000000"><a:alpha val="35000"/></a:srgbClr></a:outerShdw></a:effectLst></a:effectStyle><a:effectStyle><a:effectLst><a:outerShdw blurRad="40000" dist="23000" dir="5400000" rotWithShape="0"><a:srgbClr val="000000"><a:alpha val="35000"/></a:srgbClr></a:outerShdw></a:effectLst><a:scene3d><a:camera prst="orthographicFront"><a:rot lat="0" lon="0" rev="0"/></a:camera><a:lightRig rig="threePt" dir="t"><a:rot lat="0" lon="0" rev="1200000"/></a:lightRig></a:scene3d><a:sp3d><a:bevelT w="63500" h="25400"/></a:sp3d></a:effectStyle></a:effectStyleLst><a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:gradFill rotWithShape="1"><a:gsLst><a:gs pos="0"><a:schemeClr val="phClr"><a:tint val="40000"/><a:satMod val="350000"/></a:schemeClr></a:gs><a:gs pos="40000"><a:schemeClr val="phClr"><a:tint val="45000"/><a:shade val="99000"/><a:satMod val="350000"/></a:schemeClr></a:gs><a:gs pos="100000"><a:schemeClr val="phClr"><a:shade val="20000"/><a:satMod val="255000"/></a:schemeClr></a:gs></a:gsLst><a:path path="circle"><a:fillToRect l="50000" t="-80000" r="50000" b="180000"/></a:path></a:gradFill><a:gradFill rotWithShape="1"><a:gsLst><a:gs pos="0"><a:schemeClr val="phClr"><a:tint val="80000"/><a:satMod val="300000"/></a:schemeClr></a:gs><a:gs pos="100000"><a:schemeClr val="phClr"><a:shade val="30000"/><a:satMod val="200000"/></a:schemeClr></a:gs></a:gsLst><a:path path="circle"><a:fillToRect l="50000" t="50000" r="50000" b="50000"/></a:path></a:gradFill></a:bgFillStyleLst></a:fmtScheme>
  </a:themeElements>
  <a:objectDefaults/>
  <a:extraClrSchemeLst/>
</a:theme>
"""

_PRES_PROPS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentationPr xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:extLst><p:ext uri="{E76CE94A-603C-4142-B9EB-6D1370010A27}"><p14:discardImageEditData xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main" val="0"/></p:ext><p:ext uri="{D31A062A-798A-4329-ABDD-BBA856620510}"><p14:defaultImageDpi xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main" val="0"/></p:ext></p:extLst></p:presentationPr>"""

_VIEW_PROPS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:viewPr xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" lastView="sldThumbnailView"><p:normalViewPr><p:restoredLeft sz="15620"/><p:restoredTop sz="94660"/></p:normalViewPr><p:slideViewPr><p:cSldViewPr snapToGrid="0" snapToObjects="1"><p:cViewPr varScale="1"><p:scale><a:sx n="124" d="100"/><a:sy n="124" d="100"/></p:scale><p:origin x="-1512" y="-112"/></p:cViewPr><p:guideLst><p:guide orient="horz" pos="2160"/><p:guide pos="2880"/></p:guideLst></p:cSldViewPr></p:slideViewPr><p:notesTextViewPr><p:cViewPr><p:scale><a:sx n="100" d="100"/><a:sy n="100" d="100"/></p:scale><p:origin x="0" y="0"/></p:cViewPr></p:notesTextViewPr><p:gridSpacing cx="76200" cy="76200"/></p:viewPr>"""

_TABLE_STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:tblStyleLst xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" def="{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}"/>"""
