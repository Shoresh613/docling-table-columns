# Docling table column repair

A small Python benchmark and post-processor for columns that merge during PDF table extraction. Eight generated PDFs and their cell-level ground truth are included. All records are fictional.

The benchmark compares raw Docling output with the same output after a geometry-based repair. Each comparison records both grids, the matching outcome and the rows the repair changed or flagged for review.

## Reproduce the benchmark

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/). The first run downloads Docling's public layout and table weights. The reference run used a CPU on Linux x86-64. After the weights are cached, `HF_HUB_OFFLINE=1` runs the benchmark offline on Linux.

```sh
uv sync --locked --extra benchmark
uv run --locked --extra benchmark python benchmark.py
```

Open `runs/latest/report.md` for the summary and `runs/latest/comparison.json` for the individual grids. By default, the benchmark runs TableFormer V1 Accurate twice, with Docling cell matching enabled and disabled. Use `--cell-matching on` to run only the enabled configuration.

To regenerate the PDFs and truth or run the tests, the model dependencies are optional.

```sh
uv run --locked python make_fixtures.py
uv run --locked python -m unittest discover -s tests -v
```

To inspect another text-native PDF:

```sh
uv run --locked --extra benchmark python extract.py path/to/table.pdf
```

## How the repair works

1. **Find the same table in the PDF.** Use PDF vector rules to locate one grid on the same page that overlaps the Docling table. Read cell text from the PDF's text layer within those rules.
2. **Check the column boundaries.** For a grid with the expected shape, compare adjacent cells with their geometrically extracted values. Move text only if the non-whitespace characters match in order across the changed cells and their lengths show that text moved across a boundary.
3. **Restore one collapsed column when the evidence agrees across the table.** Require the same row count and a single unambiguous split that preserves the text in every row. At least two rows must have content in both recovered columns. A full-width heading remains full-width.
4. **Retain the original when the evidence is insufficient.** This includes missing or ambiguous ruling geometry, incompatible shapes and string differences such as text loss or duplication. The JSON records the original grid and the decision for each table.

The benchmark's expected data is used only for scoring. The repair receives the PDF and Docling's extraction. Coordinates and offsets in the JSON use page numbers starting at one and row and column indices starting at zero.

## Reference results

On Docling 2.159.2, the repair restored four collapsed columns with cell matching enabled.

| Docling cell matching | Exact cells before | Exact cells after | Exact grids before → after |
| --- | ---: | ---: | ---: |
| On | 57/226 | 170/226 | 2/8 → 6/8 |
| Off | 98/226 | 162/226 | 0/8 → 2/8 |

In the serif fixture, the row starting with `1840Björkdal | 42` became `1840 | Björkdal | 42`. No previously correct cell anchor regressed in either run. Docling 2.150.0 produced the same aggregate counts on this suite.

See the [measured report](results/report.md) and [raw comparison](results/comparison.json). An exact cell has matching text and spans at the expected row and column anchor. A collapsed column shifts later anchors, so restoring it can correct more cells than just those whose text was fused. A missing table or header stays in the denominator.

The fixtures include variable column spacing, a wrapped note, an empty cell, a legitimate merged title and borderless pages. The rule-based repair is scoped to native-text PDFs with drawn grids. These eight examples are intended to reproduce failure modes. They do not measure performance on scanned archives, OCR or arbitrary table layouts.

## Related work

- [Docling issue #4189](https://github.com/docling-project/docling/issues/4189) describes columns fused during text-to-cell matching. The synthetic suite covers both that class of text assignment problem and a complete collapse of a grid column.
- [Docling's table extraction options](https://docling-project.github.io/docling/usage/advanced_options/#control-pdf-table-extraction-options) describe the two cell-matching configurations.

This repository contains the independent post-processor, synthetic fixtures and benchmark results. Docling and its models are installed separately under their own licenses. The repository files are available under the [MIT License](LICENSE).
