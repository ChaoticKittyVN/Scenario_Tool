# 快速开始

本指南将帮助你快速上手 Scenario Tool。

建议使用 Python 3.10.2 或更高版本，并始终从仓库根目录执行命令。

## 安装依赖

### 生产环境

```bash
python -m pip install -r requirements.txt
python -m agent_tools doctor --require gui
```

完整安装包含以下主要依赖：
- `pandas` - 数据处理
- `openpyxl` - Excel 文件读写
- `pyyaml` - 配置文件解析
- `PySide6` - GUI 界面

不需要 GUI 时改用 `python -m pip install -r agent_tools/requirements.txt`。安装前也能运行 `python -m agent_tools doctor` 检查环境。Agent 的 `apply`、COM 新建以及 Windows 下修改已有演出表需要桌面 Excel。原样复制模板和生成脚本不需要 Excel。参见[新建与修改演出表](../../README.md#新建与修改演出表)。

### 开发环境

如果你需要开发或运行测试：

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
```

---

## GUI 模式

GUI 模式提供了友好的图形界面，适合不熟悉命令行的用户。

### 启动 GUI

```bash
py run_gui.py
```

### GUI 功能

GUI 提供五个功能标签页：

1. **脚本生成**
   - 选择 Excel 文件
   - 选择输出目录
   - 一键生成引擎脚本

2. **参数映射**
   - 完整更新参数映射并同步参数表
   - 独立生成基础映射、普通差分映射或 Agent 差分文档
   - 独立同步演出表格中的参数表

3. **资源管理**
   - 验证资源文件完整性
   - 同步缺失的资源文件

4. **默认配置**
   - 修改项目配置
   - 切换引擎类型

5. **工具箱**
   - 动态读取 `tools/` 中的命令行工具
   - 使用表单填写参数并在独立进程中执行
   - 设置只保存在本机的工具执行 Python

---

## 命令行模式

命令行模式适合自动化和批处理场景。

### 1. 配置引擎

编辑 `config.yaml`，选择目标引擎：

```yaml
engine:
  engine_type: "renpy"  # 或 "naninovel"、"letsgal"、"utage"

# 可选：项目只保留部分引擎目录时限制可用引擎
engines:
  enabled: []
```

### 2. 准备数据

将 Excel 文件放入 `input/` 目录。

**Excel 格式要求**：
- 必须包含 `Note` 列，用 "END" 标记数据结束
- 可选 `Ignore` 列，标记需要忽略的行
- 其他列根据引擎类型而定（详见[配置说明](configuration.md)）

### 3. 生成脚本

```bash
py generate_scenario.py
```

生成的脚本保存在 `output/` 目录：
- Ren'Py: `.rpy` 文件
- Naninovel: `.nani` 文件
- LetsGal Studio 4: 默认 `.json` 章节副本，可选 `.txt` 代码视图
- Utage: `<工作簿名>_输出脚本.xlsx`

---

## 第一个示例

以默认的 Ren'Py 为例，先生成映射，再指定仓库中的样表导出。`--mappings-only` 不改工作簿，但会更新当前项目的映射模块。切回其他引擎后请重新生成对应映射。

```bash
python update_param.py --engine renpy --mappings-only
python generate_scenario.py --workbook "sample_excel/Ren'Py版演出表格.xlsx" --sheet sample_sheet
```

打开 `output/指定导出/Ren'Py版演出表格/sample_sheet.rpy`，对照样表里的备注和指令。样表用的是示例资源名，放进实际游戏前要替换为项目资源。

- **Naninovel**：先把 `engine_type` 改成 `naninovel`，将上面两条命令中的 `renpy` 和文件名分别换为 `naninovel`、`sample_excel/Naninovel版演出表格.xlsx`。工作表名仍为 `sample_sheet`。
- **LetsGal**：使用 `sample_letsgal` 工作表，按[章节与资源配置](../letsgal-code-engine.md)生成 JSON。仅查看样例脚本时可用 `output_format: text`。
- **Utage**：直接使用项目已有的表格。配置 `engine_type: utage` 后，需要宏时先运行 `python update_macro.py`，再运行 `python generate_scenario.py`。输出为表格脚本。

---

## 下一步

- [配置说明](configuration.md) - 了解详细的配置选项
- [参数映射](param-mapping.md) - 自定义参数映射
- [工具脚本](../../TOOLS_README.md) - 使用字数统计、智能填充和批量工作流
- [演出表要求](configuration.md#演出表要求) - 了解通用列和参数表行为

---

## 常见问题

### 找不到 Excel 文件？

确保：
1. Excel 文件在 `input/` 目录
2. 文件扩展名是 `.xlsx` 或 `.xls`
3. 文件名不以 `~` 开头（临时文件）

### 生成的脚本为空？

检查：
1. Excel 中是否有 "END" 标记
2. `Ignore` 列是否标记了所有行
3. 查看 `logs/scenario_tool.log` 了解详细错误

### 更多问题？

查看 [常见问题](faq.md) 或提交 Issue。
