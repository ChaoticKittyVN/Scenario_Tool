# Agent 工具箱

第一次使用请按[首次试用指南](testing.md)检查环境、试读样表、生成审阅页并核验修改副本。示例可在项目仓库内直接创建。

从仓库根目录运行，Python 3.10+，无需个人 Skill。用 `python -m pip install -r agent_tools/requirements.txt` 安装表格依赖。只有 `apply` 需要 Windows、桌面 Excel 和 pywin32。`delta` 需要 Git；`contract` 使用主仓库引擎及其依赖。命令中的 `python` 可替换为实际解释器。

```powershell
python -m agent_tools --version
python -m agent_tools doctor
python -m agent_tools doctor --require read --require review
python -m agent_tools --help
python -m agent_tools read --help
python -m agent_tools inspect --workbook "sample_excel/Naninovel版演出表格.xlsx" --sheet sample_sheet --max-styled 2
python -m agent_tools read --workbook "sample_excel/Naninovel版演出表格.xlsx" --sheet sample_sheet --row-range 2-6 --columns Index,Name,Text
python -m agent_tools snapshot --workbook "sample_excel/Naninovel版演出表格.xlsx" --sheet sample_sheet
```

命令结果为 UTF-8 JSON。`read`、`inspect`、`verify` 直接输出结果；其余命令返回摘要与 `output` 路径，默认在 `.agents/work/<命令名>/` 新建文件。支持 `--output` 的命令可指定 `.agents/work/任务名/文件名.扩展名`，不能覆盖已有文件。`read`、`inspect`、`plan` 仍兼容 `--path`，`columns` 仍兼容位置参数。

退出码 0 表示已执行，报告仍可能含警告。输入或参数解析错误通常返回 2；执行失败、写入或回读未通过、审计发现阻断项返回 1。异常时从标准错误读取 `status`、`exit_code`、`error`，例如 `{"status":"failed","exit_code":2,"error":"缺少表头"}`。已完成但发现问题的审计或验证会把结果写到标准输出，请同时核对退出码。

## 环境自检

`doctor` 可以在安装依赖前运行。默认检查 `read`、`inspect`、`plan`、`verify`、`generate`。重复传 `--require` 可以改为只要求指定能力，例如写表前用 `--require apply`，桌面版用 `--require gui`。退出码 0 表示指定能力的前提齐全，1 表示有缺项，2 表示参数错误。按 `failed` 和 `capabilities` 查原因，`suggestions` 也可能列出可选的安装项。

此命令检查依赖版本和导入、Git 路径、Windows Excel 注册、引擎选择及生成器接口。它不启动 Excel、不执行项目生成器、不安装依赖，也不验证实际素材或游戏运行。`--version` 在上游读取 `VERSION`，同步到其他仓库后读取 `cks-sync.json` 中的工具组件版本；这不代表项目引擎版本。

## 修改工作簿

`contract` 只检查生成器定义、表头、参数源与命名范围，不自动修复。省略 `--sheet` 时检查除“参数表”之外列数最多的表。`plan` 和 `apply` 一次处理一本 `.xlsx`，可包含多张工作表。

```powershell
python -m agent_tools contract --engine naninovel --workbook "sample_excel/Naninovel版演出表格.xlsx" --sheet sample_sheet
python -m agent_tools contract --engine letsgal --workbook "sample_excel/LetsGal版演出表格.xlsx" --sheet sample_letsgal
```

将下面的示例保存为 `.agents/work/changes.json`。`row` 为从 1 开始的 Excel 物理行，第 1 行是表头；`expected` 必填，`where` 是对同一行其他列的额外检查。空单元格用 `null`，不要用空字符串。默认精确核对类型；需按数值核对时可为改单添加 `"comparison":"numeric"`。

```json
{
  "corrections": [
    {"sheet":"sample_sheet","row":2,"where":{"Index":1},"column":"Name","expected":"说话人","value":"示例角色"}
  ]
}
```

```powershell
python -m agent_tools plan --workbook "sample_excel/Naninovel版演出表格.xlsx" --changes .agents/work/changes.json --output .agents/work/plan.json
# 检查 plan.json 的 source、changes 和 operations 后再执行
$result = python -m agent_tools apply .agents/work/plan.json | ConvertFrom-Json
if ($LASTEXITCODE -eq 0) { python -m agent_tools verify --report $result.report }
```

`apply` 默认不改原文件。在 `.agents/work/apply/edit-*/` 保留 `before.xlsx`、`result.xlsx` 和 `report.json`。原地替换要显式传 `--in-place`，要求同盘且源工作簿已关闭。此时验收后的 `result.xlsx` 移到原路径，`output` 指向原表。任何失败均返回非零，先查错误信息和该次工作目录；不要把残留的工作副本当成交付文件。不能将承载团队反馈审批的计划转换为此格式来跳过审核。

`verification.target_check` 是目标回读结果。即使目标通过，非目标区域变化仍会触发 `review_required`。`verification.preservation` 列出差异总数、分类和前 12 项位置，可能包含字体、字号、数字格式或默认行高的前后值。`possible_excel_defaults` 只提示可能原因。对这类被拦截的报告运行 `verify --report` 会显示原报告中的差异并返回非零，不会将它转为通过。

`verify --report` 会重新读取输出文件和备份，核对哈希、目标单元格与工作表结构。独立核验使用存储值，不计算公式。精确改单会比较非目标格的值、类型和样式，以及行列尺寸、默认行高和合并范围。结构操作的目标表按操作核验，移列、删空列另查格式、筛选及验证范围。验收不保证所有 Excel 特性等价。若 Excel 首次保存改写字体、行高等，查看报告的 `verification.preservation.differences`。`review_required` 会阻止替换，不能将该副本当作通过验收的结果。

结构修改用 `operations` 代替 `corrections`，操作按顺序执行。例如：

```json
{"operations":[{"op":"ensure_column","sheet":"sample_sheet","header":"ReviewNote"}]}
```

| 操作 | 除 `op`、`sheet` 以外的字段 |
|---|---|
| `ensure_sheet`、`rename_sheet` | 创建缺失工作表无需其他字段；改名用 `new` |
| `rename_header`、`ensure_column` | `old` / `new`；补列用 `header`，可选 `position`、`copyFromPosition`（列序号从 1 开始） |
| `set_column_validation` | `header`、`validationType`，使用命名范围 `<类型>List`，可选 `validationEndRow` |
| `upsert_mapping` | `excelParam`、`scenarioParam`，工作表须有 ExcelParam 和 ScenarioParam 列 |
| `move_column`、`delete_empty_columns` | `source` / `destination` 或 `columns` 数组，如 `["B","D"]`；只能与这两类操作组合 |
| `delete_blank_rows` | `rows` 为不重复的物理行号数组，须单独执行，含公式的行不算空行 |

真实 Excel 测试默认关闭。在 Windows 上设置 `$env:CKS_TEST_EXCEL='1'`，再运行 `python -m pytest tests/agent_tools`，测试只在临时工作簿上执行。

## 表格

- `read` 第 1 行为表头。`--row-range` 包含两端，保留没有 Index 的技术行。按编号筛选改用 `--index-range 1-10 --include-source-rows`。多个 `--where 列名=值` 须同时满足，空值写成 `--where Name=`。`sourceRows` 与 `rows` 一一对应。
- `inspect` 可重复 `--sheet`，省略时检查整本，返回公式和样式信息；`read`、`snapshot` 读取已存值，不重算公式。
- `snapshot` 输出 TSV，默认列 `sheet,row,Name,Text`。非标准表头可传 `--header-row 3 --map 说话人=Name --map 台词=Text --map 备注=Note`。映射列全空的行跳过，行号仍指向原表。

## 资源

```powershell
python -m agent_tools inventory --resource-root sample_excel
python -m agent_tools delta --repo . --since HEAD --path engines --path sample_excel
python -m agent_tools columns --workbook "sample_excel/Naninovel版演出表格.xlsx" --sheet sample_sheet --column Music --param-data param_config/param_data_naninovel.xlsx
```

`delta` 从起始提交的第一父版本对比到 `--head`（默认 HEAD），只列最终仍存在的新增文件，不包含工作区改动。`columns` 可追加 `--mapping-module param_config/param_mappings.py` 对照导出的字典，不执行 Python 文件。可传 `--resource-root` 对照不带扩展名的资源名或相对路径。按列名匹配同名参数表，`ExcelParam` 为表内值，`ScenarioParam` 为目标名。此检查不模拟引擎的资源拼接规则。

`columns` 可重复 `--workbook`、`--sheet` 和 `--column`。每本工作簿分别检查指定的每张表；省略 `--sheet` 时扫描全部表，包括参数表。可用 `--sheet-prefix 章节 --part-range 1-3` 选择章节01到章节03，省略前缀时兼容 `part_`。查看报告的 `scope.coverage`；缺表、缺列或重复表头均返回 1，重名表头所在工作表会跳过，不推测应使用哪一列。

## 离线审阅

```powershell
python -m agent_tools review agent_tools/example-review.json
python -m agent_tools review agent_tools/example-review.json --check .agents/work/feedback.json
```

第一条生成可独立打开的 HTML。选择意见并导出，保存为第二条命令所用的文件名。核对输出为 JSON，必须包含全部条目且版本一致。“需修改”必须写备注。项目侧自建方案时可按需调用 `agent_tools.review.sources` 中的 `records`、`sheets`、`face` 读取物理行或登记已选图片，不需要把项目规则放入工具仓库。

实际任务请复制示例到 `.agents/work/`，在方案顶层用 `sources` 映射来源标签到文件路径，如 `{"演出表":"原稿.xlsx"}`。路径相对于方案文件；只有声明的来源和实际引用的图片参与文件指纹核对。图片目录 `images` 形如 `{"A":{"actor":"小夏","label":"原图","file":"a.png"}}`。条目用 `pair` 给出左右图片 ID；差分类还需 `actor`、`quote` 或 `context`，缺图时填写 `gap`。图片嵌入页面，无需另发素材目录。
