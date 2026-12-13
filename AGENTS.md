# 开发约定

面向 Windows 的独立 Python CLI。用户操作与输入版本见 [README](README.md)，原始需求见 [启动文档](HSR_MAPPING_BOOTSTRAP.md)。中文维护项目文档，命令或行为变化时同步英文 README。

## 本地检查

~~~powershell
uv sync
uv run ruff check .
uv run ruff format --check .
uv run pytest
~~~

使用 uv 管理环境及锁文件。源码位于 `src/hsrmap`，测试只用合成样本，不依赖本机游戏。不要提交游戏数据、配置快照、第三方源码、音频、生成的 MAP、报告或本机配置。游戏与相邻仓库只读。临时输入放在 `data/`，结果放在 `output/`。

## 验收

- 修改 ESFM 时保留显式键、语言表、版本和音乐。不得扩展语言或重新推导历史键。检查字节长度与偏移溢出。按 README 做全量往返并通过原版 Mapper 独立校验，记录快照和实际条数。没有真实输入时说明验证范围。
- 修改恢复逻辑时保留配置、事件和媒体证据。wwiser 只由 Bank 适配层加载。未确认完整的媒体不得新增。共享媒体保留全部事件关联。
- 类别规则集中在 naming.py。按事件与对象链对齐，禁止用语言内媒体 ID、包偏移或遍历顺序配对。改名须核对对照表、语言、无关路径和音乐，新增键另行验收。
- 涉及视频封面提示词或平台标题、简介、话题、标签与发布文案时，先读 `D:\codes\Video-Workspace\DESIGN.md` 中「视频封面与提示词」与「平台简介与发布文案」两节并按其执行。
