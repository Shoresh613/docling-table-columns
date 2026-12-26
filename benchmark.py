"""Run Docling on the synthetic PDFs and score raw and repaired grids."""
import argparse
from collections import Counter
import json
from importlib.metadata import version
from pathlib import Path
import platform

from extract import HERON_REVISION, compare, make_converter, read_rules
from repair import normalize


def indexed(grid: dict) -> dict:
    by_position = {}
    covered = set()
    for cell in grid["cells"]:
        key = cell["row"], cell["col"]
        value = normalize(cell["text"]), cell["row_span"], cell["col_span"]
        # Duplicate anchors are structurally invalid even when the strings agree.
        by_position[key] = value if key not in by_position else None
        row, col = key
        covered.update(
            (r, c)
            for r in range(row, row + cell["row_span"])
            for c in range(col, col + cell["col_span"])
            if (r, c) != key
        )
    for row in range(grid["rows"]):
        for col in range(grid["cols"]):
            if (row, col) not in covered:
                by_position.setdefault((row, col), ("", 1, 1))
    return by_position


def score(truth: dict, output: dict | None) -> Counter:
    expected = indexed(truth)
    actual = indexed(output) if output is not None else {}
    return Counter({
        "expected": len(expected),
        "exact": sum(actual.get(key) == value for key, value in expected.items()),
        "empty_or_missing": sum(
            bool(value[0]) and (actual.get(key) is None or not actual[key][0])
            for key, value in expected.items()
        ),
        "extra": len(actual.keys() - expected.keys()),
        "exact_grid": int(
            output is not None and (truth["rows"], truth["cols"]) == (output["rows"], output["cols"])
            and actual == expected
        ),
    })


def measure(case: dict, tables: list[dict]) -> dict:
    table = tables[0] if len(tables) == 1 else None
    before = table["before"] if table else None
    after = table["after"] if table else None
    changes = Counter()
    if table:
        reference, raw, corrected = map(indexed, (case, before, after))
        for key in raw.keys() | corrected.keys():
            if raw.get(key) == corrected.get(key):
                continue
            if corrected.get(key) == reference.get(key):
                changes["corrected_anchors"] += 1
            elif raw.get(key) == reference.get(key):
                changes["regressed_anchors"] += 1
            else:
                changes["changed_still_wrong"] += 1
    return {
        "pdf": case["pdf"], "kind": case["kind"], "detected_tables": len(tables),
        "status": table["status"] if table else "expected_one_detected_table",
        "before": dict(score(case, before)), "after": dict(score(case, after)),
        "changes": {key: changes[key] for key in ("corrected_anchors", "regressed_anchors", "changed_still_wrong")},
        "tables": tables,
    }


def render_report(result: dict) -> str:
    packages = ", ".join(f"{key} {value}" for key, value in result["versions"].items())
    lines = [
        "# Synthetic benchmark results", "",
        f"Run on {result['platform']} with {packages}. CPU, TableFormer V1 Accurate, OCR off.", "",
        f"Model revisions: Heron `{result['models']['heron']}`, TableFormer V1 `{result['models']['tableformer']}`.", "",
        "An exact cell has the same normalized text and span at the same row and column anchor.",
        "An omitted, uncovered slot inside the detected grid counts as an empty unit cell.",
        "The empty/missing column counts nonempty reference cells whose predicted anchor is empty or missing.",
        "The change columns count logical anchors whose correctness changed.", "",
        "| Cell matching | Exact before | Exact after | Empty/missing before → after | Exact grids before → after | Corrected | Regressed |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for mode, cases in result["runs"].items():
        totals = {key: sum((Counter(case[key]) for case in cases), Counter()) for key in ("before", "after", "changes")}
        before, after, changes = totals["before"], totals["after"], totals["changes"]
        lines.append(
            f"| {mode} | {before['exact']}/{before['expected']} | {after['exact']}/{after['expected']} | "
            f"{before['empty_or_missing']} → {after['empty_or_missing']} | "
            f"{before['exact_grid']}/{len(cases)} → {after['exact_grid']}/{len(cases)} | "
            f"{changes['corrected_anchors']} | {changes['regressed_anchors']} |"
        )
    for mode, cases in result["runs"].items():
        lines.extend([
            "", f"## Cell matching {mode}", "",
            "| Fixture | Exact before | Exact after | Corrected | Regressed | Outcome |",
            "| --- | ---: | ---: | ---: | ---: | --- |",
        ])
        for case in cases:
            before, after, changes = case["before"], case["after"], case["changes"]
            lines.append(
                f"| {case['pdf']} | {before['exact']}/{before['expected']} | {after['exact']}/{after['expected']} | "
                f"{changes['corrected_anchors']} | {changes['regressed_anchors']} | {case['status']} |"
            )
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, default=Path("fixtures"))
    parser.add_argument("--out", type=Path, default=Path("runs/latest"))
    parser.add_argument("--cell-matching", choices=("both", "on", "off"), default="both")
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("--threads must be at least 1")
    truth_file = args.fixtures / "truth.json"
    truth = json.loads(truth_file.read_text(encoding="utf-8"))
    if truth["schema"] != 1 or not truth["cases"]:
        parser.error("Expected a nonempty version 1 truth file")
    cases = truth["cases"]
    paths = [args.fixtures / case["pdf"] for case in cases]
    modes = ("on", "off") if args.cell_matching == "both" else (args.cell_matching,)
    packages = ("docling", "docling-core", "docling-parse", "docling-ibm-models", "pdfplumber", "torch")
    result = {
        "platform": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
        "versions": {package: version(package) for package in packages},
        "models": {"heron": HERON_REVISION, "tableformer": "v2.3.0"},
        "runs": {},
    }
    ruled_tables = [read_rules(path) for path in paths]
    for mode in modes:
        converter = make_converter(mode == "on", args.threads)
        measurements = []
        for case, ruled, conversion in zip(cases, ruled_tables, converter.convert_all(paths), strict=True):
            if conversion.input.file.name != case["pdf"]:
                raise RuntimeError(f"Conversion result out of order for {case['pdf']}")
            print(f"{mode:>3}  {case['pdf']}", flush=True)
            measurements.append(measure(case, compare(conversion.document, ruled)))
        result["runs"][mode] = measurements

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "comparison.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.out / "report.md").write_text(render_report(result), encoding="utf-8")
    print(f"Reports written to {args.out}")


if __name__ == "__main__":
    main()
