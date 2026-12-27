import pytest

from core.param_process.param_translator import ParamTranslator
from engines.renpy.config import RenpyConfig
from engines.renpy.sentence_generators.transition_generator import TransitionGenerator


@pytest.mark.parametrize("effect", ["hpunch", "vpunch", "move"])
def test_builtin_transition_does_not_receive_duration(tmp_path, effect):
    translator = ParamTranslator(tmp_path / "param.py", tmp_path / "variant.py")
    translator.mappings = {
        "Transition": {"效果": effect},
        "TransScene": {"局部转场": "局部转场"},
    }
    generator = TransitionGenerator(translator, RenpyConfig())
    assert generator.process({"TransWith": "效果", "TransWithAtr": "2"}) == [f"with {effect}"]
    assert generator.process({"TransWith": "效果", "TransScene": "局部转场"}) == [f"with {effect}"]
