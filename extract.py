"""Convert PDF tables with Docling and compare them with PDF ruling geometry."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path

import pdfplumber

from repair import Cell, Grid, Table, normalize, repair

HERON_REVISION = "8f39ad3c0b4c58e9c2d2c84a38465abf757272d8"


def make_converter(matching: bool, threads: int):
    from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode, TableStructureOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    options = PdfPipelineOptions(
        do_ocr=False,
        do_table_structure=True,
        table_structure_options=TableStructureOptions(
            mode=TableFormerMode.ACCURATE, do_cell_matching=matching,
        ),
        accelerator_options=AcceleratorOptions(device=AcceleratorDevice.CPU, num_threads=threads),
    )
    layout = options.layout_options
    layout.model_spec = layout.model_spec.model_copy(update={"revision": HERON_REVISION})
    return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})


def read_docling(document) -> tuple[Table, ...]:
    tables = []
    for item in document.tables:
        prov = item.prov
        page = prov[0].page_no if prov else 0
        box = None
        if len(prov) == 1:
            bbox = prov[0].bbox.to_top_left_origin(document.pages[page].size.height)
            box = bbox.l, bbox.t, bbox.r, bbox.b
        cells = tuple(
            Cell(cell.start_row_offset_idx, cell.start_col_offset_idx, cell.row_span, cell.col_span, cell.text)
            for cell in item.data.table_cells
        )
        tables.append(Table(page, box, Grid(item.data.num_rows, item.data.num_cols, cells)))
    return tuple(tables)


def read_rules(path: Path) -> tuple[Table, ...]:
    tables = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            settings = {"vertical_strategy": "lines", "horizontal_strategy": "lines"}
            for table in page.find_tables(settings):
                xs = sorted({x for box in table.cells for x in (box[0], box[2])})
                ys = sorted({y for box in table.cells for y in (box[1], box[3])})
                cells = []
                extracted_rows = table.extract()
                for row, values in zip(table.rows, extracted_rows, strict=True):
                    for box, value in zip(row.cells, values, strict=True):
                        if box is None:
                            continue
                        x0, y0, x1, y1 = box
                        cells.append(Cell(
                            ys.index(y0), xs.index(x0), ys.index(y1) - ys.index(y0),
                            xs.index(x1) - xs.index(x0), normalize(value or ""),
                        ))
                grid = Grid(len(ys) - 1, len(xs) - 1, tuple(cells))
                tables.append(Table(page.page_number, table.bbox, grid))
    return tuple(tables)


def compare(document, ruled_tables: tuple[Table, ...]) -> list[dict]:
    comparisons = []
    for raw in read_docling(document):
        corrected, findings, status = repair(raw, ruled_tables)
        comparisons.append({
            "page": raw.page, "bbox": raw.bbox, "status": status,
            "before": asdict(raw.grid), "after": asdict(corrected.grid),
            "findings": [asdict(finding) for finding in findings],
        })
    return comparisons


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--no-cell-matching", action="store_true")
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("--threads must be at least 1")
    if not args.pdf.is_file():
        parser.error("PDF does not exist")
    converter = make_converter(not args.no_cell_matching, args.threads)
    result = converter.convert(args.pdf)
    print(json.dumps(compare(result.document, read_rules(args.pdf)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
