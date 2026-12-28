"""Agent commands for Scenario Tool. Load only the requested command."""
import argparse
import importlib
import subprocess
import sys
from zipfile import BadZipFile
from . import __version__
from .common.cli import Parser, failure

COMMANDS = {
    "doctor": ("doctor", "检查依赖、项目配置与各项能力的可用条件"),
    "read": ("workbook.read", "按物理行、Index 或条件读取表格"),
    "inspect": ("workbook.inspect_sheet", "查看工作表、样式及命名范围"),
    "snapshot": ("workbook.snapshot", "按列映射导出 TSV 快照"),
    "inventory": ("resources.inventory", "盘点资源目录"),
    "delta": ("resources.delta", "检查 Git 范围内新增的资源"),
    "columns": ("resources.columns", "核对资源列、参数映射和文件名"),
    "review": ("review.page", "生成离线审阅页或核对返回意见"),
    "contract": ("workbook.contract", "对照引擎生成器检查表头、参数表和映射"),
    "plan": ("workbook.plan", "检查旧值、定位修改并生成工作簿计划"),
    "apply": ("workbook.apply", "用独立 Excel 写入并验证副本；原地替换需 --in-place"),
    "verify": ("verification.cli", "按验收报告重新检查文件、备份和目标值"),
}


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    parser = Parser(
        prog="python -m agent_tools", formatter_class=argparse.RawDescriptionHelpFormatter,
        description="\n".join(f"  {key:12} {label}" for key, (_, label) in COMMANDS.items()),
    )
    parser.add_argument("--version", action="version", version=f"Scenario Tool Agent {__version__}")
    parser.add_argument("command", choices=COMMANDS)
    if not args:
        parser.print_help()
        return 0
    try:
        command = parser.parse_args(args[:1]).command
        module = importlib.import_module("." + COMMANDS[command][0], __package__)
        return module.main(args[1:]) or 0
    except subprocess.CalledProcessError as exc:
        return failure((exc.stderr or "").strip() or str(exc))
    except (OSError, ValueError, SyntaxError, ImportError, BadZipFile, KeyError, TypeError) as exc:
        return failure(exc, 2)
    except Exception as exc:
        return failure(exc)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
