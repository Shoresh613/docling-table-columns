"""Generate deterministic, fictional register tables and their cell-level truth."""
import argparse
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

HEADER = ["År", "Församling", "Antal", "Anmärkning"]
RECORDS = [
    ["1840", "Björkdal", "42", "Ordinarie uppgift"],
    ["1841", "Ekeby", "48", "Införd efter\nkontroll"],
    ["1842", "Lindåsen", "7", ""],
    ["1843", "Åsmyra", "105", "Särskild längd"],
    ["1844", "Vikhamn", "63", "Granskad"],
    ["1845", "Ängsbacka", "9", "Ny uppgift"],
]
CASES = (
    ("01-spaced-control", "control", 15, False, True, "Helvetica"),
    ("02-tight-ruled", "challenge", 1.8, False, True, "Helvetica"),
    ("03-tight-serif", "challenge", 1.1, False, True, "Times-Roman"),
    ("04-tight-merged-heading", "challenge", 1.4, True, True, "Helvetica"),
    ("05-merged-heading-control", "control", 15, True, True, "Helvetica"),
    ("06-borderless-control", "control", 15, False, False, "Helvetica"),
    ("07-tight-courier", "challenge", 1.6, False, True, "Courier"),
    ("08-tight-unruled", "challenge", 1.2, False, False, "Helvetica"),
)


def make_pdf(path, gap, grouped, ruled, font):
    rows = [HEADER, *RECORDS]
    if grouped:
        rows = [["Registerutdrag", None, None, None], *rows]
    canvas = Canvas(str(path), pagesize=A4, invariant=True, pageCompression=True)
    canvas.setAuthor("Docling table columns benchmark")
    canvas.setTitle(path.stem)
    canvas.setFont("Helvetica-Bold", 14)
    canvas.drawString(75, 771, "Syntetiskt församlingsregister")
    canvas.setFont("Helvetica", 9)
    canvas.drawString(75, 750, "Fiktiva uppgifter för utvärdering av PDF-extraktion.")
    x = [75, 139, 275, 339, 507]
    y = [721]
    for row in rows:
        height = 37 if any(value and "\n" in value for value in row) else 25
        y.append(y[-1] - height)

    if ruled:
        canvas.setStrokeColor(colors.HexColor("#475362"))
        canvas.setLineWidth(0.55)
        for boundary in y:
            canvas.line(x[0], boundary, x[-1], boundary)
        for col, boundary in enumerate(x):
            start = y[1] if grouped and 0 < col < len(x) - 1 else y[0]
            canvas.line(boundary, start, boundary, y[-1])

    cells = []
    for row_i, row in enumerate(rows):
        heading = row_i < (2 if grouped else 1)
        canvas.setFont("Helvetica-Bold" if heading else font, 10)
        for col_i, value in enumerate(row):
            if value is None:
                continue
            col_span = len(HEADER) if grouped and row_i == 0 else 1
            cells.append({
                "row": row_i, "col": col_i, "row_span": 1,
                "col_span": col_span, "text": value.replace("\n", " "),
            })
            left = x[col_i] + 8
            if not heading and col_i == 0:
                left = x[1] - gap / 2 - stringWidth(value, font, 10)
            elif not heading and col_i == 1:
                left = x[1] + gap / 2
            for line_i, line in enumerate(value.split("\n")):
                canvas.drawString(left, y[row_i] - 16 - line_i * 12, line)
    canvas.save()
    return {"rows": len(rows), "cols": len(HEADER), "cells": cells}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("fixtures"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    cases = []
    for name, kind, gap, grouped, ruled, font in CASES:
        filename = f"{name}.pdf"
        truth = make_pdf(args.out / filename, gap, grouped, ruled, font)
        cases.append({
            "pdf": filename, "kind": kind, "gap_pt": gap, "ruled": ruled,
            "merged_heading": grouped, "font": font, **truth,
        })
    payload = {"schema": 1, "cases": cases}
    (args.out / "truth.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
