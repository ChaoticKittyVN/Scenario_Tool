"""Resolve exact changes against one immutable workbook revision, without Excel."""
import math
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from ..common.cli import Parser
from ..common.artifacts import save_report
from ..common.io import fingerprint, read_json
from ..common.table import headers
from ..verification import cell_values_match, validate_comparison
from .workbook_column_operations import STRUCTURAL_OPS, prepare_column_operations
from .workbook_sheet_operations import preflight_sheet_operations

SCHEMA = "scenario-workbook/1"
FIELDS = {
    "rename_sheet": {"new"},
    "ensure_sheet": set(),
    "move_column": {"source", "destination"},
    "delete_empty_columns": {"columns"},
    "delete_blank_rows": {"rows"},
    "rename_header": {"old", "new"},
    "ensure_column": {"header"},
    "set_column_validation": {"header", "validationType"},
    "upsert_mapping": {"excelParam", "scenarioParam"},
}


def scalar(value):
    if value is None or isinstance(value, (bool, int, str)):
        return
    if not isinstance(value, float) or not math.isfinite(value):
        raise ValueError("单元格只接受文本、有限数值、布尔值或 null")


def corrections(book, rows):
    operations, seen, columns = [], set(), {}
    for item in rows:
        required = {"sheet", "row", "column", "expected", "value"}
        if not isinstance(item, dict) or not required <= item.keys() or (
            item.keys() - required - {"where", "comparison", "reason"}
        ):
            raise ValueError("改单需要 sheet、row、column、expected、value；不支持反馈流程字段")
        name, row, column = item["sheet"], item["row"], item["column"]
        if name not in book.sheetnames or type(row) is not int or not 2 <= row <= book[name].max_row:
            raise ValueError(f"工作表或物理行不存在：{name}!{row}")
        sheet = book[name]
        if name not in columns:
            columns[name] = headers(sheet)
        lookup = columns[name]
        where = item.get("where", {})
        if not isinstance(where, dict) or column not in lookup or not where.keys() <= lookup.keys():
            raise ValueError(f"{name} 的目标列或定位列不存在")
        address = f"{get_column_letter(lookup[column])}{row}"
        if (name, address) in seen:
            raise ValueError(f"重复修改：{name}!{address}")
        seen.add((name, address))
        for key, value in [*where.items(), (column, item["expected"])]:
            scalar(value)
            if not cell_values_match(sheet.cell(row, lookup[key]).value, value):
                raise ValueError(f"旧值或定位条件不符：{name} 第 {row} 行 {key}")
        value = item["value"]
        if value == "":
            raise ValueError("清空单元格请使用 null")
        scalar(value)
        if isinstance(value, str) and value.startswith("="):
            raise ValueError("精确改单不写入公式")
        mode = item.get("comparison", "exact")
        validate_comparison(value, mode)
        operations.append(dict(op="clear_cell" if value is None else "set_cell",
                               sheet=name, cell=address, value=value, comparison=mode))
    return operations


def structure(book, ops, source):
    for op in ops:
        if not isinstance(op, dict) or op.get("op") not in FIELDS:
            raise ValueError("未知结构操作")
        kind = op["op"]
        fields = FIELDS[kind] | {"sheet", "op"}
        allowed = fields.copy()
        if kind == "ensure_column":
            allowed.update({"position", "copyFromPosition", "validationType"})
        if kind in ("ensure_column", "set_column_validation"):
            allowed.add("validationEndRow")
        if not fields <= op.keys() <= allowed:
            raise ValueError(f"{kind} 字段错误，必填：{sorted(fields)}")
        for key, value in op.items():
            if key in ("rows", "columns", "source", "destination"):
                continue
            if key in ("position", "copyFromPosition", "validationEndRow"):
                limit = 1048576 if key == "validationEndRow" else 16384
                if type(value) is not int or not 1 <= value <= limit:
                    raise ValueError(f"{key} 超出范围")
            elif not isinstance(value, str) or not value.strip() or value.startswith("="):
                raise ValueError(f"{key} 需要非空文本")
        if kind == "delete_blank_rows":
            rows = op["rows"]
            sheet = book[op["sheet"]]
            if (len(ops) != 1 or not isinstance(rows, list) or not 1 <= len(rows) <= 10000
                    or any(type(r) is not int or not 2 <= r <= sheet.max_row for r in rows)
                    or len(set(rows)) != len(rows)):
                raise ValueError("删除空行须单独执行，指定不重复的有效数据行")
            for r in rows:
                if any(c.value is not None or c.data_type == "f" for c in sheet[r]):
                    raise ValueError(f"第 {r} 行非空")
    if any(op["op"] in STRUCTURAL_OPS for op in ops):
        prepare_column_operations(source, ops)
    else:
        preflight_sheet_operations(list(book.sheetnames), ops)
    return ops


def resolve(source, spec):
    if source.suffix.lower() != ".xlsx":
        raise ValueError("仅支持 .xlsx 工作簿")
    if set(spec) not in ({"corrections"}, {"operations"}):
        raise ValueError("只接受 corrections 或 operations，不处理 feedback_mode 或其他流程字段")
    key, items = next(iter(spec.items()))
    if not isinstance(items, list) or not items:
        raise ValueError("计划不能为空")
    book = load_workbook(source, data_only=False, keep_links=False)
    try:
        if key == "corrections":
            return corrections(book, items)
        return structure(book, items, source)
    finally:
        book.close()


def main(argv=None):
    parser = Parser(description=__doc__)
    parser.add_argument("--workbook", "--path", type=Path, required=True)
    parser.add_argument("--changes", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    source = args.workbook.resolve(strict=True)
    digest = fingerprint(source)
    changes = read_json(args.changes)
    try:
        operations = resolve(source, changes)
    except (TypeError, KeyError, ValueError) as exc:
        parser.error(str(exc))
    if fingerprint(source) != digest:
        parser.error("生成计划时源表已变更")
    plan = dict(schema=SCHEMA, source=str(source), sha256=digest, changes=changes, operations=operations)
    save_report(args.output, "plan", plan, {"source": str(source), "operations": len(operations)})
    return 0
