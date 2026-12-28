# 给已有项目同步 Agent 工具包

从**工具主仓库**运行，需要 Git 和 Python 3.10+。目标是已具备 Scenario Tool 代码和 `config.yaml` 的独立项目仓库。常规同步读取当前 `HEAD` 中的 `agent_tools/`（含依赖声明）和 `.agents/skills/chaotic-vn-cks-tools/`。未提交的工具代码不发布。`version` 是选中的上游版本，`versions` 是应用后各组件的版本；没有 `VERSION` 的老提交显示 Git 短哈希。

```powershell
python tools/sync_agent_tools.py --target "D:\projects\演出仓库"
python tools/sync_agent_tools.py --target "D:\projects\演出仓库" --apply
```

第一条只预览，第二条重新检查后写入。`--component tools` 只更新程序与文档；`--component skill` 只升级指南，需要已经安装工具。默认一起更新。普通同步不修改项目的 `core/`、引擎、配置、业务表、项目专属 Skill、根 `AGENTS.md` 或 Git 索引。先检查 `checks` 和组件版本差异警告，再决定是否应用。

| 返回值 | 处理 |
| --- | --- |
| `preview` | 核对目标、上游提交 `revision`、新增和更新列表。 |
| `installed` | 保留项目的 `agent_tools/cks-sync.json`；再次预览应为 `current`。更新前的文件在项目 `.agents/work/cks-sync/`。 |
| `blocked`（退出码 1） | 存在同名不同内容、已安装文件被改动或删除、上游已移除文件等情况。整批不写。先比较并处理冲突。 |
| `failed`（退出码 2） | 检查项目路径、Git、权限及生成器接口。写入过程中失败会尝试恢复本次已改的文件。 |

版本记录按组件保存 Git 目录对象 ID 和每个文件的 SHA-256，比较时统一换行符。不要删掉版本记录来规避冲突。同步不安装依赖；首次使用按目标仓库 `agent_tools/README.md` 配置环境，运行 `python -m agent_tools --help`，再用项目实际引擎运行 `contract` 或用样表试读。生成器接口检查不能代替项目验收。

## 新项目：生成团队入口

```powershell
python tools/sync_agent_tools.py --target "D:\projects\演出仓库" --init-project ferry-team --project-name "末班船"
```

在同一命令后加 `--apply` 才会创建文件。项目 ID 使用小写字母、数字和单连字符。工具从上游 `templates/team/` 读取模板，仅补齐缺失的 `AGENTS.md`、`制作规范.md` 和 `.agents/skills/ferry-team/SKILL.md`，`preserved` 列出已有文件。这三份文件归项目维护，不进工具版本清单。若根入口已有内容，请手动补上项目指南链接；若已有团队 Skill，请沿用其 ID，避免创建多个入口。初始化后先填正式表、分工与交付约定，并核对 `.agents/work/` 已被 Git 忽略。

## 回退整个工具包

```powershell
python tools/sync_agent_tools.py --target "D:\projects\演出仓库" --rollback 5684e7f
```

`5684e7f` 是含程序和通用指南的旧提交示例。也可指定本地已存在的上游标签，目标必须属于 `HEAD` 的历史。需要两个组件均已安装。核对预览 `remove`、`update`、`add`，再附加 `--apply`。仅回退时允许移除旧版本没有的文件，且文件必须在安装清单中、与原上游目录对象及当前记录都一致。上游历史不完整或项目改过文件时会阻断。回退不处理项目模板、生产表、依赖环境或其他本地文件。

## 团队交付

**交付前检查 `ignored`**。例如部分项目忽略 `.agents/`，普通 `git add` 不会带上通用指南。确认这两个文件确实需要团队共享后，可在项目仓库中仅对它们执行：

```powershell
git add -f -- .agents/skills/chaotic-vn-cks-tools/SKILL.md .agents/skills/chaotic-vn-cks-tools/agents/openai.yaml
```

按预览清单核对程序文件和版本记录，再与指南一同提交。不要强制添加整个 `.agents/`，也不要把 `work/`、本地试稿、客户数据或个人扩展随包提交。
