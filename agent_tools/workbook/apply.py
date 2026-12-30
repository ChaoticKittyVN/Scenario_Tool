"""Apply a reviewed Scenario Tool plan to a new copy, optionally replacing its source."""
import json
import shutil
import tempfile
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from ..common.cli import Parser, failure
from ..common.artifacts import work_dir
from ..common.io import fingerprint, read_json
from ..common.table import headers
from ..verification import capture_prewrite, verify_backup
from ..verification.preservation import check_preservation, review_message
from .plan import SCHEMA, resolve
from .workbook_sheet_operations import final_sheet_operations


def check_structure(before, after, operations):
    """Check Excel's saved file independently of the COM objects used to edit it."""
    book = load_workbook(after, data_only=False, keep_links=False)
    try:
        for op in final_sheet_operations(operations):
            kind = op["op"]
            sheet = book[op["sheet"]]
            if kind == "delete_blank_rows":
                original = load_workbook(before, data_only=False, keep_links=False)
                try:
                    removed = set(op["rows"])
                    previous = original[op["sheet"]]
                    def values(ws, skip):
                        return [[c.value for c in row] for i, row in enumerate(ws.rows, 1)
                                if i not in skip]
                    if values(previous, removed) != values(sheet, set()):
                        raise ValueError("空行删除后的内容或行序与计划不符")
                finally:
                    original.close()
            elif kind == "upsert_mapping":
                columns = headers(sheet)
                matches = [row[columns["ScenarioParam"] - 1] for row in sheet.iter_rows(min_row=2, values_only=True)
                           if row[columns["ExcelParam"] - 1] == op["excelParam"]]
                if matches != [op["scenarioParam"]]:
                    raise ValueError("参数映射不唯一或目标值不符")
            elif kind in {"ensure_column", "rename_header", "set_column_validation"}:
                columns = headers(sheet)
                header = op["new"] if kind == "rename_header" else op["header"]
                if header not in columns or (kind == "rename_header" and op["old"] in columns):
                    raise ValueError(f"表头核验失败：{header}")
                if "validationType" in op:
                    col = columns[header]
                    end = op.get("validationEndRow", 10000)
                    if not any(
                        rule.type == "list" and str(rule.formula1).lstrip("=") == op["validationType"] + "List"
                        and any(r.min_col <= col <= r.max_col and r.min_row <= 2 and r.max_row >= end
                                for r in rule.ranges.ranges)
                        for rule in sheet.data_validations.dataValidation
                    ):
                        raise ValueError(f"数据验证范围不符：{get_column_letter(col)}")
    finally:
        book.close()


def check_source(source, digest):
    if source.with_name("~$" + source.name).exists():
        raise ValueError("工作簿可能正在使用，请先关闭该文件")
    if fingerprint(source) != digest:
        raise ValueError("源文件已更改，请重新生成并审核计划")


def execute(plan, inplace, report):
    if set(plan) != {"schema", "source", "sha256", "changes", "operations"} or plan["schema"] != SCHEMA:
        raise ValueError("仅接受 plan 生成的普通修改计划，不支持反馈登记流程")
    source = Path(plan["source"]).resolve(strict=True)
    digest = plan["sha256"]
    check_source(source, digest)
    ops = resolve(source, plan["changes"])
    if json.dumps(ops, sort_keys=True) != json.dumps(plan["operations"], sort_keys=True):
        raise ValueError("修改计划与输入不一致")
    try:
        from .writer import write_copy
    except ImportError as exc:
        raise RuntimeError("apply 需要 Windows 桌面 Excel 与 pywin32，请安装 agent_tools/requirements.txt") from exc

    folder = report.parent
    backup = folder / "before.xlsx"
    candidate = folder / "result.xlsx"
    if inplace and folder.stat().st_dev != source.stat().st_dev:
        raise ValueError("原地替换要求工作区与源文件同盘")
    prewrite = capture_prewrite(source)
    with source.open("rb") as src, backup.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    if prewrite["file"]["sha256"] != digest or verify_backup(prewrite, backup)["status"] != "passed":
        raise ValueError("写前备份与计划不符")

    evidence = write_copy(backup, ops, candidate)["write_self_check"]
    evidence["target_check"] = evidence["status"]
    if evidence["status"] == "passed" and "column_structure" not in evidence:
        preserved = check_preservation(backup, candidate, ops)
        evidence["preservation"] = preserved
        if preserved["status"] != "passed":
            evidence.update(status="review_required", exit_code=1)
    result = dict(status="blocked", source=str(source), output=str(candidate),
                  prewrite=prewrite, verification=evidence, operations=ops)
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    if evidence["status"] != "passed":
        if evidence.get("preservation", {}).get("status") == "review_required":
            raise ValueError("review_required：目标回读通过，未替换原表。"
                             + review_message(evidence["preservation"]))
        mismatches = [f"{item['sheet']}!{item['cell']}" for item in evidence.get("cells", [])
                      if not item["matches"]]
        if mismatches:
            raise ValueError(f"目标值回读不符：{'、'.join(mismatches[:5])}，未替换原表")
        raise ValueError(f"独立验证未通过：{evidence['status']}，请查看报告中的工作表结构及诊断")
    if any(op["op"] in {"delete_blank_rows", "upsert_mapping", "ensure_column",
                        "rename_header", "set_column_validation"} for op in ops):
        check_structure(backup, candidate, ops)
    verified = evidence["file_after"]["sha256"]
    if fingerprint(candidate) != verified or fingerprint(backup) != digest:
        raise ValueError("验收后副本或备份发生变化")
    check_source(source, digest)
    if inplace:
        candidate.replace(source)
        if fingerprint(source) != verified:
            raise RuntimeError(f"替换后指纹不符，请检查备份：{backup}")
        result["output"] = str(source)
    result["status"] = "replaced" if inplace else "verified_copy"
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    return {key: result[key] for key in ("status", "source", "output")}


def main(argv=None):
    parser = Parser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--in-place", action="store_true", help="验证成功后替换计划指定的源文件")
    args = parser.parse_args(argv)
    root = work_dir("apply")
    report = Path(tempfile.mkdtemp(dir=root, prefix="edit-")) / "report.json"
    try:
        result = execute(read_json(args.plan), args.in_place, report)
    except Exception as exc:
        error = {"status": "failed", "error": str(exc), "workspace": str(report.parent)}
        (report.parent / "error.json").write_text(json.dumps(error, ensure_ascii=False), encoding="utf8")
        return failure(exc, workspace=str(report.parent),
                       **({"report": str(report)} if report.exists() else {}))
    print(json.dumps(dict(result, report=str(report), backup=str(report.parent / "before.xlsx")), ensure_ascii=False))
    return 0
