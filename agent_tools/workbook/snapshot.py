#!/usr/bin/env python3
"""Create a mapped TSV snapshot of one Excel worksheet."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from ..common.cli import Parser
from ..common.table import read_frame
from ..common.io import read_json
from ..common.artifacts import output_path


DEFAULT_COLUMNS = [
    {"source": "Name", "field": "Name"},
    {"source": "Text", "field": "Text"},
]
RESERVED_FIELDS = {"sheet", "row"}
FIELD_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]*$")


def parse_cli_mapping(values: list[str]) -> list[dict[str, str]]:
    columns = []
    for value in values:
        source, separator, field = value.partition("=")
        if not separator or not source.strip() or not field.strip():
            raise ValueError(f"Invalid --map {value!r}; expected SOURCE=FIELD")
        columns.append({"source": source.strip(), "field": field.strip()})
    return columns


def load_mapping(path: Path | None, cli_maps: list[str]) -> list[dict[str, str]]:
    if path is not None and cli_maps:
        raise ValueError("Use either --mapping or --map, not both")
    if path is None and not cli_maps:
        columns = DEFAULT_COLUMNS
    elif cli_maps:
        columns = parse_cli_mapping(cli_maps)
    else:
        try:
            config: Any = read_json(path)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Cannot read mapping config {path}: {exc}") from exc
        if not isinstance(config, dict) or config.get("version") != 1:
            raise ValueError("Mapping config must be an object with version: 1")
        columns = config.get("columns")
        if not isinstance(columns, list) or not columns:
            raise ValueError("Mapping config 'columns' must be a non-empty array")

    normalized = []
    sources = set()
    fields = set()
    for item in columns:
        if not isinstance(item, dict) or not isinstance(item.get("source"), str) or not isinstance(item.get("field"), str):
            raise ValueError("Each mapping entry must contain string 'source' and 'field'")
        source = item["source"].strip()
        field = item["field"].strip()
        if not source or not FIELD_PATTERN.fullmatch(field):
            raise ValueError(f"Invalid source or semantic field in mapping entry: {item!r}")
        if source in sources:
            raise ValueError(f"Source column is mapped more than once: {source}")
        if field in fields or field in RESERVED_FIELDS:
            raise ValueError(f"Duplicate or reserved semantic field: {field}")
        sources.add(source)
        fields.add(field)
        normalized.append({"source": source, "field": field})

    missing_semantics = {"Name", "Text"} - fields
    if missing_semantics:
        raise ValueError("Mapping must provide semantic fields Name and Text")
    return normalized


def cell_text(value: Any) -> str:
    if value is None or pd.isna(value):
        return ""
    if hasattr(value, "item"):
        value = value.item()
    return str(value)


def main(argv=None) -> int:
    parser = Parser(description="Create a mapped TSV snapshot from one Excel sheet")
    parser.add_argument("--workbook", required=True, type=Path)
    parser.add_argument("--sheet", required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--mapping", type=Path, help="UTF-8 JSON mapping config")
    parser.add_argument("--map", action="append", default=[], metavar="SOURCE=FIELD")
    parser.add_argument("--header-row", type=int, default=1, help="1-based Excel header row (default: 1)")
    args = parser.parse_args(argv)

    try:
        if args.header_row < 1:
            raise ValueError("--header-row must be at least 1")
        mappings = load_mapping(args.mapping, args.map)
        frame = read_frame(args.workbook, args.sheet, header_row=args.header_row)
        source_columns = [entry["source"] for entry in mappings]
        missing_sources = [column for column in source_columns if column not in frame.columns]
        if missing_sources:
            raise ValueError(f"Missing source columns in worksheet: {', '.join(missing_sources)}")

        output_fields = [entry["field"] for entry in mappings]
        output_fields = [field for field in ("Name", "Text") if field in output_fields] + [
            field for field in output_fields if field not in {"Name", "Text"}
        ]
        destination = output_path(args.output, "snapshot", ".tsv")
        written_rows = 0
        with destination.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(["sheet", "row", *output_fields])
            for offset, (_, record) in enumerate(frame.iterrows()):
                values = {entry["field"]: record[entry["source"]] for entry in mappings}
                if all(not cell_text(values[field]).strip() for field in output_fields):
                    continue
                excel_row = args.header_row + 1 + offset
                writer.writerow(
                    [args.sheet, excel_row, *(cell_text(values[field]) for field in output_fields)]
                )
                written_rows += 1

        print(json.dumps({
            "output": str(destination),
            "sheet": args.sheet,
            "rows": written_rows,
            "columns": ["sheet", "row", *output_fields],
        }, ensure_ascii=False))
        return 0
    except (OSError, ValueError, ImportError) as exc:
        parser.error(str(exc))
