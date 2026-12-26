import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from benchmark import measure
from extract import read_rules
from make_fixtures import make_pdf
from repair import Cell, Grid, Table, repair

BOX = (10.0, 10.0, 100.0, 100.0)


def table(rows, *, extra=(), cols=None):
    """None marks a covered position or an absent model cell."""
    cells = tuple(
        Cell(row, col, 1, 1, text)
        for row, values in enumerate(rows)
        for col, text in enumerate(values)
        if text is not None
    )
    return Table(1, BOX, Grid(len(rows), cols or len(rows[0]), cells + tuple(extra)))


class RepairTests(unittest.TestCase):
    def test_repairs_a_boundary_in_an_existing_grid(self):
        raw = table([["1840 Björkdal", "", "42"]])
        physical = table([["1840", "Björkdal", "42"]])
        corrected, findings, _ = repair(raw, (physical,))
        self.assertEqual(corrected, physical)
        self.assertEqual(findings[0].action, "repaired")
        self.assertEqual(raw.grid.cells[0].text, "1840 Björkdal")

    def test_declines_to_remove_duplicate_text(self):
        raw = table([["1840 Björkdal", "1840 Björkdal", "42"]])
        physical = table([["1840", "Björkdal", "42"]])
        corrected, findings, _ = repair(raw, (physical,))
        self.assertEqual(corrected, raw)
        self.assertEqual(findings[0].action, "review")

    def test_declines_to_insert_text_that_was_lost(self):
        raw = table([["", "", "42"]])
        physical = table([["1840", "Björkdal", "42"]])
        self.assertEqual(repair(raw, (physical,))[0], raw)

    def test_restores_collapsed_column_keeps_heading_and_accepts_sparse_empty_cell(self):
        raw = table(
            [[None, None], ["År Församling", "Antal"], ["1840Björkdal", None]],
            extra=(Cell(0, 0, 1, 2, "Register"),),
        )
        physical = table(
            [[None, None, None], ["År", "Församling", "Antal"], ["1840", "Björkdal", ""]],
            extra=(Cell(0, 0, 1, 3, "Register"),),
        )
        corrected, findings, status = repair(raw, (physical,))
        self.assertEqual(status, "restored_column")
        self.assertEqual(corrected, physical)
        self.assertEqual(len(findings), 2)

    def test_rejects_global_repair_if_a_single_row_loses_text(self):
        raw = table([["År Församling", "Antal"], ["1840Björkdal", None]])
        physical = table([["År", "Församling", "Antal"], ["1840", "Björkdal", "42"]])
        corrected, _, status = repair(raw, (physical,))
        self.assertEqual(corrected, raw)
        self.assertEqual(status, "grid_shape_differs")

    def test_preserves_legitimate_spans_in_same_shape(self):
        raw = table([[None, None], ["1840", "Björkdal"]], extra=(Cell(0, 0, 1, 2, "Register"),))
        physical = table([[None, None], ["1840", "Björkdal"]], extra=(Cell(0, 0, 1, 2, "Register"),))
        self.assertEqual(repair(raw, (physical,)), (raw, (), "checked"))

    def test_requires_unique_overlapping_physical_grid_on_same_page(self):
        raw = table([["1840 Björkdal", ""]])
        physical = table([["1840", "Björkdal"]])
        for grids in ((), (physical, physical), (Table(2, BOX, physical.grid),)):
            with self.subTest(grids=grids):
                self.assertEqual(repair(raw, grids), (raw, (), "no_unique_ruled_table"))

    def test_pdf_geometry_matches_merged_heading_fixture_truth(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.pdf"
            truth = make_pdf(path, 1.4, True, True, "Helvetica")
            grids = read_rules(path)
        self.assertEqual(len(grids), 1)
        cells = tuple(Cell(**cell) for cell in truth["cells"])
        self.assertEqual(grids[0].grid, Grid(truth["rows"], truth["cols"], cells))

    def test_report_does_not_drop_missing_tables_from_denominator(self):
        truth = {
            "pdf": "example.pdf", "kind": "challenge", "rows": 1, "cols": 1,
            "cells": [dict(row=0, col=0, row_span=1, col_span=1, text="1840")],
        }
        result = measure(truth, [])
        self.assertEqual(result["before"]["expected"], 1)
        self.assertEqual(result["before"]["empty_or_missing"], 1)
        self.assertEqual(result["after"]["exact"], 0)

    def test_committed_fixtures_are_deterministic(self):
        from make_fixtures import CASES

        root = Path(__file__).resolve().parents[1] / "fixtures"
        truth = json.loads((root / "truth.json").read_text(encoding="utf-8"))
        self.assertEqual(len(truth["cases"]), len(CASES))
        with TemporaryDirectory() as directory:
            for (name, _, gap, grouped, ruled, font), expected in zip(CASES, truth["cases"], strict=True):
                filename = f"{name}.pdf"
                path = Path(directory) / filename
                self.assertEqual(expected["pdf"], filename)
                generated = make_pdf(path, gap, grouped, ruled, font)
                self.assertEqual(generated["cells"], expected["cells"])
                self.assertEqual(path.read_bytes(), (root / filename).read_bytes())


if __name__ == "__main__":
    unittest.main()
