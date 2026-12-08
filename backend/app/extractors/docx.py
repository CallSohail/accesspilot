"""DOCX extraction using python-docx.

Walks the document body in reading order (paragraphs and tables), mapping
heading styles to levels, and flags inline images (which in DOCX carry no
meaningful accessible-name signal by default) and hyperlink labels.

Alt text: DOCX pictures can carry an ``a:title`` accessible name. We detect
whether a drawing has a non-empty title; if the API is unavailable we mark
``has_alt_text=None`` (unknown) rather than guessing.
"""

from __future__ import annotations

from pathlib import Path

from ..models import Block, BlockType
from . import Extraction

_HEADING_PREFIXES = ("Heading", "Title", "Subtitle", "Heading 1", "Heading 2")


def _heading_level(style_name: str) -> int | None:
    name = style_name.lower()
    if name.startswith("heading"):
        digits = "".join(ch for ch in name if ch.isdigit())
        if digits:
            return int(digits)
        return 1
    if name.startswith("title"):
        return 1
    if name.startswith("subtitle"):
        return 2
    return None


def _drawings(paragraph) -> list:
    """Return the w:drawing elements in a paragraph (empty list on error)."""
    try:
        from docx.oxml.ns import qn

        return paragraph._p.findall(".//" + qn("w:drawing"))
    except Exception:  # pragma: no cover
        return []


def _image_alt_statuses(paragraph) -> list[bool | None]:
    """Per-drawing alt-text status: True/False if a title exists, else None.

    Checked per drawing so a title on one image never leaks onto another.
    """
    try:
        from docx.oxml.ns import qn

        statuses: list[bool | None] = []
        for drawing in _drawings(paragraph):
            if not drawing.findall(".//" + qn("a:blip")):
                continue  # not an image drawing
            titles = drawing.findall(".//" + qn("a:title"))
            statuses.append(any((t.text or "").strip() for t in titles))
        return statuses
    except Exception:  # pragma: no cover
        return []


def _hyperlink_labels(paragraph) -> list[str]:
    """Visible text of each hyperlink in the paragraph (not the whole text)."""
    try:
        from docx.oxml.ns import qn

        labels: list[str] = []
        for hl in paragraph._p.findall(".//" + qn("w:hyperlink")):
            text = "".join(node.text or "" for node in hl.findall(".//" + qn("w:t")))
            if text.strip():
                labels.append(text.strip())
        return labels
    except Exception:  # pragma: no cover
        return []


def extract_docx(path: Path) -> Extraction:
    import docx

    result = Extraction()
    document = docx.Document(path)

    from docx.oxml.ns import qn
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    body = document.element.body
    index = 0
    image_count = 0
    image_with_title = 0

    for child in body.iterchildren():
        tag = child.tag
        if tag.endswith("}p"):  # paragraph
            paragraph = Paragraph(child, document)
            text = paragraph.text.strip()
            style = paragraph.style.name if paragraph.style is not None else ""

            # One IMAGE block per image drawing in the paragraph; the
            # paragraph text (if any) is emitted separately below so a
            # caption is never double-counted as part of the image.
            for alt in _image_alt_statuses(paragraph):
                image_count += 1
                if alt is True:
                    image_with_title += 1
                index += 1
                result.blocks.append(
                    Block(
                        index=index,
                        kind=BlockType.IMAGE,
                        text="",
                        has_alt_text=alt,
                    )
                )

            if not text:
                continue
            level = _heading_level(style)
            labels = _hyperlink_labels(paragraph)
            link_label = labels[0] if labels else None
            index += 1
            kind = (
                BlockType.HEADING
                if level
                else BlockType.LINK
                if link_label
                else BlockType.PARAGRAPH
            )
            result.blocks.append(
                Block(
                    index=index,
                    kind=kind,
                    text=text[:500],
                    heading_level=level,
                    link_label=link_label,
                )
            )
        elif tag.endswith("}tbl"):  # table
            table = Table(child, document)
            rows = len(table.rows)
            cols = len(table.columns) if table.rows else 0
            index += 1
            result.blocks.append(
                Block(
                    index=index,
                    kind=BlockType.TABLE,
                    text=f"Table with {rows} rows and {cols} columns",
                )
            )

    result.meta["image_count"] = image_count
    result.meta["image_with_title"] = image_with_title
    return result
