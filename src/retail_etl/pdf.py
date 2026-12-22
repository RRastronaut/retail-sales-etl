"""Extract the sales table from a PDF print-out of the workbook.

The PDF has no ruled lines and prints numbers hard against the next column
("782.56Vodka"), so both line-based and whitespace-based table detection
fail. Two properties of the print-out are reliable instead:

* every table starts with a filled header band spanning the full table width;
* every header label is centred in its column.

Starting at the band's left edge, each column's right edge therefore mirrors
its left edge around the label's centre. The last edge must land on the band's
right edge, which verifies the whole chain. Characters are then assigned to
columns by position.
"""

from pathlib import Path

import pandas as pd
import pdfplumber

from .clean import DataError
from .schema import SOURCE_COLUMNS

EDGE_TOLERANCE = 1.0  # points
LINE_TOLERANCE = 1.0


def _lines(chars: list[dict]) -> list[list[dict]]:
    """Group characters into text lines, top to bottom, each sorted left to right."""
    lines: list[list[dict]] = []
    for char in sorted(chars, key=lambda c: c["top"]):
        if lines and char["top"] - lines[-1][0]["top"] <= LINE_TOLERANCE:
            lines[-1].append(char)
        else:
            lines.append([char])
    return [sorted(line, key=lambda c: c["x0"]) for line in lines]


def _is_header(line: list[dict]) -> bool:
    text = "".join(c["text"] for c in line if not c["text"].isspace())
    return text == "".join(SOURCE_COLUMNS).replace(" ", "")


def _column_edges(line: list[dict], rects: list[dict]) -> list[float]:
    middle = (line[0]["top"] + line[0]["bottom"]) / 2
    bands = [r for r in rects if r["top"] <= middle <= r["bottom"]]
    if not bands:
        raise DataError("PDF header row has no background band to measure columns from")
    left, right = min(r["x0"] for r in bands), max(r["x1"] for r in bands)

    edges = [left]
    glyphs = [c for c in line if not c["text"].isspace()]
    for name in SOURCE_COLUMNS:
        length = len(name.replace(" ", ""))
        label, glyphs = glyphs[:length], glyphs[length:]
        edges.append(label[0]["x0"] + label[-1]["x1"] - edges[-1])
    if abs(edges[-1] - right) > EDGE_TOLERANCE or edges != sorted(edges):
        raise DataError(
            f"PDF column edges do not add up: ended at {edges[-1]:.1f}, expected {right:.1f}"
        )
    return edges


def _cells(line: list[dict], edges: list[float]) -> list[str]:
    cells = [""] * (len(edges) - 1)
    for char in line:
        centre = (char["x0"] + char["x1"]) / 2
        column = sum(centre >= edge for edge in edges[1:-1])
        cells[column] += char["text"]
    return [cell.strip() for cell in cells]


def read_pdf(path: Path) -> pd.DataFrame:
    """Combine every table on every page. A table may continue across a page break."""
    rows: list[list[str]] = []
    edges: list[float] | None = None
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for line in _lines(page.chars):
                if all(c["text"].isspace() for c in line):
                    continue
                if _is_header(line):
                    edges = _column_edges(line, page.rects)
                elif edges is None:
                    raise DataError(f"PDF page {page.page_number}: text before the first header")
                else:
                    rows.append(_cells(line, edges))
    if not rows:
        raise DataError("no table rows found in the PDF")
    return pd.DataFrame(rows, columns=SOURCE_COLUMNS)
