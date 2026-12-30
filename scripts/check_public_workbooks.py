"""Audit repository Excel packages without opening Excel or printing private values."""
import argparse
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile


PUBLIC_AUTHORS = {"", "Scenario Tool", "ChaoticKitty", "openpyxl"}
LOCAL_PATH = re.compile(r"(?i)(?:file:/|(?<![a-z])[a-z]:[\\/]|[/\\]users[/\\]|\.agents[/\\]work[/\\])")


def findings(path):
    with ZipFile(path) as book:
        for part in book.namelist():
            if part.startswith("xl/externalLinks/"):
                yield "外部工作簿链接或缓存"
            if not part.endswith((".xml", ".rels")):
                continue
            raw = book.read(part)
            if LOCAL_PATH.search(unquote(raw.decode("utf-8-sig"))):
                yield f"{part}: 本地路径"
            if part in ("docProps/core.xml", "docProps/app.xml", "xl/workbook.xml") or \
                    part.endswith(".rels") or part.startswith("xl/comments"):
                for element in ET.fromstring(raw).iter():
                    key = element.tag.split("}")[-1]
                    value = (element.text or "").strip()
                    if key in {"creator", "lastModifiedBy", "author", "Company", "Manager"} and value not in PUBLIC_AUTHORS:
                        yield f"{part}: 非公开署名字段 {key}"
                    if key == "absPath":
                        yield "Excel 保存路径"
                    if key == "definedName" and re.search(r"\[\d+\][^!]*!", value):
                        yield "引用外部工作簿的命名区域"
                    if key == "Relationship" and element.get("TargetMode") == "External":
                        yield f"{part}: 外部关系"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path)
    paths = parser.parse_args().paths
    if not paths:
        paths = [Path(p) for p in subprocess.check_output(
            ["git", "ls-files", "-z", "--", ":(icase)*.xlsx", ":(icase)*.xlsm",
             ":(icase)*.xltx", ":(icase)*.xltm"]
        ).decode("utf8").split("\0") if p]
    failed = 0
    for path in paths:
        try:
            issues = sorted(set(findings(path)))
        except (OSError, ValueError, BadZipFile, ET.ParseError, RuntimeError) as exc:
            issues = [f"无法检查：{type(exc).__name__}"]
        if issues:
            failed += 1
            print(f"{path}: {'；'.join(issues)}")
    print(f"检查 {len(paths)} 份工作簿，{failed} 份需处理")
    return int(bool(failed) or not paths)


if __name__ == "__main__":
    raise SystemExit(main())
