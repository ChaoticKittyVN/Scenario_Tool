"""Build native Studio 4 blocks directly from named Excel fields."""
from decimal import Decimal, InvalidOperation

from .generator_base import LetsGalGeneratorBase as Base

TRANSITIONS = """cover crossfade fade-to-black wipe slide blinds rotate iris checkerboard
pixel-dissolve random-dissolve radial-wipe barn-door diagonal-wipe zoom-fade blur-dissolve
mosaic glitch page-turn fade-to-white cut""".split()


def number(value, signed=False):
    try:
        n = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(f"不是有效数字：{value}") from exc
    if not n.is_finite() or (not signed and n < 0):
        raise ValueError(f"数值超出范围：{value}")
    return n


def ms(value):
    text = str(value).strip().lower()
    if text.endswith("ms"):
        return round(number(text[:-2]))
    return round(number(text.removesuffix("s")) * 1000)


def boolean(value, default=False):
    return Base.normalize_bool(value, default=default)


def flag(value, default=False):
    return str(boolean(value, default)).lower()


def block(kind, content=None, **props):
    result = {"type": kind, "props": {"disabled": False, **props}}
    if content is not None:
        result["content"] = [{"type": "text", "text": content, "styles": {}}]
    return result


class BlockFactory:
    """One instance per main fragment. Time values in the sheet are seconds."""

    def __init__(self, config, resources):
        self.config = config
        self.resources = resources
        self.on_stage = set()
        self.sounds = {}
        self.segment = False
        self.options = None

    def scene(self, row):
        if "Background" in row and "Event" in row:
            raise ValueError("Background、Event 不能同填")
        key = "Event" if "Event" in row else "Background"
        name = row[key]
        if row.get("EventVariant"):
            name += " " + row["EventVariant"]
        scene = self.resources.entity(key, name)
        effect = row.get("With") or self.config.default_transition or "cover"
        effect = self.resources.mapped("With", effect)
        effect = {"渐变": "crossfade", "溶解": "crossfade", "dissolve": "crossfade",
                  "fade": "crossfade", "淡入淡出": "crossfade", "无": "cut", "切换": "cut"}.get(effect, effect)
        if effect not in TRANSITIONS:
            raise ValueError(f"不支持的场景转场：{effect}")
        duration = row.get("WithAtr") or self.config.default_transition_duration or "0.5"
        return block("scene", sceneId=scene["id"], sceneName=scene["name"],
                     autoAddToGallery=flag(key == "Event"), transitionMode=effect,
                     transitionDuration=str(ms(str(duration).strip("()"))),
                     waitForComplete=flag(row.get("WithWait"), self.config.default_transition_wait))

    def sound(self, row, field):
        kind = {"Music": "BGM", "Sound": "SE", "Ambience": "SE", "Voice": "VOCAL"}[field]
        value = row[field]
        fade = str(ms(row["AudioFade"])) if "AudioFade" in row else ""
        if self.resources.mapped(field, value) in ("停止", "关闭", "stop"):
            target = self.sounds.pop(field, "")
            if field == "Ambience" and not target:
                raise ValueError("当前片段没有可停止的环境音，不能误停其他 SE")
            return block("stopSound", action="stop", soundType=kind, soundId=target, fadeDuration=fade)
        path, sound_id = self.resources.audio(field, value)
        self.sounds[field] = sound_id
        volume = number(row.get("Volume", "100").removesuffix("%"))
        if volume > 100:
            raise ValueError("Volume 应在 0–100 之间")
        loop = getattr(self.config, field.lower() + "_loop", False)
        return block("sound", soundType=kind, soundId=sound_id, uri=path,
                     loop=flag(row.get(field + "Loop", row.get("AudioLoop")), loop),
                     volume=str(volume), fadeDuration=fade)

    def character(self, row):
        actor = self.resources.entity("Character", row.get("Character") or row["Sprite"])
        key = actor["id"]
        cmd = row.get("CharacterCommand") or row.get("SpriteCommand") or "显示"
        cmd = self.resources.mapped("CharacterCommand", cmd)
        props = dict(characterId=key, characterName=actor["name"])
        if cmd in ("隐藏", "退场", "hide", "removeCharacter"):
            self.on_stage.discard(key)
            return block("removeCharacter", **props)
        if cmd not in ("显示", "登场", "show", "showCharacter", "更新", "updateCharacter"):
            raise ValueError(f"未知立绘操作：{cmd}")
        update = cmd in ("更新", "updateCharacter") or (key in self.on_stage and cmd not in ("登场", "showCharacter"))
        self.on_stage.add(key)
        props["expression"] = self.resources.expression(actor, row.get("Variant"))
        position = row.get("Position") or row.get("SpriteAt")
        props["position"] = Base.normalize_position(self.resources.mapped("Position", position) if position else "")
        if props["position"] not in ("", "left", "center-left", "center", "center-right", "right"):
            raise ValueError(f"不支持的 Position：{props['position']}")
        if "SpriteWithAtr" in row:
            props["placementTransitionDuration" if update else "motionDuration"] = ms(row["SpriteWithAtr"])
        if "SpriteWithWait" in row:
            props["placementTransitionBlocking" if update else "motionWait"] = boolean(row["SpriteWithWait"])
        return block("updateCharacter" if update else "showCharacter", **props)

    @staticmethod
    def camera(row):
        reset = row.get("Camera", "").lower() in ("reset", "恢复镜头")
        props = dict(duration=str(ms(row.get("CameraTime") or row.get("CameraDuration") or (0 if reset else 1))),
                     easing=row.get("CameraEasing", "easeInOut" if reset else "linear"),
                     waitForComplete=flag(row.get("CameraWait"), True))
        if reset:
            return block("resetCamera", resetMode="animated" if props["duration"] != "0" else "instant", **props)
        fields = {}
        for col, key in (("Zoom", "zoom"), ("OffsetX", "offsetX"), ("OffsetY", "offsetY")):
            if col in row:
                fields[key] = str(number(row[col], signed=key != "zoom"))
        if not fields:
            raise ValueError("镜头移动至少填写 Zoom、OffsetX 或 OffsetY")
        return block("camera", **fields, **props, targets="scene,characters", tweenFields=",".join(fields))

    def action(self, action, text):
        if action == "演出开始" and not self.segment:
            self.segment = True
            return block("performanceStart", name=text)
        if action == "演出结束" and self.segment:
            self.segment = False
            return block("performanceEnd")
        if not self.segment:
            if action == "菜单" and self.options is None:
                self.options = 0
                self.branch = (self.on_stage.copy(), self.sounds.copy())
                return block("choiceStart", title=text, choiceMode="default")
            if action == "选项" and self.options is not None and text:
                self.options += 1
                self.on_stage, self.sounds = (item.copy() for item in self.branch)
                return block("choiceOption", text=text)
            if action == "菜单结束" and self.options:
                self.options = None
                self.on_stage.clear()
                self.sounds.clear()
                return block("choiceEnd")
        raise ValueError(f"不支持或未配对的 Action：{action}")

    def generate(self, row):
        text = row.get("Text", "")
        if row.get("Code") or row.get("Name", "").lower() in ("code", "letsgal"):
            raise ValueError("原生 JSON 不执行代码行；请改成参数列或改用 text 模式")
        if row.get("Action"):
            extra = row.keys() - {"Index", "Ignore", "Note", "Done", "Action", "Text"}
            if extra:
                raise ValueError(f"Action 请独占一行，另行填写 {sorted(extra)}")
            action = self.resources.mapped("Action", row["Action"])
            if text and action in ("菜单结束", "演出结束"):
                raise ValueError("结束行不能填写正文")
            if self.options == 0 and action != "选项":
                raise ValueError("菜单后请先填选项")
            yield self.action(action, text)
            return
        if self.options == 0 and row.keys() - {"Index", "Ignore", "Note", "Done"}:
            raise ValueError("菜单后请先填选项")
        if not text and ("StartTime" in row or "HoldTime" in row or "Name" in row):
            raise ValueError("Name、StartTime、HoldTime 需要正文")
        for required, params in (
            ("Character Sprite", "Variant Position SpriteAt CharacterCommand SpriteCommand SpriteWithAtr SpriteWithWait"),
            ("Event", "EventVariant"),
            ("Background Event", "With WithAtr WithWait"),
            ("Camera Zoom OffsetX OffsetY", "CameraEasing CameraWait"),
            ("Music Sound Ambience" if text else "Music Sound Ambience Voice", "Volume AudioFade AudioLoop"),
        ):
            dangling = row.keys() & set(params.split())
            if dangling and not row.keys() & set(required.split()):
                raise ValueError(f"{sorted(dangling)} 缺少对应指令：{required}")
        for channel in ("Music", "Sound", "Ambience", "Voice"):
            if channel + "Loop" in row and (channel not in row or (channel == "Voice" and text)):
                raise ValueError(f"{channel}Loop 需要独立播放指令")
        if "Background" in row or "Event" in row:
            yield self.scene(row)
        for channel in ("Music", "Ambience", "Sound"):
            if channel in row:
                yield self.sound(row, channel)
        if row.keys() & {"Camera", "OffsetX", "OffsetY", "Zoom", "CameraTime", "CameraDuration"}:
            yield self.camera(row)
        if "Character" in row or "Sprite" in row:
            yield self.character(row)
        if "Pause" in row:
            value = row["Pause"]
            click = value.lower() in ("hard", "click", "input", "点击", "等待点击")
            if click and self.segment:
                raise ValueError("演出段内不能等待点击")
            yield block("wait", duration=1000 if click else ms(value), waitForInput=click)
        if "Voice" in row and not text:
            yield self.sound(row, "Voice")
        if not text:
            return
        props = {}
        if "Name" in row:
            actor = self.resources.entity("Name", row["Name"])
            props.update(characterId=actor["id"], characterName=actor["name"],
                         showCharacter=False, keepCharacter=False, isFirst=True, isLast=True)
        if "Voice" in row:
            _, props["voiceHash"] = self.resources.audio("Voice", row["Voice"])
        for field, prop in (("StartTime", "segmentStart"), ("HoldTime", "segmentHold")):
            if field in row:
                if not self.segment:
                    raise ValueError(f"{field} 只适用于演出段内")
                props[prop] = ms(row[field])
        if "HoldTime" in row:
            props["segmentHoldAuto"] = False
        yield block("dialogue" if "Name" in row else "narration", text, **props)
