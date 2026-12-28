"""Formatter for LetsGal Studio's Ren'Py-style code view."""

from typing import Any, List, NamedTuple

from core.scenario_output.base import IFormatter


class MenuDirective(NamedTuple):
    action: str
    title: str


class LetsgalFormatter(IFormatter):
    """Keep generated code lines intact and avoid Ren'Py indentation."""

    def format(self, structured_data: dict) -> Any:
        return structured_data

    def format_output(self, data: Any, engine_config: Any) -> List[str]:
        if not isinstance(data, list):
            return []
        lines = []
        indent = ""
        for line in data:
            if isinstance(line, MenuDirective):
                if line.action == "菜单":
                    lines.append(f"menu {line.title}:")
                    indent = "    "
                elif line.action == "选项":
                    lines.append(f"    {line.title}:")
                    indent = "        "
                else:
                    indent = ""
            else:
                lines.extend(indent + part for part in str(line).split("\n"))
        return lines

    def get_format_type(self) -> str:
        return "text"

    def get_engine_type(self) -> str:
        return "letsgal"
