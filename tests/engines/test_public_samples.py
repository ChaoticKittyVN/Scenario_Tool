"""Exercise the workbooks shipped to users with the matching parameter sources."""

from pathlib import Path
import shutil

import pytest

from core.config_manager import AppConfig
from core.param_update import ParamUpdater
from core.scenario_generation.service import ScenarioGenerationService


@pytest.mark.parametrize("engine, title, output, commands", [
    ("renpy", "Ren'Py", "sample_sheet.rpy", (
        "camera the_layer at the_transform", "scene black at the_back_transform",
    )),
    ("naninovel", "Naninovel", "sample_sheet.nani", (
        "@hide the_id", "@printer the_printer pos:50,50", "@hidePrinter wait:true",
    )),
    ("letsgal", "LetsGal", "sample_letsgal.txt", (
        "show 立绘 差分 at center", 'menu "选项标题":',
    )),
])
def test_public_sample_roundtrip(tmp_path, monkeypatch, engine, title, output, commands):
    repo = Path(__file__).resolve().parents[2]
    monkeypatch.chdir(tmp_path)
    options = {"engine_type": engine}
    if engine == "letsgal":
        options["output_format"] = "text"
    config = AppConfig.from_dict({"engine": options, "processing": {"ignore_mode": False}})
    config.paths.ensure_dirs_exist()
    for name in (f"param_data_{engine}.xlsx", "variant_data.xlsx"):
        shutil.copy(repo / "param_config" / name, config.paths.param_config_dir)
    source = repo / "sample_excel" / f"{title}版演出表格.xlsx"
    sample = config.paths.input_dir / source.name
    shutil.copyfile(source, sample)

    assert ParamUpdater(config).update_mappings()
    assert sample.read_bytes() == source.read_bytes(), "默认参数同步不应改写随仓样表"
    summary = ScenarioGenerationService(config).generate_all()
    assert summary.success and summary.untranslatable_count == 0
    script = (config.paths.output_dir / output).read_text(encoding="utf8")
    for command in commands:
        assert command in script
