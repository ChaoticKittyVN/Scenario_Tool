from __future__ import annotations

from ..common.cli import Parser, failure
from ..common.io import read_json
import json
from pathlib import Path
from typing import Any

from ..common.artifacts import output_path
from .preservation import check_preservation, review_message
from . import API_VERSION, __version__, capture_prewrite, verify_backup, verify_postwrite


def run_request(request: dict[str, Any]) -> dict[str, Any]:
    action = request.get("action")
    if action == "capture_prewrite":
        return capture_prewrite(request["target_path"])
    if action == "verify_backup":
        return verify_backup(request["prewrite"], request.get("backup_path"))
    if action == "verify_postwrite":
        return verify_postwrite(
            request["target_path"],
            request.get("expected_cells", []),
            request["prewrite"],
            request["backup"],
            timeout_seconds=float(request.get("timeout_seconds", 180)),
            expected_sheets=request.get("expected_sheets"),
            readback_backend=request.get("readback_backend", "auto"),
        )
    raise ValueError(f"unsupported action: {action}")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description="Independent read-only workbook write verification")
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--request", type=Path, help="UTF-8 JSON request file")
    inputs.add_argument("--report", type=Path, help="Recheck a successful apply report")
    parser.add_argument("--output", type=Path, help="Optional evidence JSON output file")
    args = parser.parse_args(argv)
    try:
        if args.report:
            report = read_json(args.report)
            evidence = report["verification"]
            if report["status"] not in ("verified_copy", "replaced") or evidence["status"] != "passed":
                preservation = evidence.get("preservation", {})
                if preservation.get("status") == "review_required":
                    preservation.setdefault("difference_count", len(preservation["differences"]))
                    return failure("review_required：原报告未通过，未重新验收。"
                                   + review_message(preservation),
                                   target_check=evidence.get("target_check"), preservation=preservation)
                raise ValueError("Report was not accepted")
            result = verify_postwrite(
                report["output"], evidence["cells"], report["prewrite"], evidence["backup"],
                expected_sheets=evidence["sheet_structure"]["expected"],
            )
            if result["file_after"]["sha256"] != evidence["file_after"]["sha256"]:
                result.update(status="failed", exit_code=1, error="Workbook changed after acceptance")
            elif result["status"] == "passed" and "column_structure" not in evidence:
                checked = check_preservation(evidence["backup"]["path"], report["output"], report["operations"])
                result["preservation"] = checked
                if checked["status"] != "passed":
                    result.update(status="review_required", exit_code=1)
        else:
            result = run_request(read_json(args.request))
        result = {"api_version": API_VERSION, "package_version": __version__, **result}
        rendered = json.dumps(result, ensure_ascii=False, indent=2)
        if args.output:
            with output_path(args.output, "verify").open("x", encoding="utf8") as stream:
                stream.write(rendered + "\n")
        print(rendered)
        return int(result.get("exit_code", 0))
    except Exception as exc:
        return failure(exc)
