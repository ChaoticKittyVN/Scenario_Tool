"""Replace only main.blocks in saved chapter templates, never in the live project."""
from copy import deepcopy
import logging
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from core.scenario_output import OutputFormat

from .block_factory import BlockFactory
from .resources import Resources, load

logger = logging.getLogger("scenario_tool")
TEXT_TYPES = {"dialogue", "narration", "choiceOption"}
COMMAND_TYPES = set("""
    scene sound stopSound showCharacter updateCharacter removeCharacter camera resetCamera
    wait performanceStart performanceEnd choiceStart choiceEnd
""".split())
SUPPORTED = set("""
    Index Ignore Note Done Name Text Action Code Background Event EventVariant With WithAtr WithWait
    Character Sprite CharacterCommand SpriteCommand Variant Position SpriteAt SpriteWithAtr SpriteWithWait
    Pause Camera OffsetX OffsetY Zoom CameraTime CameraDuration CameraEasing CameraWait StartTime HoldTime
    Music Sound Ambience Voice Volume AudioFade AudioLoop MusicLoop SoundLoop AmbienceLoop VoiceLoop
""".split())


def register(ids, key, where):
    if not isinstance(key, str) or not key.strip() or len(key) > 200:
        raise ValueError(f"{where}：Block ID 为空或超过 200 字符")
    if key in ids:
        raise ValueError(f"Block ID 重复：{key}（{ids[key]}；{where}）")
    ids[key] = where


def text_key(block):
    props = block.get("props", {})
    if block["type"] == "choiceOption":
        return block["type"], None, props.get("text")
    content = block.get("content", [])
    if len(content) != 1 or not isinstance(content[0], dict) or content[0].get("type") != "text":
        raise ValueError(f"{block['id']}：原块含复杂行内格式，不能自动覆盖")
    return block["type"], props.get("characterId"), content[0].get("text")


def merge_text(old, new, where):
    """Keep Studio-owned settings for stable text identities only."""
    if old["type"] != new["type"]:
        raise ValueError(f"{where}：旧文本类型变化，请先核对 Index")
    old_props = old.get("props", {})
    props = new["props"]
    if new["type"] == "dialogue" and old_props.get("characterId") != props["characterId"]:
        raise ValueError(f"{where}：原说话人变化，请先核对 Index 和配音")
    if "content" in new:
        content = old.get("content", [])
        text = new["content"][0]["text"]
        if text != content[0].get("text"):
            logger.warning("%s 正文已变化，需复核翻译与配音", where)
        new["content"] = [{**content[0], "text": text}]
    elif old_props.get("text") != props.get("text"):
        logger.warning("%s 选项已变化，需复核翻译", where)
    # Omitted timing belongs to the sheet; voice, expression, and manual
    # presentation belong to Studio unless explicitly supplied by the sheet.
    combined = dict(old_props)
    for key in ("segmentStart", "segmentHold", "segmentHoldAuto"):
        combined.pop(key, None)
    for key in ("isFirst", "isLast", "keepCharacter", "showCharacter"):
        if key in combined:
            props.pop(key, None)
    return {**old, **new, "props": {**combined, **props}}


def build_main(factory, sheet, rows, old_blocks, ids, *, output_start=None):
    prefix = sheet + "_"
    cmd = prefix + "cmd_"
    previous = {}
    for b in old_blocks:
        uid = b.get("id", "")
        if b["type"] in TEXT_TYPES and uid.startswith(prefix) and not uid.startswith(cmd):
            previous[uid] = b
        elif not re.fullmatch(re.escape(cmd) + r"[0-9]{4,}", uid) or b["type"] not in COMMAND_TYPES:
            raise ValueError(f"{sheet}/main 含非表格管理的旧块 {uid}，请先使用空章节或人工迁移")
    output = []
    counter = 0
    for position, (_, values) in enumerate(rows.iterrows(), 2):
        row = {key: str(value) for key, value in values.items() if value is not None and str(value) != ""}
        index = row.get("Index", "").strip()
        row_number = int(row.pop("_excel_row", position))
        where = f"{sheet} 第 {row_number} 行 Index={index or '空'}"
        try:
            extra = row.keys() - SUPPORTED
            if extra:
                raise ValueError(f"暂不支持非空列 {sorted(extra)}")
            warming = output_start is not None and row_number < output_start
            if not warming and not output and (factory.segment or factory.options is not None):
                raise ValueError("范围不能从演出段或菜单中间开始，请包含起始行")
            for b in factory.generate(row):
                if warming:
                    continue
                if b["type"] in TEXT_TYPES:
                    if not index or index.lower().startswith("cmd_") or re.search(r"[\s/\\:]", index):
                        raise ValueError("文本/选项需要稳定 Index，不能以 cmd_ 开头或含空白、斜杠、冒号")
                    uid = prefix + index
                else:
                    counter += 1
                    uid = f"{cmd}{counter:04d}"
                register(ids, uid, where)
                output.append({"id": uid, **b})
        except (ValueError, KeyError) as exc:
            raise ValueError(f"{where}：{exc}") from exc
    if factory.segment or factory.options is not None:
        raise ValueError(f"{sheet} 缺少演出结束或菜单结束")
    if not output:
        raise ValueError(f"{sheet} 没有有效 Block，不能清空章节")
    # Compare the whole fragment first: an inserted line may reuse an old ID
    # before the original line appears later in the workbook.
    old_keys = {uid: text_key(b) for uid, b in previous.items()}
    new_keys = {b["id"]: text_key(b) for b in output if b["type"] in TEXT_TYPES}
    removed = sorted(old_keys.keys() - new_keys.keys())
    if removed and output_start is None:
        logger.warning("%s 删除或重编号后有 %d 个旧文本 ID 不再使用：%s。按表格生成，请复核配音和翻译",
                       sheet, len(removed), "、".join(removed[:5]))
    moved = {key for uid, key in new_keys.items() if old_keys.get(uid) != key}
    for i, block in enumerate(output):
        uid = block["id"]
        if uid not in previous:
            continue
        if old_keys[uid] != new_keys[uid] and ((removed and output_start is None) or old_keys[uid] in moved):
            logger.warning("%s 可能复用了旧编号，按表格生成，不继承旧配音和属性", ids[uid])
            continue
        output[i] = merge_text(previous[uid], block, ids[uid])
    return output


def build_documents(config, translator, sheets, output_dir, *, output_start=None):
    resources = Resources(config.resources.project_root, translator)
    root = resources.root
    output = Path(output_dir).resolve()
    if output.is_relative_to(root):
        raise ValueError("生成目录不能位于 Studio 工程内，请先输出到独立 output 目录")
    templates, ids, chapter_ids, fragment_ids = {}, {}, set(), set()
    for file in sorted((root / "chapters").glob("*.json")):
        chapter = load(file)
        name = chapter["name"]
        if name in templates or not chapter["id"] or chapter["id"] in chapter_ids:
            raise ValueError(f"章节名或 ID 无效或重复：{file}")
        chapter_ids.add(chapter["id"])
        for fragment in chapter["fragments"]:
            if not fragment["id"] or fragment["id"] in fragment_ids:
                raise ValueError(f"片段 ID 无效或重复：{file}")
            fragment_ids.add(fragment["id"])
            for b in fragment["blocks"]:
                register(ids, b.get("id"), f"{name}/{fragment['name']}")
        templates[name] = (file.name, chapter)

    sources = {}
    for book, name, _ in sheets:
        if name.casefold() in sources:
            raise ValueError(f"重复生成章节 {name}：{sources[name.casefold()]}、{book}")
        sources[name.casefold()] = book
        if name not in templates:
            raise ValueError(f"{book}/{name}：请先在 Studio 创建同名章节并保存")
        _, chapter = templates[name]
        tree = resources.project.get("chapterTreeOrder")
        if tree is not None and all(item["type"] == "chapter" for item in tree):
            registered = chapter["id"] in {item["id"] for item in tree}
        else:
            registered = name in resources.project.get("chapterOrder", [name])
        if not registered:
            raise ValueError(f"{name} 未在 Studio 工程登记，请先在 Studio 保存章节")
        main = [f for f in chapter["fragments"] if f["name"] == "main"]
        if len(main) != 1:
            raise ValueError(f"{name} 需要唯一 main 片段")
        for block in main[0]["blocks"]:
            del ids[block["id"]]

    documents = {}
    for book, name, rows in sheets:
        filename, template = templates[name]
        chapter = deepcopy(template)
        main = next(f for f in chapter["fragments"] if f["name"] == "main")
        factory = BlockFactory(config.engine, resources)
        try:
            main["blocks"] = build_main(factory, name, rows, main["blocks"], ids, output_start=output_start)
        except ValueError as exc:
            raise ValueError(f"{book} / {exc}") from exc
        documents[filename] = chapter
    return documents


def export_range(config, runtime, path, case, rows, row_column, target, output_manager):
    if case.label:
        raise ValueError("LetsGal 原生章节不支持测试标签，请移除 --with-label 或计划中的 label")
    if "_excel_row" in rows.columns:
        raise ValueError("工作表含保留列 _excel_row")
    selected = [(path.name, case.sheet, rows.rename(columns={row_column: "_excel_row"}))]
    documents = build_documents(config, runtime.translator, selected, target.parent,
                                output_start=case.output_start_row)
    chapter = next(iter(documents.values()))
    _publish(config, {target.name: chapter}, target.parent, output_manager)
    return len(next(f for f in chapter["fragments"] if f["name"] == "main")["blocks"])


def export_chapters(config, runtime, selected_sheets, output, output_manager):
    """Validate the whole batch before publishing any chapter."""
    sheets = []
    for path, name, frame in selected_sheets:
        if "_excel_row" in frame.columns:
            raise ValueError(f"{path.name}/{name} 含保留列 _excel_row")
        for column in frame.columns:
            base = re.sub(r"\.\d+$", "", str(column))
            if base != str(column) and base in frame.columns:
                raise ValueError(f"{path.name}/{name} 表头重复：{base}")
        frame = frame.assign(_excel_row=range(2, len(frame) + 2))
        rows = runtime.dataframe_processor.extract_valid_rows(frame, name)
        if rows.empty:
            raise ValueError(f"{path.name}/{name} 没有有效行，请检查 Note=END 和忽略模式")
        sheets.append((path.name, name, rows))
    if not sheets:
        raise ValueError("没有可生成的工作表")
    documents = build_documents(config, runtime.translator, sheets, output)
    return _publish(config, documents, output, output_manager)


def _publish(config, documents, output, output_manager):
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as staging:
        staged = []
        for filename, document in documents.items():
            if Path(filename).name != filename or not filename.endswith(".json"):
                raise ValueError(f"无效输出文件名：{filename}")
            target = output / filename
            if target.is_symlink() or (target.exists() and not target.is_file()):
                raise ValueError(f"不安全的输出路径：{target}")
            temp = Path(staging) / filename
            if not output_manager.output(
                data=document, output_path=temp, format=OutputFormat.JSON,
                engine_config=config.engine, apply_formatting=False,
            ):
                raise OSError(f"生成失败：{filename}")
            staged.append((temp, target))
        for temp, target in staged:
            temp.replace(target)
            logger.info(f"已生成: {target}")
    return True
