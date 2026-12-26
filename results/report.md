# Synthetic benchmark results

Run on Linux x86_64, Python 3.12.14 with docling 2.159.2, docling-core 2.110.0, docling-parse 7.29.1, docling-ibm-models 4.0.6, pdfplumber 0.11.9, torch 2.11.0+cpu. CPU, TableFormer V1 Accurate, OCR off.

Model revisions: Heron `8f39ad3c0b4c58e9c2d2c84a38465abf757272d8`, TableFormer V1 `v2.3.0`.

An exact cell has the same normalized text and span at the same row and column anchor.
An omitted, uncovered slot inside the detected grid counts as an empty unit cell.
The empty/missing column counts nonempty reference cells whose predicted anchor is empty or missing.
The change columns count logical anchors whose correctness changed.

| Cell matching | Exact before | Exact after | Empty/missing before → after | Exact grids before → after | Corrected | Regressed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| on | 57/226 | 170/226 | 43 → 15 | 2/8 → 6/8 | 113 | 0 |
| off | 98/226 | 162/226 | 58 → 26 | 0/8 → 2/8 | 64 | 0 |

## Cell matching on

| Fixture | Exact before | Exact after | Corrected | Regressed | Outcome |
| --- | ---: | ---: | ---: | ---: | --- |
| 01-spaced-control.pdf | 28/28 | 28/28 | 0 | 0 | checked |
| 02-tight-ruled.pdf | 0/28 | 28/28 | 28 | 0 | restored_column |
| 03-tight-serif.pdf | 0/28 | 28/28 | 28 | 0 | restored_column |
| 04-tight-merged-heading.pdf | 0/29 | 29/29 | 29 | 0 | restored_column |
| 05-merged-heading-control.pdf | 29/29 | 29/29 | 0 | 0 | checked |
| 06-borderless-control.pdf | 0/28 | 0/28 | 0 | 0 | no_unique_ruled_table |
| 07-tight-courier.pdf | 0/28 | 28/28 | 28 | 0 | restored_column |
| 08-tight-unruled.pdf | 0/28 | 0/28 | 0 | 0 | no_unique_ruled_table |

## Cell matching off

| Fixture | Exact before | Exact after | Corrected | Regressed | Outcome |
| --- | ---: | ---: | ---: | ---: | --- |
| 01-spaced-control.pdf | 16/28 | 26/28 | 10 | 0 | checked |
| 02-tight-ruled.pdf | 16/28 | 28/28 | 12 | 0 | checked |
| 03-tight-serif.pdf | 16/28 | 26/28 | 10 | 0 | checked |
| 04-tight-merged-heading.pdf | 17/29 | 27/29 | 10 | 0 | checked |
| 05-merged-heading-control.pdf | 17/29 | 27/29 | 10 | 0 | checked |
| 06-borderless-control.pdf | 0/28 | 0/28 | 0 | 0 | no_unique_ruled_table |
| 07-tight-courier.pdf | 16/28 | 28/28 | 12 | 0 | checked |
| 08-tight-unruled.pdf | 0/28 | 0/28 | 0 | 0 | no_unique_ruled_table |
