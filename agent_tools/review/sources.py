"""Optional read-only helpers for a project's local plan builder (requires openpyxl)."""
from pathlib import Path

from ..common.table import header_map


def records(book, sheet, *, header=1, required=()):
    """Preserve physical Excel coordinates. Do not infer deleted rows or scene state."""
    cols = None
    for n, values in enumerate(book[sheet].iter_rows(min_row=header, values_only=True), header):
        if cols is None:
            columns = header_map(values, sheet, start=0)
            cols = [str(v).strip() if v is not None else "" for v in values]
            missing = set(required) - columns.keys()
            if missing:
                raise ValueError(f"{sheet}: 缺列 {missing}")
            continue
        row = {k: v for k, v in zip(cols, values) if k and v is not None}
        if row:
            yield n, row
    if cols is None:
        raise ValueError(f"{sheet}: 缺少表头")


def sheets(files, wanted, **kwargs):
    """Collect explicitly requested, uniquely named sheets across local workbooks."""
    import openpyxl
    found = {}
    for file in files:
        book = openpyxl.load_workbook(file, read_only=True, data_only=False)
        try:
            for sheet in book.sheetnames:
                if sheet not in wanted:
                    continue
                if sheet in found:
                    raise ValueError(f"{sheet}: 工作表跨文件重名，请分开读取")
                found[sheet] = dict(records(book, sheet, **kwargs))
        finally:
            book.close()
    if set(wanted) != set(found):
        raise ValueError(f"未找到工作表: {set(wanted) - set(found)}")
    return found


def face(images, key, *, actor, label, file, note="", sprite=None):
    """Register a resolved mapping; reject ID collisions and missing runtime assets."""
    for path in (file, sprite):
        if path is not None and not Path(path).is_file():
            raise FileNotFoundError(path)
    record = dict(actor=actor, label=label, file=str(Path(file).resolve()), note=note)
    if images.setdefault(key, record) != record:
        raise ValueError(f"{key}: 差分 ID 与原有角色或图片冲突")
    return key
