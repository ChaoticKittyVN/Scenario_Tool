"""Read the upstream VERSION or the installed component's recorded version."""
import json
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent


def package_version():
    manifest = PACKAGE / "cks-sync.json"
    if manifest.is_file():
        try:
            return json.loads(manifest.read_text(encoding="utf-8"))["components"]["tools"]["version"]
        except (ValueError, KeyError, TypeError):
            return "unknown"
    version = PACKAGE.parent / "VERSION"
    return version.read_text(encoding="utf-8").strip() if version.is_file() else "unknown"


__version__ = package_version()
