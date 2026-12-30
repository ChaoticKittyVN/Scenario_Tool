import json
from pathlib import Path
import shutil

from openpyxl import Workbook, load_workbook
import pytest

from core.config_manager import AppConfig
from core.scenario_generation.service import ScenarioGenerationService
from tools.export_letsgal_params import main as export_params


def save(path, data):
    path.write_text(json.dumps(data), encoding="utf8")


def read(path):
    return path.read_text(encoding="utf8")


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("input").mkdir()
    root = Path("studio")
    (root / "chapters").mkdir(parents=True)
    (root / "assets/voice").mkdir(parents=True)
    (root / "assets/voice/a.wav").touch()
    save(root / "assets/.manifest.json", {"entries": {"hash": {"path": "voice/a.wav"}}})
    save(root / "characters.json", {"characters": [
        {"name": name, "id": str(i), "expressions": [{"name": "笑"}]}
        for i, name in enumerate(["铃", "林", "=特殊", "林"])
    ]})
    save(root / "project.json", {"id": "project", "chapterOrder": ["第1章"]})
    template = root / "chapters/001.json"
    save(template, {"id": "chapter", "name": "第1章", "custom": 123, "fragments": [
        {"name": "main", "id": "f1", "blocks": []},
        {"name": "other", "id": "f2", "blocks": [{"id": "manual", "type": "custom"}]},
    ]})
    Path("config.yaml").write_text(
        "engine:\n  engine_type: letsgal\nresources:\n  project_root: studio\n"
        "processing:\n  ignore_mode: true\n  ignore_words: ['跳过']\n", encoding="utf8")
    return template


def story(*rows):
    book = Workbook()
    sheet = book.active
    sheet.title = "第1章"
    keys = list(dict.fromkeys(["Note", *(k for row in rows for k in row)]))
    sheet.append(keys)
    for row in rows:
        sheet.append([row.get(k) for k in keys])
    sheet.append(["END"])
    book.save("input/story.xlsx")


def generate(output="output"):
    config = AppConfig.from_file(Path("config.yaml"))
    config.paths.output_dir = Path(output)
    return ScenarioGenerationService(config).generate_all().error


result = Path("output/001.json")


def test_reorder_and_insert_keep_voice(project, caplog):
    dialogue = dict(Index="001", Name="铃", Text="你好")
    narration = dict(Index="NA", Text="NULL")
    story({**dialogue, "Voice": "voice/a.wav"}, narration)
    original = json.loads(read(project))
    assert not generate()
    assert json.loads(read(project)) == original
    first = json.loads(read(result))
    first["fragments"][0]["blocks"][0]["props"]["manual"] = True
    save(project, first)
    story(dict(Pause="0.3"), narration, {**dialogue, "Text": "再见"})
    assert not generate()
    second = json.loads(read(result))
    blocks = second["fragments"][0]["blocks"]
    assert [b["id"] for b in blocks] == ["第1章_cmd_0001", "第1章_NA", "第1章_001"]
    assert blocks[1]["content"][0]["text"] == "NULL"
    assert blocks[2]["content"][0]["text"] == "再见"
    assert blocks[2]["props"]["voiceHash"] == "hash"
    assert blocks[2]["props"]["manual"]
    second["fragments"][0]["blocks"] = []
    assert second == original
    story(narration)
    assert not generate()
    assert "第1章_001" in caplog.text and "不再使用" in caplog.text
    assert [b["id"] for b in json.loads(read(result))["fragments"][0]["blocks"]] == ["第1章_NA"]


@pytest.mark.parametrize("old_index", ["0004", "5"])
def test_renumber_uses_sheet_voice_without_copying_it_to_inserted_line(project, caplog, old_index):
    line = dict(Name="铃", Text="原句", Voice="voice/a.wav")
    story(dict(Index=old_index, **line))
    assert not generate()
    shutil.copyfile(result, project)
    before = read(project)
    story(dict(Index="5", Name="铃", Text="插句"), dict(Index="6", **line))
    assert not generate()
    inserted, moved = json.loads(read(result))["fragments"][0]["blocks"]
    assert inserted["id"] == "第1章_5" and "voiceHash" not in inserted["props"]
    assert moved["id"] == "第1章_6" and moved["props"]["voiceHash"] == "hash"
    assert "重编号" in caplog.text or "复用了旧编号" in caplog.text
    assert read(project) == before


@pytest.mark.parametrize("row,reason", [
    (dict(Text="漏填"), "Index"),
    (dict(Index="001", Text="重复"), "重复"),
    (dict(Index="cmd_2", Text="占用"), "cmd_"),
    (dict(Code="pass"), "代码行"),
    (dict(SpriteWith="抖动"), "暂不支持"),
    (dict(Variant="笑"), "缺少对应指令"),
    (dict(Voice="voice/b.wav"), "未在工程"),
    (dict(Name="林", Text="重名", Index="2"), "2 个对象"),
    (dict(Pause="-1"), "超出范围"),
])
def test_reject_invalid_before_write(project, row, reason):
    story(dict(Index="001", Text="正文"), dict(Ignore="跳过", Text="忽略"), row)
    error = generate()
    assert reason in error and "第 4 行" in error
    assert not result.exists()


def test_reject_duplicate_sheets_and_project_output(project):
    story(dict(Pause="点击"))
    assert "工程内" in generate("studio/chapters")
    assert not generate()
    before = read(result)
    story(dict(Pause="200ms"))
    shutil.copyfile("input/story.xlsx", "input/duplicate.xlsx")
    assert "重复生成" in generate()
    assert read(result) == before


def test_block_conflicts_and_manual_content(project):
    story(dict(Index="x", Text="正文"))
    template = json.loads(read(project))
    template["fragments"][1]["blocks"][0]["id"] = "第1章_x"
    save(project, template)
    assert "重复" in generate()
    template["fragments"][0]["blocks"] = [{"id": "abc", "type": "narration"}]
    save(project, template)
    assert "非表格管理" in generate()


def test_candidates(project):
    export_params([])
    path = Path("output/param_data_letsgal.xlsx")
    book = load_workbook(path)
    assert book["Character"]["A4"].data_type == "s"
    assert book["Character"]["A5"].value == "林 (2)"
    assert book["Voice"]["B3"].value == "hash"
    assert book["Variant"].max_row == 2
    with pytest.raises(SystemExit):
        export_params([])


def test_selected_chapter_uses_designated_output(project):
    story(dict(Index="001", Text="只导出这一章"))
    path = Path("input/story.xlsx")
    book = load_workbook(path)
    book.create_sheet("未登记的草稿")
    book.save(path)
    service = ScenarioGenerationService(AppConfig.from_file(Path("config.yaml")))
    summary = service.generate_all(workbook_path=path, sheet_name="第1章")
    assert summary.succeeded_files == 1
    assert not result.exists()
    target = Path("output/指定导出/story/001.json")
    assert "只导出这一章" in read(target)
    assert "工作表不存在" in service.generate_all(workbook_path=path, sheet_name="不存在").error


def test_native_sample(project):
    sample = Path(__file__).resolve().parents[1] / "fixtures/letsgal/LetsGal4-原生章节.xlsx"
    shutil.copyfile(sample, "input/story.xlsx")
    assert not generate()
    blocks = json.loads(read(result))["fragments"][0]["blocks"]
    assert len(blocks) == 12
    assert blocks[3]["props"]["segmentStart"] == 400
    assert [b["id"] for b in blocks if b["type"] == "choiceOption"] == ["第1章_opt01", "第1章_opt02"]


def test_range_exports_real_chapter_with_warmup(project):
    from tools.generate_range_test_case import main
    story(dict(Character="铃"), dict(Character="铃", Variant="笑"),
          dict(Index="001", Text="NA"), dict(Index="002", Text="未选中"))
    args = ["--input", "input/story.xlsx", "--output-dir", "out", "--range", "第1章:3-4"]
    original = read(project)
    assert main(args) == 0
    case = json.loads(read(Path("out/manifest.json")))["cases"][0]
    assert case["warmup_rows"] == 1 and case["generated_commands"] == 2
    chapter = json.loads(read(Path(case["output_file"])))
    assert chapter["id"] == "chapter"
    assert chapter["fragments"][1] == json.loads(original)["fragments"][1]
    blocks = chapter["fragments"][0]["blocks"]
    assert [b["type"] for b in blocks] == ["updateCharacter", "narration"]
    assert blocks[1]["content"][0]["text"] == "NA"
    assert read(project) == original


def test_range_rejects_incomplete_menu_or_live_project(project):
    from tools.generate_range_test_case import main
    story(dict(Action="菜单"), dict(Action="选项", Index="opt", Text="选项一"),
          dict(Index="001", Text="正文"), dict(Action="菜单结束"))
    args = ["--input", "input/story.xlsx", "--output-dir", "out"]
    assert main([*args, "--range", "第1章:4-4"]) != 0
    assert main([*args, "--range", "第1章:2-3"]) != 0
    assert main([*args, "--range", "第1章:2-5", "--with-label"]) != 0
    assert main([*args, "--range", "第1章:2-5", "--output-dir", "studio/ranges"]) != 0
    assert not Path("studio/ranges").exists()
    assert not Path("out/manifest.json").exists()


def test_public_template_with_example_resources(project):
    template = json.loads(read(project))
    template["name"] = "sample_letsgal"
    save(project, template)
    save(Path("studio/project.json"), {"id": "project", "chapterOrder": ["sample_letsgal"]})
    save(Path("studio/characters.json"), {"characters": [
        {"id": "speaker", "name": "说话人"},
        {"id": "actor", "name": "立绘", "expressions": [{"name": "差分"}, {"name": "差分2"}]},
    ]})
    save(Path("studio/scenes.json"), {"scenes": [
        {"id": "bg", "name": "背景"}, {"id": "cg", "name": "CG"},
    ]})
    entries = {}
    for path in ("bgm/音乐.ogg", "se/氛围.ogg", "se/音效.ogg", "voice/语音.ogg"):
        asset = Path("studio/assets") / path
        asset.parent.mkdir(exist_ok=True)
        asset.touch()
        entries[asset.stem] = {"path": path}
    save(Path("studio/assets/.manifest.json"), {"entries": entries})
    sample = Path(__file__).resolve().parents[2] / "sample_excel/LetsGal版演出表格.xlsx"
    shutil.copyfile(sample, "input/story.xlsx")
    assert not generate()
    blocks = json.loads(read(result))["fragments"][0]["blocks"]
    assert blocks[0]["id"] == "sample_letsgal_0001"
    assert blocks[0]["props"]["characterId"] == "speaker"
    assert next(b for b in blocks if b["id"] == "sample_letsgal_0003")["props"]["voiceHash"] == "语音"
    assert any(b["type"] == "updateCharacter" and b["props"]["expression"] == "差分2" for b in blocks)
    assert sum(b["type"] == "choiceOption" for b in blocks) == 2
    assert blocks[-1]["type"] == "narration"
