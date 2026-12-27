from core.base_sentence_generator import BaseSentenceGenerator


class EffectGenerator(BaseSentenceGenerator):
    param_config = {
        "PackedEffect": {
            "translate_type": "PackedEffect"
        },

        "Effect": {
            "translate_type": "Effect"
        },

        "EffectId": {
            "translate_type": "Id",
        },

        "EffectAtr1": {
        },

        "EffectAtr2": {
        },

        "Power": {
            "format": " power:{value}"
        },

        "EffectTime": {
            "format": " time:{value}",
            "default": "1"
        },
        "EffectWait": {
            "format": " wait:{value}",
        },
        "Transition": {},
        "TransBack": {},
    }
    @property
    def category(self):
        return "Effect"

    @property
    def priority(self) -> int:
        return 125

    def process(self, data):
        if not self.can_process(data):
            return
        
        data = self.do_translate(data)

        lines = []

        command = ""

        trans = self.get_value("TransBack", data)
        if trans in ["block", "trans"] or self.exists_param("Transition", data):
            command += "    "

        if self.exists_param("PackedEffect", data):
            packed_effect = self.get_value("PackedEffect", data)
            return [f"{command}{packed_effect}"]

        if self.exists_param("Effect", data):
            effect = self.get_value("Effect", data)
            id_ = self.get_value("EffectId", data)

            time = self.get_sentence("EffectTime", data)
            wait = self.get_sentence("EffectWait", data).lower()
            match effect:
                case "blur":
                    power = self.get_sentence("Power", data)
                    line = f"{command}@blur {id_}{power}{wait}{time}"
                case "shake":
                    power = self.get_sentence("Power", data)
                    count = f" count:{self.get_value('EffectAtr1', data)}"
                    line = f"{command}@shake {id_}{power}{count}{wait}{time}"
                case _:
                    line = ""

            lines.append(line)

        return lines


class ScreenEffectGenerator(BaseSentenceGenerator):
    """屏幕特效生成器：原样输出整条预置特效命令"""

    param_config = {
        "ScreenEffect": {
            "translate_type": "PackedEffect",
        },
    }

    @property
    def category(self):
        return "ScreenEffect"

    @property
    def priority(self) -> int:
        # 在背景/立绘相关命令之后输出
        return 400

    def process(self, data):
        if not self.exists_param("ScreenEffect", data):
            return []

        translated = self.do_translate(data)
        return [self.get_value("ScreenEffect", translated)]
