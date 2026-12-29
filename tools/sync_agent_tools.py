"""Preview or install the committed Scenario Tool agent package in a project."""
from __future__ import annotations

import argparse
import ast
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tarfile
import tempfile

SOURCE = Path(__file__).resolve().parents[1]
ROOTS = {"tools": "agent_tools", "skill": ".agents/skills/chaotic-vn-cks-tools"}
MANIFEST = "agent_tools/cks-sync.json"
SCHEMA = "cks-sync/1"


def git(root, *args, data=None):
    return subprocess.run(
        ["git", "-C", str(root), *args], input=data, capture_output=True, check=True,
    ).stdout


def package_bytes(name, data):
    # Only text files may have their checkout line endings normalized.
    return data if name.endswith(".xlsx") else data.replace(b"\r\n", b"\n")


def digest(data, name=""):
    return hashlib.sha256(package_bytes(name, data)).hexdigest()


def safe_path(root, name):
    parts = PurePosixPath(name).parts
    if not parts or any(part in ("..", "/") or ":" in part or "\\" in part for part in parts):
        raise ValueError(f"无效相对路径：{name}")
    path = root
    for part in parts:
        path = path / part
        if path.is_symlink() or (path.exists() and getattr(path.lstat(), "st_file_attributes", 0)
                                 & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError(f"拒绝通过目录联接或符号链接写入：{path}")
    return path


def package(source, revision, component):
    prefix = ROOTS[component]
    tree = git(source, "rev-parse", f"{revision}:{prefix}").decode().strip()
    archive = git(source, "archive", "--format=tar", revision, "--", prefix)
    files = {}
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tar:
        for entry in tar:
            if entry.isdir():
                continue
            if not entry.isfile() or not entry.name.startswith(prefix + "/") or entry.name == MANIFEST:
                raise ValueError(f"不支持的包内容：{entry.name}")
            content = tar.extractfile(entry).read()
            if not entry.name.endswith(".xlsx"):
                content.decode("utf-8")
            files[entry.name] = package_bytes(entry.name, content)
    required = ("__main__.py", "requirements.txt") if component == "tools" else ("SKILL.md",)
    if any(f"{prefix}/{name}" not in files for name in required):
        raise ValueError(f"工具包不完整：{prefix}")
    return files, {"tree": tree, "files": {key: digest(value, key) for key, value in files.items()}}


def release_version(source, revision):
    if not git(source, "ls-tree", "--name-only", revision, "--", "VERSION").strip():
        return "git-" + revision[:12]
    version = git(source, "show", f"{revision}:VERSION").decode().strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[\w.-]+)?", version):
        raise ValueError("上游 VERSION 格式错误")
    return version


def can_retire(source, prior, name, before):
    """Deletion is allowed only for an unchanged file in a known upstream tree."""
    tree = prior.get("tree", "")
    if not isinstance(tree, str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", tree):
        return False
    prefix = next(root for root in ROOTS.values() if name.startswith(root + "/"))
    path = name[len(prefix) + 1:]
    try:
        original = git(source, "show", f"{tree}:{path}")
    except subprocess.CalledProcessError:
        return False
    return digest(original, name) == prior["files"][name] == digest(before, name)


def check_project(source, target):
    if source == target or source in target.parents or target in source.parents:
        raise ValueError("请选择独立的项目仓库，不能使用工具仓库或其子目录")
    if not (target / ".git").exists() or not all(
        (target / f).is_file() for f in ("config.yaml", "generate_scenario.py", "core/sentence_generator_manager.py")
    ):
        raise ValueError("目标须为 Scenario Tool 项目 Git 根目录")
    manager = ast.parse((target / "core/sentence_generator_manager.py").read_text(encoding="utf-8-sig"))
    methods = {fn.name for cls in manager.body if isinstance(cls, ast.ClassDef)
               and cls.name == "SentenceGeneratorManager" for fn in cls.body if isinstance(fn, ast.FunctionDef)}
    if not {"load", "get_validate_params"} <= methods:
        raise ValueError("项目缺少 contract 所需的生成器接口")
    if Path(git(target, "rev-parse", "--show-toplevel").decode().strip()).resolve() != target:
        raise ValueError("目标与 Git 根目录不一致")
    return {"generator_api": "compatible", "git_root": True}


def team_files(project_id, title):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", project_id) or len(project_id) > 64:
        raise ValueError("项目 ID 请用小写字母、数字和单连字符，最长 64 字符")
    if project_id in {"chaotic-vn-cks-tools", "con", "prn", "aux", "nul"}:
        raise ValueError("项目 ID 与保留名称冲突")
    if not title.strip() or len(title.splitlines()) != 1 or len(title) > 100:
        raise ValueError("项目名称须为 1–100 字符的单行文本")
    folder = SOURCE / "templates" / "team"
    files = {}
    for filename, destination in [
        ("entry.md", "AGENTS.md"),
        ("production.md", "制作规范.md"),
        ("project.md", f".agents/skills/{project_id}/SKILL.md"),
    ]:
        template = (folder / filename).read_text(encoding="utf-8")
        description = f"用于《{title}》的演出表定位、项目规则、团队协作与脚本交付。"
        rendered = template.replace("{project_id}", project_id).replace(
            "{description}", json.dumps(description, ensure_ascii=False)
        ).replace("{title}", title)
        files[destination] = rendered.encode()
    return files


def read_file(path):
    return path.read_bytes() if path.exists() else None


def install(target, changes):
    """Save old bytes before mutation and roll back only files this run wrote."""
    work = safe_path(target, ".agents/work/cks-sync")
    work.mkdir(parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(dir=work))
    written = []
    try:
        for name, (before, after) in changes.items():
            dest = safe_path(target, name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if before is not None:
                copy = backup / "before" / name
                copy.parent.mkdir(parents=True, exist_ok=True)
                copy.write_bytes(before)
            if after is not None:
                staged = backup / "staged" / name
                staged.parent.mkdir(parents=True, exist_ok=True)
                staged.write_bytes(after)
            if read_file(dest) != before:
                raise ValueError(f"同步期间目标已变化：{name}")
            if after is None:
                dest.unlink()
            elif before is None:
                os.link(staged, dest)
            else:
                staged.replace(dest)
            written.append(name)
            if before is None:
                staged.unlink()
            if read_file(dest) != after:
                raise ValueError(f"写后核对失败：{name}")
    except BaseException:
        for name in reversed(written):
            dest = safe_path(target, name)
            before, after = changes[name]
            if read_file(dest) == after:
                if before is None:
                    dest.unlink()
                else:
                    (backup / "before" / name).replace(dest)
        raise
    return str(backup)


def sync(source, target, *, apply=False, component="all", rollback=None, project_id=None, title=None):
    source, target = source.resolve(strict=True), target.resolve(strict=True)
    checks = check_project(source, target)
    if project_id is not None and (rollback or component != "all"):
        raise ValueError("项目初始化不能与回退或单组件同步同时使用")
    if title is not None and project_id is None:
        raise ValueError("--project-name 需与 --init-project 一起使用")
    ref = rollback or "HEAD"
    revision = git(source, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").decode().strip()
    if rollback:
        git(source, "merge-base", "--is-ancestor", revision, "HEAD")
    version = release_version(source, revision)
    manifest = safe_path(target, MANIFEST)
    previous = read_file(manifest)
    state = json.loads(previous) if previous is not None else {"schema": SCHEMA, "components": {}}
    if not isinstance(state, dict) or state.get("schema") != SCHEMA or not isinstance(state.get("components"), dict):
        raise ValueError(f"无法识别版本记录：{manifest}")
    components = state["components"]
    if rollback and (component != "all" or "tools" not in components):
        raise ValueError("回退要求已有完整版本记录，且不能指定单独组件")
    if component == "skill" and "tools" not in components:
        raise ValueError("首次安装请使用 all，或先安装 tools")
    changes, conflicts, included = {}, [], []
    report = {"target": str(target), "revision": revision, "version": version, "component": component,
              "mode": "rollback" if rollback else "sync", "checks": checks,
              "status": "preview", "add": [], "update": [], "remove": [], "conflicts": conflicts}
    for key in ROOTS if component == "all" else [component]:
        files, info = package(source, revision, key)
        prior = components.get(key, {})
        if not isinstance(prior, dict) or not isinstance(prior.get("files", {}), dict):
            raise ValueError(f"版本记录损坏：{key}")
        old = prior.get("files", {})
        info["version"] = version
        if rollback and not old:
            raise ValueError(f"缺少已安装组件的版本记录：{key}")
        included.extend(files)
        for name in sorted(old.keys() - files.keys()):
            if not name.startswith(ROOTS[key] + "/") or name == MANIFEST:
                raise ValueError(f"版本记录含非组件路径：{name}")
            before = read_file(safe_path(target, name))
            if before is None:
                continue
            if rollback and can_retire(source, prior, name, before):
                changes[name] = (before, None)
                report["remove"].append(name)
            else:
                conflicts.append({"path": name, "reason": "retired_file_requires_review"})
        for name, contents in files.items():
            before = read_file(safe_path(target, name))
            current = digest(before, name) if before is not None else None
            if current == info["files"][name]:
                continue
            if current != old.get(name):
                conflicts.append({"path": name, "reason": "local_change" if name in old else "unmanaged"})
                continue
            changes[name] = (before, contents)
            report["add" if before is None else "update"].append(name)
        components[key] = info
    if project_id is not None:
        report["preserved"] = []
        for name, data in team_files(project_id, title if title is not None else project_id).items():
            included.append(name)
            dest = safe_path(target, name)
            if dest.exists():
                if not dest.is_file():
                    raise ValueError(f"模板目标不是普通文件：{name}")
                report["preserved"].append(name)
            else:
                changes[name] = (None, data)
                report["add"].append(name)
    report["versions"] = {key: item.get("version", "unknown") for key, item in components.items()}
    if len(set(report["versions"].values())) > 1:
        report["warning"] = "组件版本不一致，请核对指南与程序支持的命令"
    encoded = (json.dumps(state, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    if previous is None or digest(previous) != digest(encoded):
        changes[MANIFEST] = (previous, encoded)
        report["add" if previous is None else "update"].append(MANIFEST)
    names = "\0".join([*included, MANIFEST]) + "\0"
    # check-ignore can also evaluate paths that do not exist during a preview.
    check = subprocess.run(["git", "-C", str(target), "check-ignore", "--stdin", "-z"],
                           input=names.encode(), capture_output=True)
    if check.returncode not in (0, 1):
        raise ValueError(check.stderr.decode(errors="replace"))
    report["ignored"] = sorted(set(check.stdout.decode().split("\0")) - {""})
    if conflicts:
        report["status"] = "blocked"
    elif not changes:
        report["status"] = "current"
    elif apply:
        report["backup"] = install(target, changes)
        report["status"] = "installed"
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, type=Path, help="Scenario Tool project Git root")
    parser.add_argument("--component", choices=["all", *ROOTS], default="all")
    parser.add_argument("--rollback", metavar="REF", help="Restore both components from a previous upstream commit/tag")
    parser.add_argument("--init-project", dest="project_id", metavar="ID", help="Create missing team entry files")
    parser.add_argument("--project-name", dest="title", help="Display name for new team templates")
    parser.add_argument("--apply", action="store_true", help="Install after a conflict-free comparison")
    args = parser.parse_args(argv)
    try:
        result = sync(SOURCE, **vars(args))
    except (OSError, ValueError, SyntaxError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        message = exc.stderr.decode(errors="replace") if isinstance(exc, subprocess.CalledProcessError) else str(exc)
        print(json.dumps({"status": "failed", "error": message}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(result["status"] == "blocked")


if __name__ == "__main__":
    raise SystemExit(main())
