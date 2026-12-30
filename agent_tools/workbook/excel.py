from __future__ import annotations

import gc
import csv
import ctypes
import io
import subprocess
import traceback
from typing import Any

from ..verification import wait_for_owned_excel_exit

import pythoncom
from win32com.client import dynamic


def excel_process_ids() -> set[int]:
    result = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq EXCEL.EXE", "/FO", "CSV", "/NH"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    process_ids: set[int] = set()
    for row in csv.reader(io.StringIO(result.stdout)):
        if len(row) < 2 or row[0].lower() != "excel.exe":
            continue
        try:
            process_ids.add(int(row[1]))
        except ValueError:
            continue
    return process_ids


def window_process_id(window_handle: Any) -> int:
    process_id = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(int(window_handle), ctypes.byref(process_id))
    if not process_id.value:
        raise RuntimeError("无法取得 Excel COM 实例的进程 ID")
    return int(process_id.value)


def create_isolated_excel() -> tuple[Any, int]:
    existing_processes = excel_process_ids()
    excel_object = pythoncom.CoCreateInstance(
        "Excel.Application", None, pythoncom.CLSCTX_LOCAL_SERVER, pythoncom.IID_IDispatch
    )
    excel = dynamic.Dispatch(excel_object)
    process_id = window_process_id(excel.Hwnd)
    if process_id in existing_processes:
        excel = None
        raise RuntimeError("Excel COM 未创建独立进程；为保护用户正在使用的 Excel，已中止")
    return excel, process_id


def quit_owned_excel(excel: Any, process_id: int | None) -> None:
    if excel is None or process_id is None:
        return
    # process_id only comes from create_isolated_excel after proving it was not pre-existing.
    excel.Quit()


def select_single_worksheet(worksheet: Any) -> None:
    """Ungroup tabs before sheet-local edits, including clipboard operations."""
    worksheet.Select(Replace=True)
    excel = worksheet.Application
    window = excel.ActiveWindow
    if window is None or int(window.SelectedSheets.Count) != 1:
        raise RuntimeError("Cannot isolate target worksheet: multiple tabs remain selected")
    active = excel.ActiveSheet
    if str(active.Name) != str(worksheet.Name) or str(active.Parent.FullName) != str(worksheet.Parent.FullName):
        raise RuntimeError("Cannot isolate target worksheet: active sheet identity differs")


def save_workbook(target_path, edit, *, create=False):
    """Run an edit on a private working file in a dedicated Excel process."""
    excel = workbook = None
    excel_pid: int | None = None
    com_initialized = False
    original_error: BaseException | None = None
    cleanup_errors: list[str] = []

    try:
        pythoncom.CoInitialize()
        com_initialized = True
        excel, excel_pid = create_isolated_excel()
        excel.Visible = False
        excel.DisplayAlerts = False
        excel.EnableEvents = False
        excel.AskToUpdateLinks = False
        excel.AutomationSecurity = 3
        workbook = excel.Workbooks.Add(-4167) if create else excel.Workbooks.Open(str(target_path), 0, False)

        if workbook.ReadOnly:
            raise RuntimeError("Excel opened the working copy read-only")
        result = edit(workbook)
        if create:
            workbook.SaveAs(str(target_path), 51)  # xlOpenXMLWorkbook
        else:
            workbook.Save()
    except BaseException as exc:
        # A failed edit may still hold Worksheet/Range proxies in its frames.
        traceback.clear_frames(exc.__traceback__)
        original_error = exc
        raise
    finally:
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
        if com_initialized:
            try:
                pythoncom.CoUninitialize()
            except Exception as exc:
                cleanup_errors.append(f"COM uninitialization failed: {exc}")
        if excel_pid is not None:
            try:
                wait_for_owned_excel_exit(excel_pid)
            except Exception as exc:
                cleanup_errors.append(f"Excel process cleanup failed: {exc}")
        if cleanup_errors:
            message = "; ".join(cleanup_errors)
            if original_error is not None and hasattr(original_error, "add_note"):
                original_error.add_note(message)
            else:
                raise RuntimeError(message)
    return result
