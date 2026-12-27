"""Excel operations on a new working copy only; never open the original for writing."""
from __future__ import annotations

import gc
import shutil
import time
from pathlib import Path
from typing import Any

import pythoncom

from ..verification import capture_prewrite, verify_backup, verify_postwrite, wait_for_owned_excel_exit
from .excel import create_isolated_excel, quit_owned_excel, select_single_worksheet
from .workbook_sheet_operations import expected_patch_cells, preflight_sheet_operations
from .workbook_column_operations import STRUCTURAL_OPS, prepare_column_operations, verify_column_operations


def _sheet_structure(workbook: Any) -> list[dict[str, str]]:
    structure = []
    for index in range(1, int(workbook.Sheets.Count) + 1):
        sheet = None
        try:
            sheet = workbook.Sheets.Item(index)
            structure.append({"name": str(sheet.Name), "code_name": str(sheet.CodeName)})
        finally:
            sheet = None
    return structure


def _worksheet(workbook: Any, name: str) -> Any | None:
    for index in range(1, int(workbook.Worksheets.Count) + 1):
        candidate = workbook.Worksheets.Item(index)
        if str(candidate.Name).casefold() == name.casefold():
            return candidate
        candidate = None
    gc.collect()
    return None


def _required_worksheet(workbook: Any, name: str) -> Any:
    sheet = _worksheet(workbook, name)
    if sheet is None:
        raise RuntimeError(f"Worksheet not found: {name}")
    return sheet


def _find_header_column(sheet: Any, header_row: int, header: str) -> int:
    used_range = None
    try:
        used_range = sheet.UsedRange
        first_column = int(used_range.Column)
        column_count = int(used_range.Columns.Count)
        for column in range(first_column, first_column + column_count):
            cell = None
            try:
                cell = sheet.Cells.Item(header_row, column)
                value = cell.Value2
                text = "" if value is None else str(value)
                if text == header:
                    return column
            finally:
                cell = None
        return 0
    finally:
        used_range = None
        gc.collect()


def _check_deadline(deadline: float | None) -> None:
    if deadline is not None and time.monotonic() >= deadline:
        raise TimeoutError("Excel COM patch exceeded the requested timeout")


def _attach_column_check(write_self_check: dict[str, Any], column_check: dict[str, Any]) -> None:
    write_self_check["column_structure"] = column_check
    if column_check["status"] != "passed":
        write_self_check["status"] = column_check["status"]
        write_self_check["exit_code"] = 1


def _stage_validations(workbook: Any, expected: dict[str, Any], sheet_names: set[str]) -> tuple[Any, dict[Any, int]]:
    stage = workbook.Worksheets.Add()
    staged = {}
    row_number = 0
    for sheet_name in sheet_names:
        sheet = _required_worksheet(workbook, sheet_name)
        for key, (source_row, source_column) in expected[sheet_name]["validation_sources"].items():
            row_number += 1
            sheet.Cells.Item(source_row, source_column).Copy()
            stage.Cells.Item(row_number, 1).PasteSpecial(6)
            staged[(sheet_name, key)] = row_number
        sheet = None
    return stage, staged


def _restore_list_validations(workbook: Any, stage: Any, staged: dict[Any, int],
                              sheet_name: str, validations: dict[Any, Any]) -> None:
    from openpyxl.utils import get_column_letter

    sheet = cells = cell_range = validation = None
    try:
        sheet = _required_worksheet(workbook, sheet_name)
        cells = sheet.Cells
        cells.Validation.Delete()
        for (key, column), ranges in validations.items():
            for start, end in ranges:
                address = f"{get_column_letter(column)}{start}:{get_column_letter(column)}{end}"
                cell_range = sheet.Range(address)
                try:
                    stage.Cells.Item(staged[(sheet_name, key)], 1).Copy()
                    cell_range.PasteSpecial(6)
                except Exception as exc:
                    raise RuntimeError(f"Could not restore list validation {sheet_name}!{address}") from exc
                validation = cell_range = None
    finally:
        validation = cell_range = cells = sheet = None
        gc.collect()


def _apply_operation(workbook: Any, operation: dict[str, Any]) -> None:
    op = str(operation.get("op", ""))
    if op != "ensure_sheet" and operation.get("sheet"):
        target_sheet = _required_worksheet(workbook, str(operation["sheet"]))
        select_single_worksheet(target_sheet)
        target_sheet = None
    if op in STRUCTURAL_OPS:
        sheet = columns = source = destination = None
        try:
            sheet = _required_worksheet(workbook, str(operation["sheet"]))
            columns = sheet.Columns
            if op == "delete_empty_columns":
                for column in reversed(operation["columns"]):
                    source = columns.Item(column)
                    source.Delete()
                    source = None
            elif operation["source"] != operation["destination"]:
                source = columns.Item(operation["source"])
                insert_at = operation["destination"] + (operation["source"] < operation["destination"])
                destination = columns.Item(insert_at)
                source.Cut()
                destination.Insert()
        finally:
            destination = source = columns = sheet = None
            gc.collect()
        return
    if op == "rename_sheet":
        sheet = None
        try:
            sheet = _required_worksheet(workbook, str(operation["sheet"]))
            sheet.Name = operation["new"]
        finally:
            sheet = None
            gc.collect()
        return

    if op == "delete_blank_rows":
        sheet = _required_worksheet(workbook, operation["sheet"])
        for row in sorted(operation["rows"], reverse=True):
            if workbook.Application.WorksheetFunction.CountA(sheet.Rows(row)):
                raise ValueError(f"Row {row} is not blank")
            sheet.Rows(row).Delete()
        return

    if op == "ensure_sheet":
        name = str(operation.get("sheet", ""))
        existing = _worksheet(workbook, name)
        if existing is None:
            added = None
            try:
                added = workbook.Worksheets.Add()
                added.Name = name
            finally:
                added = None
                gc.collect()
        else:
            existing = None
        return

    if op == "set_cell":
        sheet = cell = None
        try:
            sheet = _required_worksheet(workbook, str(operation.get("sheet", "")))
            cell = sheet.Range(str(operation.get("cell", "")))
            # Keep JSON scalar types intact so Excel receives strings, integers, and floats as such.
            value = operation["value"]
            if isinstance(value, str) and operation["comparison"] == "exact":
                # A leading apostrophe tells Excel to keep numeric-looking strings as text.
                value = "'" + value
            cell.Value2 = value
        finally:
            cell = None
            sheet = None
            gc.collect()
        return

    if op == "clear_cell":
        sheet = cell = None
        try:
            sheet = _required_worksheet(workbook, str(operation.get("sheet", "")))
            cell = sheet.Range(str(operation.get("cell", "")))
            cell.ClearContents()
        finally:
            cell = None
            sheet = None
            gc.collect()
        return

    if op == "ensure_column":
        sheet = used_range = columns = insert_column = None
        source_column = target_column = cell = None
        start_cell = end_cell = validation_range = validation = None
        try:
            sheet = _required_worksheet(workbook, str(operation.get("sheet", "")))
            header_row = int(operation.get("headerRow", 1))
            header = str(operation.get("header", ""))
            column = _find_header_column(sheet, header_row, header)
            if column:
                return

            inserted = False
            position = operation.get("position")
            if position is not None:
                column = int(position)
                columns = sheet.Columns
                insert_column = columns.Item(column)
                insert_column.Insert()
                inserted = True
                insert_column = None
            else:
                used_range = sheet.UsedRange
                column = int(used_range.Column) + int(used_range.Columns.Count)

            copy_from_position = operation.get("copyFromPosition")
            if copy_from_position is not None:
                if columns is None:
                    columns = sheet.Columns
                source_position = int(copy_from_position)
                if inserted and source_position >= column:
                    source_position += 1
                source_column = columns.Item(source_position)
                target_column = columns.Item(column)
                source_column.Copy()
                target_column.PasteSpecial(-4122)
                target_column.PasteSpecial(8)
                target_column.Hidden = source_column.Hidden

            cell = sheet.Cells.Item(header_row, column)
            cell.Value2 = header

            validation_type = operation.get("validationType")
            if validation_type is not None and str(validation_type):
                validation_start_row = header_row + 1
                validation_end_row = int(operation.get("validationEndRow", 10000))
                if validation_end_row < validation_start_row:
                    raise ValueError(f"validationEndRow must be at least {validation_start_row}")
                start_cell = sheet.Cells.Item(validation_start_row, column)
                end_cell = sheet.Cells.Item(validation_end_row, column)
                validation_range = sheet.Range(start_cell, end_cell)
                validation = validation_range.Validation
                try:
                    validation.Delete()
                except Exception:
                    pass
                validation.Add(3, 1, 1, f"={validation_type}List")
                validation.IgnoreBlank = True
                validation.InCellDropdown = True
                validation.ShowError = True
        finally:
            validation = validation_range = end_cell = start_cell = None
            cell = target_column = source_column = columns = used_range = None
            insert_column = sheet = None
            gc.collect()
        return

    if op == "set_column_validation":
        sheet = start_cell = end_cell = validation_range = validation = None
        try:
            sheet = _required_worksheet(workbook, str(operation.get("sheet", "")))
            header_row = int(operation.get("headerRow", 1))
            column = _find_header_column(sheet, header_row, str(operation.get("header", "")))
            if column == 0:
                raise RuntimeError(
                    f"Header not found on {operation.get('sheet')}: {operation.get('header')}"
                )
            validation_start_row = header_row + 1
            validation_end_row = int(operation.get("validationEndRow", 10000))
            if validation_end_row < validation_start_row:
                raise ValueError(f"validationEndRow must be at least {validation_start_row}")
            start_cell = sheet.Cells.Item(validation_start_row, column)
            end_cell = sheet.Cells.Item(validation_end_row, column)
            validation_range = sheet.Range(start_cell, end_cell)
            validation = validation_range.Validation
            try:
                validation.Delete()
            except Exception:
                pass
            validation.Add(3, 1, 1, f"={operation.get('validationType', '')}List")
            validation.IgnoreBlank = True
            validation.InCellDropdown = True
            validation.ShowError = True
        finally:
            validation = validation_range = end_cell = start_cell = sheet = None
            gc.collect()
        return

    if op == "rename_header":
        sheet = cell = None
        try:
            sheet = _required_worksheet(workbook, str(operation.get("sheet", "")))
            header_row = int(operation.get("headerRow", 1))
            column = _find_header_column(sheet, header_row, str(operation.get("old", "")))
            if column == 0:
                raise RuntimeError(
                    f"Header not found on {operation.get('sheet')}: {operation.get('old')}"
                )
            cell = sheet.Cells.Item(header_row, column)
            cell.Value2 = str(operation.get("new", ""))
        finally:
            cell = sheet = None
            gc.collect()
        return

    if op == "upsert_mapping":
        sheet = used_range = excel_cell = scenario_cell = None
        try:
            sheet = _required_worksheet(workbook, str(operation.get("sheet", "")))
            excel_column = _find_header_column(sheet, 1, "ExcelParam")
            scenario_column = _find_header_column(sheet, 1, "ScenarioParam")
            if excel_column == 0 or scenario_column == 0:
                raise RuntimeError(
                    "Mapping sheet must contain ExcelParam and ScenarioParam headers: "
                    f"{operation.get('sheet')}"
                )

            used_range = sheet.UsedRange
            last_row = int(used_range.Row) + int(used_range.Rows.Count) - 1
            target_row = 0
            expected_param = str(operation.get("excelParam", ""))
            for row in range(2, last_row + 1):
                candidate = None
                try:
                    candidate = sheet.Cells.Item(row, excel_column)
                    value = candidate.Value2
                    if ("" if value is None else str(value)) == expected_param:
                        target_row = row
                        break
                finally:
                    candidate = None
            if target_row == 0:
                target_row = max(2, last_row + 1)

            excel_cell = sheet.Cells.Item(target_row, excel_column)
            scenario_cell = sheet.Cells.Item(target_row, scenario_column)
            excel_cell.Value2 = str(operation.get("excelParam", ""))
            scenario_cell.Value2 = str(operation.get("scenarioParam", ""))
        finally:
            scenario_cell = excel_cell = used_range = sheet = None
            gc.collect()
        return

    raise RuntimeError(f"Unsupported patch operation: {op}")


def write_copy(path: Path, operations: list[dict[str, Any]], output_path: Path, timeout=180):
    source_path = path.resolve(strict=True)
    target_path = output_path.resolve()
    expected_columns = None
    source_before = None
    if any(operation.get("op") in STRUCTURAL_OPS for operation in operations):
        source_before = capture_prewrite(source_path)
        operations, expected_columns = prepare_column_operations(source_path, operations)
        for sheet_name in {operation["sheet"] for operation in operations}:
            if any(key[0][0] != "list" or key[0][13] is not None
                   for key in expected_columns[sheet_name]["validations"]):
                raise ValueError(f"Only list validations without IME settings are supported: {sheet_name}")
        if capture_prewrite(source_path)["file"]["sha256"] != source_before["file"]["sha256"]:
            raise RuntimeError("Workbook changed during column preflight; write blocked")
    with source_path.open('rb') as source_stream, target_path.open('xb') as target_stream:
        shutil.copyfileobj(source_stream, target_stream)
    prewrite = capture_prewrite(target_path)
    if source_before is not None and prewrite["file"]["sha256"] != source_before["file"]["sha256"]:
        raise RuntimeError("Workbook changed after column preflight; write blocked")
    backup_evidence = verify_backup(prewrite, source_path)
    if backup_evidence["status"] != "passed":
        raise RuntimeError(f"Prewrite backup verification failed: {backup_evidence}")

    deadline = time.monotonic() + timeout if timeout > 0 else None
    excel = workbook = stage = None
    excel_pid: int | None = None
    com_initialized = False
    original_error: BaseException | None = None
    cleanup_errors: list[str] = []
    expected_sheets = None

    try:
        pythoncom.CoInitialize()
        com_initialized = True
        excel, excel_pid = create_isolated_excel()
        excel.Visible = False
        excel.DisplayAlerts = False
        excel.EnableEvents = False
        excel.AskToUpdateLinks = False
        excel.AutomationSecurity = 3
        workbook = excel.Workbooks.Open(str(target_path), 0, False)

        if workbook.ReadOnly:
            raise RuntimeError("Excel opened the working copy read-only")
        expected_sheets = _sheet_structure(workbook)
        preflight_sheet_operations([sheet["name"] for sheet in expected_sheets], operations)

        if expected_columns is not None:
            sheet_names = {operation["sheet"] for operation in operations}
            if any(expected_columns[name]["validation_sources"] for name in sheet_names):
                stage, staged_validations = _stage_validations(workbook, expected_columns, sheet_names)

        for operation in operations:
            _check_deadline(deadline)
            if expected_sheets is not None and operation.get("op") == "rename_sheet":
                expected_sheet = next(
                    sheet for sheet in expected_sheets
                    if sheet["name"].casefold() == operation["sheet"].casefold()
                )
                expected_sheet["name"] = operation["new"]
            _apply_operation(workbook, operation)
            if expected_sheets is not None and operation.get("op") == "ensure_sheet":
                existing_codes = {sheet["code_name"] for sheet in expected_sheets}
                for index, sheet in enumerate(_sheet_structure(workbook)):
                    if sheet["code_name"] not in existing_codes:
                        expected_sheets.insert(index, sheet)

        if expected_columns is not None:
            for sheet_name in {operation["sheet"] for operation in operations}:
                validations = expected_columns[sheet_name]["validations"]
                if expected_columns[sheet_name]["validation_sources"]:
                    _check_deadline(deadline)
                    _restore_list_validations(workbook, stage, staged_validations, sheet_name, validations)
            if stage is not None:
                stage.Delete()
                stage = None

        _check_deadline(deadline)
        workbook.Save()
    except BaseException as exc:
        original_error = exc
        raise
    finally:
        stage = None
        if workbook is not None:
            try:
                workbook.Close(False)
            except Exception as exc:
                cleanup_errors.append(f"Workbook close failed: {exc}")
            workbook = None
        if excel is not None:
            try:
                quit_owned_excel(excel, excel_pid)
            except Exception as exc:
                cleanup_errors.append(f"Excel Quit failed: {exc}")
            excel = None
        gc.collect()
        if excel_pid is not None:
            try:
                wait_for_owned_excel_exit(excel_pid)
            except Exception as exc:
                cleanup_errors.append(f"Excel process cleanup failed: {exc}")
        if com_initialized:
            try:
                pythoncom.CoUninitialize()
            except Exception as exc:
                cleanup_errors.append(f"COM uninitialization failed: {exc}")
        if cleanup_errors:
            message = "; ".join(cleanup_errors)
            if original_error is not None and hasattr(original_error, "add_note"):
                original_error.add_note(message)
            else:
                raise RuntimeError(message)

    expected_cells = expected_patch_cells(operations)
    write_self_check = verify_postwrite(
        target_path,
        expected_cells,
        prewrite,
        backup_evidence,
        timeout_seconds=timeout,
        expected_sheets=expected_sheets,
    )
    if expected_columns is not None and write_self_check["status"] == "passed":
        before_structure_read = capture_prewrite(target_path)["file"]
        try:
            if before_structure_read["sha256"] != write_self_check["file_after"]["sha256"]:
                raise RuntimeError("Workbook changed after independent value verification")
            column_check = verify_column_operations(target_path, expected_columns)
            after_structure_read = capture_prewrite(target_path)["file"]
            if before_structure_read["sha256"] != after_structure_read["sha256"]:
                raise RuntimeError("Workbook changed during column verification")
        except Exception as exc:
            raise RuntimeError(f"Independent column verification failed: {exc}") from exc
        _attach_column_check(write_self_check, column_check)
    return {
        "path": str(target_path),
        "operationCount": len(operations),
        "saved": True,
        "backup_path": backup_evidence["path"],
        "write_self_check": write_self_check,
    }
