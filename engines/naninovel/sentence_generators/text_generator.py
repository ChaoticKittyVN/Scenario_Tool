"""
Naninovel Text Generator
生成文本和对话命令
"""
from core.base_sentence_generator import BaseSentenceGenerator
from core.constants import WindowMode, SpecialName


class TextGenerator(BaseSentenceGenerator):
    """文本生成器"""

    param_config = {
        "Name": {
            "validate_type": "Name"
        },
        "Text": {},
        "AsName" : {
            "format": "[< as:{value}]"
        },

        "Printer": {
            "validate_type": "Printer"
        },
        "PrinterState": {
            "validate_type": "PrinterState"
        },
        "PrinterPos": {"format": " pos:{value}"},
        "Transition": {},
        "TransitionSub": {}
    }

    SPECIAL_NAME_VALUES = {member.value for member in SpecialName}

    @property
    def category(self):
        return "Text"

    @property
    def priority(self) -> int:
        return 900

    def process(self, data):
        """
        处理文本参数

        Args:
            data: 参数字典

        Returns:
            List[str]: 生成的文本命令
        """
        if not self.can_process(data):
            return None

        character_name = self.get_value("Name", data)
        text = self.get_value("Text", data)
        printer = self.get_value("Printer", data)
        printer_state = self.get_value("PrinterState", data)

        transition = self.get_value("Transition", data)
        transition_sub = self.get_value("TransitionSub", data)
    
        lines = []
        # 处理打印机设置

        printer_show = "@printer"

        if printer_state != WindowMode.HIDE.value:
            if printer_state in [WindowMode.SHOW.value, WindowMode.SHOW_AND_HIDE.value] or printer or (transition in ["局部转场", "新场景", "立绘转场"] and transition_sub not in ["过渡", "开始"]):
                if printer:
                    printer = self.translator.translate('Printer', printer)
                    printer_show += f" {printer}"

                printer_pos = self.get_sentence("PrinterPos", data)
                if printer_pos:
                    printer_show += printer_pos
                lines.append(printer_show)             
            else:
                pass

        # 处理对话文本
        if character_name:
            if character_name in self.SPECIAL_NAME_VALUES:
                if character_name == SpecialName.NANINOVEL_COMMAND.value:
                    # 直接输入 Naninovel 命令
                    lines.append(text)
                elif character_name == SpecialName.LABEL_COMMAND.value:
                    lines.append(f"# {text}")
                elif character_name == SpecialName.JUMP_COMMAND.value:
                    lines.append(f"@goto {text}")
                else:
                    raise ValueError(f"不支持的特殊说话者：{character_name}。")
            elif self.exists_param("AsName", data): 
                if self.get_value("AsName", data) in ["无头像"]:
                    as_name = self.get_value("AsName", data)
                    lines.append(f"{as_name}: {text}[< as:{character_name}]")
                else:
                    as_name = self.get_sentence("AsName", data)
                    lines.append(f"{character_name}: {text}{as_name}")

            else:
                # character_name = self.translator.translate("Name", character_name)
                lines.append(f'{character_name}: {text}')
        else:
            if text:
                lines.append(text)

        if printer_state in [WindowMode.HIDE.value, WindowMode.SHOW_AND_HIDE.value]:
            lines.append("@hidePrinter wait:true")

        return lines
