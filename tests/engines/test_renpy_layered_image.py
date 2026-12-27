import pandas as pd
import pytest

from core.param_process.param_translator import ParamTranslator
from engines.renpy import create_renpy_processor
from engines.renpy.config import RenpyConfig
from engines.renpy.layered_image import layered_dropdowns
from engines.renpy.sentence_generators.character_generator import CharacterGenerator


@pytest.fixture
def translator(tmp_path):
    t = ParamTranslator(tmp_path / "param.py", tmp_path / "variant.py")
    t.mappings = {
        "Character": {"贝拉": "bella_front"},
        "LayeredImage": {"贝拉·正身": "bella_front", "贝拉·侧身": "bella_side"},
        "LayeredSlot": {
            "bella_front 正常眼": "Eyes", "bella_front 生气": "Eyebrow",
            "bella_front 闭嘴": "Mouth", "bella_front 张嘴": "Mouth",
            "bella_front 汗": "State:汗", "bella_front 阴影": "State:阴影",
            "bella_side 怒": "Face",
        },
        "Command": {"hide": "hide"}, "Transition": {"空": "empty"},
    }
    t.variant_mappings = {"bella_front": {"生气": "正常眼 生气 闭嘴"}, "bella_side": {"生气": "怒"}}
    return t


def test_preset_with_override_through_processor(translator):
    processor = create_renpy_processor(RenpyConfig(), translator)
    row = pd.Series(dict(Character="贝拉", Posture="正身", Emotion="生气",
                         Mouth="张嘴", Eyes=pd.NA, SpriteWith="空", Text="嗯。"))
    assert processor.process_row(row) == ['show bella_front 正常眼 生气 张嘴', '"嗯。"']
    assert processor.process_row(pd.Series(dict(Character="贝拉", Posture="侧身", Emotion="生气"))) == [
        "show bella_side 怒 with dissolve"
    ]


def test_partial_change_and_hide(translator):
    g = CharacterGenerator(translator, RenpyConfig())
    assert not g.process({})
    assert g.process({"Character": "贝拉", "Mouth": "闭嘴"}) == ["show bella_front 闭嘴 with dissolve"]
    assert g.process({"Character": "贝拉", "State": "汗 -阴影"}) == ["show bella_front 汗 -阴影 with dissolve"]
    assert g.process({"Character": "贝拉", "SpriteCommand": "hide", "Emotion": "生气"}) == [
        "hide bella_front with dissolve"
    ]


def test_lists_are_scoped_to_the_pose(translator):
    lists = layered_dropdowns(translator.mappings, translator.variant_mappings)
    assert lists["LI_贝拉_Posture"] == ["正身", "侧身"]
    assert lists["LI_贝拉_侧身_Emotion"] == ["生气"]
    assert lists["LI_贝拉_正身_Mouth"] == ["闭嘴", "张嘴"]
    assert "LI_贝拉_侧身_Mouth" not in lists
    assert "LI_贝拉_侧身_Face" not in lists


@pytest.mark.parametrize("params", [
    {"Posture": "背身"}, {"Posture": "侧身", "Mouth": "闭嘴"},
    {"Eyes": "生气"}, {"Emotion": "未知"}, {"Mouth": "闭嘴 张嘴"}, {"Atr1": "闭嘴"},
])
def test_wrong_pose_or_part_is_rejected(translator, params):
    with pytest.raises(ValueError):
        CharacterGenerator(translator, RenpyConfig()).process({"Character": "贝拉", **params})


def test_legacy_and_non_character_sprite(translator):
    g = CharacterGenerator(translator, RenpyConfig())
    assert g.process({"Sprite": "filter", "Atr1": "dark"}) == ["show filter dark with dissolve"]
    del translator.mappings["LayeredImage"]
    assert g.process({"Character": "贝拉", "Variant": "A", "Atr1": "B"}) == [
        "show bella_front A B with dissolve"
    ]
