import json
import os
from pathlib import Path

from openpyxl import load_workbook
import pytest

from core.excel_management import workbook_write
from core.excel_management.excel_editor import CellUpdate, ExcelEditor
from core.excel_management.excel_exceptions import ExcelWriteError
from tools.create_workbook import main


@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = Path(__file__).resolve().parents[2] / "agent_tools/example-demo.xlsx"
    target = tmp_path / "副本.xlsx"
    main(["--template", str(source), "--output", str(target)])
    assert target.read_bytes() == source.read_bytes()
    return target


def test_template_never_overwrites_or_opens_excel(demo):
    before = demo.read_bytes()
    with pytest.raises(ExcelWriteError, match="拒绝覆盖"):
        workbook_write.create_workbook(demo, template=demo)
    assert demo.read_bytes() == before


def test_preflight_and_noop_do_not_start_excel(demo, monkeypatch):
    monkeypatch.setattr(workbook_write, "USE_COM", True)
    monkeypatch.setattr(workbook_write, "desktop_save", lambda *_: pytest.fail("unexpected write"))
    editor = ExcelEditor()
    assert editor.update_cell(demo, "Demo", 2, "Text", "Hello")
    before = demo.read_bytes()
    with pytest.raises(ExcelWriteError, match="列不存在"):
        editor.update_cells_batch(demo, [
            CellUpdate("Demo", 2, "Text", "Welcome"), CellUpdate("Demo", 3, "Unknown", "X")
        ])
    assert demo.read_bytes() == before


@pytest.mark.parametrize("failure", ["format", "wrong_value", "changed_source", "com"])
def test_blocked_save_preserves_original(demo, monkeypatch, failure):
    before = demo.read_bytes()
    other = b"another editor's changes"

    def simulate_save(path, edit):
        if failure == "com":
            raise RuntimeError("COM unavailable")
        book = load_workbook(path)
        if failure != "wrong_value":
            book.active["C2"] = "Welcome"
        if failure == "format":
            book.active.sheet_format.defaultRowHeight = 24
        if failure == "changed_source":
            demo.write_bytes(other)
        book.save(path)
        book.close()

    monkeypatch.setattr(workbook_write, "USE_COM", True)
    monkeypatch.setattr(workbook_write, "desktop_save", simulate_save)
    with pytest.raises(ExcelWriteError, match="未替换原表"):
        ExcelEditor().update_cell(demo, "Demo", 2, "Text", "Welcome")
    assert demo.read_bytes() == (other if failure == "changed_source" else before)
    folder = next(Path(".agents/work/workbook-edits").iterdir())
    assert (folder / "before.xlsx").read_bytes() == before
    report = json.loads((folder / "report.json").read_text(encoding="utf8"))
    if failure == "format":
        assert report["target_check"] == "passed"
        assert "defaultRowHeight" in report["error"]
    if failure == "wrong_value":
        assert report["target_check"] == "failed"
        assert "Demo!C2" in report["error"]


@pytest.mark.skipif(os.environ.get("CKS_TEST_EXCEL") != "1", reason="Requires desktop Excel")
def test_desktop_create_edit_and_sync(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    target = tmp_path / "chapter.xlsx"
    main(["--output", str(target), "--sheet", "CH01", "--columns", "Index,Name,Text"])
    editor = ExcelEditor()
    editor.update_cells_batch(target, [
        CellUpdate("CH01", 2, "Index", "0001"), CellUpdate("CH01", 2, 3, "=原文"),
    ])
    params = {"Name": ["角色", "001"], "Variant": []}
    editor.update_parameter_sheet(target, "参数表", params)
    before = target.read_bytes()
    editor.update_parameter_sheet(target, "参数表", params)
    assert editor.last_update_status == "unchanged" and before == target.read_bytes()
    book = load_workbook(target)
    assert book.sheetnames == ["CH01", "参数表"]
    assert book["CH01"]["A2"].value == "0001"
    assert book["CH01"]["C2"].data_type == "s" and book["CH01"]["C2"].value == "=原文"
    assert book["参数表"]["A3"].value == "001" and "NameList" in book.defined_names
    book.close()
