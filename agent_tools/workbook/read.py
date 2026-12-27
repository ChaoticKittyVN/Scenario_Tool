#!/usr/bin/env python3
"""Read and filter rows from one xlsx sheet without starting Excel.

Examples:
  # Read the entire sheet.
  python -m agent_tools read --workbook "input.xlsx" --sheet "Sheet1"

  # Read Index 1-16 from Chapter1 and return only the requested columns.
  python -m agent_tools read --workbook "input.xlsx" --sheet "Chapter1" \
    --index-range 1-16 \
    --columns Index,Name,Text,Character,Emotion,EmotionAtr

  # Exact value filters can be repeated and are combined with AND.
  # An empty value, as in Character=, matches blank cells.
  python -m agent_tools read --workbook "input.xlsx" --sheet "Sheet1" \
    --where "Name=X" --where "Character="

  # Drop columns that are blank across the returned rows.
  python -m agent_tools read --workbook "input.xlsx" --sheet "Sheet1" --drop-empty-cols

When --columns is supplied, columns needed for filtering are also read internally,
but only the requested columns appear in the output.
Use --row-range 118-122 for an inclusive Excel row window, including rows with
blank Index. Row 1 is the header. This mode returns sourceRows aligned with rows.
Use --include-source-rows with other modes to return the same source-row metadata.
Index and physical-row ranges are mutually exclusive; --where may refine either.
Add future row-filter kinds in apply_row_filters().
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from ..common.cli import Parser
from ..common.table import read_frame


def parse_columns(value: str | None) -> list[str] | None:
    if value is None:
        return None
    columns = [item.strip() for item in value.split(",") if item.strip()]
    if not columns:
        raise argparse.ArgumentTypeError("columns must contain at least one column name")
    return columns


def parse_index_range(value: str | None) -> tuple[int, int] | None:
    if value is None:
        return None
    match = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", value)
    if not match:
        raise argparse.ArgumentTypeError("Index range must look like 1-16")
    start, end = (int(part) for part in match.groups())
    if start > end:
        raise argparse.ArgumentTypeError("Index range start must not exceed its end")
    return start, end


def parse_row_range(value: str) -> tuple[int, int]:
    match = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", value)
    if not match:
        raise argparse.ArgumentTypeError("Excel row range must look like 118-122")
    start, end = (int(part) for part in match.groups())
    if start < 2 or end > 1048576:
        raise argparse.ArgumentTypeError("Excel data rows must be between 2 and 1048576")
    if start > end:
        raise argparse.ArgumentTypeError("Excel row range start must not exceed its end")
    return start, end


def parse_where(value: str) -> tuple[str, str | None]:
    column, separator, expected = value.partition("=")
    column = column.strip()
    if not separator or not column:
        raise argparse.ArgumentTypeError('filter must look like "Column=value"')
    return column, expected.strip() or None


def apply_row_filters(
    frame: pd.DataFrame,
    index_range: tuple[int, int] | None,
    where_filters: list[tuple[str, str | None]],
) -> pd.DataFrame:
    # Extend this function when adding another row-filter kind.
    if index_range is not None:
        if "Index" not in frame.columns:
            raise ValueError("Index range filtering requires an Index column")
        start, end = index_range
        index_values = pd.to_numeric(frame["Index"], errors="coerce")
        frame = frame.loc[(index_values >= start) & (index_values <= end)]

    for column, expected in where_filters:
        if column not in frame.columns:
            raise ValueError(f"Filter column does not exist: {column}")
        values = frame[column].astype("string").str.strip()
        if expected is None:
            frame = frame.loc[values.isna() | values.eq("")]
        else:
            frame = frame.loc[values.eq(expected)]

    return frame


def json_value(value: Any) -> Any:
    if value is None or pd.isna(value):
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    return value


def main(argv=None) -> int:
    parser = Parser(description="Read rows from one xlsx sheet as JSON")
    parser.add_argument("--workbook", "--path", required=True, type=Path, help="xlsx file path")
    parser.add_argument("--sheet", required=True, help="sheet name")
    parser.add_argument(
        "--columns", type=parse_columns,
        help="comma-separated output columns; omit to return every column",
    )
    range_group = parser.add_mutually_exclusive_group()
    range_group.add_argument(
        "--index-range", type=parse_index_range,
        help="inclusive Index range, for example 1-16",
    )
    range_group.add_argument(
        "--row-range", type=parse_row_range,
        help="inclusive source Excel row range, for example 118-122; header is row 1",
    )
    parser.add_argument(
        "--include-source-rows", action="store_true",
        help="include sourceRows metadata aligned with rows; automatic for --row-range",
    )
    parser.add_argument(
        "--where", action="append", type=parse_where, default=[], metavar="COLUMN=VALUE",
        help="exact value filter; repeat to combine filters, use COLUMN= for blank cells",
    )
    parser.add_argument(
        "--drop-empty-cols", action="store_true",
        help="drop columns that are entirely blank after row filtering",
    )
    args = parser.parse_args(argv)

    filter_columns = [column for column, _ in args.where]
    if args.index_range is not None:
        filter_columns.append("Index")

    read_columns = None
    if args.columns is not None:
        read_columns = list(dict.fromkeys(args.columns + filter_columns))

    source_start = args.row_range[0] if args.row_range else 2
    frame = read_frame(args.workbook, args.sheet, columns=read_columns, row_range=args.row_range)
    frame = apply_row_filters(frame, args.index_range, args.where)

    if args.columns is not None:
        missing = [column for column in args.columns if column not in frame.columns]
        if missing:
            parser.error(f"Output columns do not exist: {', '.join(missing)}")
        frame = frame.loc[:, args.columns]

    if args.drop_empty_cols:
        non_empty = frame.apply(
            lambda column: (
                column.notna() & column.astype("string").str.strip().ne("")
            ).any()
        )
        frame = frame.loc[:, non_empty]

    rows = [
        {str(column): json_value(value) for column, value in record.items()}
        for record in frame.to_dict(orient="records")
    ]
    result = {
        "path": str(args.workbook.resolve()),
        "sheet": args.sheet,
        "columns": list(frame.columns),
        "rowCount": len(rows),
        "rows": rows,
    }
    if args.include_source_rows or args.row_range is not None:
        result["sourceRows"] = [int(position) + source_start for position in frame.index]
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0
