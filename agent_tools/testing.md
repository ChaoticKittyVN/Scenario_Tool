# 演出工具首次试用指南

在收到的项目仓库根目录运行，不依赖维护者的私人 Skill。可以直接告诉 Agent：

> 按 `agent_tools/testing.md` 做首次试用。只用示例和临时文件，不改正式演出表。逐项报告通过、失败或未测，保留第一处报错。

## 1. 环境

```powershell
python -m agent_tools --version
python -m agent_tools doctor
```

记录系统、Python 和工具版本。缺依赖时先记录 `failed` 和 `suggestions`，再按项目 README 安装；仅用工具箱可执行 `python -m pip install -r agent_tools/requirements.txt`。重新自检，单项缺失不妨碍其他可用项目继续测试。`ready` 表示前提齐全，不代表实际操作已经通过。

## 2. 读表和快照

下面的命令创建一份虚构样表，不要求项目有 `sample_excel/`。若 `.agents/work/first-run` 已存在，请换一个新目录并同步替换后续路径。

```powershell
python -c "from pathlib import Path; from openpyxl import Workbook; d=Path('.agents/work/first-run'); d.mkdir(parents=True); b=Workbook(); s=b.active; s.title='Demo'; s.append(['Index','Name','Text']); s.append([1,'A','Hello']); s.append([None,None,'Pause']); s.append([2,'B','Bye']); b.save(d/'demo.xlsx')"
python -m agent_tools read --workbook .agents/work/first-run/demo.xlsx --sheet Demo --row-range 2-4 --columns Index,Name,Text
python -m agent_tools snapshot --workbook .agents/work/first-run/demo.xlsx --sheet Demo
```

预期：`sourceRows` 为 `[2,3,4]`，第 3 行没有 Index，但仍能看到 `Pause`。打开快照返回的 `output`，确认三行都在，行号与 Excel 一致。

## 3. 离线审阅

```powershell
python -m agent_tools review agent_tools/example-review.json
```

打开 `output` 指向的 HTML，确认可以看到“末班船”。选择“需修改”，填写备注并导出意见。将导出的 JSON 保存到 `.agents/work/first-run/feedback.json`，再运行：

```powershell
python -m agent_tools review agent_tools/example-review.json --check .agents/work/first-run/feedback.json
```

预期：核对结果有一条“需修改”，备注与页面一致。如果当前环境无法操作浏览器，标明页面交互和意见回收未测，不要编造反馈。

## 4. 写入副本与独立回读

先将以下内容保存为 `.agents/work/first-run/changes.json`，编码 UTF-8：

```json
{"corrections":[{"sheet":"Demo","row":2,"where":{"Index":1},"column":"Text","expected":"Hello","value":"Welcome"}]}
```

```powershell
python -m agent_tools plan --workbook .agents/work/first-run/demo.xlsx --changes .agents/work/first-run/changes.json --output .agents/work/first-run/plan.json
python -m agent_tools doctor --require apply
```

计划应只有 `Demo!C2` 一项。没有 Windows 桌面 Excel 时，记录写入与回读未测。有条件时关闭样表，继续执行以下 PowerShell 命令，**不加 `--in-place`**：

```powershell
$result = python -m agent_tools apply .agents/work/first-run/plan.json | ConvertFrom-Json
if ($LASTEXITCODE -eq 0) { python -m agent_tools verify --report $result.report }
```

确认副本 `C2` 为 `Welcome`、原表仍为 `Hello`，且验证为 `passed`。若出现 `review_required`，记录报告和差异，停止写入测试。Excel 首次保存可能改写字体或行高，不要绕过拦截。

## 5. 项目导出与反馈

按[项目说明](../README.md)在可丢弃的测试副本中试一次 GUI 或命令行指定工作表导出。使用项目认可的引擎样表，不把上述三列表当成完整演出表。没有合适样表就标记未测，不同步到游戏仓。

反馈请列出：系统、版本、逐项结果、第一处卡住的命令或操作、预期与实际、脱敏报错，以及仍未验证的部分。无需附上项目原表、客户素材或私人路径。参数详见[工具箱说明](README.md)。
