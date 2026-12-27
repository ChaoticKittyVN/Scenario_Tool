#!/usr/bin/env python3
"""Export a narrow, final-tree Git resource delta without flooding stdout."""

from __future__ import annotations

import argparse
import subprocess
from collections import Counter
from pathlib import Path

from ..common.cli import Parser
from ..common.artifacts import save_report


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return result.stdout


def parse_args(argv=None) -> argparse.Namespace:
    parser = Parser(
        description="Audit files added from an inclusive Git commit within selected paths."
    )
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--since", required=True, help="Inclusive starting commit or tag.")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--path", action="append", dest="paths", required=True)
    parser.add_argument("--output", type=Path)
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    repo = args.repo.resolve()
    if not (repo / ".git").exists():
        raise ValueError(f"Not a Git repository: {repo}")

    since = git(repo, "rev-parse", "--verify", "--end-of-options", args.since + "^{commit}").strip()
    head = git(repo, "rev-parse", "--verify", "--end-of-options", args.head + "^{commit}").strip()
    parents = git(repo, "show", "-s", "--format=%P", since).split()
    start = parents[0] if parents else git(repo, "hash-object", "-t", "tree", "--stdin").strip()
    output = git(
        repo,
        "diff",
        "--name-only",
        "-z",
        "--diff-filter=A",
        start,
        head,
        "--",
        *args.paths,
    )

    files = []
    counts: Counter[str] = Counter()
    for relative in filter(None, output.split("\0")):
        category = next(
            (path for path in args.paths if relative == path or relative.startswith(f"{path}/")),
            "other",
        )
        size_text = git(repo, "cat-file", "-s", f"{head}:{relative}").strip()
        item = {
            "path": relative,
            "category": category,
            "extension": Path(relative).suffix.lower(),
            "size": int(size_text),
        }
        files.append(item)
        counts[category] += 1

    report = {
        "repo": str(repo),
        "since_inclusive": args.since,
        "start_parent": start,
        "head": head,
        "paths": args.paths,
        "diff_filter": "A",
        "counts": dict(sorted(counts.items())),
        "files": files,
    }
    save_report(args.output, 'delta', report, {'added': len(files), 'counts': report['counts']})
    return 0
