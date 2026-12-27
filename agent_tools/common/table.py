"""Use physical, one-based Excel columns everywhere unless explicitly requested."""
from copy import copy


def cell_style(cell):
    """Compare effective properties, not workbook-local style IDs."""
    return (
        copy(cell.font), copy(cell.fill), copy(cell.border), copy(cell.alignment),
        copy(cell.protection), cell.number_format,
        cell._style.quotePrefix if cell._style else 0,
        cell._style.pivotButton if cell._style else 0,
    )


def header_map(values, context, *, start=1):
    result = {}
    for index, value in enumerate(values, start):
        name = "" if value is None else str(value).strip()
        if not name:
            continue
        if name in result:
            raise ValueError(f"{context}: 重复表头 {name}（列 {result[name]+1-start}、{index+1-start}）")
        result[name] = index
    return result


def headers(sheet):
    return header_map((cell.value for cell in sheet[1]), sheet.title)


def read_frame(path, sheet, *, header_row=1, columns=None, row_range=None):
    """Validate raw headers before pandas can silently suffix duplicate names."""
    import pandas as pd

    with pd.ExcelFile(path) as book:
        labels = book.parse(sheet, header=None, skiprows=header_row - 1, nrows=1,
                            dtype=object, keep_default_na=False)
        if labels.empty:
            raise ValueError(f"{path} / {sheet}: 缺少表头")
        mapping = header_map(labels.iloc[0], f"{path} / {sheet}", start=0)
        if columns and set(columns) - mapping.keys():
            raise ValueError(f"{sheet}: 缺列 {sorted(set(columns) - mapping.keys())}")
        options = {}
        if row_range:
            first, last = row_range
            options.update(skiprows=range(header_row, first - 1), nrows=last - first + 1)
        indices = sorted(mapping[c] for c in columns) if columns else None
        frame = book.parse(sheet, header=header_row - 1, usecols=indices, dtype=object,
                           keep_default_na=False, na_values=[""], **options)
        frame.columns = [str(name).strip() for name in frame.columns]
        return frame
