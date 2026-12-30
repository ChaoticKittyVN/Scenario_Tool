# ChaoticKitty Scenario Tool

用 Excel 编排视觉小说演出，生成 Ren'Py、Naninovel、Utage 脚本或 [LetsGal Studio 4 原生章节](docs/letsgal-code-engine.md)。演出人员可以从图形界面选择工作簿和章节，团队的 Agent 也可以用仓库自带的命令查表、核对资源、生成审阅页和执行明确的修改。

[当前代码版本](VERSION) · [更新日志](CHANGELOG.md) · [Agent 工具箱](agent_tools/README.md) · [项目同步与初始化](docs/sync-agent-tools.md)

## 第一次使用

在仓库根目录执行下列命令。推荐 Python 3.10.2 或更高版本。各步骤使用同一个 Python 解释器；Windows 上也可以将命令中的 `python` 统一换成 `py`。

```powershell
python -m agent_tools --version
python -m agent_tools doctor
```

自检可在安装依赖前运行。输出会列出当前解释器、依赖版本、项目引擎、缺少的能力和安装建议。按用途选择一种安装方式：

| 用途 | 安装命令 | 安装后检查 |
| --- | --- | --- |
| 完整桌面版，含 GUI 和全部命令 | `python -m pip install -r requirements.txt` | `python -m agent_tools doctor --require gui` |
| 命令行生成、查表和审阅 | `python -m pip install -r agent_tools/requirements.txt` | `python -m agent_tools doctor` |
| 还需要写入工作簿 | 在 Windows 安装上述任一套依赖并准备桌面 Excel | `python -m agent_tools doctor --require apply` |

不需要安装私人 Skill。自检报告中的 `ready` 表示具备检查到的前提条件，不能代替实际工作簿或游戏验收。

## 从一件小事开始

**演出人员**：运行 `python run_gui.py`。在脚本生成页核对引擎和输入、输出目录，可指定一本工作簿，或进一步指定其中一张表。批量生成前先检查 `config.yaml`，把待生成的表格放在配置的输入目录。命令行等价入口是 `python generate_scenario.py`，使用 `--workbook` 时可附带 `--sheet`，结果位于配置输出目录下的 `指定导出/`。

**使用 Agent 的成员**：先读 [AGENTS.md](AGENTS.md)。下面两条命令分别读取样表和生成一个可离线打开的审阅页，不修改 Excel：

```powershell
python -m agent_tools read --workbook "sample_excel/Naninovel版演出表格.xlsx" --sheet sample_sheet --row-range 2-6 --columns Index,Name,Text
python -m agent_tools review agent_tools/example-review.json
```

打开第二条命令返回的 `output` 路径。计划、审阅材料、备份与验证报告保存在 `.agents/work/`。修改工作簿时按 `plan → apply → verify` 核对结果；默认生成副本，只有显式指定 `--in-place` 才会在验收通过后替换原表。详见[修改工作簿](agent_tools/README.md#修改工作簿)。

**项目负责人**：用上游的 `python tools/sync_agent_tools.py --target "项目仓库路径"` 查看要更新的通用文件、冲突与 Git 忽略项。新项目附加 `--init-project ferry-team --project-name "项目名称"` 可预览缺少的团队入口。先看[同步和回退说明](docs/sync-agent-tools.md)，再决定是否应用。

## 样表与输出

| 引擎 | 输入示例 | 默认输出 |
| --- | --- | --- |
| Ren'Py | [演出表格](sample_excel/Ren'Py版演出表格.xlsx) | `sample_sheet.rpy` |
| Naninovel | [演出表格](sample_excel/Naninovel版演出表格.xlsx) | `sample_sheet.nani` |
| LetsGal Studio 4 | [演出表格](sample_excel/LetsGal版演出表格.xlsx) | 已有章节的 `.json` 副本，例如 `sample_letsgal.json` |
| Utage | 使用项目已有表格，宏定义见 [宏表](param_config/macro_data_utage.xlsx) | `<工作簿名>_输出脚本.xlsx` |

每次只使用当前引擎的样表。首次试跑见[快速开始](docs/markdown/getting-started.md#第一个示例)。LetsGal 在没有工程时可先导出 TXT 查看指令，生成 JSON 前须匹配实际章节和资源。

### 新建与修改演出表

在工具箱打开「新建演出工作簿」，或按需要选下面一种方式。两者都拒绝覆盖已有文件。

```powershell
# 原样复制，包括示例行、格式、下拉和参数表。复制不需要 Excel。
python tools/create_workbook.py --template "sample_excel/Naninovel版演出表格.xlsx" --output "input/第一章.xlsx"
# 用 Windows 桌面 Excel 新建，只写指定表头。录入时在 Note 列末尾添加 END。
python tools/create_workbook.py --output "input/第二章.xlsx" --sheet CH02 --columns Index,Ignore,Note,Name,Text
```

Windows 下，参数表同步、Index 填充、智能填表及改动和语音同步使用独立 Excel 进程修改副本，回读通过后才替换对应原表。没有变化时无需启动 Excel。COM 失败不会自动换用其他写入器。非 Windows 环境沿用 openpyxl 写入副本，同样需要通过回读。读表、干跑、生成映射和脚本导出不依赖 Excel。

出现 `review_required` 时，按报错路径查看 `.agents/work/workbook-edits/` 下的 `report.json`、`before.xlsx` 和 `result.xlsx`。先确认目标值及非目标区域变化，勿直接用未通过的副本覆盖原表。批量任务按工作簿验收，一本失败时已完成的其他文件不会回滚。

## 日常制作

- 维护参数和差分：用 `update_param.py` 管理源表、映射和下拉列表。可按项目启用独立音频资料、导出差分文档。
- 处理台本：使用 `tools/` 完成 Index、智能填表、配音与翻译导出、字数统计和语音同步。
- 核对资源：用 `agent_tools columns` 定位表内映射问题；引擎实际资源验证和同步仍使用 `tools/validate_resources.py` 与 `tools/sync_resources.py`。


## 📚 文档

### 用户文档

- [快速开始](docs/markdown/getting-started.md) - 安装和基本使用
- [配置说明](docs/markdown/configuration.md) - 引擎配置和路径设置
- [参数映射](docs/markdown/param-mapping.md) - 参数映射管理
- [工具脚本](TOOLS_README.md) - 工具箱、字数统计和批量工作流
- [更新日志](CHANGELOG.md) - 版本变更记录
- [资源管理](docs/markdown/resource-management.md) - 资源验证和同步
- [常见问题](docs/markdown/faq.md) - 常见问题解答

### 开发文档

- [测试指南](docs/markdown/testing.md) - 运行和编写测试
- [开发指南](docs/markdown/development.md) - 贡献代码和开发环境
- [架构设计](docs/markdown/architecture.md) - 项目架构和设计理念

---

## 🏗️ 项目结构

```
scenario_tool/
├── agent_tools/    # Agent CLI
├── .agents/skills/ # Team skills
├── templates/team/ # Project templates
├── core/           # 核心框架
│   └── excel_management       # Excel表格操作类
├── engines/        # 引擎实现（Ren'Py、Naninovel、Utage、LetsGal）
├── gui/            # GUI 界面
├── tests/          # 测试代码
├── docs/           # 文档
├── param_config/   # 参数映射配置
├── input/          # Excel 输入目录
└── output/         # 脚本输出目录
```

---

## ⌨️ 常规工作流程

```mermaid
graph LR
    A[在input文件夹中放入需要的演出表格] --> B
    B[编辑 param_data、可选 variant_data 和已启用的 audio_data] --> C
    C[执行update_param] --> D
    D[在演出表格中确认数据验证后进行演出参数填写] --> E
    E[执行generate_scenario] --> F
    F[从output文件夹中获取需要的脚本文件]
```

---

## 🧰 附加功能

除基础的演出脚本生成外，项目还提供以下可直接执行的 Python 工具。所有命令均应在项目根目录运行。

### 独立音频资料

`param_config/audio_data.xlsx` 提供 Music / Ambience / Sound 三张无格式工作表，每张仅有两列映射和六个中文维度。显式启用 `audio_data` 后，统一映射及参数候选由 `update_param.py` 更新；音频资料可用 `--audio-doc-only` 导出，自动导出开关为 `audio_doc_export`。旧项目默认沿用 `param_data`。

可直接填写或复制该空白表。文件选择、冲突规则和使用方法见[音频资料说明](docs/markdown/audio-data.md)。

### 自动整理 Index

按照有效文本行预览并重新填写连续的 `Index` 序号：

```bash
# 先预览，不修改文件
python tools/fill_scenario_index.py --input ./input --dry-run

# 写到新目录，保留原表
python tools/fill_scenario_index.py --input ./input --output ./output/index

# 省略 --output 时原地修改
python tools/fill_scenario_index.py --input ./input
```

副本模式支持 `.xlsx`，保留原文件名，拒绝覆盖已有输出和使用相同输入输出目录。`--dry-run` 不写入副本。执行前注意重排编号会影响已分发的配音和翻译表。

### 智能参数填充

根据 YAML 规则填充默认值、继承上下文或生成规则化参数：

```bash
# 使用模块入口，并先进行干跑预览
python -m tools.smart_fill --config ./config/filling_rules.yaml --input-dir ./input --dry-run
```

正式执行前应先确认规则文件可以被 YAML 正确解析，并检查干跑结果。

### 配音、翻译与审查导出

```bash
# 导出配音台本；默认直接抓取演出表格的 Voice 列
python tools/export_dubbing_script.py --sort Name Idx

# 按原有自动预设规则生成 Voice 文件名
python tools/export_dubbing_script.py --voice-mode auto-preset --sort Name Idx

# 限定角色和工作表，并输出同步工具可直接使用的定位列
python tools/export_dubbing_script.py --characters 主角 --sheets Scene01 --sync-ready

# 合并导出翻译表格
python tools/export_translation_script.py --merge

# 导出供人工或 AI 审查的纯文本
python tools/export_script_review.py
```

默认输出目录分别为：

- `output/dialogue_exports/`
- `output/translation_exports/`
- `output/script_review/`

### 文本与语音改动同步

将审查表格中的文本或语音文件名回写到原始演出表格：

```bash
# 文本改动预览
python tools/sync_changes.py --input ./input --changes ./input/sync/review.xlsx --dry-run

# 语音改动预览
python tools/sync_voice_changes.py --input ./input --changes ./input/sync/voice.xlsx --dry-run
```

同步工具正式运行时仍会原地修改 Excel 文件。语音同步以 `Index` 为主要定位值，`Idx` 只辅助校验；导出时可使用 `--sync-ready` 直接生成 `ExcelFilename`、`SheetName`，语音同步工具也兼容默认的 `Filename`、`Sheet`。

文本同步同时支持原有 `Text` 新值格式，以及包含 `OriginalText`、`ProposedText`、`Decision` 的 AI/ASR 审核计划格式。审核格式只处理已批准记录，并在写入前确认原文未发生变化。

### 资源验证与同步

```bash
# 检查演出表格引用的资源是否存在
python tools/validate_resources.py

# 根据验证报告同步缺失资源
python tools/sync_resources.py
```

验证报告保存在 `output/validation_reports/`。资源同步为交互式操作，建议先选择干跑模式预览复制计划。

### 语音测试脚本生成

从配音台本生成仅包含语音相关内容的测试脚本：

```bash
python -m tools.voice_only_script_generate --input ./input/voice --output ./output/voice_test
```

配音台本通常需要包含 `Name`、`Text`、`Voice` 和 `Index` 列。

### 字数统计与批量工作流

```bash
# 按正式生成规则统计 input 中的演出文本
python tools/count_words.py

# 预览一套批量工作流
python tools/run_workflow.py --workflow config/workflows/prepare_and_generate.yaml
```

工具参数、GUI 工具箱和工作流 YAML 的完整说明见 [TOOLS_README.md](TOOLS_README.md)。

---

## 📝 反馈与已知限制

使用过程中可以重点反馈：

- 工具上手难度
- 工具使用的效率提升
- 需要优化的不便之处

**反馈方式**：
1. 前往issues页面提出反馈
2. 描述问题出现的情况
3. 提供示例文件（如可能）
4. 截图错误信息

**已知限制**：
- 不支持Excel合并单元格
- 暂不支持.xlsm格式（宏文件）
- 工作表名称不能包含特殊字符 `: \ / ? * [ ]`

---

## 🤝 贡献

欢迎贡献！请查看 [开发指南](docs/markdown/development.md) 了解如何参与项目。

### 开发环境设置

```bash
# 安装开发依赖
python -m pip install -r requirements.txt -r requirements-dev.txt

# 运行测试
pytest tests/ -v
```

---

## 🔒 安全说明

本工具仅处理本地文件，不会上传任何数据到网络。所有配置和脚本数据都保存在本地。

---

## 📄 许可证

使用 Apache 2.0 License

---

## 🔗 相关链接

- [快速开始指南](docs/markdown/getting-started.md) - 5 分钟上手
- [完整文档](docs/markdown/) - 查看所有文档
- [常见问题](docs/markdown/faq.md) - 遇到问题？先看这里

---

## 🔧 反馈与建议

请前往GitHub的 [issues页面](https://github.com/ChaoticKittyVN/Scenario_Tool/issues) 进行反馈。

反馈建议内容包括BUG、新的引擎支持（需要确认是否普遍使用）、其他功能。
**对于个别引擎的、基于项目要求而产生的对参数以及参数生成逻辑的需求等，不包含在该部分收集的反馈中。**

---

## 🐱 开发者的话

感谢您的支持与使用！


本工具的基础版本在生成演出的功能上采用了固定的模式。
如果您是第一次接触Python或者没有代码经验，在需要自定义生成演出的参数与逻辑的情况下，可能会遇到困难。


推荐您与有程序经验的开发者进行合作，或者联系我们提供基本的帮助。


在使用了本工具的情况下，您发布的游戏中，仅以我个人希望：
- 在工作人员名单中或其他可见位置展示本工作室的logo，并注明使用了本工具。
- 在本工作室合作参与开发的情况，游戏启动画面或其他重要的展示开发者的画面中，展示本工作室的logo。
  
**以上仅作为建议，并非强制要求。**

---

**最后更新**: 2026-08-05
