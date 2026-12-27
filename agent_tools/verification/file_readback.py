from __future__ import annotations

import posixpath
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Mapping, Sequence
from xml.etree import ElementTree
from zipfile import ZipFile

from openpyxl import load_workbook
from openpyxl.utils.cell import column_index_from_string, coordinate_from_string
from openpyxl.utils.datetime import time_to_days, timedelta_to_days, to_excel


def _coordinate(address: str) -> tuple[int, int]:
    column_label, row = coordinate_from_string(address)
    column = column_index_from_string(column_label)
    if not 1 <= row <= 1048576 or not 1 <= column <= 16384:
        raise ValueError(f"Cell address outside worksheet bounds: {address}")
    return row, column


def _sheet_structure(
    target: Path, expected_sheets: Sequence[Mapping[str, Any]], progress: Any,
) -> dict[str, Any]:
    actual_sheets = []
    with ZipFile(target) as archive:
        workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        relationships = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {item.attrib["Id"]: item for item in relationships}
        for item in workbook.findall("{*}sheets/{*}sheet"):
            progress.check()
            relationship_id = next(
                value for key, value in item.attrib.items() if key.endswith("}id")
            )
            relationship = targets[relationship_id]
            if relationship.attrib.get("TargetMode") == "External":
                raise ValueError("An external worksheet cannot be verified")
            part = relationship.attrib["Target"]
            part = part.lstrip("/") if part.startswith("/") else posixpath.normpath(f"xl/{part}")
            if part.startswith("../"):
                raise ValueError("Invalid worksheet part path")
            code_name = ""
            with archive.open(part) as stream:
                for _, element in ElementTree.iterparse(stream, events=("start",)):
                    progress.check()
                    local_name = element.tag.rsplit("}", 1)[-1]
                    if local_name == "sheetPr":
                        code_name = element.attrib.get("codeName", "")
                        break
                    if local_name in {"sheetViews", "sheetData", "drawing"}:
                        break
            actual_sheets.append({"name": item.attrib["name"], "code_name": code_name})
    return {
        "expected": [dict(item) for item in expected_sheets],
        "actual": actual_sheets,
        "matches": len(actual_sheets) == len(expected_sheets) and all(
            actual["name"] == expected["name"]
            and ("code_name" not in expected or actual["code_name"] == expected["code_name"])
            for actual, expected in zip(actual_sheets, expected_sheets)
        ),
    }


def _stored_value(value: Any, epoch: datetime) -> Any:
    if isinstance(value, (datetime, date)):
        return to_excel(value, epoch)
    if isinstance(value, time):
        return time_to_days(value)
    if isinstance(value, timedelta):
        return timedelta_to_days(value)
    return value


def read_cells_file(
    target_path: str | Path,
    expected_cells: Sequence[Mapping[str, Any]],
    expected_sheets: Sequence[Mapping[str, Any]] | None,
    progress: Any,
    make_result: Any,
) -> dict[str, Any] | None:
    target = Path(target_path).resolve(strict=True)
    grouped: dict[str, dict[int, list[tuple[int, Mapping[str, Any]]]]] = {}
    for item in expected_cells:
        progress.check()
        row, column = _coordinate(str(item["cell"]))
        grouped.setdefault(str(item["sheet"]), {}).setdefault(row, []).append((column, item))
    sheet_structure = None
    if expected_sheets is not None:
        progress.phase("sheet_structure")
        sheet_structure = _sheet_structure(target, expected_sheets, progress)
    if not grouped and expected_sheets is not None:
        progress.check()
        return sheet_structure
    workbook = None
    try:
        progress.phase("open_workbook")
        workbook = load_workbook(target, read_only=True, data_only=False, keep_links=False)
        progress.check()
        progress.phase("read_cells")
        for sheet_name, expected_rows in grouped.items():
            progress.current_sheet = sheet_name
            progress.check()
            sheet = workbook[sheet_name]
            sheet.reset_dimensions()
            min_column = min(column for items in expected_rows.values() for column, _ in items)
            max_column = max(column for items in expected_rows.values() for column, _ in items)
            first_row, last_row = min(expected_rows), max(expected_rows)
            last_seen_row = first_row - 1
            for row_number, row_values in enumerate(sheet.iter_rows(
                min_row=first_row, max_row=last_row,
                min_col=min_column, max_col=max_column,
            ), start=first_row):
                last_seen_row = row_number
                progress.check()
                for column, item in expected_rows.get(row_number, []):
                    progress.current_cell = str(item["cell"])
                    progress.check()
                    cell = row_values[column - min_column]
                    actual = _stored_value(cell.value, workbook.epoch)
                    result = make_result(
                        sheet_name, str(item["cell"]), item.get("expected"), actual,
                        item.get("comparison", "exact"),
                    )
                    result["stored_type"] = cell.data_type
                    progress.cells.append(result)
            for row_number, items in expected_rows.items():
                if row_number <= last_seen_row:
                    continue
                for _, item in items:
                    progress.current_cell = str(item["cell"])
                    progress.check()
                    result = make_result(
                        sheet_name, str(item["cell"]), item.get("expected"), None,
                        item.get("comparison", "exact"),
                    )
                    result["stored_type"] = "n"
                    progress.cells.append(result)
            progress.check()
    except Exception:
        progress.failed_stage = progress.failed_stage or progress.stage
        raise
    finally:
        progress.phase("close_workbook")
        if workbook is not None:
            workbook.close()
    return sheet_structure
