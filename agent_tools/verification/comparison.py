from __future__ import annotations

import re
from decimal import Decimal
from typing import Any


DECIMAL_TEXT = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _decimal_value(value: Any) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal, str)):
        raise ValueError("numeric comparison requires a finite numeric scalar or decimal string")
    if isinstance(value, str) and DECIMAL_TEXT.fullmatch(value) is None:
        raise ValueError("numeric comparison requires a decimal string without whitespace or expressions")
    number = Decimal(str(value))
    if not number.is_finite():
        raise ValueError("numeric comparison requires a finite value")
    return number


def validate_comparison(expected: Any, comparison: str = "exact") -> None:
    if not isinstance(comparison, str) or comparison not in ("exact", "numeric"):
        raise ValueError(f"Unsupported cell comparison mode: {comparison!r}")
    if comparison == "numeric":
        _decimal_value(expected)


def cell_values_match(actual: Any, expected: Any, comparison: str = "exact") -> bool:
    validate_comparison(expected, comparison)
    if comparison == "numeric":
        try:
            return _decimal_value(actual) == _decimal_value(expected)
        except ValueError:
            return False
    if expected is None:
        return actual in (None, "")
    if isinstance(expected, bool):
        return isinstance(actual, bool) and actual is expected
    if isinstance(expected, str):
        return isinstance(actual, str) and actual == expected
    if isinstance(expected, (int, float)):
        return isinstance(actual, (int, float)) and not isinstance(actual, bool) and float(actual) == float(expected)
    return actual == expected
