from __future__ import annotations

import csv
import ctypes
import io
import subprocess
from typing import Any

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
