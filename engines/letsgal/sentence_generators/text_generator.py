"""Generate LetsGal dialogue and narration code."""

from typing import Any, Dict, Optional

from engines.letsgal.generator_base import LetsGalGeneratorBase
from engines.letsgal.formatter import MenuDirective


class TextGenerator(LetsGalGeneratorBase):
    """Emit the code-layer dialogue form ``Name \"Text\"``."""

    param_config = {
        "Name": {"validate_type": "Name"},
        "Text": {},
        "Window": {},
        "Action": {"validate_type": "Action"},
        "Code": {},
        "StartTime": {},
        "HoldTime": {},
    }

    @property
    def category(self) -> str:
        return "Text"

    @property
    def priority(self) -> int:
        return 900

    def can_process(self, data: Dict[str, Any]) -> bool:
        return any(not self.is_empty(data.get(key)) for key in ("Text", "Action", "Code"))

    def process(self, data: Dict[str, Any]) -> Optional[list[str]]:
        if not self.can_process(data):
            return None

        text = data.get("Text", "")
        action = str(data.get("Action", "")).strip()
        if action == "代码" or "Code" in data:
            return [str(data.get("Code", text))]
        if action in ("菜单", "选项", "菜单结束"):
            return [MenuDirective(action, self.quote_text(text))]
        if action == "演出开始":
            return [f"performance begin {self.quote_text(text)}"]
        if action == "演出结束":
            return ["performance end"]
        if action:
            raise ValueError(f"未知 LetsGal Action：{action}")
        timing = [
            f"{key}={self.normalize_number(data[field], field=field)}"
            for field, key in (("StartTime", "at"), ("HoldTime", "hold"))
            if not self.is_empty(data.get(field))
        ]
        line = self.quote_text(text)
        if timing:
            line += " (" + ", ".join(timing) + ")"
        name = data.get("Name")
        if not self.is_empty(name):
            name_text = str(name).strip()
            # Escape hatch for the small set of code-layer commands that do
            # not have a dedicated table column yet.
            if name_text.lower() in {"letsgal", "code"}:
                return [str(text)]
            return [f"{self.token(name_text)} {line}"]
        return [line]
