# LetsGal Studio 4：表格生成原生章节

## 演出模板与样例脚本

复制 [LetsGal 版演出表格](../sample_excel/LetsGal版演出表格.xlsx) 到输入目录。`sample_letsgal` 第 2 至 27 行逐项演示对白、音频、场景、镜头、立绘、配音、停顿、演出段和菜单。对照 `Note` 查看各行参数的用法。

只看样例脚本可按下方 **TXT 代码视图** 原样导出，无需 Studio 工程。生成原生 JSON 时，先把「说话人」「立绘」「差分」「背景」「CG」及音频路径替换成工程内的实际资源，或按「参数与素材」配置别名。

从空表制作时，清除 `A2:AL27` 的内容，保留格式、下拉、`参数表` 和 `Note=END`。需要更多行时在 `END` 上方插入。对白、旁白和选项填写 `Index`，纯指令行留空。

## 第一次生成

1. 在 Studio 建一个空章节 `sample_letsgal`，保留 `main` 片段，保存工程。已有工程请先在副本上试用。
2. 只将已匹配工程资源的模板副本放入输入目录。工作表名对应 Studio 章节名，最后一行 `Note=END`。`参数表` 不参与生成。
3. 运行 `python run_gui.py`，在配置页把「项目库目录」设为含 `project.json` 的工程根目录并保存。脚本生成页选 **LetsGal Studio**，指定输入目录及工程外的输出目录，点击生成。
4. 检查 `output/sample_letsgal.json`。输出沿用工程内实际的章节文件名、章节 ID、片段 ID 和其他片段，只替换副本里的 `main.blocks`。生成不需要启动 Studio 或 MCP。

命令行使用 `python generate_scenario.py`。只生成一章可用 `python generate_scenario.py --workbook "input/剧本.xlsx" --sheet "sample_letsgal"`，结果在 `output/指定导出/剧本/`。在 `config.yaml` 对应段设置以下字段；如配置了 `engines.enabled`，需允许 `letsgal`。

```yaml
engine:
  engine_type: letsgal
  output_format: json
resources:
  project_root: D:/LetsgalProjects/测试工程
processing:
  ignore_mode: false
```

## 让 Studio 读取

JSON 是当前工程已有章节的替换文件，不能当作新章节跨工程导入。生成后若有人在 Studio 修改了章节，先保存并重新生成。

- 离线替换：在 Studio 中关闭目标工程，备份工程，在工程副本的 `chapters/` 中替换对应同名文件，再打开副本检查章节、预览、配音与翻译。已在 Studio 4.0.7 测试工程中验证关闭、替换和重新打开。不要在目标工程打开时直接覆盖磁盘文件。
- 已开启 Studio MCP 时，Agent 可按 Studio 的 `studio_file_edit_begin` / `studio_file_edit_end` 外部编辑流程申请目标章节、核对文件和 ID、提交并检查重新加载结果。工具本身只负责生成，未自动执行交接。

## 编号与迭代

- 旁白、对白和 `Action=选项` 填章内唯一的 `Index`，如 `0001`、`opt01`。用文本格式保存前导零。生成的 ID 如 `第1章_0001`。不同章节可复用同一 Index。禁止 `cmd_` 前缀、空格、斜杠、反斜杠或冒号。
- 插句建议用新编号，移动时带上 Index。纯指令留空，按顺序生成 `第1章_cmd_0001` 等。菜单标题、演出段名属于指令。
- 每次读取已保存的 Studio 章节，不读取上次的 output。删除或重排编号导致旧文本 ID 消失时，工具会警告并按当前表格生成。新编号或疑似复用的编号不继承旧配音和手动属性，请把配音填在对应行的 `Voice`，并核对已发出的翻译表及配音表。
- 保持编号只改正文时，`Voice` 留空仍保留原有配音。工具无法可靠区分所有改字和换句情况。时序以表格为准，普通指令重新生成。
- 非表格管理的旧块、复杂行内内容、未重编号时的说话人或文本类型冲突、重复 ID 和缺失资源仍会阻止生成。整批工作簿校验通过后才开始输出，失败时注意区分上次留下的文件。

## 参数与素材

`Name` 是说话人，`Character` 是立绘，`Variant` 为对应表情。`Background`、`Event` 使用场景。可直接写工程内唯一的名称或 ID。`Music` 用 `bgm/`，`Sound` 和 `Ambience` 用 `se/`，`Voice` 用 `voice/` 下已登记的相对路径或哈希。与正文同一行的 Voice 绑定配音；单独一行则播放。`停止` 用于独立音频指令。

要用简称，在工具箱选择 **LetsGal 参数候选表** 或运行 `python tools/export_letsgal_params.py`。默认写入 `output/param_data_letsgal.xlsx`；已存在时用 `--output` 另选文件。核对 `ScenarioParam`，在 `ExcelParam` 填简称，将需要的映射合入 `param_config/param_data_letsgal.xlsx` 或项目专用表，再运行 `python update_param.py --engine letsgal` 同步映射和工作簿参数表。只更新映射可加 `--mappings-only`。切换引擎或项目后要重新生成映射。

`Pause`、`CameraTime`、`WithAtr`、`AudioFade` 默认秒，也接受 `500ms`。演出段内可填 `StartTime`、`HoldTime`；菜单只支持一层。`Note` 是制作备注。原生模式不接受任意 `Code`。

## 可选：TXT 代码视图

将 `engine.output_format` 设为 `text`。以下说明仅适用于 TXT。

1. 使用上面的 [LetsGal 版演出表格](../sample_excel/LetsGal版演出表格.xlsx)，保留示例行即可。
2. 在 `config.yaml` 将 `engine.engine_type` 设为 `letsgal`、`engine.output_format` 设为 `text`，把工作簿放入 `input/` 后运行 `python generate_scenario.py`。
3. 每张有效工作表输出同名 UTF-8 `.txt`，例如 `output/sample_letsgal.txt`。把正文粘贴到对应空片段的代码视图。该文件不是可由游戏运行目录直接加载的脚本。已有配音或译文的片段不要整段覆盖。

导出 TXT 不需要启动 Studio、安装 MCP 或维护 Block ID。实际播放前须替换示例资源。若启用忽略模式，确保普通行的 `Ignore` 不在忽略词中。缺少 END 会跳过整张表；检查日志及实际输出文件。

### TXT 表格列约定

- `Background` 和 `Event` 共用 `SceneGenerator`，输出 `scene`；同一行不能同时填写。
- `Character`/`Sprite` 输出 `show`，`SpriteCommand` 或 `CharacterCommand` 只接受显示/隐藏。
  角色已经在场时仍然重复输出 `show`，由 Studio 负责更新，不暴露 `update` 列。
- `Name` + `Text` 输出 `Name "Text"`；没有 `Name` 时输出旁白。
- `Music` 和 `Sound` 由 `AudioGenerator` 处理；`Ambience` 有独立生成器和独立循环默认。
  LetsGal 代码语法没有独立的 ambience 关键字，因此 ambience 落为 `play sound ... loop`。
- `Voice` 直接按单元格中的路径输出 `play voice <path>`，不经过资源 UUID 翻译。
- `Volume=80` 输出 `volume 80%`；`AudioFade=0.5` 输出 `fadein 0.5`，停止时输出 `fadeout 0.5`。
- `Pause` 支持秒数、`500ms` 和 `hard`/`点击`（后两者输出 `studio wait:` 和 `waitForInput = true`）。
- `Action` 的 `演出开始`、`演出结束` 各占一行，开始行 `Text` 为段名。段内对白或旁白可用 `StartTime`、`HoldTime` 指定起始时间和持续秒数。
- `Action` 的 `菜单`、`选项` 各占一行，标题放 `Text`，选项后写普通表格行，用独立一行 `菜单结束` 恢复原缩进。仅支持一层菜单。复杂结构可用 `Action=代码` 配合 `Code` 原样写入。
- `Event` 和 `EventVariant` 合成一个完整场景名。旧版的 `SpriteWith` 等立绘转场参数不适用于 Studio 4 简写，生成时会记录警告。`play voice` 是独立播放，不是对白配音绑定。

低频代码层指令可将 `Name` 填为 `code` 或 `letsgal`，把整行代码放在 `Text` 中。

## 项目默认值

`LetsGalConfig` 提供以下默认值，可在配置文件的 `engine` 段覆盖：

- `default_transition`
- `default_transition_duration`
- `default_transition_wait`
- `music_loop`
- `ambience_loop`
- `sound_loop`

当前实现只依赖 LetsGal 官方代码视图支持的常用语法；复杂 Block 仍应在 Studio
属性面板中调整。
