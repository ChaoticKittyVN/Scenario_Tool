"""Check saved cells and layout outside the scope of an approved edit."""
from collections import Counter
from contextlib import closing

from openpyxl import load_workbook
from openpyxl.styles.styleable import StyleableObject

from ..common.table import cell_style


def review_message(result):
    """Describe a blocked save without treating a suspected cause as approval."""
    examples = "、".join(f"{d['sheet']}!{d['location']}" for d in result["differences"][:5])
    details = []
    for item in result["differences"]:
        for key, change in item.get("details", {}).items():
            text = f"{key}: {change['before']} → {change['after']}"
            if text not in details:
                details.append(text)
    message = f"非目标区域有 {result['difference_count']} 处差异：{examples}"
    if details:
        message += "（" + "；".join(details[:4]) + "）"
    if result.get("possible_excel_defaults"):
        message += "。可能与 Excel 首次保存或本机默认字体、行高有关"
    return message


def _dimensions(sheet, dimensions):
    return {
        key: (tuple(sorted((k, v) for k, v in dict(dim).items() if k not in {"s", "style"})),
              cell_style(StyleableObject(sheet, dim._style)) if dim.has_style else None)
        for key, dim in dimensions.items()
    }


def check_preservation(before, after, operations):
    """Limit diagnostics, never the number of sheets or populated cells checked."""
    targets = {(op["sheet"], op["cell"]) for op in operations if "cell" in op}
    structural = {op["sheet"] for op in operations if "cell" not in op}
    changes = []
    counts = Counter()
    checked = []
    count = 0

    def note(sheet, location, kind, details=None):
        counts[kind] += 1
        if len(changes) < 12:
            change = {"sheet": sheet, "location": location}
            if details:
                change["details"] = details
            changes.append(change)

    with closing(load_workbook(before, keep_links=False)) as original, \
            closing(load_workbook(after, keep_links=False)) as saved:
        for left in original.worksheets:
            name = left.title
            if name in structural:
                continue  # structural operations have their own projected checks
            checked.append(name)
            if name not in saved.sheetnames:
                note(name, "missing_sheet", "missing_sheet")
                continue
            right = saved[name]
            if left.sheet_format != right.sheet_format:
                details = {key: {"before": getattr(left.sheet_format, key),
                                 "after": getattr(right.sheet_format, key)}
                           for key in ("defaultRowHeight", "defaultColWidth", "baseColWidth")
                           if getattr(left.sheet_format, key) != getattr(right.sheet_format, key)}
                note(name, "sheet_format", "sheet_format", details)
            for attr in ("row_dimensions", "column_dimensions"):
                if _dimensions(left, getattr(left, attr)) != _dimensions(right, getattr(right, attr)):
                    note(name, attr, attr)
            if left.merged_cells != right.merged_cells:
                note(name, "merged_cells", "merged_cells")
            # Sparse traversal avoids materializing a rectangle out to the last styled row.
            style_differences = {}
            for coord in sorted(left._cells.keys() | right._cells.keys()):
                a = left._cells.get(coord)
                b = right._cells.get(coord)
                address = (a or b).coordinate
                if (name, address) in targets:
                    continue
                count += 1
                if a is None or b is None:
                    cell = a or b
                    if cell.value is not None or cell.has_style:
                        note(name, address, "cell")
                    continue
                if a.data_type != b.data_type or a.value != b.value:
                    note(name, address, "value_or_type")
                pair = (a.style_id, b.style_id)
                if pair not in style_differences:
                    style_differences[pair] = None
                    if cell_style(a) != cell_style(b):
                        style_differences[pair] = {
                            key: {"before": old, "after": new}
                            for key, old, new in (
                                ("font", a.font.name, b.font.name),
                                ("fontSize", a.font.sz, b.font.sz),
                                ("numberFormat", a.number_format, b.number_format),
                            ) if old != new
                        }
                if style_differences[pair] is not None:
                    note(name, address + ":style", "style", style_differences[pair])
    defaults = any("defaultRowHeight" in d.get("details", {}) for d in changes)
    font = any("font" in d.get("details", {}) for d in changes)
    return {"status": "review_required" if changes else "passed",
            "difference_count": sum(counts.values()), "difference_types": dict(counts),
            "possible_excel_defaults": defaults and font and set(counts) <= {"style", "sheet_format"},
            "sheets": checked, "cells_checked": count, "differences": changes}
