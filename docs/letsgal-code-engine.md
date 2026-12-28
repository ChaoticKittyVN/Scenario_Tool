# LetsGal 代码层适配

`letsgal` 输出的是可粘贴到 LetsGal Studio Ren'Py 风格代码视图的纯文本，
不是剧本 JSON，也不维护 LetsGal 内部 UUID。

## 和其他引擎一样生成

1. 打开 [标准生成样表](../sample_excel/LetsGal4-标准生成.xlsx)，保留第一行表头和末行 `Note=END`，在两者之间填演出。建议先原样试生成一次。
2. 从原来的 `run_gui.py` 打开脚本生成页，选择 **LetsGal Studio (Code)**、输入目录和输出目录，点击生成。也可以在 `config.yaml` 将 `engine.engine_type` 设为 `letsgal`，把工作簿放入 `input/` 后运行 `python generate_scenario.py`。若设置了 `engines.enabled`，需允许 `letsgal`。
3. 每张有效工作表输出同名 UTF-8 `.txt`，例如 `output/main.txt`。把正文粘贴到对应空片段的代码视图。该文件不是可由游戏运行目录直接加载的脚本。已有配音或译文的片段不要整段覆盖。

基础生成不需要启动 Studio、安装 MCP 或维护 Block ID。示例不引用素材。角色、表情、场景、音频使用工程中真实存在的名称、别名或路径。若启用忽略模式，确保普通行的 `Ignore` 不在忽略词中。缺少 END 会跳过整张表；检查日志及实际输出文件。

## 表格列约定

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
