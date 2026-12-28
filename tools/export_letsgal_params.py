"""从已保存的 LetsGal 工程提取参数候选表。"""
import argparse
from pathlib import Path
import sys

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config_manager import AppConfig
from engines.letsgal.block_factory import TRANSITIONS
from engines.letsgal.resources import Resources

TOOL_UI = {
    "title": "LetsGal 参数候选表",
    "description": "只读扫描 Studio 工程，导出角色、表情、场景和音频映射，不覆盖已有表格。",
    "arguments": {
        "project_root": {"label": "Studio 工程目录", "kind": "directory", "order": 10},
        "output": {"label": "候选表", "kind": "save_file", "file_filter": "Excel (*.xlsx)", "order": 20},
    },
}


def candidate_book(resources=None):
    values = {name: {} for name in (
        "Name", "Character", "Variant", "Background", "Event", "Music", "Sound", "Ambience", "Voice",
        "Action", "Position", "CharacterCommand", "With",
    )}
    for key, options in {
        "Action": ["演出开始", "演出结束", "菜单", "选项", "菜单结束"],
        "Position": ["左", "中", "右", "center-left", "center-right"],
        "CharacterCommand": ["显示", "更新", "隐藏"],
        "With": ["渐变", "无", *TRANSITIONS],
    }.items():
        values[key].update({option: (option, []) for option in options})
    for key in ("Music", "Sound", "Ambience", "Voice"):
        values[key]["停止"] = ("stop", [])
    if resources:
        for key, name, identity, context in resources.candidates():
            entries = values[key]
            if key == "Variant" and name in entries:
                entries[name][1].append(context)
                continue
            alias = name
            n = 1
            while alias in entries:
                n += 1
                alias = f"{name} ({n})"
            entries[alias] = (identity, [context])

    book = Workbook()
    book.remove(book.active)
    for key, entries in values.items():
        sheet = book.create_sheet(key)
        sheet.append(["ExcelParam", "ScenarioParam", "备注"])
        for cell in sheet[1]:
            cell.font = Font(color="FFFFFF", bold=True)
            cell.fill = PatternFill("solid", fgColor="245573")
        for row, (alias, (identity, notes)) in enumerate(entries.items(), 2):
            for col, value in enumerate((alias, identity, "、".join(notes)), 1):
                sheet.cell(row, col, value).data_type = "s"
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for col, width in zip("ABC", (35, 68, 40)):
            sheet.column_dimensions[col].width = width
    return book


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, help="Studio 工程目录，默认使用 resources.project_root")
    parser.add_argument("--output", type=Path, help="候选表文件名，默认 output/param_data_letsgal.xlsx")
    args = parser.parse_args(argv)
    root = args.project_root or AppConfig.from_file(Path("config.yaml")).resources.project_root
    output = args.output or Path("output/param_data_letsgal.xlsx")
    try:
        resources = Resources(root)
        if output.resolve().is_relative_to(resources.root) or output.suffix.lower() != ".xlsx":
            parser.error("请在 Studio 工程外指定 .xlsx 文件")
        book = candidate_book(resources)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("xb") as stream:
            book.save(stream)
    except FileExistsError:
        parser.error(f"候选表已存在，请另选文件名：{output}")
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))
    print(f"候选表：{output.resolve()}")


if __name__ == "__main__":
    main()
