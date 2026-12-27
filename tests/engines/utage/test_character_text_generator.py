from engines.utage.sentence_generators.character_text_generator import CharacterTextGenerator
from engines.utage.config import UtageConfig


class StubTranslator:
    def translate(self, param_type, value):
        if param_type == "CharacterCommand" and value == "不显示":
            return ""
        return value

    def has_mapping(self, param_type, value):
        return False


def test_hold_command_skips_character_text_generator():
    generator = CharacterTextGenerator(StubTranslator(), UtageConfig())

    result = generator.process(
        {
            "CharacterCommand": "暂存",
            "Character": "角色",
            "Name": "角色",
            "Text": "这一行暂时不生成。",
            "Voice": "voice_001",
        }
    )

    assert result is None


def test_no_display_skips_character_visual_processing():
    generator = CharacterTextGenerator(StubTranslator(), UtageConfig())

    result = generator.process(
        {
            "CharacterCommand": "不显示",
            "Character": "角色",
            "Variant": "微笑",
            "CharacterLayer": "左",
            "CharacterX": "800",
            "CharacterY": "20",
            "CharacterFade": "1.5",
            "Name": "角色",
            "Text": "不显示立绘。",
            "Voice": "voice_002",
        }
    )

    assert result == [
        {
            "Arg1": "角色",
            "Arg2": "<Off>",
            "Voice": "voice_002",
            "Text": "不显示立绘。",
        }
    ]


def test_no_display_without_text_emits_nothing():
    generator = CharacterTextGenerator(StubTranslator(), UtageConfig())

    result = generator.process(
        {
            "CharacterCommand": "不显示",
            "Character": "角色",
            "Variant": "微笑",
        }
    )

    assert result is None
