---
name: chaotic-vn-cks-tools
description: 用 ChaoticKitty Scenario Tool 仓库的 agent_tools 读演出表、查参数和资源、生成或核对离线审阅页、按明确改单修改及验证 Excel。适合需要调用仓库脚本的视觉小说协作；演出设计、审批和项目规则由上游决定。
---

在含 `agent_tools/__main__.py` 的工具仓库根目录执行 `python -m agent_tools <命令> --help`。首次使用或环境变动时，先用 `python -m agent_tools doctor --require <命令>` 检查所需能力。先确认目标工作簿和资源根目录；跨仓库传绝对路径。输入格式、示例及环境要求见[工具箱说明](../../../agent_tools/README.md)。脚本由仓库提供，不依赖本机其他 Skill。

用户要求首次试用、验收安装或测试整套工具时，按[首次试用指南](../../../agent_tools/testing.md)使用临时样表，逐项报告通过、失败或未测。日常命令无需跑整套试用。

| 目标 | 选择 |
|---|---|
| 读对白或技术行 | `read --workbook … --sheet … --row-range 2-8`。物理行不同于 Index；按 Index 筛选时加 `--include-source-rows`。样式和公式用 `inspect`，列映射快照用 `snapshot`。 |
| 查资源或缺列 | 目录用 `inventory`，Git 新增用 `delta`，资源列和映射用 `columns`，生成器与表头约定用 `contract`。查看覆盖范围与未检查项；引擎实际文件解析走 `tools/validate_resources.py`。 |
| 生成审阅页或核对意见 | `review` 使用给定方案和来源；`review --check` 核对同一版本。意见文件不能直接当写表计划。 |
| 执行明确的单元格或结构修改 | `plan` → 核对源文件、物理行、旧值、目标及范围 → `apply` → `verify --report`。默认生成副本；仅明确要求原地修改时加 `--in-place`。 |

本地计划、报告、备份只放 `.agents/work/`。出现冲突、非零退出或 `review_required`，保留报告，说明未通过的项目，不把工作副本当交付文件。不可去掉审批字段改走普通写入。需要推断演出、迁移 Note、插行、标色或执行反馈审批时，交还对应项目流程；不要将其规则写入公共工具。
