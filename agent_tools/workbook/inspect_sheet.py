#!/usr/bin/env python3
"""Inspect xlsx cell styles and worksheet metadata without starting Excel.

Examples:
  python -m agent_tools inspect --workbook "input.xlsx"
  python -m agent_tools inspect --workbook "input.xlsx" --sheet "Chapter1"

The workbook is opened with read_only=False because styles, validations, merged
ranges, and defined names are not all available from a read-only worksheet.
This script never saves the workbook. Styled-cell details are capped by
--max-styled while the total and omitted count are still reported.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from ..common.cli import Parser


def color_info(color: Any) -> dict[str, Any] | None:
    if color is None:
        return None
    return {
        "type": color.type,
        "rgb": getattr(color, "rgb", None),
        "indexed": getattr(color, "indexed", None),
        "theme": getattr(color, "theme", None),
        "tint": getattr(color, "tint", None),
    }


def side_info(side: Any) -> dict[str, Any]:
    if side is None:
        return None
    return {"style": side.style, "color": color_info(side.color)}


def cell_format(cell: Any) -> dict[str, Any]:
    font = cell.font
    fill = cell.fill
    border = cell.border
    return {
        "styleId": cell.style_id,
        "font": {
            "name": font.name,
            "size": font.sz,
            "bold": font.bold,
            "italic": font.italic,
            "underline": font.underline,
            "strike": font.strike,
            "color": color_info(font.color),
        },
        "fill": {
            "type": fill.fill_type,
            "foreground": color_info(fill.fgColor),
            "background": color_info(fill.bgColor),
        },
        "border": {
            name: side_info(getattr(border, name))
            for name in ("left", "right", "top", "bottom", "diagonal", "vertical", "horizontal")
        },
        "numberFormat": cell.number_format,
    }


def defined_name_info(item: Any, scope: str) -> dict[str, Any]:
    return {
        "name": item.name,
        "formula": item.attr_text,
        "scope": scope,
        "hidden": item.hidden,
    }


def inspect_sheet(
    ws: Any,
    sample_rows: int,
    max_cells: int,
    max_styled: int,
) -> dict[str, Any]:
    cell_count = ws.max_row * ws.max_column
    if cell_count > max_cells:
        raise ValueError(
            f"{ws.title}: inspection area has {cell_count} cells, exceeding --max-cells {max_cells}"
        )

    styled_count = 0
    styled_cells = []
    for row in ws.iter_rows():
        for cell in row:
            if cell.has_style:
                styled_count += 1
                if len(styled_cells) < max_styled:
                    styled_cells.append({
                        "cell": cell.coordinate,
                        "value": cell.value,
                        "format": cell_format(cell),
                    })

    validations = []
    for rule in ws.data_validations.dataValidation:
        validations.append({
            "ranges": str(rule.sqref),
            "type": rule.type,
            "operator": rule.operator,
            "formula1": rule.formula1,
            "formula2": rule.formula2,
            "allowBlank": rule.allowBlank,
            "showDropDown": rule.showDropDown,
            "showErrorMessage": rule.showErrorMessage,
            "errorTitle": rule.errorTitle,
            "error": rule.error,
            "promptTitle": rule.promptTitle,
            "prompt": rule.prompt,
        })

    local_names = [
        defined_name_info(item, ws.title)
        for item in ws.defined_names.values()
    ]

    samples = []
    last_sample_row = min(ws.max_row, 1 + sample_rows)
    for row_number in range(2, last_sample_row + 1):
        samples.append({
            "row": row_number,
            "values": [
                ws.cell(row=row_number, column=column).value
                for column in range(1, ws.max_column + 1)
            ],
        })

    column_dimensions = []
    for column in range(1, ws.max_column + 1):
        letter = get_column_letter(column)
        dimension = ws.column_dimensions.get(letter)
        if dimension is not None:
            column_dimensions.append({
                "column": letter,
                "width": dimension.width,
                "hidden": dimension.hidden,
            })

    return {
        "name": ws.title,
        "dimension": ws.calculate_dimension(),
        "rows": ws.max_row,
        "columns": ws.max_column,
        "headers": [
            ws.cell(row=1, column=column).value
            for column in range(1, ws.max_column + 1)
        ],
        "sampleRows": samples,
        "columnDimensions": column_dimensions,
        "styledCellCount": styled_count,
        "styledCells": styled_cells,
        "styledCellsOmitted": styled_count - len(styled_cells),
        "validations": validations,
        "definedNames": local_names,
        "mergedCells": [str(item) for item in ws.merged_cells.ranges],
    }


def main(argv=None) -> int:
    parser = Parser(description="Inspect xlsx styles and metadata as JSON")
    parser.add_argument("--workbook", "--path", required=True, type=Path, help="xlsx file path")
    parser.add_argument(
        "--sheet", action="append",
        help="sheet to inspect; repeat to select several, omit to inspect all",
    )
    parser.add_argument("--sample-rows", type=int, default=3)
    parser.add_argument("--max-cells", type=int, default=250_000)
    parser.add_argument(
        "--max-styled", type=int, default=500,
        help="maximum styled-cell details per sheet; total and omitted counts are retained",
    )
    args = parser.parse_args(argv)

    if args.sample_rows < 0 or args.max_cells < 1 or args.max_styled < 0:
        parser.error("sample-rows/max-styled must be non-negative and max-cells must be positive")

    workbook = load_workbook(args.workbook, read_only=False, data_only=False)
    try:
        if not hasattr(workbook.defined_names, "values"):
            parser.error("inspect requires openpyxl >= 3.1")
        selected_names = args.sheet or workbook.sheetnames
        missing = [name for name in selected_names if name not in workbook.sheetnames]
        if missing:
            parser.error(f"sheet does not exist: {', '.join(missing)}")

        global_names = [
            defined_name_info(item, "workbook")
            for item in workbook.defined_names.values()
        ]
        result = {
            "path": str(args.workbook.resolve()),
            "definedNames": global_names,
            "sheets": [
                inspect_sheet(
                    workbook[name],
                    args.sample_rows,
                    args.max_cells,
                    args.max_styled,
                )
                for name in selected_names
            ],
        }
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    finally:
        workbook.close()

    return 0
