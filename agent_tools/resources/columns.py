#!/usr/bin/env python3
"""Audit workbook resource columns against param_data, mappings, and files."""

from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from ..common.cli import Parser
from ..common.artifacts import save_report
from ..common.table import header_map

DEFAULT_IGNORES = {"stop", "停止"}


def clean(value: Any) -> str:
    return "" if value in (None, "") else str(value)


def load_param_data(path: Path, categories: list[str]) -> dict[str, dict[str, str]]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    result: dict[str, dict[str, str]] = {}
    for category in categories:
        if category not in workbook.sheetnames:
            continue
        rows = workbook[category].iter_rows(values_only=True)
        headers = next(rows, ())
        columns = header_map(headers, f"{path} / {category}", start=0)
        if "ExcelParam" not in columns:
            raise ValueError(f"param_data sheet {category!r} is missing ExcelParam")
        excel_index = columns["ExcelParam"]
        scenario_index = columns.get("ScenarioParam")
        entries: dict[str, str] = {}
        for values in rows:
            excel_value = clean(values[excel_index] if excel_index < len(values) else None)
            if not excel_value:
                continue
            scenario_value = clean(
                values[scenario_index]
                if scenario_index is not None and scenario_index < len(values)
                else None
            )
            if excel_value in entries:
                raise ValueError(f"{path} / {category}: ExcelParam 重复：{excel_value}")
            entries[excel_value] = scenario_value
        result[category] = entries
    workbook.close()
    return result


def load_mapping_module(path: Path, categories: list[str]) -> dict[str, dict[str, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    assignments = [
        node.value for node in tree.body if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "PARAM_MAPPINGS" for t in node.targets)
    ]
    mappings = ast.literal_eval(assignments[0]) if len(assignments) == 1 else None
    if not isinstance(mappings, dict):
        raise ValueError(f"{path} does not define PARAM_MAPPINGS")
    return {
        category: {
            clean(key): clean(value)
            for key, value in mappings.get(category, {}).items()
            if clean(key)
        }
        for category in categories
        if isinstance(mappings.get(category), dict)
    }


def compare_mappings(
    param_data: dict[str, dict[str, str]],
    generated: dict[str, dict[str, str]],
    categories: list[str],
) -> list[dict[str, Any]]:
    drift: list[dict[str, Any]] = []
    for category in categories:
        source = param_data.get(category, {})
        derived = generated.get(category, {})
        for value in sorted(source.keys() - derived.keys()):
            drift.append({"type": "missing_from_mapping", "category": category, "value": value})
        for value in sorted(derived.keys() - source.keys()):
            drift.append({"type": "missing_from_param_data", "category": category, "value": value})
        for value in sorted(source.keys() & derived.keys()):
            if source[value] != derived[value]:
                drift.append(
                    {
                        "type": "target_mismatch",
                        "category": category,
                        "value": value,
                        "param_data": source[value],
                        "param_mappings": derived[value],
                    }
                )
    return drift


def build_indexes(
    mappings: dict[str, dict[str, str]],
) -> tuple[dict[str, set[str]], dict[str, set[str]], dict[str, set[str]]]:
    exact: dict[str, set[str]] = defaultdict(set)
    targets: dict[str, set[str]] = defaultdict(set)
    folded: dict[str, set[str]] = defaultdict(set)
    for category, entries in mappings.items():
        for excel_value, scenario_value in entries.items():
            exact[excel_value].add(category)
            folded[excel_value.casefold()].add(excel_value)
            if scenario_value:
                targets[scenario_value].add(category)
                folded[scenario_value.casefold()].add(scenario_value)
    return exact, targets, folded


def scan_resources(root: Path | None) -> tuple[dict[str, list[dict[str, str]]], dict[str, set[str]]]:
    exact: dict[str, list[dict[str, str]]] = defaultdict(list)
    folded: dict[str, set[str]] = defaultdict(set)
    if root is None:
        return exact, folded
    if not root.is_dir():
        raise ValueError(f"resource root does not exist: {root}")
    for path in root.rglob("*"):
        if ".agents" in path.relative_to(root).parts or not path.is_file() or path.suffix.lower() == ".meta":
            continue
        record = {
            "path": str(path.relative_to(root)).replace("\\", "/"),
            "extension": path.suffix.lower(),
        }
        for key in {path.stem, path.relative_to(root).with_suffix("").as_posix()}:
            exact[key].append(record)
            folded[key.casefold()].add(key)
    return exact, folded


def parse_part_range(value: str | None) -> tuple[int, int] | None:
    if value is None:
        return None
    try:
        start, end = (int(item) for item in value.split("-", 1))
    except (TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError("part range must look like 04-13") from exc
    if start > end:
        raise argparse.ArgumentTypeError("part range start must not exceed end")
    return start, end


def part_number(sheet_name: str, prefix: str) -> int | None:
    if not sheet_name.startswith(prefix):
        return None
    try:
        return int(sheet_name[len(prefix):])
    except ValueError:
        return None


def normalized_candidates(value: str, rules: list[str]) -> list[str]:
    candidates = [value]
    if "spaces_to_underscores" in rules:
        candidate = value.replace(" ", "_")
        if candidate not in candidates:
            candidates.append(candidate)
    return candidates


def main(argv=None) -> int:
    parser = Parser(description=__doc__)
    parser.add_argument("legacy_paths", type=Path, nargs="*", help=argparse.SUPPRESS)
    parser.add_argument("--workbook", type=Path, action="append", dest="workbooks")
    parser.add_argument("--column", action="append", required=True, dest="columns")
    parser.add_argument("--param-data", type=Path)
    parser.add_argument("--mapping-module", type=Path)
    parser.add_argument("--resource-root", type=Path)
    parser.add_argument("--sheet", action="append", default=[])
    parser.add_argument("--part-range", type=parse_part_range)
    parser.add_argument("--sheet-prefix", default="part_", help="Prefix before the number in --part-range")
    parser.add_argument("--normalization", action="append", default=[])
    parser.add_argument("--ignore-value", action="append", default=[])
    parser.add_argument("--preferred-extension", action="append", default=[])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if bool(args.workbooks) == bool(args.legacy_paths):
        parser.error("请用 --workbook 指定工作簿，可重复；不能与位置参数混用")
    args.workbooks = args.workbooks or args.legacy_paths

    if args.param_data is None and args.mapping_module is None:
        parser.error("provide --param-data or --mapping-module")

    categories = list(dict.fromkeys(args.columns))
    param_data = load_param_data(args.param_data, categories) if args.param_data else {}
    generated = load_mapping_module(args.mapping_module, categories) if args.mapping_module else {}
    classification = param_data or generated
    source_name = "param_data" if param_data else "param_mappings"
    mapping_drift = []
    if args.param_data and args.mapping_module:
        mapping_drift = compare_mappings(param_data, generated, categories)
    exact, targets, folded = build_indexes(classification)
    resource_exact, resource_folded = scan_resources(args.resource_root)
    ignores = DEFAULT_IGNORES | set(args.ignore_value)
    preferred = {
        extension.lower() if extension.startswith(".") else f".{extension.lower()}"
        for extension in args.preferred_extension
    }

    references: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    selected_sheets = set(args.sheet)
    coverage = []

    for workbook_path in args.workbooks:
        found_sheets = set()
        workbook = load_workbook(workbook_path, read_only=True, data_only=True)
        for sheet_name in workbook.sheetnames:
            if selected_sheets and sheet_name not in selected_sheets:
                continue
            if args.part_range is not None:
                number = part_number(sheet_name, args.sheet_prefix)
                if number is None or not args.part_range[0] <= number <= args.part_range[1]:
                    continue
            sheet = workbook[sheet_name]
            rows = sheet.iter_rows(values_only=True)
            header_values = next(rows, ())
            found_sheets.add(sheet_name)
            location = {"workbook": str(workbook_path), "sheet": sheet_name}
            try:
                headers = header_map(header_values, f"{workbook_path} / {sheet_name}", start=0)
            except ValueError as exc:
                findings.append({**location, "type": "duplicate_header", "detail": str(exc)})
                coverage.append({**location, "checked": [], "skipped": "duplicate_header"})
                continue
            present_categories = [category for category in categories if category in headers]
            missing = sorted(set(categories) - headers.keys())
            coverage.append({**location, "checked": present_categories, "missing": missing})
            if missing:
                findings.append({**location, "type": "missing_columns", "columns": missing})
            for row_number, values in enumerate(rows, start=2):
                for category in present_categories:
                    column_index = headers[category]
                    value = clean(values[column_index] if column_index < len(values) else None)
                    if not value or value in ignores:
                        continue
                    reference = {
                        "workbook": str(workbook_path),
                        "sheet": sheet_name,
                        "row": row_number,
                        "column": category,
                        "value": value,
                    }
                    references.append(reference)

                    candidates = normalized_candidates(value, args.normalization)
                    matched_value = next((item for item in candidates if item in exact or item in targets), None)
                    matched_categories = set()
                    if matched_value is not None:
                        matched_categories = exact.get(matched_value, set()) | targets.get(matched_value, set())
                    elif value.casefold() in folded:
                        canonical = sorted(folded[value.casefold()])
                        findings.append({**reference, "type": "case_mismatch", "canonical": canonical})
                        for item in canonical:
                            matched_categories |= exact.get(item, set()) | targets.get(item, set())
                    else:
                        findings.append({**reference, "type": "unknown_mapping", "action": "manual_context_required"})

                    if matched_value is not None and matched_value != value:
                        findings.append(
                            {**reference, "type": "normalized_match", "normalized": matched_value}
                        )
                    if len(matched_categories) > 1:
                        findings.append(
                            {**reference, "type": "mapping_conflict", "categories": sorted(matched_categories)}
                        )
                    elif matched_categories and category not in matched_categories:
                        findings.append(
                            {**reference, "type": "wrong_column", "expected": sorted(matched_categories)}
                        )

                    if args.resource_root is not None:
                        mapped = classification.get(category, {}).get(matched_value)
                        lookup = mapped.replace("\\", "/") if mapped else value
                        choices = normalized_candidates(lookup, args.normalization)
                        resource_name = next((item for item in choices if item in resource_exact), None)
                        if resource_name is None and lookup.casefold() in resource_folded:
                            findings.append(
                                {
                                    **reference,
                                    "type": "resource_case_mismatch",
                                    "canonical": sorted(resource_folded[lookup.casefold()]),
                                }
                            )
                            resource_name = sorted(resource_folded[lookup.casefold()])[0]
                        if resource_name is None:
                            findings.append({**reference, "type": "missing_resource", "target": lookup})
                        else:
                            extensions = sorted({item["extension"] for item in resource_exact[resource_name]})
                            if preferred and not preferred.intersection(extensions):
                                findings.append(
                                    {
                                        **reference,
                                        "type": "non_preferred_format",
                                        "extensions": extensions,
                                        "preferred": sorted(preferred),
                                    }
                                )

        workbook.close()
        if not found_sheets or selected_sheets - found_sheets:
            findings.append({"type": "missing_sheets", "workbook": str(workbook_path),
                             "sheets": sorted(selected_sheets - found_sheets)})
    counts = Counter(item["type"] for item in findings)
    report = {
        "data_lineage": [
            "param_data",
            "mapping_export",
            "param_mappings",
        ],
        "classification_lookup": [
            "param_data",
            "param_mappings_if_param_data_unavailable",
            "resource_files",
            "manual_context",
        ],
        "classification_source": source_name,
        "scope": {
            "workbooks": [str(path) for path in args.workbooks],
            "columns": categories,
            "sheets": args.sheet,
            "part_range": list(args.part_range) if args.part_range else None,
            "sheet_prefix": args.sheet_prefix if args.part_range else None,
            "coverage": coverage,
        },
        "summary": {
            "references": len(references),
            "findings": len(findings),
            "finding_counts": dict(sorted(counts.items())),
            "mapping_drift": len(mapping_drift),
        },
        "mapping_drift": mapping_drift,
        "findings": findings,
    }
    save_report(args.output, 'columns', report, report['summary'])
    return int(bool(counts.keys() & {"missing_resource", "mapping_conflict", "missing_columns",
                                     "missing_sheets", "duplicate_header"}))
