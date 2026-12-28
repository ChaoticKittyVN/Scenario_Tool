# Scenario Tool

在仓库根目录运行 `python -m agent_tools --help` 即可发现 Agent 工具，不需要安装个人 Skill。
首次使用先执行 `python -m agent_tools doctor`；只检查指定能力可加 `--require read` 或 `--require apply`。环境自检不等于工作簿验收。
选命令见[仓库内的简明指南](.agents/skills/chaotic-vn-cks-tools/SKILL.md)，示例、输入格式和退出码见 [agent_tools/README.md](agent_tools/README.md)。

- 工作表查询用 `read`，检查样式与数据验证用 `inspect`，提取对照文本用 `snapshot`。区分 Excel 物理行和 `Index`，引用结果时保留工作簿、工作表和行号。
- 资源盘点用 `inventory`，Git 新增文件用 `delta`，列值与映射核对用 `columns`。引擎实际资源校验仍用 `tools/validate_resources.py`。
- 已有审阅方案用 `review` 构建离线页，收到意见后用 `review --check` 核对来源。审阅意见本身不执行写表。
- 用 `contract` 核对引擎要求。明确的工作簿修改先 `plan`，核对文件、工作表、旧值和目标后才 `apply`。默认生成副本；只有明确要求修改原表时才用 `--in-place`。用 `verify --report` 复核。失败或需要人工复核时保留工作区证据，勿绕过校验。
- 遇到带反馈审批元数据的任务交给团队流程，不要删掉审批字段再按普通改单执行。
- 本地计划、报告、备份和中间文件统一放在 `.agents/work/`，不要写进 `input/`、`param_config/`、`sample_excel/` 或通用 `logs/`。
- 每次任务的临时文件集中放在 `.agents/work/<任务名>/`。验收结束后清理本次生成且可重建的源码副本、测试目录、探测脚本和重复素材。保留交付文件、原始备份、工作记录及失败或待复核的证据；不要按目录名批量清理其他任务的文件。
- 原有生成、同步及参数更新沿用仓库现有入口，见 [README.md](README.md)。不要将客户表格、审阅结果或个人规则作为工具示例提交。
- 从上游为项目升级通用工具包，先按[跨项目同步](docs/sync-agent-tools.md)预览 `tools/sync_agent_tools.py`，核对 `conflicts` 和 `ignored`。不要用目录覆盖代替冲突处理。
