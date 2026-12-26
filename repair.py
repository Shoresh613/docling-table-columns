"""Repair conservative column-boundary errors in ruled, text-native PDF tables."""
from dataclasses import dataclass, replace
from itertools import groupby
import re

BBox = tuple[float, float, float, float]


def normalize(text: str) -> str:
    return " ".join(text.split())


@dataclass(frozen=True)
class Cell:
    row: int
    col: int
    row_span: int
    col_span: int
    text: str


@dataclass(frozen=True)
class Grid:
    rows: int
    cols: int
    cells: tuple[Cell, ...]

    def simple_rows(self, *, allow_sparse: bool = False) -> dict[int, tuple[Cell, ...]]:
        """Return complete rows containing only unmerged cells."""
        covered = set()
        buckets: dict[int, list[Cell]] = {}
        for cell in self.cells:
            if cell.row_span != 1 or cell.col_span != 1:
                covered.update(range(cell.row, cell.row + cell.row_span))
            else:
                buckets.setdefault(cell.row, []).append(cell)
        result = {}
        for row, cells in buckets.items():
            by_col = {cell.col: cell for cell in cells}
            if row in covered or len(by_col) != len(cells):
                continue
            if any(col < 0 or col >= self.cols for col in by_col):
                continue
            if allow_sparse or len(by_col) == self.cols:
                result[row] = tuple(by_col.get(col, Cell(row, col, 1, 1, "")) for col in range(self.cols))
        return result


@dataclass(frozen=True)
class Table:
    page: int
    bbox: BBox | None
    grid: Grid


@dataclass(frozen=True)
class Finding:
    row: int
    columns: tuple[int, ...]
    before: tuple[str, ...]
    geometric: tuple[str, ...]
    action: str


def area(box: BBox) -> float:
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def matches(a: BBox, b: BBox) -> bool:
    intersection = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    overlap = area(intersection)
    # A model box may fit the text more tightly than the outer rules.
    return overlap >= 0.9 * max(area(a), 1.0) and overlap >= 0.55 * max(area(b), 1.0)


def payload(values: tuple[str, ...]) -> str:
    return re.sub(r"\s+", "", "".join(values))


def full_width_headings(grid: Grid) -> dict[int, Cell]:
    return {
        cell.row: cell for cell in grid.cells
        if cell.col == 0 and cell.col_span == grid.cols and cell.row_span == 1
        and sum(other.row == cell.row for other in grid.cells) == 1
    }


def restore_column(grid: Grid, geometry: Grid) -> tuple[Grid, tuple[Finding, ...]] | None:
    """Recover one consistently collapsed boundary when every row is accounted for."""
    existing_rows = grid.simple_rows(allow_sparse=True)
    physical_rows = geometry.simple_rows()
    headings = full_width_headings(grid)
    physical_headings = full_width_headings(geometry)
    if existing_rows.keys() != physical_rows.keys() or headings.keys() != physical_headings.keys():
        return None
    if existing_rows.keys() | headings.keys() != set(range(grid.rows)):
        return None
    if any(normalize(cell.text) != normalize(physical_headings[row].text) for row, cell in headings.items()):
        return None

    candidates = []
    for col in range(grid.cols):
        findings = []
        for row, cells in existing_rows.items():
            current = tuple(normalize(cell.text) for cell in cells)
            measured = tuple(normalize(cell.text) for cell in physical_rows[row])
            split = measured[col:col + 2]
            if (
                current[:col] != measured[:col] or current[col + 1:] != measured[col + 2:]
                or payload((current[col],)) != payload(split)
            ):
                break
            findings.append(Finding(row, (col, col + 1), (current[col],), split, "restored_column"))
        else:
            if sum(all(finding.geometric) for finding in findings) >= 2:
                candidates.append(tuple(findings))
    if len(candidates) != 1:
        return None
    return geometry, candidates[0]


def repair(model: Table, physical: tuple[Table, ...]) -> tuple[Table, tuple[Finding, ...], str]:
    candidates = [
        table for table in physical
        if model.bbox and table.bbox and model.page == table.page and matches(model.bbox, table.bbox)
    ]
    if len(candidates) != 1:
        return model, (), "no_unique_ruled_table"
    geometry = candidates[0].grid
    grid = model.grid
    if (grid.rows, grid.cols + 1) == (geometry.rows, geometry.cols):
        restored = restore_column(grid, geometry)
        if restored is not None:
            corrected, findings = restored
            return replace(model, grid=corrected), findings, "restored_column"
    if (grid.rows, grid.cols) != (geometry.rows, geometry.cols):
        return model, (), "grid_shape_differs"

    findings = []
    updates = {}
    geometry_rows = geometry.simple_rows()
    for row, model_cells in grid.simple_rows().items():
        if row not in geometry_rows:
            continue
        physical_cells = geometry_rows[row]
        differences = [
            col for col in range(grid.cols)
            if normalize(model_cells[col].text) != normalize(physical_cells[col].text)
        ]
        for _, changes in groupby(enumerate(differences), key=lambda pair: pair[1] - pair[0]):
            columns = tuple(col for _, col in changes)
            if len(columns) < 2:
                continue
            before = tuple(model_cells[col].text for col in columns)
            geometric = tuple(physical_cells[col].text for col in columns)
            # Ordered text must be conserved. There must also be an actual move
            # across a boundary, as opposed to differences only in word spacing.
            lengths_before = tuple(len(payload((value,))) for value in before)
            lengths_after = tuple(len(payload((value,))) for value in geometric)
            safe = bool(payload(before)) and payload(before) == payload(geometric)
            if safe and lengths_before != lengths_after:
                action = "repaired"
                updates.update(zip(((row, col) for col in columns), geometric))
            else:
                action = "review"
            findings.append(Finding(row, columns, before, geometric, action))

    if not updates:
        return model, tuple(findings), "checked"
    cells = tuple(replace(cell, text=updates.get((cell.row, cell.col), cell.text)) for cell in grid.cells)
    return replace(model, grid=replace(grid, cells=cells)), tuple(findings), "checked"
