from __future__ import annotations

from typing import Any


def validate_sheet_name(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Worksheet name must be a nonempty string")
    if len(value.encode("utf-16-le")) // 2 > 31:
        raise ValueError("Worksheet name exceeds 31 UTF-16 code units")
    if any(character in value for character in "[]:*?/\\"):
        raise ValueError(f"Invalid worksheet name: {value!r}")
    if value.startswith("'") or value.endswith("'") or any(ord(character) < 32 for character in value):
        raise ValueError(f"Invalid worksheet name: {value!r}")
    return value


def rename_sheet_in_names(names: list[str], operation: dict[str, Any]) -> None:
    source = validate_sheet_name(operation.get("sheet"))
    destination = validate_sheet_name(operation.get("new"))
    source_index = next(
        (index for index, name in enumerate(names) if name.casefold() == source.casefold()), None
    )
    if source_index is None:
        raise ValueError(f"Worksheet not found: {source}")
    if any(
        index != source_index and name.casefold() == destination.casefold()
        for index, name in enumerate(names)
    ):
        raise ValueError(f"Destination worksheet already exists: {destination}")
    names[source_index] = destination


def preflight_sheet_operations(names: list[str], operations: list[dict[str, Any]]) -> None:
    projected = list(names)
    for operation in operations:
        if operation.get("op") == "rename_sheet":
            rename_sheet_in_names(projected, operation)
        elif operation.get("op") == "ensure_sheet":
            name = validate_sheet_name(operation.get("sheet"))
            if not any(existing.casefold() == name.casefold() for existing in projected):
                projected.append(name)
        elif operation.get("sheet") not in projected:
            raise ValueError(f"Worksheet not found: {operation.get('sheet')}")


def final_sheet_operations(operations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    resolved = []
    for index, operation in enumerate(operations):
        if operation.get("op") == "rename_sheet":
            continue
        final = dict(operation)
        if "sheet" in final:
            name = str(final["sheet"])
            for following in operations[index + 1:]:
                if following.get("op") == "rename_sheet" and name.casefold() == str(following["sheet"]).casefold():
                    name = str(following["new"])
            final["sheet"] = name
        resolved.append(final)
    return resolved


def expected_patch_cells(operations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cells = {}
    for operation in final_sheet_operations(operations):
        if operation.get("op") in {"set_cell", "clear_cell"}:
            sheet = str(operation["sheet"])
            address = str(operation["cell"])
            cells[(sheet.casefold(), address.casefold())] = {
                "sheet": sheet,
                "cell": address,
                "expected": None if operation["op"] == "clear_cell" else operation.get("value"),
                "comparison": operation.get("comparison", "exact"),
            }
    return list(cells.values())
