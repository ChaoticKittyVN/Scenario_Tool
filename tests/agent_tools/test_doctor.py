import json
from pathlib import Path
import subprocess
import sys

from agent_tools import __version__, doctor
from agent_tools.__main__ import main


def test_version_and_diagnostics_without_site_packages():
    root = Path(__file__).resolve().parents[2]
    command = [sys.executable, "-B", "-S", "-X", "utf8", "-m", "agent_tools"]
    version = subprocess.check_output(command + ["--version"], cwd=root, encoding="utf8")
    assert version.strip() == f"Scenario Tool Agent {__version__}"
    assert __version__ == (root / "VERSION").read_text(encoding="utf8").strip()
    result = subprocess.run(command + ["doctor", "--require", "review"], cwd=root,
                            capture_output=True, encoding="utf8", check=True)
    report = json.loads(result.stdout)
    assert report["capabilities"]["review"]["ready"]
    assert not report["capabilities"]["apply"]["ready"]
    assert report["suggestions"]


def test_optional_dependencies_are_scoped(monkeypatch, capsys, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(doctor, "dependencies", lambda: {
        key: {"ok": key == "openpyxl"} for key in ["openpyxl", "pandas", "PySide6", "pywin32"]
    })
    monkeypatch.setattr(doctor, "excel_registered", lambda: False)
    assert main(["doctor", "--require", "verify"]) == 0
    assert json.loads(capsys.readouterr().out)["capabilities"]["verify"]["ready"]
    assert main(["doctor", "--require", "apply", "--require", "read"]) == 1
    assert json.loads(capsys.readouterr().out)["failed"] == ["apply", "read"]
    assert not list(tmp_path.iterdir())


def test_disabled_engine_is_not_reported_as_available(tmp_path):
    engine = tmp_path / "engines/renpy"
    engine.mkdir(parents=True)
    (engine / "__init__.py").write_text("raise AssertionError('must not execute engine')")
    config = tmp_path / "config.yaml"
    config.write_text("engine: renpy\nengines: {enabled: [utage]}")
    assert doctor.project_info(tmp_path)["errors"]
    config.write_text("engine: {engine_type: renpy}")
    assert doctor.project_info(tmp_path)["engine"] == "renpy"
