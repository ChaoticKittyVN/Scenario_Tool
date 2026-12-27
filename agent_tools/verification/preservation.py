"""Check saved cells and layout outside the scope of an approved edit."""
from contextlib import closing

from openpyxl import load_workbook
from openpyxl.styles.styleable import StyleableObject

from ..common.table import cell_style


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
    checked = []
    count = 0

    def note(sheet, location):
        if len(changes) < 12:
            changes.append({"sheet": sheet, "location": location})

    with closing(load_workbook(before, keep_links=False)) as original, \
            closing(load_workbook(after, keep_links=False)) as saved:
        for left in original.worksheets:
            name = left.title
            if name in structural:
                continue  # structural operations have their own projected checks
            checked.append(name)
            if name not in saved.sheetnames:
                note(name, "missing_sheet")
                continue
            right = saved[name]
            if left.sheet_format != right.sheet_format:
                note(name, "sheet_format")
            for attr in ("row_dimensions", "column_dimensions"):
                if _dimensions(left, getattr(left, attr)) != _dimensions(right, getattr(right, attr)):
                    note(name, attr)
            if left.merged_cells != right.merged_cells:
                note(name, "merged_cells")
            # Sparse traversal avoids materializing a rectangle out to the last styled row.
            matched_styles = set()
            for coord in left._cells.keys() | right._cells.keys():
                a = left._cells.get(coord)
                b = right._cells.get(coord)
                address = (a or b).coordinate
                if (name, address) in targets:
                    continue
                count += 1
                if a is None or b is None:
                    cell = a or b
                    if cell.value is not None or cell.has_style:
                        note(name, address)
                    continue
                if a.data_type != b.data_type or a.value != b.value:
                    note(name, address)
                pair = (a.style_id, b.style_id)
                if pair not in matched_styles:
                    if cell_style(a) != cell_style(b):
                        note(name, address + ":style")
                    else:
                        matched_styles.add(pair)
    return {"status": "review_required" if changes else "passed",
            "sheets": checked, "cells_checked": count, "differences": changes}
