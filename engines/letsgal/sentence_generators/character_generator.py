"""Generate LetsGal ``show`` and ``hide`` character code."""

from typing import Any, Dict, Optional
import logging

from engines.letsgal.generator_base import LetsGalGeneratorBase


class CharacterGenerator(LetsGalGeneratorBase):
    """Use repeated ``show`` lines for both initial display and updates."""

    resource_config = {
        "resource_type": "Character",
        "resource_category": "图片",
        "main_param": "Character",
        "part_params": ["Variant", "Atr1", "Atr2", "Atr3"],
        "separator": " ",
        "folder": "Characters/",
    }

    param_config = {
        "SpriteCommand": {},
        "CharacterCommand": {"validate_type": "CharacterCommand"},
        "Character": {"validate_type": "Character"},
        "Sprite": {},
        "Variant": {"validate_type": "Variant"},
        "Atr1": {},
        "Atr2": {},
        "Atr3": {},
        "SpriteAt": {},
        "SpriteOnlayer": {},
        "SpriteWith": {},
        "SpriteWithAtr": {},
        "SpriteWithWait": {},
        "Position": {"validate_type": "Position"},
    }

    _SHOW_ALIASES = {
        "show",
        "display",
        "showcharacter",
        "显示",
        "登场",
    }
    _HIDE_ALIASES = {
        "hide",
        "remove",
        "removecharacter",
        "隐藏",
        "退场",
    }

    @property
    def category(self) -> str:
        return "Character"

    @property
    def priority(self) -> int:
        return 250

    def can_process(self, data: Dict[str, Any]) -> bool:
        return any(
            not self.is_empty(data.get(name)) for name in ("Character", "Sprite")
        )

    def _command(self, value: Any) -> str:
        if self.is_empty(value):
            return "show"
        command = str(value).strip().lower()
        if command in self._SHOW_ALIASES:
            return "show"
        if command in self._HIDE_ALIASES:
            return "hide"
        raise ValueError("SpriteCommand 只能是 show/显示 或 hide/隐藏")

    def process(self, data: Dict[str, Any]) -> Optional[list[str]]:
        if not self.can_process(data):
            return None

        character = self.first_value(data, ("Character", "Sprite"))
        command = self._command(
            self.first_value(data, ("SpriteCommand", "CharacterCommand"))
        )
        unsupported = ("SpriteWith", "SpriteWithWait", "SpriteWithAtr", "SpriteOnlayer", "Atr1", "Atr2", "Atr3")
        ignored = [key for key in unsupported if not self.is_empty(data.get(key))]
        if ignored:
            logging.getLogger("scenario_tool").warning("Studio 4 立绘简写不支持以下列，未输出：%s", ignored)
        if command == "hide":
            return [f"hide {self.token(character)}"]

        tokens = ["show", self.token(character)]
        variant = self.first_value(data, ("Variant",))
        if not self.is_empty(variant):
            tokens.append(self.token(variant))

        position = self.first_value(data, ("Position", "SpriteAt"))
        if not self.is_empty(position):
            tokens.extend(["at", self.normalize_position(position)])

        return [" ".join(tokens)]
