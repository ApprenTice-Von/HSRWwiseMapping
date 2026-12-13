# HSRWwiseMapping

[English](README.en.md)

从《崩坏：星穹铁道》的配置和本地音频包恢复名称，生成 AnimeWwise 可加载的 `maps/hkrpg.map`。纯 Python 读写 ESFM 32。重建已有 MAP 只需 Python 3.12+ 和 [uv](https://docs.astral.sh/uv/)。

## 重建并独立验证

以下 PowerShell 命令假定 AnimeWwise 与本项目位于同一父目录。4.7 参考基准来自 AnimeWwise 提交 `52d24e3`，包含 1,126,125 个键、四种语音和 SFX，音乐表为空。其他版本的条数可能不同。

~~~powershell
uv sync
$map = "../AnimeWwise/maps/hkrpg.map"
uv run hsrmap inspect $map
uv run hsrmap rebuild $map
uv run hsrmap verify $map output/maps/hkrpg.map --animewwise ../AnimeWwise
~~~

`rebuild` 原样保留显式键、版本、路径、语言和音乐关系，二进制布局可以变化。默认写入 `output/maps/hkrpg.map`，用 `-o` 指定另一个文件。重复执行会替换同名输出。先在独立目录中验证，再将选定版本用于 AnimeWwise。

`verify` 默认用内置读取器比较。提供 `--animewwise` 后还会调用该目录中的原版 Mapper，分别加载输入与输出并逐键检查。传入 `--changes` 只允许报告声明的新增和改名。`--diff` 在校验前写出全部键差异，包括丢失和语言冲突。失败返回非零退出码。

## 从本地游戏恢复

准备与游戏版本一致的快照。下列目录相对于项目根目录，来源见文末。只使用可信的 wwiser 和 AnimeWwise 源码目录，CLI 会导入其中的 Python 模块。

| 本地位置 | 输入 |
| --- | --- |
| `data/ExcelOutput/` | TurnBasedGameData 的同名目录内的 VoiceConfig、ResourceDeletionVPList、SFXConfig JSON |
| `data/events/` | `Config/ConfigAnimEvents/Avatar/Audio/` 下的角色动画 JSON |
| `data/AudioConfig.json` | `Config/AudioConfig.json`，包含战斗与冒险事件模板 |
| `$game` | 包含 StarRail_Data 的 Windows 游戏根目录 |
| `$wwiser` | 包含 wwiser/parser/wparser.py 的源码根目录，仅 banks 需要 |

~~~powershell
$game = "D:/software/miHoYo Launcher/games/Star Rail Game"
$wwiser = "data/wwiser-24eb88f3b2a99d54c1062d8438a7bd04be88335d"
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

- [Escartem / AnimeWwise](https://github.com/Escartem/AnimeWwise) — 目标读取器与提取流程 · [4.7 Mapper](https://github.com/ApprenTice-Von/AnimeWwise/blob/52d24e3/mapper.py)
- [Escartem / WwiseMapper](https://github.com/Escartem/WwiseMapper) — ESFM 布局与路径哈希规则 · [map.zig](https://github.com/Escartem/WwiseMapper/blob/6635af6/src/map.zig)
- [Dimbreath / TurnBasedGameData](https://github.com/DimbreathBot/TurnBasedGameData) — 角色、语音和动画事件配置 · [4.7](https://github.com/DimbreathBot/TurnBasedGameData/tree/dad9155eb00fdeda31fb8456507c53590d49071f)
- [bnnm / wwiser](https://github.com/bnnm/wwiser) — Wwise Bank 对象解析 · [24eb88f](https://github.com/bnnm/wwiser/tree/24eb88f3b2a99d54c1062d8438a7bd04be88335d)
