"""All local outputs stay in the repository's ignored workspace."""
import json
from datetime import datetime
from pathlib import Path


def work_dir(name: str) -> Path:
    root = Path.cwd() / ".agents" / "work"
    directory = root / name
    if directory.resolve() != directory or not directory.is_relative_to(root):
        raise ValueError(f"工作目录不可重定向：{directory}")
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def output_path(requested: Path | None, name: str, suffix: str = ".json") -> Path:
    root = work_dir("")
    path = requested or root / name / f"{datetime.now():%Y%m%d-%H%M%S-%f}{suffix}"
    path = path.resolve()
    if not path.is_relative_to(root) or path.suffix.lower() != suffix:
        raise ValueError(f"输出须为 .agents/work/ 下的新 {suffix} 文件：{path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def save_report(requested, name, report, summary):
    path = output_path(requested, name)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(json.dumps({"output": str(path), **summary}, ensure_ascii=False))
