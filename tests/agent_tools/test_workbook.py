import json
import os
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from agent_tools.__main__ import main
from agent_tools.verification import capture_prewrite, verify_backup, verify_postwrite
from agent_tools.verification.preservation import check_preservation
from agent_tools.workbook.plan import resolve
from agent_tools.workbook.workbook_column_operations import prepare_column_operations, verify_column_operations


@pytest.fixture
def source(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    book = Workbook()
    book.active.title = "场一"
    book.active.append(["Index", "Text", "Name"])
    book.active.append([10, "旧", "甲"])
    book.active.append([None, None, None])
    book.active.append([20, "尾", "乙"])
    book.create_sheet("场二").append(["Index", "Text"])
    book["场二"].append([30, "夜"])
    path = tmp_path / "样章.xlsx"
    book.save(path)
    return path


def edits():
    return {"corrections": [
        dict(sheet="场一", row=2, column="Text", expected="旧", value="001", where={"Index": 10}),
        dict(sheet="场二", row=2, column="Text", expected="夜", value="晚"),
    ]}


def make_plan(source, changes, capsys):
    path = Path("changes.json")
    path.write_text(json.dumps(changes), encoding="utf8")
    assert main(["plan", "--path", str(source), "--changes", str(path)]) == 0
    return json.loads(capsys.readouterr().out)["output"]


def test_preflight_rejects_conflicts_and_workflow_metadata(source, capsys):
    spec = edits()
    with pytest.raises(ValueError, match="feedback_mode"):
        resolve(source, dict(spec, feedback_mode={}))
    with pytest.raises(ValueError, match="重复"):
        resolve(source, {"corrections": spec["corrections"] * 2})
    spec["corrections"][0]["where"]["Index"] = 20
    with pytest.raises(ValueError, match="定位"):
        resolve(source, spec)
    with pytest.raises(ValueError, match="非空"):
        resolve(source, {"operations": [dict(op="delete_blank_rows", sheet="场一", rows=[2])]})
    plan = make_plan(source, edits(), capsys)
    source.write_bytes(b"another writer")
    assert main(["apply", plan, "--in-place"]) == 1
    assert "源文件已更改" in capsys.readouterr().err
    assert source.read_bytes() == b"another writer"


def test_file_verification_checks_backup_and_values(source):
    before = capture_prewrite(source)
    backup = Path("original.xlsx")
    backup.write_bytes(source.read_bytes())
    checked = verify_backup(before, backup)
    cells = [dict(sheet="场二", cell="B2", expected="夜")]
    assert verify_postwrite(source, cells, before, checked)["status"] == "passed"
    cells[0]["expected"] = "晚"
    assert verify_postwrite(source, cells, before, checked)["status"] == "failed"
    backup.write_bytes(b"tampered")
    assert verify_postwrite(source, [], before, checked)["status"] == "failed"


def test_column_verification_catches_unrelated_format_changes(source):
    _, expected = prepare_column_operations(source, [
        dict(op="move_column", sheet="场一", source="C", destination="B")
    ])
    book = load_workbook(source)
    for row in book["场一"].rows:
        row[1].value, row[2].value = row[2].value, row[1].value
    book.save("moved.xlsx")
    assert verify_column_operations(Path("moved.xlsx"), expected)["status"] == "passed"
    book["场二"].sheet_format.defaultRowHeight = 24
    book.save("changed.xlsx")
    book.close()
    with pytest.raises(RuntimeError, match="sheet_format"):
        verify_column_operations(Path("changed.xlsx"), expected)


def test_preservation_checks_target_sheet_and_other_sheets(source):
    book = load_workbook(source)
    ops = [{"op": "set_cell", "sheet": "场一", "cell": "B2"}]
    book["场一"]["B2"] = "新"
    book.save("after.xlsx")
    assert check_preservation(source, "after.xlsx", ops)["status"] == "passed"
    book["场二"].sheet_format.defaultRowHeight = 22
    book["场一"]["C2"].number_format = "@"
    book.save("after.xlsx")
    book.close()
    result = check_preservation(source, "after.xlsx", ops)
    assert result["status"] == "review_required"
    assert {d["location"] for d in result["differences"]} == {"C2:style", "sheet_format"}


def test_default_format_diagnostics_keep_blocked_status(source, capsys):
    from openpyxl.styles import Font
    book = load_workbook(source)
    sheet = book["场一"]
    sheet.sheet_format.defaultRowHeight = 14
    sheet["B2"].font = Font(name="宋体", size=11)
    book.save("changed.xlsx")
    book.close()
    result = check_preservation(source, "changed.xlsx", [])
    assert result["possible_excel_defaults"]
    assert result["difference_types"] == {"sheet_format": 1, "style": 1}
    report = {"status": "blocked", "verification": {
        "status": "review_required", "target_check": "passed", "preservation": result,
    }}
    Path("report.json").write_text(json.dumps(report), encoding="utf8")
    assert main(["verify", "--report", "report.json"]) == 1
    message = json.loads(capsys.readouterr().err)
    assert message["target_check"] == "passed"
    assert "B2:style" in message["error"] and "宋体" in message["error"]


@pytest.fixture(scope="module")
def excel_baseline():
    return {}


@pytest.mark.skipif(os.environ.get("CKS_TEST_EXCEL") != "1", reason="Requires Windows desktop Excel")
@pytest.mark.parametrize("case", ["edits", "structure", "rows", "columns"])
def test_excel_copy_and_replace(source, capsys, case, excel_baseline):
    # Normalize once using Excel's locale-specific fonts and default row height.
    if not excel_baseline:
        from agent_tools.workbook.writer import write_copy
        normalized = source.with_name("excel.xlsx")
        write_copy(source, [{"op": "ensure_sheet", "sheet": "场一"}], normalized)
        excel_baseline["bytes"] = normalized.read_bytes()
    source.write_bytes(excel_baseline["bytes"])
    changes = {
        "edits": edits(),
        "structure": {"operations": [
            dict(op="rename_sheet", sheet="场二", new="夜景"),
            dict(op="rename_header", sheet="夜景", old="Text", new="对白"),
            dict(op="ensure_column", sheet="场一", header="Note"),
        ]},
        "rows": {"operations": [dict(op="delete_blank_rows", sheet="场一", rows=[3])]},
        "columns": {"operations": [dict(op="move_column", sheet="场一", source="C", destination="B")]},
    }[case]
    before = source.read_bytes()
    plan = make_plan(source, changes, capsys)
    args = ["apply", plan]
    if case == "rows":
        args.append("--in-place")
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    output = Path(result["output"])
    assert Path(result["backup"]).read_bytes() == before
    if case == "rows":
        assert source == output
    else:
        assert source != output and source.read_bytes() == before
    book = load_workbook(output)
    if case == "edits":
        assert book["场一"]["B2"].value == "001" and book["场二"]["B2"].value == "晚"
    elif case == "structure":
        assert book["夜景"]["B1"].value == "对白" and book["场一"]["D1"].value == "Note"
    elif case == "rows":
        assert book["场一"]["B3"].value == "尾"
    else:
        assert book["场一"]["B2"].value == "甲"
    book.close()
    assert main(["verify", "--report", result["report"]]) == 0
    output.write_bytes(before)
    assert main(["verify", "--report", result["report"]]) == 1
