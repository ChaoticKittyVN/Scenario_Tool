"""Publish only independently checked workbook copies."""
from contextlib import closing
import logging
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

from openpyxl import load_workbook

from agent_tools.common.artifacts import work_dir
from agent_tools.common.io import fingerprint
from agent_tools.verification.preservation import check_preservation, review_message
from agent_tools.workbook.apply import check_source
from agent_tools.workbook.workbook_sheet_operations import validate_sheet_name
from .excel_exceptions import ExcelWriteError


USE_COM = sys.platform == "win32"


def desktop_save(path, edit, *, create=False):
    try:
        from agent_tools.workbook.excel import save_workbook
    except ImportError as exc:
        raise ExcelWriteError("需要 Windows 桌面 Excel 和 pywin32，请运行 python -m agent_tools doctor --require apply") from exc
    try:
        save_workbook(path, edit, create=create)
    except Exception as exc:
        raise ExcelWriteError(f"Excel COM 写入失败：{exc}。请检查桌面 Excel 和文件占用情况。", exc) from exc


def excel_value(value):
    # Preserve leading zeroes and formula-like text without changing NumberFormat.
    return "'" + value if isinstance(value, str) else value


def create_workbook(output, *, template=None, sheet_name="Sheet1", columns=()):
    """Copy a template byte-for-byte, or create a new .xlsx with desktop Excel."""
    output = Path(output).absolute()
    if output.suffix.lower() != ".xlsx":
        raise ExcelWriteError("新工作簿必须使用 .xlsx")
    if output.exists() or output.is_symlink():
        raise ExcelWriteError(f"目标已存在，拒绝覆盖：{output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work_dir("create")) as folder:
        staged = Path(folder) / "new.xlsx"
        if template is not None:
            source = Path(template).resolve(strict=True)
            if source.suffix.lower() != ".xlsx" or columns or sheet_name != "Sheet1":
                raise ExcelWriteError("复制模式只接受 .xlsx 模板，保留原工作表和表头")
            digest = fingerprint(source)
            shutil.copyfile(source, staged)
            if fingerprint(staged) != digest:
                raise ExcelWriteError("模板复制校验失败")
        else:
            validate_sheet_name(sheet_name)
            def initialize(book):
                sheet = book.Worksheets.Item(1)
                sheet.Name = sheet_name
                if columns:
                    sheet.Range(sheet.Cells(1, 1), sheet.Cells(1, len(columns))).Value2 = (
                        tuple(excel_value(value) for value in columns),
                    )
            desktop_save(staged, initialize, create=True)
        with closing(load_workbook(staged, read_only=True)) as book:
            if template is None and (book.sheetnames != [sheet_name] or
                    (columns and [c.value for c in book.active[1]] != list(columns))):
                raise ExcelWriteError("新工作簿的工作表或表头回读不一致")
        with staged.open("rb") as src, output.open("xb") as dst:
            try:
                shutil.copyfileobj(src, dst)
                dst.flush()
                if fingerprint(output) != fingerprint(staged):
                    raise ExcelWriteError("输出工作簿校验失败")
            except BaseException:
                dst.close()
                output.unlink(missing_ok=True)
                raise
    return output


def _publish(candidate, source, digest, candidate_digest):
    if candidate.stat().st_dev == source.stat().st_dev:
        check_source(source, digest)
        os.replace(candidate, source)
        return
    # Cross-volume moves are not atomic. Stage the verified bytes beside the
    # original only for the final replace, then remove the staging file.
    with tempfile.NamedTemporaryFile(dir=source.parent, suffix=".tmp", delete=False) as stream:
        staged = Path(stream.name)
    try:
        shutil.copyfile(candidate, staged)
        if fingerprint(staged) != candidate_digest:
            raise ExcelWriteError("跨盘复制校验失败")
        check_source(source, digest)
        os.replace(staged, source)
    finally:
        staged.unlink(missing_ok=True)


def verified_edit(source, digest, operations, edit_excel, edit_portable, verify):
    """Work on a private copy; preserve failed candidates and evidence for review."""
    source = Path(source).resolve(strict=True)
    check_source(source, digest)
    folder = Path(tempfile.mkdtemp(prefix="edit-", dir=work_dir("workbook-edits")))
    before = folder / ("before" + source.suffix)
    candidate = folder / ("result" + source.suffix)
    report = {"source": str(source), "target_check": "not_run"}
    try:
        shutil.copyfile(source, before)
        if fingerprint(before) != digest:
            raise ExcelWriteError("复制过程中原表发生变化")
        shutil.copyfile(before, candidate)
        if USE_COM:
            desktop_save(candidate, edit_excel)
        else:
            # Retain the existing non-Windows workflow. Never retry a failed
            # desktop Excel edit with a different writer.
            with closing(load_workbook(candidate, keep_vba=source.suffix.lower() == ".xlsm")) as book:
                edit_portable(book)
                book.save(candidate)
        candidate_digest = fingerprint(candidate)
        report["target_check"] = "failed"
        with closing(load_workbook(candidate, keep_links=False)) as book:
            verify(book)
        report["target_check"] = "passed"
        preserved = check_preservation(before, candidate, operations)
        report["preservation"] = preserved
        if preserved["status"] != "passed":
            raise ExcelWriteError("review_required：目标回读通过。" + review_message(preserved))
        if fingerprint(candidate) != candidate_digest or fingerprint(before) != digest:
            raise ExcelWriteError("验收过程中工作副本发生变化")
        _publish(candidate, source, digest, candidate_digest)
    except Exception as exc:
        report["error"] = str(exc)
        (folder / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
        raise ExcelWriteError(f"{exc}；未替换原表，复核目录：{folder}", exc) from exc
    try:
        candidate.unlink(missing_ok=True)
        before.unlink()
        folder.rmdir()
    except OSError:
        logging.getLogger("scenario_tool").warning("已完成替换，临时文件未能清理：%s", folder)
