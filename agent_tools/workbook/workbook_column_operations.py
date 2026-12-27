from __future__ import annotations

from copy import copy
import posixpath
from pathlib import Path
from typing import Any
from xml.etree import ElementTree
from zipfile import ZipFile

from openpyxl import load_workbook
from openpyxl.styles.styleable import StyleableObject
from openpyxl.utils import column_index_from_string, get_column_letter, range_boundaries
from ..common.table import cell_style as _style


STRUCTURAL_OPS = {"delete_empty_columns", "move_column"}
MAX_COLUMN = 16384
MAIN_NAMESPACE = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REVISION_UID = "{http://schemas.microsoft.com/office/spreadsheetml/2014/revision}uid"


def column_number(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("Column must be an Excel column letter or 1-based number")
    if isinstance(value, int):
        number = value
    elif isinstance(value, str) and value.isascii() and value.isalpha():
        number = column_index_from_string(value.upper())
    else:
        raise ValueError("Column must be an Excel column letter or 1-based number")
    if not 1 <= number <= MAX_COLUMN:
        raise ValueError(f"Column outside worksheet bounds: {value!r}")
    return number


def _reject_filter_extensions(path: Path) -> dict[str, str | None]:
    filter_uids = {}
    with ZipFile(path) as archive:
        workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        relationships = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {item.attrib["Id"]: item.attrib["Target"] for item in relationships}
        for sheet in workbook.findall("{*}sheets/{*}sheet"):
            relationship_id = next(
                value for key, value in sheet.attrib.items() if key.endswith("}id")
            )
            target = targets[relationship_id]
            part = target.lstrip("/") if target.startswith("/") else posixpath.normpath(f"xl/{target}")
            if part.startswith("../"):
                raise ValueError(f"Invalid worksheet part for {sheet.attrib['name']}")
            root = ElementTree.fromstring(archive.read(part))
            for element in root.iter():
                local_name = element.tag.rsplit("}", 1)[-1]
                namespace = element.tag[1:].split("}", 1)[0] if element.tag.startswith("{") else ""
                if local_name == "autoFilter":
                    if namespace != MAIN_NAMESPACE:
                        raise ValueError(f"Unsupported auto-filter extension on worksheet: {sheet.attrib['name']}")
                    filter_uids[sheet.attrib["name"]] = element.get(REVISION_UID)
                    for child in element.iter():
                        child_namespace = child.tag[1:].split("}", 1)[0] if child.tag.startswith("{") else ""
                        if (child.tag.rsplit("}", 1)[-1] == "extLst"
                                or child_namespace != MAIN_NAMESPACE
                                or any(key.startswith("{") and not key.startswith(f"{{{MAIN_NAMESPACE}}}")
                                       and not (child is element and key == REVISION_UID)
                                       for key in child.attrib)):
                            raise ValueError(f"Unsupported auto-filter extension on worksheet: {sheet.attrib['name']}")
                elif local_name == "extLst":
                    for child in element.iter():
                        local = child.tag.rsplit("}", 1)[-1].lower()
                        if "filter" in local or local in {"sortstate", "sortcondition"}:
                            raise ValueError(f"Unsupported auto-filter extension on worksheet: {sheet.attrib['name']}")
    return filter_uids


def _snapshot(path: Path) -> dict[str, Any]:
    if path.suffix.lower() != ".xlsx":
        raise ValueError("Column operations currently support .xlsx only")
    filter_uids = _reject_filter_extensions(path)
    workbook = load_workbook(path, data_only=False, read_only=False, keep_links=True)
    try:
        if len(workbook.worksheets) != len(workbook.sheetnames):
            raise ValueError("Chart sheets are not supported")
        if workbook._external_links:
            raise ValueError("Column verification does not support external links")
        names = {("", name): value.attr_text for name, value in workbook.defined_names.items()}
        result = {None: names}
        for sheet in workbook.worksheets:
            names.update({(sheet.title, name): value.attr_text for name, value in sheet.defined_names.items()})
            unsupported = [
                label for label, present in (
                    ("merged cells", sheet.merged_cells.ranges),
                    ("tables", sheet.tables),
                    ("conditional formatting", sheet.conditional_formatting),
                    ("charts", sheet._charts),
                    ("images", sheet._images),
                    ("sheet protection", sheet.protection.sheet),
                    ("pivot tables", sheet._pivots),
                    ("print area", sheet.print_area),
                    ("print title rows", sheet.print_title_rows),
                    ("print title columns", sheet.print_title_cols),
                ) if present
            ]
            if unsupported:
                raise ValueError(f"Unsupported worksheet structures on {sheet.title}: {', '.join(unsupported)}")
            if any(cell.comment for cell in sheet._cells.values()):
                raise ValueError(f"Unsupported comments on worksheet: {sheet.title}")
            if any(cell.hyperlink for cell in sheet._cells.values()):
                raise ValueError(f"Unsupported hyperlinks on worksheet: {sheet.title}")
            cells = {}
            for (row, column), cell in sheet._cells.items():
                if cell.value is not None or cell.has_style:
                    if cell.data_type == "f" and not isinstance(cell.value, str):
                        raise ValueError(f"Unsupported formula type: {sheet.title}!{cell.coordinate}")
                    cells[(row, column)] = (cell.value, cell.data_type, _style(cell))
            columns = {}
            for dimension in sheet.column_dimensions.values():
                first = dimension.min or column_index_from_string(dimension.index)
                last = dimension.max or first
                style = _style(StyleableObject(sheet, copy(dimension._style))) if dimension.has_style else None
                for column in range(first, last + 1):
                    columns[column] = (
                        dimension.width, bool(dimension.hidden), dimension.outlineLevel,
                        bool(dimension.collapsed), bool(dimension.bestFit), style,
                    )
            validations = {}
            validation_sources = {}
            for validation in sheet.data_validations.dataValidation:
                key = (
                    validation.type, validation.formula1, validation.formula2,
                    validation.operator, validation.errorStyle, validation.allow_blank,
                    validation.showDropDown, validation.showInputMessage, validation.showErrorMessage,
                    validation.errorTitle, validation.error, validation.promptTitle, validation.prompt,
                    validation.imeMode,
                )
                for region in validation.sqref.ranges:
                    validation_sources.setdefault(key, (region.min_row, region.min_col))
                    for column in range(region.min_col, region.max_col + 1):
                        validations.setdefault((key, column), []).append((region.min_row, region.max_row))
            rows = {}
            for row, dimension in sheet.row_dimensions.items():
                if dimension.has_style:
                    raise ValueError(f"Row-level styles are not supported: {sheet.title}")
                rows[row] = (dimension.height, bool(dimension.hidden), dimension.outlineLevel,
                             bool(dimension.collapsed))
            result[sheet.title] = {
                "cells": cells, "columns": columns, "rows": rows,
                "sheet_format": copy(sheet.sheet_format), "validations": validations,
                "validation_sources": validation_sources,
                "auto_filter": copy(sheet.auto_filter),
                "auto_filter_before": copy(sheet.auto_filter),
                "auto_filter_uid": filter_uids.get(sheet.title),
            }
        return result
    finally:
        workbook.close()


def _shift_index(column: int, op: dict[str, Any]) -> int | None:
    if op["op"] == "delete_empty_columns":
        removed = op["columns"]
        return None if column in removed else column - sum(item < column for item in removed)
    source, destination = op["source"], op["destination"]
    if column == source:
        return destination
    if source < destination and source < column <= destination:
        return column - 1
    if destination < source and destination <= column < source:
        return column + 1
    return column


def _project_auto_filter(sheet_name: str, auto_filter: Any, operation: dict[str, Any]) -> None:
    if not auto_filter.ref:
        if auto_filter.filterColumn or auto_filter.sortState:
            raise ValueError(f"Unsupported auto-filter without range on worksheet: {sheet_name}")
        return
    if auto_filter.sortState:
        raise ValueError(f"Unsupported auto-filter sort state on worksheet: {sheet_name}")
    first_column, first_row, last_column, last_row = range_boundaries(auto_filter.ref)
    if operation["op"] == "delete_empty_columns":
        removed = operation["columns"]
        new_first = first_column - sum(column < first_column for column in removed)
        new_last = last_column - sum(column <= last_column for column in removed)
        if new_last < new_first:
            raise ValueError(f"Cannot delete every auto-filter column on worksheet: {sheet_name}")
    else:
        new_first, new_last = first_column, last_column
        def region(column: int) -> int:
            return -1 if column < first_column else (1 if column > last_column else 0)

        if region(operation["source"]) != region(operation["destination"]):
            raise ValueError(
                f"Cannot move column across auto-filter boundary on worksheet: {sheet_name} "
                f"({auto_filter.ref})"
            )
    for criterion in auto_filter.filterColumn:
        source_column = first_column + criterion.colId
        if not first_column <= source_column <= last_column:
            raise ValueError(f"Invalid auto-filter column on worksheet: {sheet_name}")
        target_column = _shift_index(source_column, operation)
        if target_column is None or not new_first <= target_column <= new_last:
            raise ValueError(
                f"Cannot preserve auto-filter condition for column "
                f"{get_column_letter(source_column)} on worksheet: {sheet_name}"
            )
        criterion.colId = target_column - new_first
    auto_filter.ref = f"{get_column_letter(new_first)}{first_row}:{get_column_letter(new_last)}{last_row}"


def prepare_column_operations(path: Path, operations: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if any(op.get("op") not in STRUCTURAL_OPS for op in operations):
        raise ValueError("Column operations cannot be mixed with other patch operations")
    expected = _snapshot(path)
    normalized = []
    for item in operations:
        sheet_name = item.get("sheet")
        if sheet_name not in expected:
            raise ValueError(f"Worksheet not found: {sheet_name}")
        sheet = expected[sheet_name]
        if item["op"] == "delete_empty_columns":
            raw = item.get("columns")
            if not isinstance(raw, list) or not raw:
                raise ValueError("delete_empty_columns requires a nonempty columns array")
            columns = [column_number(value) for value in raw]
            if len(columns) != len(set(columns)):
                raise ValueError("Duplicate columns are not allowed")
            for (row, column), (value, data_type, _) in sheet["cells"].items():
                if column in columns and (value is not None or data_type == "f"):
                    raise ValueError(f"Cannot delete nonempty column: {sheet_name}!{get_column_letter(column)}{row}")
            operation = {"op": item["op"], "sheet": sheet_name, "columns": sorted(columns)}
        else:
            source = column_number(item.get("source"))
            destination = column_number(item.get("destination"))
            if source < destination and destination == MAX_COLUMN:
                raise ValueError("Moving right to XFD is not supported")
            operation = {"op": item["op"], "sheet": sheet_name, "source": source, "destination": destination}
        _project_auto_filter(sheet_name, sheet["auto_filter"], operation)
        for key in ("cells", "columns", "validations"):
            transformed = {}
            for coordinate, value in sheet[key].items():
                column = coordinate[1] if key in ("cells", "validations") else coordinate
                shifted = _shift_index(column, operation)
                if shifted is not None:
                    target = (coordinate[0], shifted) if key in ("cells", "validations") else shifted
                    if key == "validations":
                        transformed.setdefault(target, []).extend(value)
                    else:
                        transformed[target] = value
            sheet[key] = transformed
        normalized.append(operation)
    return normalized, expected


def verify_column_operations(path: Path, expected: dict[str, Any]) -> dict[str, Any]:
    actual = _snapshot(path)
    expected_names, actual_names = expected[None], actual[None]
    if expected_names.keys() != actual_names.keys():
        raise RuntimeError("Column verification failed: defined name identities differ")
    changed_names = []
    for key, value in expected_names.items():
        new_value = actual_names[key]
        if "#REF!" in str(new_value).upper() and "#REF!" not in str(value).upper():
            raise RuntimeError(f"Column verification failed: broken defined name {key}")
        if value != new_value:
            changed_names.append({"scope": key[0], "name": key[1], "before": value, "after": new_value})
    formula_changes = []
    for sheet_name in set(expected) | set(actual):
        if sheet_name is None:
            continue
        if sheet_name not in expected or sheet_name not in actual:
            raise RuntimeError(f"Column verification failed: worksheet mismatch: {sheet_name}")
        if expected[sheet_name]["auto_filter"] != actual[sheet_name]["auto_filter"]:
            raise RuntimeError(
                f"Column verification failed: {sheet_name} auto-filter range or conditions "
                f"(expected {expected[sheet_name]['auto_filter'].ref}, actual {actual[sheet_name]['auto_filter'].ref})"
            )
        if expected[sheet_name]["auto_filter_uid"] != actual[sheet_name]["auto_filter_uid"]:
            raise RuntimeError(f"Column verification failed: {sheet_name} auto-filter revision UID")
        for kind in ("cells", "columns"):
            expected_items, actual_items = expected[sheet_name][kind], actual[sheet_name][kind]
            for key in set(expected_items) | set(actual_items):
                before, after = expected_items.get(key), actual_items.get(key)
                if (kind == "cells" and before is not None and after is not None
                        and before[1] == after[1] == "f"
                        and before[2] == after[2] and before[0] != after[0]):
                    if "#REF!" in after[0].upper() and "#REF!" not in before[0].upper():
                        raise RuntimeError(f"Column verification failed: broken formula {sheet_name} {key}")
                    formula_changes.append({"sheet": sheet_name, "row": key[0], "column": key[1],
                                            "before": before[0], "after": after[0]})
                elif before != after:
                    raise RuntimeError(f"Column verification failed: {sheet_name} {kind} {key}")
        def coverage(items):
            result = {}
            for key, ranges in items.items():
                merged = []
                for start, end in sorted(ranges):
                    if merged and start <= merged[-1][1] + 1:
                        merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
                    else:
                        merged.append((start, end))
                result[key] = merged
            return result
        if coverage(expected[sheet_name]["validations"]) != coverage(actual[sheet_name]["validations"]):
            raise RuntimeError(f"Column verification failed: {sheet_name} validation coverage or formulas")
        for kind in ("rows", "sheet_format"):
            if expected[sheet_name][kind] != actual[sheet_name][kind]:
                raise RuntimeError(f"Column verification failed: {sheet_name} {kind}")
    return {
        "status": "review_required" if changed_names or formula_changes else "passed",
        "readback_channel": "independent_openpyxl_file",
        "sheets": [name for name in expected if name is not None],
        "cell_count": sum(len(sheet["cells"]) for name, sheet in expected.items() if name is not None),
        "column_dimension_count": sum(len(sheet["columns"]) for name, sheet in expected.items() if name is not None),
        "defined_name_count": len(expected_names),
        "auto_filters": [
            {"sheet": name, "before": sheet["auto_filter_before"].ref,
             "expected": sheet["auto_filter"].ref, "actual": actual[name]["auto_filter"].ref,
             "condition_count": len(sheet["auto_filter"].filterColumn)}
            for name, sheet in expected.items() if name is not None and sheet["auto_filter_before"].ref
        ],
        "changed_defined_names_unverified": changed_names,
        "changed_formulas_unverified": formula_changes,
    }
