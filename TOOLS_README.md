# Tools 工具脚本使用说明

## 概述

`tools/` 目录包含辅助工具脚本。当前直接执行具体脚本；需要串联多个工具时使用 `tools/run_workflow.py`。`run_tool.py` 仍处于规划阶段，不作为可用入口。

## 📖 使用方法

### GUI 工具箱

运行 `python run_gui.py` 后打开“工具箱”标签页。页面会扫描 `tools/*.py`，从源码中读取模块说明和 `argparse.add_argument`，动态生成参数控件；新增标准 argparse 工具时不需要再修改主窗口代码。

- 工具在独立 Python 子进程中执行，工作目录固定为仓库根目录。
- 支持实时输出、交互输入和停止进程。
- 声明 `--dry-run` 的工具默认启用预览模式。
- 取消预览或执行没有 dry-run 的工具前，窗口会再次确认。
- 无法自动表达的参数可放在“附加参数”中，每行作为一个独立参数传递。

工具箱默认使用启动 GUI 的 Python。可在“默认配置”页的“本机 GUI 设置”中选择其他 Python；该路径和窗口尺寸通过 Qt 本机设置保存，不写入、也不会覆盖项目的 `config.yaml`。

“保存项目配置”只更新 GUI 当前管理的项目字段，并保留 `config.yaml` 中其他工具或新版功能添加的未知字段。切换引擎时会重建引擎配置段，避免旧引擎专属字段污染新引擎配置。

### 直接执行

```bash
# 在根目录或 VS Code 中直接运行 tools 中的脚本
python tools/voice_only_script_generate.py

# 或者使用 python -m
python -m tools.voice_only_script_generate
```

**优势：**
- ✅ 便于调试和开发
- ✅ 可以直接传递参数
- ✅ 适合快速测试

## 字数统计工具

`tools/count_words.py` 直接读取指定演出表格，使用与脚本生成相同的 `END` 和 Ignore 规则，并按文件、工作表、角色输出明细。统计时始终保持 `Name` 和 `Text` 的原始行对应关系。GUI 工具箱中可通过文件选择器指定表格。

```powershell
# 直接统计一个表格
python tools/count_words.py --input input/chapter01.xlsx

# 统计指定工作表
python tools/count_words.py --input input/chapter01.xlsx --sheet Scene01 --sheet Scene02

# 排除角色，或只看部分角色
python tools/count_words.py --input input/chapter01.xlsx --exclude-name 系统
python tools/count_words.py --input input/chapter01.xlsx --only-name 主角 --only-name 女主角

# 特殊名称默认不计；按需纳入部分或全部特殊名称
python tools/count_words.py --input input/chapter01.xlsx --include-special-name text
python tools/count_words.py --input input/chapter01.xlsx --include-all-special-names

# 查看可用特殊名称
python tools/count_words.py --list-special-names

# 批量统计目录；完全省略输入时仍使用 config.yaml 的 input_dir
python tools/count_words.py --input-dir input/chapter02
python tools/count_words.py

# 同时保存便于比较的 JSON 报告
python tools/count_words.py --output output/word_count.json

# Word 风格：中文逐字、连续英文和数字按词，默认不计标点
python tools/count_words.py --count-mode word

# Word 风格并逐个计入标点
python tools/count_words.py --count-mode word-with-punctuation

# 同时输出旧 Basic、Word 不含标点、Word 含标点三种结果
python tools/count_words.py --count-mode all --output output/word_count_comparison.json

# 审查 END 后或 Ignore 行中是否存在额外文本
python tools/count_words.py --all-rows
```

默认 `--count-mode basic` 保持原有字符统计和报告结构兼容：先删除非字母数字字符，再计算剩余字符长度，因此不能视为 Word 字数。`word` 使用接近 Word 中文文档的规则，中文字符逐字计算、连续英文和数字按词计算，并忽略空白、换行、控制字符、Unicode 格式字符和标点；`word-with-punctuation` 在此基础上逐个计入 Unicode 标点。`all` 会使用明确命名的字段同时输出三种口径。

默认行范围与正式生成一致；`--all-rows` 仅用于排查表尾残留或忽略行，不代表正式脚本字数。特殊名称来自 `core.constants.SpecialName`，默认排除；`--exclude-name` 的优先级高于其他名称选项。

---

## 指定范围测试片段生成

LetsGal 的原生模式需要已保存的同名 Studio 章节和真实资源。范围输出是只包含所选演出行的章节副本，保留其他片段，仅用于测试，不能覆盖正式章节。选择完整的菜单或演出段，不支持 `--with-label`。需要连同前置指令一起输出时用 `--mode prefix`。未配置 Studio 工程时可将 `engine.output_format` 设为 `text`，输出 `.txt`。

`tools/generate_range_test_case.py` 从演出表格中选择一个或多个 Excel 实际行号范围，并通过与正式生成共用的核心服务生成独立测试片段。默认使用 `warmup` 模式，从状态回放起点静默处理到目标范围，以保留角色姿势等生成器缓存，但只输出目标行。

```powershell
# 同一工作簿生成两个独立测试片段
python tools/generate_range_test_case.py `
  --input input/ch09.xlsx `
  --range ch09:120-140 `
  --range ch09:250-275

# @100 表示输出第 100-140 行，其中 120-140 是目标范围
python tools/generate_range_test_case.py `
  --input input/ch09.xlsx `
  --range ch09:120-140@100

# 从第 100 行开始回放并输出，生成更完整的独立测试上下文
python tools/generate_range_test_case.py `
  --input input/ch09.xlsx `
  --range ch09:120-140 `
  --mode prefix `
  --replay-start 100

# 不预热前文状态，仅使用目标行快速检查无状态生成器
python tools/generate_range_test_case.py `
  --input input/ch09.xlsx `
  --range ch09:120-140 `
  --mode target-only

# 自动在各片段开头生成 Test01、Test02 标签
python tools/generate_range_test_case.py `
  --input input/ch09.xlsx `
  --range ch09:120-140 `
  --range ch09:250-275 `
  --with-label

# 执行包含名称、上下文起点和自定义标签的 YAML 计划
python tools/generate_range_test_case.py --plan config/test_cases/ch09.yaml
```

计划文件示例：

```yaml
input: input/ch09.xlsx
output_dir: output/test_cases/ch09
cases:
  - name: camera_move
    sheet: ch09
    rows: 120-140
    context_start: 100
    mode: context
    replay_start: 80
    label: TestCamera
  - name: character_animation
    sheet: ch09
    rows: 250-275
```

行号使用 Excel 界面显示的实际行号并包含首尾。范围必须位于 `END` 之前，Ignore 行按照正式生成规则跳过。执行模式如下：

- `target-only`：创建全新 Processor，只处理并输出目标范围，适合无状态生成器。
- `warmup`：从 `replay_start`（默认第 2 行）回放状态，只输出目标范围；这是默认模式。
- `context`：回放更早内容，并从 `context_start` 开始输出到目标结束；`@100` 是该模式的简写。
- `prefix`：从 `replay_start` 开始同时回放和输出，适合需要较完整引擎运行状态的独立片段。

`--with-label` 或计划中的 `label` 会通过合成 `Name=label`、`Text=<标签名>` 的行调用现有引擎生成器。输出目录同时生成 `manifest.json`，记录执行模式、回放与输出起点、跳过行、生成命令数和错误。

---

## 🎙️ 配音台本导出工具

### 基本用法

```bash
# 导出所有文件的配音台本
python tools/export_dubbing_script.py

# 默认使用抓取模式，直接沿用演出表格中的 Voice 列
python tools/export_dubbing_script.py --voice-mode capture

# 使用自动预设模式，按原有规则生成语音文件名
python tools/export_dubbing_script.py --voice-mode auto-preset

# 只导出指定角色和工作表
python tools/export_dubbing_script.py --characters 主角 女主角 --sheets Scene01 Scene02

# 输出可直接交给同步工具的定位列名
python tools/export_dubbing_script.py --sync-ready

# 合并所有文件为一个表格
python tools/export_dubbing_script.py --merge

# 按角色分别导出
python tools/export_dubbing_script.py --per-character

# 指定排序字段
python tools/export_dubbing_script.py --sort Name Idx

# 输出为 CSV 格式
python tools/export_dubbing_script.py --format csv
```

`--voice-mode` 支持两种模式：

- `capture`（默认）：配音台本的 `Voice` 直接取自演出表格的 `Voice` 列，空单元格输出为空。
- `auto-preset`：优先使用参数映射中的 `NameToVoice` 作为文件名前缀；多个别名可映射到同一前缀并共享连续编号。角色没有 `NameToVoice` 时保持原有回退规则。

默认定位列仍为 `Filename`、`Sheet`。启用 `--sync-ready` 后仅将它们改名为 `ExcelFilename`、`SheetName`，其他导出列和默认格式不变。

### 同步配音与审核文本

```bash
# 先预览 Voice 修改；支持 sync-ready 或默认 Filename/Sheet 导出表
python tools/sync_voice_changes.py --input ./input --changes ./voice.xlsx --dry-run

# 预览已批准的 AI/ASR 文本修改计划
python tools/sync_changes.py --input ./input --changes ./text_review.xlsx --dry-run
```

两个同步工具都以 `ExcelFilename + SheetName + Index` 为主要定位契约，`Idx` 只用于辅助验证。语音同步表若包含 `Text` 或 `Name`，当前演出表格内容必须与其一致才会写入 `Voice`。

文本审核格式包含 `OriginalText`、`ProposedText`、`Decision`。仅批准状态会进入同步，并且写入前当前 `Text` 必须仍等于 `OriginalText`。原有直接提供 `Text` 新值的同步表继续可用。工具不调用 ASR 服务，识别结果、置信度和修改原因等列可作为审核元数据保留。

### 🔄 转换为演出脚本格式

**场景：** 将导出的配音台本转换回演出脚本生成器可识别的格式

```bash
# 基本转换（添加语音文件名和行号前缀）
python tools/export_dubbing_script.py --convert dialogue_主角.xlsx

# 只添加行号，不添加语音文件名
python tools/export_dubbing_script.py --convert dialogue_主角.xlsx --no-voice-prefix

# 不添加任何前缀，只转换列名
python tools/export_dubbing_script.py --convert dialogue_主角.xlsx --no-voice-prefix --no-index

# 批量转换多个文件
for file in dialogue_*.xlsx; do
    python tools/export_dubbing_script.py --convert "$file"
done
```

**转换效果对比：**

| 配音台本列 | → | 演出脚本列 | 说明 |
|-----------|---|-----------|------|
| 角色 | → | Name | 角色名 |
| 文本 | → | Text | 文本内容（可添加前缀） |
| 语音文件名 | → | Voice | 语音文件名 |
| 文本行号 | → | Index | 原始行号（可选） |

**文本前缀格式：**
```
默认：[语音文件名][行号] 原文本
例如：[hero_Sheet1_001][1001] 你好，世界！

无行号：[语音文件名] 原文本
例如：[hero_Sheet1_001] 你好，世界！

无前缀：原文本
例如：你好，世界！
```

### 完整示例流程

```bash
# 1. 从 Excel 剧本导出配音台本
python tools/export_dubbing_script.py --per-character --format excel

# 2. 录音师完成配音后，将生成的配音台本转换回演出脚本格式
python tools/export_dubbing_script.py --convert dialogue_主角.xlsx

# 3. 使用转换后的文件生成演出脚本
# （需要配置 config.yaml 指向正确的输入目录）
python generate_scenario.py
```

---

## 🔧 工具开发模板

如果你要添加新工具，可以参考以下模板：

```python
"""
工具名称描述
"""
import sys
from pathlib import Path

# 支持独立执行
if __name__ == "__main__":
    project_root = Path(__file__).parent.parent
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

from core.config_manager import AppConfig
from core.logger import get_logger

logger = get_logger()


def main():
    """主函数（必需）"""
    # 1. 加载配置
    config = AppConfig.from_file("config.yaml")

    # 2. 实现工具逻辑
    logger.info("开始处理...")

    # 3. 输出结果
    logger.info("处理完成")


if __name__ == "__main__":
    main()
```

---

## 批量工作流

工作流执行器位于 `tools/run_workflow.py`。它会自行定位仓库根目录，因此可以直接运行，不依赖 `run_tool.py`：

```powershell
# 默认即安全预览
python tools/run_workflow.py --workflow config/workflows/prepare_and_generate.yaml

# 正式执行
python tools/run_workflow.py --workflow config/workflows/prepare_and_generate.yaml --apply

# 只运行部分步骤
python tools/run_workflow.py --workflow config/workflows/prepare_and_generate.yaml `
  --dry-run --step fill-index --step smart-fill

# 临时覆盖 YAML 变量
python tools/run_workflow.py --workflow config/workflows/prepare_and_generate.yaml `
  --dry-run --set input_dir=input/chapter01
```

默认报告写入 `logs/workflows/`。控制台只显示步骤状态；使用 `--verbose` 查看子工具完整输出。

每个步骤必须指定一个 Python 入口：

```yaml
steps:
  - id: update-parameter-sheet
    script: update_param.py
    args: [--parameter-sheet-only]
    dry_run_args: [--dry-run]
    apply_args: [--apply]

  - id: smart-fill
    module: tools.smart_fill
    args: [--config, "{filling_rules}", --input-dir, "{input_dir}"]
    dry_run_args: [--dry-run]
```

- 预览模式下，有 `dry_run_args` 的步骤会执行安全预览。
- `preview: run` 可将只读步骤直接纳入预览。
- `preview: skip` 会在预览时跳过步骤。
- `apply_args` 可在正式执行时附加 `--yes` 等非交互参数；`apply_stdin` 可兼容仍只有确认提示的旧工具。
- `continue_on_error: true` 可允许单个步骤失败后继续。
- 顶层 `targets` 配合步骤的 `for_each: targets`，可对 glob 匹配的文件逐个执行，并使用 `{target}`、`{target_name}` 等变量。

---

## ❓ 常见问题

### Q: 移入 tools 后还能在 VS Code 直接运行吗？

A: 可以。工具入口会根据 `__file__` 将仓库根目录加入模块搜索路径，不依赖 VS Code 当前工作目录。

### Q: 配音台本的列名可以自定义吗？

A: 目前固定为：角色、文本、语音文件名、文本行号。如需自定义，请修改 `convert_to_performance_format()` 方法中的列名映射。

### Q: 如何批量转换所有配音台本？

A: 使用循环命令：
```bash
# Windows PowerShell
Get-ChildItem dialogue_*.xlsx | ForEach-Object {
    python tools/export_dubbing_script.py --convert $_.Name
}

# Linux/Mac
for file in dialogue_*.xlsx; do
    python tools/export_dubbing_script.py --convert "$file"
done
```
