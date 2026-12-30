"""Check local prerequisites without starting Excel, writing files or installing packages."""
from __future__ import annotations

import ast
import importlib
from importlib import metadata
import json
from pathlib import Path
import platform
import re
import shutil
import sys

from . import PACKAGE, __version__
from .common.cli import Parser


def dependencies():
    """Check the simple numeric bounds used by the shipped requirements."""
    specs = (PACKAGE / "requirements.txt").read_text(encoding="utf-8").splitlines()
    aliases = {"PyYAML": "yaml", "pywin32": "pythoncom", "concurrent-log-handler": "concurrent_log_handler"}
    checks = {}
    for line in [*specs, "PySide6>=6.0.0"]:
        spec = line.split(";", 1)[0].strip()
        if not spec or spec.startswith("#"):
            continue
        name, bounds = spec.split(">=", 1)
        minimum, _, maximum = bounds.partition(",<")
        check = checks[name] = {"required": spec, "ok": False}
        try:
            version = metadata.version(name)
            check["version"] = version
            parts = tuple(map(int, re.match(r"\d+(?:\.\d+)*", version)[0].split(".")))
            if parts + (0, 0) < tuple(map(int, minimum.split("."))) or (
                    maximum and parts >= tuple(map(int, maximum.split(".")))):
                check["error"] = "version"
                continue
            importlib.import_module(aliases.get(name, name))
            if name == "pywin32":
                importlib.import_module("win32com.client")
            check["ok"] = True
        except metadata.PackageNotFoundError:
            check["error"] = "not_installed"
        except Exception as exc:
            check["error"] = str(exc)
    return checks


def excel_registered():
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Excel.Application\CLSID") as key:
            return bool(winreg.QueryValue(key, None))
    except OSError:
        return False


def project_info(root):
    """Inspect project files as data, without importing a project's generators."""
    info = {"engine": None, "errors": []}
    try:
        import yaml
        config = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8-sig"))
        if not isinstance(config, dict):
            raise ValueError("config.yaml 应为映射")
        engine = config.get("engine", {})
        engine = engine if isinstance(engine, str) else engine.get("engine_type")
        enabled = config.get("engines", {}).get("enabled", [])
        if not isinstance(enabled, list) or not all(isinstance(x, str) for x in enabled):
            raise ValueError("engines.enabled 应为引擎名称列表")
        installed = sorted(p.parent.name for p in (root / "engines").glob("*/__init__.py")
                           if not p.parent.name.startswith("_"))
        if enabled:
            installed = [name for name in enabled if name in installed]
        if not engine and installed:
            engine = "renpy" if "renpy" in installed else installed[0]
        if engine not in installed:
            raise ValueError(f"引擎未安装或未启用：{engine}")
        info["engine"] = engine
    except Exception as exc:
        info["errors"].append(str(exc))
    info["generation_entry"] = (root / "generate_scenario.py").is_file()
    try:
        manager = ast.parse((root / "core/sentence_generator_manager.py").read_text(encoding="utf-8-sig"))
        methods = {fn.name for cls in manager.body if isinstance(cls, ast.ClassDef)
                   and cls.name == "SentenceGeneratorManager" for fn in cls.body if isinstance(fn, ast.FunctionDef)}
        info["contract_api"] = {"load", "get_validate_params"} <= methods
    except (OSError, SyntaxError, UnicodeError):
        info["contract_api"] = False
    return info


def diagnose(root):
    packages = dependencies()
    project = project_info(root)
    checks = {name: item["ok"] for name, item in packages.items()}
    checks.update(python=sys.version_info >= (3, 10), git=bool(shutil.which("git")),
                  excel=excel_registered(), config=not project["errors"], manager=project["contract_api"],
                  generator=project["generation_entry"], gui_entry=(root / "run_gui.py").is_file(),
                  template=(PACKAGE / "review/review.html").is_file())
    generator = ["pandas", "openpyxl", "PyYAML", "tqdm", "concurrent-log-handler", "config", "manager"]
    needs = {
        "read": ["pandas", "openpyxl"], "inspect": ["openpyxl"], "snapshot": ["pandas", "openpyxl"],
        "inventory": [], "delta": ["git"], "columns": ["openpyxl"], "review": ["template"],
        "contract": generator, "plan": ["openpyxl"], "apply": ["openpyxl", "pywin32", "excel"],
        "verify": ["openpyxl"], "generate": [*generator, "generator"], "gui": [*generator, "PySide6", "gui_entry"],
    }
    missing = {name: [key for key in ["python", *deps] if not checks.get(key)] for name, deps in needs.items()}
    hints = []
    if any(not item["ok"] for name, item in packages.items()
           if name != "PySide6" and (name != "pywin32" or sys.platform == "win32")):
        hints.append("python -m pip install -r agent_tools/requirements.txt")
    if not checks["PySide6"]:
        hints.append("GUI 可选：python -m pip install -r requirements.txt")
    if not checks["excel"]:
        hints.append("Agent 写入、COM 新建和 Windows 演出表修改需要已注册的桌面 Excel。")
    if not checks["git"]:
        hints.append("delta 需要能在 PATH 中找到 Git。")
    return {
        "version": __version__, "python": platform.python_version(), "executable": sys.executable,
        "platform": sys.platform, "packages": packages, "project": project,
        "excel_registered": checks["excel"], "git": checks["git"],
        "capabilities": {key: {"ready": not reasons, "missing": reasons} for key, reasons in missing.items()},
        "suggestions": hints,
    }


def main(argv=None):
    parser = Parser(description=__doc__)
    parser.add_argument("--require", action="append", help="Require a command, generate or gui; repeatable")
    args = parser.parse_args(argv)
    report = diagnose(Path.cwd())
    required = args.require or ["read", "inspect", "plan", "verify", "generate"]
    unknown = set(required) - report["capabilities"].keys()
    if unknown:
        parser.error(f"未知能力：{sorted(unknown)}")
    failed = [name for name in required if not report["capabilities"][name]["ready"]]
    report.update(status="missing" if failed else "ready", required=required, failed=failed)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(bool(failed))
