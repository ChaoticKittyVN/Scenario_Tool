from __future__ import annotations

import json
import math
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from ..common.io import fingerprint
from . import API_VERSION, __version__
from .comparison import cell_values_match, validate_comparison
from .file_readback import read_cells_file

SCHEMA_VERSION = "vn-workbook-write-self-check/1"


class VerificationError(RuntimeError):
    pass


class _ReadbackProgress:
    def __init__(self, expected_count: int, timeout_seconds: float) -> None:
        self.started = time.monotonic()
        self.phase_started = self.started
        self.stage = "preflight"
        self.stage_seconds: dict[str, float] = {}
        self.expected_count = expected_count
        self.timeout_seconds = timeout_seconds
        self.current_sheet: str | None = None
        self.current_cell: str | None = None
        self.failed_stage: str | None = None
        self.cells: list[dict[str, Any]] = []

    def phase(self, stage: str) -> None:
        observed = time.monotonic()
        self.stage_seconds[self.stage] = (
            self.stage_seconds.get(self.stage, 0.0) + observed - self.phase_started
        )
        self.stage = stage
        self.phase_started = observed

    def check(self) -> None:
        if time.monotonic() - self.started > self.timeout_seconds:
            self.failed_stage = self.stage
            raise TimeoutError(f"independent readback timed out during {self.stage}")

    def evidence(self) -> dict[str, Any]:
        observed = time.monotonic()
        stages = dict(self.stage_seconds)
        stages[self.stage] = stages.get(self.stage, 0.0) + observed - self.phase_started
        return {
            "expected_cell_count": self.expected_count,
            "checked_cell_count": len(self.cells),
            "timeout_seconds": self.timeout_seconds,
            "elapsed_seconds": round(observed - self.started, 6),
            "stage": self.stage,
            "failed_stage": self.failed_stage,
            "stage_seconds": {key: round(value, 6) for key, value in stages.items()},
            "current_sheet": self.current_sheet,
            "current_cell": self.current_cell,
        }


def _fingerprint(path: str | Path) -> dict[str, Any]:
    target = Path(path).resolve(strict=True)
    stat = target.stat()
    return {
        "path": str(target),
        "mtime_ns": stat.st_mtime_ns,
        "size": stat.st_size,
        "sha256": fingerprint(target),
    }


def capture_prewrite(target_path: str | Path) -> dict[str, Any]:
    """Capture the target file fingerprint immediately before a write stage."""
    return {
        "schema_version": SCHEMA_VERSION,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "file": _fingerprint(target_path),
    }


def verify_backup(
    prewrite: Mapping[str, Any], backup_path: str | Path | None
) -> dict[str, Any]:
    """Compare a retained backup byte-for-byte with the captured prewrite file."""
    expected_hash = str(prewrite.get("file", {}).get("sha256", ""))
    if not backup_path:
        return {
            "path": None,
            "sha256": None,
            "matches_prewrite": False,
            "status": "failed",
            "error": "backup path is required",
            "exit_code": 1,
        }
    try:
        backup = _fingerprint(backup_path)
    except (OSError, ValueError) as exc:
        return {
            "path": str(backup_path),
            "sha256": None,
            "matches_prewrite": False,
            "status": "failed",
            "error": str(exc),
            "exit_code": 1,
        }
    matches = bool(expected_hash) and backup["sha256"] == expected_hash
    return {
        "path": backup["path"],
        "sha256": backup["sha256"],
        "expected_prewrite_sha256": expected_hash,
        "matches_prewrite": matches,
        "status": "passed" if matches else "failed",
        "exit_code": 0 if matches else 1,
    }


def wait_for_owned_excel_exit(process_id: int, timeout_ms: int = 30000) -> None:
    """Wait for a caller-owned Excel process to exit; never affect other PIDs."""
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    kernel32.WaitForSingleObject.restype = ctypes.c_ulong
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_int
    handle = kernel32.OpenProcess(0x00100000, False, process_id)
    if not handle:
        if ctypes.get_last_error() == 87:
            return
        raise OSError(ctypes.get_last_error(), f"Unable to wait for owned Excel PID {process_id}")
    try:
        result = kernel32.WaitForSingleObject(handle, timeout_ms)
        if result == 0:
            return
        if result == 0x102:
            raise TimeoutError(f"Owned Excel PID {process_id} did not exit after Quit")
        raise OSError(f"Unexpected wait result for owned Excel PID {process_id}: {result}")
    finally:
        kernel32.CloseHandle(handle)


def _json_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    return str(value)


def _matches(actual: Any, expected: Any, comparison: str = "exact") -> bool:
    return cell_values_match(actual, expected, comparison)


def _cell_result(
    sheet: str, address: str, expected: Any, actual: Any, comparison: str = "exact",
) -> dict[str, Any]:
    return {
        "sheet": sheet,
        "cell": address,
        "expected": _json_value(expected),
        "expected_type": type(expected).__name__,
        "actual": _json_value(actual),
        "actual_type": type(actual).__name__,
        "comparison": comparison,
        "matches": _matches(actual, expected, comparison),
    }


def verify_postwrite(
    target_path: str | Path,
    expected_cells: Sequence[Mapping[str, Any]],
    prewrite: Mapping[str, Any],
    backup: Mapping[str, Any],
    *,
    timeout_seconds: float = 180,
    expected_sheets: Sequence[Mapping[str, Any]] | None = None,
    readback_backend: str = "auto",
) -> dict[str, Any]:
    """Independently reopen the final target read-only and assemble traceable evidence."""
    evidence_id = str(uuid.uuid4())
    before = dict(prewrite.get("file", {}))
    cells: list[dict[str, Any]] = []
    sheet_structure = None
    error: str | None = None
    progress = _ReadbackProgress(len(expected_cells), timeout_seconds)
    readback_channel: str | None = None
    readback_before = None
    backup_check = verify_backup(prewrite, backup.get("path"))
    try:
        if isinstance(timeout_seconds, bool) or not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be a positive finite number")
        if backup_check.get("status") != "passed":
            raise VerificationError("prewrite backup hash did not match")
        for item in expected_cells:
            validate_comparison(item.get("expected"), item.get("comparison", "exact"))
        if readback_backend not in {'auto', 'openpyxl'}:
            raise ValueError('Only independent file readback is supported')
        readback_before = _fingerprint(target_path)
        readback_channel = 'independent_openpyxl_read_only'
        sheet_structure = read_cells_file(
            target_path, expected_cells, expected_sheets, progress, _cell_result,
        )
        progress.check()
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    cells = progress.cells
    diagnostics = progress.evidence()
    try:
        after = _fingerprint(target_path)
    except Exception as exc:
        after = {"path": str(target_path), "mtime_ns": None, "size": None, "sha256": None}
        error = error or f"postwrite fingerprint failed: {exc}"
    unchanged_during_read = bool(readback_before) and (
        readback_before["sha256"] == after.get("sha256")
        and readback_before["size"] == after.get("size")
    )
    if error is None and not unchanged_during_read:
        error = "Workbook changed during independent readback"
    passed = (
        error is None and len(cells) == len(expected_cells) and all(item["matches"] for item in cells)
        and (expected_sheets is None or sheet_structure is not None and sheet_structure["matches"])
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "api_version": API_VERSION,
        "package_version": __version__,
        "evidence_id": evidence_id,
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "status": "passed" if passed else "failed",
        "readback_channel": readback_channel,
        "diagnostics": diagnostics,
        "target_path": str(Path(target_path).resolve()),
        "cells": cells,
        "sheet_structure": sheet_structure,
        "file_before": before,
        "file_after": after,
        "readback_file_before": readback_before,
        "readback_file_unchanged": unchanged_during_read,
        "file_changed": before.get("sha256") != after.get("sha256"),
        "backup": backup_check,
        "error": error,
        "exit_code": 0 if passed else 1,
    }


def evidence_json(evidence: Mapping[str, Any]) -> str:
    return json.dumps(evidence, ensure_ascii=False, sort_keys=True)
