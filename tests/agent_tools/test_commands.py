import json
from pathlib import Path
import subprocess

import pytest
from openpyxl import Workbook

from agent_tools.__main__ import main


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    def command(*args, code=0):
        assert (main(list(args)) or 0) == code
        result = json.loads(capsys.readouterr().out)
        if "output" in result:
            assert Path(result["output"]).is_relative_to(tmp_path.resolve() / ".agents/work")
        return result

    return command


def test_read_and_snapshot_keep_physical_rows(run):
    book = Workbook()
    sheet = book.active
    sheet.append(["Index", "Name", "Text"])
    sheet.append([100, "小夏", "等等"])
    sheet.append([None, None, "NA"])
    sheet.append([101, "小夏", "到了"])
    source = Path("样章.xlsx")
    book.save(source)
    before = source.read_bytes()
    args = ["--path", str(source), "--sheet", sheet.title]
    assert run("inspect", *args)["sheets"][0]["name"] == sheet.title
    rows = run("read", *args, "--row-range", "3-4", "--where", "Name=")
    assert rows["sourceRows"] == [3]
    assert rows["rows"][0]["Text"] == "NA"
    opts = ["snapshot", "--workbook", str(source), "--sheet", sheet.title]
    target = Path(run(*opts)["output"])
    assert "Sheet\t3\t\tNA\n" in target.read_text(encoding="utf8")
    for name in (str(target), "outside.tsv"):
        assert main([*opts, "--output", name]) == 2
    assert not Path("outside.tsv").exists()
    assert source.read_bytes() == before


def test_mapping_targets_and_inventory(run):
    book = Workbook()
    book.active.append(["Music"])
    book.active.append(["片头"])
    book.active.append(["片尾"])
    book.save("story.xlsx")
    Path("mapping.py").write_text(
        "PARAM_MAPPINGS = {'Music': {'片头': 'music/start', '片尾': 'end'}}\n"
        "raise RuntimeError('mapping files are data, not plugins')", encoding="utf8",
    )
    Path("music").mkdir()
    Path("music/start.ogg").touch()
    summary = run("columns", "story.xlsx", "--column", "Music", "--mapping-module",
                  "mapping.py", "--resource-root", ".", code=1)
    report = json.loads(Path(summary["output"]).read_text(encoding="utf8"))
    assert [(r["row"], r["target"]) for r in report["findings"]] == [(3, "end")]
    assert run("inventory", "--resource-root", ".")["files"] == 3


def test_delta_includes_first_commit_and_chinese_names(run):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                        "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)
    git("init")
    Path("图").mkdir()
    Path("图/雪 夜.png").write_bytes(b"sample")
    git("add", "图")
    git("commit", "-m", "sample")
    summary = run("delta", "--repo", ".", "--since", "HEAD", "--path", "图")
    report = json.loads(Path(summary["output"]).read_text(encoding="utf8"))
    assert report["files"][0]["path"] == "图/雪 夜.png"


def test_review_rejects_changed_sources(run, capsys):
    sample = Path(__file__).resolve().parents[2] / "agent_tools/example-review.json"
    plan = json.loads(sample.read_text(encoding="utf8"))
    plan["sources"] = {"原稿": "story.txt"}
    Path("story.txt").write_text("first")
    Path("plan.json").write_text(json.dumps(plan), encoding="utf8")
    page = run("review", "plan.json")
    assert page["revision"] in Path(page["output"]).read_text(encoding="utf8")
    feedback = {"schema": "vn-review/1", "revision": page["revision"],
                "decisions": [{"id": "ferry-8", "state": "采纳", "comment": ""}]}
    Path("feedback.json").write_text(json.dumps(feedback), encoding="utf8")
    args = ["review", "plan.json", "--check", "feedback.json"]
    assert run(*args)["summary"] == {"采纳": 1}
    Path("story.txt").write_text("changed")
    assert main(args) == 2
    error = json.loads(capsys.readouterr().err)
    assert error["exit_code"] == 2 and "来源文件" in error["error"]


def test_resource_audit_cannot_hide_incomplete_coverage(run):
    book = Workbook()
    book.active.title = "章01"
    book.active.append(["Music"])
    book.active.append(["ok"])
    book.create_sheet("章02").append(["Name"])
    book.save("a.xlsx")
    del book["章02"]
    book["章01"].append(["bad", "ok"])
    book["章01"]["B1"] = " Music "
    book.save("b.xlsx")
    Path("map.py").write_text("PARAM_MAPPINGS={'Music':{'ok':'ok'}}", encoding="utf8")
    result = run("columns", "--workbook", "a.xlsx", "--workbook", "b.xlsx",
                 "--sheet", "章01", "--sheet", "章02", "--part-range", "1-2",
                 "--sheet-prefix", "章", "--column", "Music", "--mapping-module", "map.py", code=1)
    assert result["finding_counts"] == {"duplicate_header": 1, "missing_columns": 1, "missing_sheets": 1}
    assert result["references"] == 1


@pytest.mark.parametrize("command,tail", [("snapshot", ["--map", "Name=Name", "--map", "Text=Text"]),
                                          ("read", ["--columns", "Name"])])
def test_raw_duplicate_header_is_not_disambiguated_by_pandas(run, capsys, command, tail):
    book = Workbook()
    book.active.append(["Name", "Text", "Name"])
    book.active.append(["A", "hello", "B"])
    book.save("ambiguous.xlsx")
    assert main([command, "--workbook", "ambiguous.xlsx", "--sheet", "Sheet", *tail]) == 2
    assert "重复表头" in json.loads(capsys.readouterr().err)["error"]


def test_contract_uses_generator_manager_precedence(monkeypatch):
    from agent_tools.workbook.contract import load_generator_contract
    from core.sentence_generator_manager import SentenceGeneratorManager

    class Generator:
        param_config = {"Name": {"translate_type": "Speaker", "validate_type": "Ignored"}}

    monkeypatch.setattr(SentenceGeneratorManager, "load",
                        lambda manager: setattr(manager, "generator_classes", [Generator]))
    _, types, findings = load_generator_contract(Path.cwd(), "renpy")
    assert types == {"translate_types": ["Speaker"], "validate_types": []}
    assert any(f.code == "BOTH_TRANSLATE_AND_VALIDATE" for f in findings)
