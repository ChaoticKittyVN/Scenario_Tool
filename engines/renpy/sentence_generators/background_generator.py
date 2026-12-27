"""
Ren'Py Background Generator
生成背景和事件相关命令
"""
from core.base_sentence_generator import BaseSentenceGenerator


class BackgroundGenerator(BaseSentenceGenerator):
    """背景生成器"""

    # 背景资源配置
    resource_config = {
        "resource_type": "Background",
        "resource_category": "图片",
        "main_param": "Background",
        "part_params": [],
        "separator": " ",
        "folder": "images/Background/"
    }

    # 事件CG资源配置
    resource_config_event = {
        "resource_type": "Event",
        "resource_category": "图片",
        "main_param": "Event",
        "part_params": ["EventVariant"],
        "separator": " ",
        "folder": "images/Event/"
    }

    param_config = {
        "Command": {
            "translate_type": "Command",
            "default": "show"
        },
        "Background": {
            "translate_type": "Background",
        },
        "Event": {
            "translate_type": "Event",
        },
        "EventVariant": {},
        "At": {
            "translate_type": "BackTransform",
            "format": " at {value}"
        },
        "AtAtr": {
            "format": "({value})"
        },
        "Onlayer": {
            "translate_type": "Layer",
            "format": " onlayer {value}"
        },
        "With": {
            "translate_type": "Transition",
            "format": " with {value}",
            "default": "dissolve",
        },
        "WithAtr": {
            "format": "({value})"
        },
        "ATLType": {},
        "TransScene": {},
        "TransSub": {},

    }

    @property
    def category(self):
        return "Background"

    @property
    def priority(self) -> int:
        return 200

    def process(self, data):
        """
        构建场景命令

        Args:
            data: 参数字典

        Returns:
            List[str]: 生成的背景命令
        """
        if not self.can_process(data):
            return None

        data = self.do_translate(data)
        lines = []

        if self.exists_param("TransScene", data) and self.get_value("TransScene", data) not in ["转场组件", "转黑", "转白"] and self.get_value("TransSub", data) not in ["结束", "过渡", "开场"]:
            lines.append("window hide")

        if self.exists_param("Background", data) or self.exists_param("Event", data):
            background = self.get_value("Background", data)
            event = self.get_value("Event", data)

            # 构建场景命令
            command = self.get_value("Command", data, use_default=True) + " "
            if self.get_value("TransScene", data) in ("新场景", "立绘转场"):
                command = "scene "

            image = background or event

            # 添加事件属性（差分）
            variant = self.get_value("EventVariant", data)
            if variant:
                image += f" {variant}"

            # 添加位置
            at = self.get_sentence("At", data)

            if self.exists_param("AtAtr", data):
                at += self.get_sentence("AtAtr", data)

            # 添加图层
            onlayer = self.get_sentence("Onlayer", data)

            # 添加过渡效果
            transition = self.get_value("With", data)
            if transition != "empty" and not self.exists_param("TransScene", data):
                transition = self.get_sentence("With", data, use_default=True)
                with_atr = self.get_sentence("WithAtr", data, use_default=True)
                if with_atr:
                    transition += with_atr
            else:
                transition = ""

            # 构建最终命令
            line = f"{command}{image}{at}{onlayer}{transition}"

            if self.exists_param("ATLType", data):
                line = f"{line}:"

            lines.append(line)

        return lines
