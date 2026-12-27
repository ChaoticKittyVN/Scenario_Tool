#!/usr/bin/env python3
"""Read-only inventory audit for visual-novel resource workspaces."""

from __future__ import annotations

import os
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..common.cli import Parser
from ..common.artifacts import save_report

DEFAULT_EXCLUDED_DIRS = {
    ".agents",
    ".pytest-tmp",
    "tmp_pytest",
    "trash or backup",
    ".git",
    ".idea",
    ".pytest_cache",
    ".venv",
    ".vscode",
    "__pycache__",
    "bin",
    "build",
    "builds",
    "library",
    "logs",
    "node_modules",
    "obj",
    "temp",
    "venv",
}

EXTENSION_GROUPS = {
    "image": {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".psd", ".tga"},
    "audio": {".ogg", ".mp3", ".wav", ".m4a", ".flac", ".aac"},
    "video": {".mp4", ".webm", ".ogv", ".mov", ".avi", ".mkv"},
    "archive": {".zip", ".rar", ".7z", ".tar", ".gz", ".pkf"},
    "spreadsheet": {".xlsx", ".xls", ".xlsm", ".csv", ".tsv"},
    "document": {".doc", ".docx", ".pdf", ".txt", ".md", ".rtf"},
    "script": {".py", ".ps1", ".bat", ".cmd", ".sh", ".yaml", ".yml", ".json"},
    "engine": {".rpy", ".nani", ".prefab", ".asset", ".meta", ".unity"},
}


def classify(extension: str) -> str:
    for group, extensions in EXTENSION_GROUPS.items():
        if extension in extensions:
            return group
    return "other"


def scan_root(role: str, root: Path, include_generated: bool) -> dict[str, Any]:
    result: dict[str, Any] = {
        "role": role,
        "root": str(root),
        "exists": root.is_dir(),
        "files": [],
        "skipped_directories": [],
        "errors": [],
    }
    if not root.is_dir():
        return result

    def record_error(exc):
        result["errors"].append(str(exc))

    for current, dirnames, filenames in os.walk(root, onerror=record_error):
        current_path = Path(current)
        if not include_generated:
            kept = []
            for dirname in dirnames:
                if dirname.lower() in DEFAULT_EXCLUDED_DIRS:
                    result["skipped_directories"].append(
                        str((current_path / dirname).relative_to(root)).replace("\\", "/")
                    )
                else:
                    kept.append(dirname)
            dirnames[:] = kept

        for filename in filenames:
            path = current_path / filename
            try:
                stat = path.stat()
            except OSError as exc:
                result["errors"].append(f"{path}: {exc}")
                continue
            extension = path.suffix.lower()
            result["files"].append(
                {
                    "relative_path": str(path.relative_to(root)).replace("\\", "/"),
                    "name": path.name,
                    "stem": path.stem,
                    "extension": extension,
                    "kind": classify(extension),
                    "size": stat.st_size,
                    "modified_utc": datetime.fromtimestamp(
                        stat.st_mtime, tz=timezone.utc
                    ).isoformat(),
                }
            )

    return result


def summarize(scan: dict[str, Any]) -> dict[str, Any]:
    files = scan["files"]
    name_paths: dict[str, list[str]] = defaultdict(list)
    stem_paths: dict[str, list[str]] = defaultdict(list)
    for item in files:
        name_paths[item["name"].casefold()].append(item["relative_path"])
        stem_paths[item["stem"].casefold()].append(item["relative_path"])

    duplicates_by_name = {
        name: paths for name, paths in sorted(name_paths.items()) if len(paths) > 1
    }
    duplicates_by_stem = {
        stem: paths for stem, paths in sorted(stem_paths.items()) if len(paths) > 1
    }
    temporary = [
        item["relative_path"]
        for item in files
        if item["name"].startswith("~$")
        or item["extension"] in {".tmp", ".temp", ".bak"}
    ]
    names_with_spaces = [
        item["relative_path"] for item in files if " " in item["name"]
    ]
    large_files = [
        {"relative_path": item["relative_path"], "size": item["size"]}
        for item in files
        if item["size"] >= 500 * 1024 * 1024
    ]

    return {
        "role": scan["role"],
        "root": scan["root"],
        "exists": scan["exists"],
        "file_count": len(files),
        "total_size": sum(item["size"] for item in files),
        "kind_counts": dict(sorted(Counter(item["kind"] for item in files).items())),
        "extension_counts": dict(
            sorted(Counter(item["extension"] or "<none>" for item in files).items())
        ),
        "archive_count": sum(item["kind"] == "archive" for item in files),
        "temporary_files": temporary,
        "names_with_spaces": names_with_spaces,
        "duplicate_names": duplicates_by_name,
        "duplicate_stems": duplicates_by_stem,
        "large_files": large_files,
        "skipped_directories": scan["skipped_directories"],
        "errors": scan["errors"],
    }


def main(argv=None) -> int:
    parser = Parser(description=__doc__)
    parser.add_argument("--resource-root", type=Path)
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--performance-root", type=Path)
    parser.add_argument("--processing-root", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--include-generated", action="store_true")
    args = parser.parse_args(argv)

    roots: list[tuple[str, Path]] = []
    for role, root in (
        ("resource", args.resource_root),
        ("project", args.project_root),
        ("performance", args.performance_root),
    ):
        if root is not None:
            roots.append((role, root.resolve()))
    roots.extend(
        (f"processing-{index}", root.resolve())
        for index, root in enumerate(args.processing_root, start=1)
    )
    if not roots:
        parser.error("provide at least one workspace root")

    scans = [scan_root(role, root, args.include_generated) for role, root in roots]
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "summaries": [summarize(scan) for scan in scans],
        "inventories": scans,
    }
    save_report(args.output, 'inventory', report, {
        'files': sum(len(scan['files']) for scan in scans),
        'errors': sum(len(scan['errors']) for scan in scans),
        'missing': [scan['root'] for scan in scans if not scan['exists']],
    })
    return int(any(not scan['exists'] or scan['errors'] for scan in scans))
