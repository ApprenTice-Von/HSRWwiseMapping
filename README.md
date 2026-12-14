# HSRWwiseMapping

[English](README.en.md)

从《崩坏：星穹铁道》的配置和本地音频包恢复名称，生成 AnimeWwise 可加载的 `maps/hkrpg.map`。纯 Python 读写 ESFM 32。使用 Python 3.12+ 和 [uv](https://docs.astral.sh/uv/)。

## 从本地游戏恢复

准备与游戏版本一致的快照。下列目录相对于项目根目录，来源见文末。只使用可信的 wwiser 和 AnimeWwise 源码目录，CLI 会导入其中的 Python 模块。

| 本地位置 | 输入 |
| --- | --- |
| `data/ExcelOutput/` | TurnBasedGameData 的同名目录内的 VoiceConfig、ResourceDeletionVPList、SFXConfig JSON |
| `data/events/` | `Config/ConfigAnimEvents/Avatar/Audio/` 下的角色动画 JSON |
| `data/AudioConfig.json` | `Config/AudioConfig.json`，包含战斗与冒险事件模板 |
| `$game` | 包含 StarRail_Data 的 Windows 游戏根目录 |
| `$wwiser` | 包含 wwiser/parser/wparser.py 的源码根目录，build 和 banks 需要 |

~~~powershell
uv sync
$game = "D:/software/miHoYo Launcher/games/Star Rail Game"
$wwiser = "data/wwiser-24eb88f3b2a99d54c1062d8438a7bd04be88335d"
$inputs = @("--game", $game, "--excel", "data/ExcelOutput", "--events", "data/events", "--audio", "data/AudioConfig.json", "--wwiser", $wwiser)

# 从零生成
uv run hsrmap build @inputs --version 47 --out-dir output/fresh

# 增量生成
$map = "../AnimeWwise/maps/hkrpg.map"
uv run hsrmap build @inputs --base $map --out-dir output/incremental
~~~

按需选择一条构建命令。从零生成需指定 ESFM 版本号（4.7 填 47，范围 1–127）。按本地索引建立语音及 SFX 语言表，音乐表留空。缺少本地证据的历史条目无法恢复。无需 AnimeWwise 仓库。

使用 `--base` 时保留原版本、语言表、显式键、名称和音乐，缺包也保留历史条目。拒绝指定不同版本，跳过表外语言。加 `--rename` 允许改动已有角色语音路径。两种模式都会新增已验证的普通语音、SFX 和 Bank 映射。请自行核对游戏与快照版本。

`--out-dir` 默认是 `output/build`。全部回读比对通过后替换目录内的 `maps/hkrpg.map`、`banks.jsonl` 和 `changes.jsonl`，请为不同构建指定不同目录。加 `--animewwise ../AnimeWwise` 可在替换前调用原版 Mapper 逐键检查。变更报告包含本地索引条数、缺失及排除语言、候选证据、变更对照和最终条数。往返与提取抽检见[开发验收](docs/validation.md)。

## 迁移已有角色语音名

首次更新仍用数字编号的 PR 时，把该分支当前的 MAP 作为基准，输出到独立目录。替换前先核对 `changes.jsonl` 中的新增、改名与冲突，并验证候选文件。

~~~powershell
uv run hsrmap build @inputs --base $map --rename --out-dir output/pr-update --animewwise ../AnimeWwise
uv run hsrmap verify $map output/pr-update/maps/hkrpg.map --changes output/pr-update/changes.jsonl
~~~

合入后，日常增量使用合入后的 MAP 作为基准，省略 `--rename`。新增键仍会按事件命名。只有主动修正旧名或切换命名规则时才需要再次启用。事件新增、缺包或规则变化都可能影响变体编号。从零生成没有旧名可迁移。

Bank 报告记录角色、事件中的角色标识和配置文件名。同一动画文件中的死亡与重击事件可共同确认别名，用于展开运行时模板。跳过多个角色共用的歧义别名。类别及 Self、Team 等分支标记来自事件，历史角色目录保持原样。

## 分步排查

~~~powershell
uv run hsrmap update $map --game $game --excel data/ExcelOutput
uv run hsrmap banks $map --game $game --events data/events --audio data/AudioConfig.json --wwiser $wwiser
uv run hsrmap rename $map output/banks.jsonl
uv run hsrmap verify $map output/named/maps/hkrpg.map --changes output/changes.jsonl --animewwise ../AnimeWwise
uv run hsrmap rename $map output/banks.jsonl --include-new -o output/expanded/maps/hkrpg.map --report output/expanded/changes.jsonl
uv run hsrmap verify $map output/expanded/maps/hkrpg.map --changes output/expanded/changes.jsonl --diff output/diff.jsonl --animewwise ../AnimeWwise
~~~

- `update` 按 HSR FNV-1 64 位规则查询普通语音和 SFX。保留配置中的章节号（含 64.5），展开性别后缀。可用 `--radius 2` 试探末尾数字 ID 前后各两项。缺少游戏包时只报告候选。仅完整 WAVE 命中可新增。结果写入 `output/updated/maps/hkrpg.map`。示例分别从原始基准运行两个流程，如需串联，可将后续命令的 `$map` 指向更新版。
- `banks` 用 FNV-1 32 位事件 ID 定位 Play Action，再通过 wwiser 遍历本地化容器、Switch 和 Sound，跨 Bank 查询 sourceID。按语言、包名、媒体标识和长度生成 BLAKE2b 键。跳过生成音源、预取片段和位置不唯一的媒体。
- `rename` 默认只改已有角色语音。加 `--include-new` 可纳入证据中的新增键。MAP 中路径以反斜杠分隔，不含语言前缀和扩展名。导出示例为 `voice/battle/acheron/battle_acheron_05_UltimateCast_Breath_01.wem`。

## 报告和命名边界

JSONL 每行一条记录。`update.jsonl` 分开记录历史命中、验证通过和未验证候选。`banks.jsonl` 保留同一媒体的所有事件关联，`unresolved` 包含模板生成但没有 Play Action 的组合，不能据此推算缺失音频数。`changes.jsonl` 是旧路径到新路径的对照表，含 16 位十六进制键、语言、old 和 new。候选、冲突和语言覆盖不全分别标记为 candidate、conflict 和 uncertain。

类别顺序集中在 [naming.py](src/hsrmap/naming.py)。保留 battle、archive 与原角色目录写法。两位类别号固定，缺类留空。按事件、Action、Bank、Switch 分支和对象链对齐变体，缺语言留号，单语言内同分支有多个键时跳过。未知类别用 `99_Unknown_001`。共享媒体只取一个名称，已知类别优先。

仅支持 hkrpg ESFM 32 和小端 Windows AKPK。已覆盖常用容器及跨 Bank 媒体引用，未覆盖所有运行时事件和跨 Bank 对象跳转。恢复名来自事件语义，不能保证还原原始文件名或台词。媒体检查核对索引范围和 RIFF/RIFX 长度，不做解码。

## Credits

- [Escartem / AnimeWwise](https://github.com/Escartem/AnimeWwise) — 目标读取器与音频提取工具。本项目的提取流程见 [PCK 媒体索引](src/hsrmap/packages.py) 和 [Bank 事件追踪](src/hsrmap/banks.py)。
- [Escartem / WwiseMapper](https://github.com/Escartem/WwiseMapper) — ESFM 布局与路径哈希规则 · [map.zig](https://github.com/Escartem/WwiseMapper/blob/6635af6/src/map.zig)
- [Dimbreath / TurnBasedGameData](https://github.com/DimbreathBot/TurnBasedGameData) — 角色、语音和动画事件配置 · [4.7](https://github.com/DimbreathBot/TurnBasedGameData/tree/dad9155eb00fdeda31fb8456507c53590d49071f)
- [bnnm / wwiser](https://github.com/bnnm/wwiser) — Wwise Bank 对象解析 · [24eb88f](https://github.com/bnnm/wwiser/tree/24eb88f3b2a99d54c1062d8438a7bd04be88335d)
