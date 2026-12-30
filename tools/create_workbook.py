"""Copy an existing .xlsx template or create a fresh workbook with desktop Excel."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.excel_management.workbook_write import create_workbook

TOOL_UI = {
    "title": "新建演出工作簿",
    "description": "选模板时原样复制，留空时用桌面 Excel 创建。已有文件不会被覆盖。",
    "arguments": {
        "template": {"label": "源模板（可选）", "kind": "file", "file_filter": "Excel (*.xlsx)", "order": 10},
        "output": {"label": "新工作簿", "kind": "save_file", "file_filter": "Excel (*.xlsx)", "order": 20},
        "sheet": {"label": "新建时的工作表名", "order": 30},
        "columns": {"label": "新建时的表头（逗号分隔）", "order": 40},
    },
}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, help="原样复制现有 .xlsx，保留全部内容和格式")
    parser.add_argument("--output", required=True, type=Path, help="新文件路径")
    parser.add_argument("--sheet", help="COM 新建时的工作表名，默认 Sheet1")
    parser.add_argument("--columns", help="COM 新建时的表头，如 Index,Ignore,Note,Name,Text")
    args = parser.parse_args(argv)
    if args.template and (args.sheet or args.columns):
        parser.error("复制模板时不能同时改工作表名或表头")
    columns = [c.strip() for c in args.columns.split(",")] if args.columns else []
    if "" in columns or len(set(columns)) != len(columns):
        parser.error("表头不能重复或为空")
    try:
        result = create_workbook(args.output, template=args.template,
                                 sheet_name=args.sheet or "Sheet1", columns=columns)
    except Exception as exc:
        parser.error(str(exc))
    print(f"已创建：{result}")


if __name__ == "__main__":
    main()
