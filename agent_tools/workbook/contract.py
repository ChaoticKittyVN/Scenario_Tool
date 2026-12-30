from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from ..common.cli import Parser
from ..common.artifacts import save_report


UTAGE_STANDARD_COLUMNS = [
    "Command",
    "Arg1",
    "Arg2",
    "Arg3",
    "Arg4",
    "Arg5",
    "Arg6",
    "WaitType",
    "Text",
    "PageCtrl",
    "Voice",
    "WindowType",
]


@dataclass
class Finding:
    severity: str
    code: str
    message: str
    source: str = ""
    data: dict[str, Any] = field(default_factory=dict)


def add(
    findings: list[Finding],
    severity: str,
    code: str,
    message: str,
    source: str = "",
    data: dict[str, Any] | None = None,
) -> None:
    findings.append(Finding(severity, code, message, source, data or {}))


def load_generator_contract(repo: Path, engine: str) -> tuple[dict[str, dict[str, Any]], dict[str, list[str]], list[Finding]]:
    findings: list[Finding] = []
    from core.sentence_generator_manager import SentenceGeneratorManager
    manager = SentenceGeneratorManager(engine)
    manager.load()

    if not manager.generator_classes:
        add(findings, "error", "NO_GENERATORS", f"未发现 {engine} 的 sentence generator。", str(repo))

    definitions: dict[str, list[tuple[str, Any]]] = defaultdict(list)
    configs: dict[str, dict[str, Any]] = {}

    for generator_class in manager.generator_classes:
        class_config = getattr(generator_class, "param_config", {}) or {}
        for param_name, config in class_config.items():
            source = f"{generator_class.__module__}.{generator_class.__name__}"
            definitions[param_name].append((source, config))
            if isinstance(config, dict):
                configs[param_name] = config
                translate_type = config.get("translate_type")
                validate_type = config.get("validate_type")
                if translate_type and validate_type:
                    add(
                        findings,
                        "warning",
                        "BOTH_TRANSLATE_AND_VALIDATE",
                        f"参数 {param_name} 同时声明 translate_type 和 validate_type；当前管理器只会收集 translate_type。",
                        source,
                    )

    for param_name, entries in sorted(definitions.items()):
        distinct_configs = {repr(config) for _, config in entries}
        if len(entries) > 1 and len(distinct_configs) > 1:
            sources = [source for source, _ in entries]
            add(
                findings,
                "warning",
                "DUPLICATE_PARAM_CONFIG",
                f"参数 {param_name} 被多个 generator 声明，后加载配置可能覆盖前者：{', '.join(sources)}",
                data={"parameter": param_name, "generators": sources},
            )

    types = manager.get_validate_params()
    return configs, types, findings


def inspect_workbook(path, include_rows=False):
    book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        sheets = []
        for sheet in book.worksheets:
            rows = sheet.iter_rows(values_only=True)
            headers = ["" if v is None else str(v) for v in next(rows, ())]
            sample = [["" if v is None else str(v) for v in row] for row in rows] if include_rows else []
            sheets.append(dict(name=sheet.title, columns=len(headers), headers=headers, sampleRows=sample))
        return {"sheets": sheets, "definedNames": [{"name": name} for name in book.defined_names]}
    finally:
        book.close()


def sheet_by_name(workbook: dict[str, Any], name: str) -> dict[str, Any] | None:
    return next((sheet for sheet in workbook.get("sheets", []) if sheet.get("name") == name), None)


def choose_scenario_sheet(workbook: dict[str, Any], requested: str | None) -> dict[str, Any] | None:
    if requested:
        return sheet_by_name(workbook, requested)
    candidates = [sheet for sheet in workbook.get("sheets", []) if sheet.get("name") != "参数表"]
    return max(candidates, key=lambda item: int(item.get("columns", 0)), default=None)


def normalized_defined_names(workbook: dict[str, Any]) -> set[str]:
    names = set()
    for item in workbook.get("definedNames", []):
        name = str(item.get("name", ""))
        names.add(name.split("!", 1)[-1])
    return names


def audit_mapping_workbook(
    path: Path,
    translate_types: list[str],
    findings: list[Finding],
) -> dict[str, Any] | None:
    if not path.exists():
        if translate_types:
            add(
                findings,
                "error",
                "PARAM_DATA_MISSING",
                f"存在 translate_type，但参数映射工作簿不存在：{path.name}",
                str(path),
            )
        else:
            add(findings, "info", "PARAM_DATA_ABSENT", f"参数映射工作簿不存在：{path.name}", str(path))
        return None

    workbook = inspect_workbook(path, include_rows=True)
    sheets = {sheet.get("name"): sheet for sheet in workbook.get("sheets", [])}

    for param_type in translate_types:
        if param_type not in sheets:
            add(
                findings,
                "error",
                "MAPPING_TYPE_MISSING",
                f"translate_type {param_type} 在 {path.name} 中没有同名工作表。",
                str(path),
                {"parameter_type": param_type, "workbook": str(path)},
            )

    for sheet_name, sheet in sheets.items():
        headers = [str(value) for value in sheet.get("headers", [])]
        if "模板" in str(sheet_name) and not headers:
            continue
        if "ExcelParam" not in headers or "ScenarioParam" not in headers:
            add(
                findings,
                "warning",
                "MAPPING_HEADERS_MISSING",
                f"映射工作表 {sheet_name} 缺少 ExcelParam 或 ScenarioParam 表头。",
                str(path),
            )
            continue

        excel_index = headers.index("ExcelParam")
        scenario_index = headers.index("ScenarioParam")
        extra_indexes = [
            index for index in range(len(headers)) if index not in {excel_index, scenario_index}
        ]
        excel_values: list[str] = []
        blank_scenarios: list[str] = []
        for row in sheet.get("sampleRows", []):
            if not isinstance(row, list):
                continue
            excel_value = str(row[excel_index]).strip() if excel_index < len(row) else ""
            scenario_value = str(row[scenario_index]).strip() if scenario_index < len(row) else ""
            if excel_value:
                excel_values.append(excel_value)
                has_composite_value = any(
                    index < len(row) and str(row[index]).strip() for index in extra_indexes
                )
                if not scenario_value and not has_composite_value:
                    blank_scenarios.append(excel_value)

        duplicates = sorted(value for value, count in Counter(excel_values).items() if count > 1)
        if duplicates:
            add(
                findings,
                "error",
                "DUPLICATE_EXCEL_PARAM",
                f"映射工作表 {sheet_name} 存在重复 ExcelParam：{', '.join(duplicates[:10])}",
                str(path),
            )
        if blank_scenarios and sheet_name in translate_types:
            add(
                findings,
                "warning",
                "BLANK_SCENARIO_PARAM",
                f"映射工作表 {sheet_name} 有 ExcelParam 但 ScenarioParam 为空：{', '.join(blank_scenarios[:10])}",
                str(path),
            )
    return workbook


def main(argv=None):
    parser = Parser(description="Audit workbook headers against the engine generator definitions")
    parser.add_argument("--engine", choices=["renpy", "naninovel", "utage", "letsgal"], required=True)
    parser.add_argument("--workbook", type=Path, required=True, action="append")
    parser.add_argument("--sheet")
    parser.add_argument("--param-data", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    configs, types, findings = load_generator_contract(Path.cwd(), args.engine)
    params = args.param_data or Path("param_config") / f"param_data_{args.engine}.xlsx"
    audit_mapping_workbook(params, types["translate_types"], findings)
    expected = sorted(set(types["translate_types"] + types["validate_types"]))
    for path in args.workbook:
        audit_workbook(path, args.sheet, configs, expected, args.engine, findings)
    counts = Counter(item.severity for item in findings)
    report = dict(engine=args.engine, workbooks=list(map(str, args.workbook)),
                  param_data=str(params), findings=[asdict(item) for item in findings])
    save_report(args.output, "contract", report, {"counts": counts})
    return int(bool(counts["error"]))


def audit_workbook(
    workbook_path: Path,
    sheet_name: str | None,
    configs: dict[str, dict[str, Any]],
    expected_types: list[str],
    engine: str,
    findings: list[Finding],
) -> dict[str, Any]:
    workbook = inspect_workbook(workbook_path)
    scenario_sheet = choose_scenario_sheet(workbook, sheet_name)
    if scenario_sheet is None:
        add(
            findings,
            "error",
            "SCENARIO_SHEET_MISSING",
            "找不到演出数据工作表。",
            str(workbook_path),
            {"workbook": str(workbook_path)},
        )
        return workbook

    headers = [str(value).strip() for value in scenario_sheet.get("headers", []) if str(value).strip()]
    header_counts = Counter(headers)
    duplicate_headers = sorted(header for header, count in header_counts.items() if count > 1)
    if duplicate_headers:
        add(
            findings,
            "error",
            "DUPLICATE_HEADERS",
            f"工作表 {scenario_sheet['name']} 存在重复列名：{', '.join(duplicate_headers)}",
            str(workbook_path),
        )

    generator_params = set(configs)
    required = generator_params
    if engine == "letsgal":
        # Native chapters accept a sparse sheet. TXT generator declarations
        # include legacy aliases that need not appear in the native template.
        from engines.letsgal.chapter_builder import SUPPORTED
        generator_params = SUPPORTED - {"Code"}
        required = {"Note", "Index", "Text"}
    missing_columns = sorted(required - set(headers))
    if missing_columns:
        add(
            findings,
            "error",
            "GENERATOR_COLUMNS_MISSING",
            f"{len(missing_columns)} 个 generator 参数在演出表格中没有同名列：{', '.join(missing_columns)}",
            str(workbook_path),
            {
                "workbook": str(workbook_path),
                "sheet": str(scenario_sheet["name"]),
                "columns": missing_columns,
            },
        )

    undeclared_columns = sorted(set(headers) - generator_params)
    if undeclared_columns:
        add(
            findings,
            "info",
            "WORKBOOK_ONLY_COLUMNS",
            f"{len(undeclared_columns)} 个列未由 param_config 声明，可能由流程层处理或已废弃：{', '.join(undeclared_columns)}",
            str(workbook_path),
        )

    parameter_sheet = sheet_by_name(workbook, "参数表")
    if expected_types and parameter_sheet is None:
        add(
            findings,
            "error",
            "PARAMETER_SHEET_MISSING",
            "工作簿缺少 参数表。",
            str(workbook_path),
            {"workbook": str(workbook_path)},
        )
    elif parameter_sheet is not None:
        parameter_headers = {
            str(value).strip() for value in parameter_sheet.get("headers", []) if str(value).strip()
        }
        missing_types = sorted(set(expected_types) - parameter_headers)
        if missing_types:
            add(
                findings,
                "error",
                "VALIDATION_TYPES_MISSING",
                f"参数表缺少 generator 引用的参数类型：{', '.join(missing_types)}",
                str(workbook_path),
                {"workbook": str(workbook_path), "parameter_types": missing_types},
            )

        defined_names = normalized_defined_names(workbook)
        missing_names = sorted(
            param_type for param_type in expected_types if f"{param_type}List" not in defined_names
        )
        if missing_names:
            add(
                findings,
                "warning",
                "NAMED_RANGES_MISSING",
                f"缺少预期命名区域：{', '.join(name + 'List' for name in missing_names)}",
                str(workbook_path),
                {"workbook": str(workbook_path), "parameter_types": missing_names},
            )

    if engine == "utage":
        keys = sorted(
            {
                str(config.get("key"))
                for config in configs.values()
                if isinstance(config, dict) and config.get("key")
            }
        )
        custom_keys = [key for key in keys if key not in UTAGE_STANDARD_COLUMNS]
        if custom_keys:
            add(
                findings,
                "info",
                "UTAGE_CUSTOM_OUTPUT_KEYS",
                f"Utage generator 声明了非标准输出字段，将追加在标准列之后：{', '.join(custom_keys)}",
            )
    return workbook
