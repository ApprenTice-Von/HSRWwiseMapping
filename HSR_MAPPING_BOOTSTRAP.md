# HSRWwiseMapping 开发启动提示词

请在当前仓库直接开始开发一个独立的 Python CLI，用于恢复《崩坏：星穹铁道》音频名称，生成 AnimeWwise 可直接加载的 `maps/hkrpg.map`。仓库名以当前项目为准。先检查现有代码与可用输入，简述计划后直接实施、测试和记录结果。首次开发优先打通下面的第一阶段，再按顺序推进。

## 工程约定

- 使用 uv 管理 Python、依赖、开发环境和锁文件，提交 `pyproject.toml` 和 `uv.lock`。采用 `src/` 布局，提供 CLI 入口。用 Ruff 做 lint 和格式化，用 pytest 测试。确保 `uv sync`、`uv run ruff check .`、`uv run ruff format --check .`、`uv run pytest` 可运行。
- 优先支持 Windows。通过 CLI 参数或本地配置传入游戏、配置快照、基准 MAP、wwiser 和输出路径。游戏安装目录及相邻仓库只读。默认写入独立输出目录，避免覆盖基准。忽略游戏数据、提取音频、生成的映射与本机配置。
- 纯 Python 直接写 ESFM 32，构建不依赖 Zig、WwiseMapper 可执行文件或 AnimeWwise GUI。封装 wwiser 适配层，仅恢复银行媒体时需要。TSV 可用于人工检查，JSONL 可记录证据，两者均为可选导出。

## 第一阶段：验证 MAP 读写

1. 先实现最小可用的 inspect、rebuild、verify 命令。以显式的 64 位 key、语言和逻辑路径作为内部记录，保留游戏版本、语言表和音乐映射。写入器不得重新推导 key 或自动展开语言。相同 key 对应不同记录时报告冲突，禁止静默覆盖。
2. 对照下方源码实现字符串、词、路径、键和音乐区。检查各字段长度、索引和偏移上限，溢出时报出具体位置。覆盖带小数点的 `64.5`、SFX 根目录、空路径段、大小写、前导零哈希、数字字符串和缺失语言。固定输入应得到可重复的输出。
3. 用未改名的 4.7 基准做完整往返。用 AnimeWwise 原有 Mapper 独立回读，逐键比较路径、语言和音乐映射，允许二进制布局不同。基准提交 `52d24e3` 共 **1,126,125** 条，含之前的 1,118,469 条和新增的 7,656 条。此数字仅用于该快照。不要把同一个读写器自测当作兼容性验证。

## 第二阶段：恢复和增量更新

- 普通语音和 SFX 从 VoiceConfig 等配置生成候选，结合已有规则扩展数字 ID、性别和章节变体。按 HSR 的 FNV-1 64 位规则计算查询键。区分历史保留、配置推导和本地 PCK 已验证记录。缺少语言包时保留历史数据，单列未验证候选。
- 从动画 SoundName、CharacterVOEventMap 和 AdventureCharacterVOEventMap 取事件名，使用小写名称的 Wwise FNV-1 32 位事件 ID。用 wwiser 跟踪 Event → Play Action → 本地化 Bank → 容器及 Switch 分支 → Sound/sourceID，处理跨 Bank 引用。对照 PCK 索引及 DIDX/DATA，仅接纳完整媒体，排除预取片段和生成音源。
- 严格复现 AnimeWwise 的 `bank_media_key`。对 `language.casefold()/package_basename.casefold()/ident/size` 拼成的 UTF-8 字符串计算 BLAKE2b，使用 `digest_size=8`、`person=b"HSR bank media"`。独立媒体 ident 为十进制媒体 ID，嵌入媒体为 `bankID_mediaID`，size 为完整媒体字节数。以读取器的十六进制结果核对字节序。
- 保留事件、分支、媒体及语言的对应证据。每条完整媒体只输出一个路径，多事件复用时保留全部关联。输出新增、改名、丢失、冲突、未解析事件及跨语言对应不确定的报告。

## 第三阶段：按 GUI 顺序命名

允许重新编号。对恢复出的角色语音使用 `voice/{分类}/{角色}/{分类}_{角色}_{类别序号}_{事件语义}_{变体编号}.wem`。保留 battle 和 archive 目录及角色写法。不要批量更改无关的剧情、音乐或普通外部映射。

AnimeWwise 在每个目录内按文件名字符串升序排列。类别序号固定为两位，各角色共用同一张表，缺类留空。变体在同一角色、同一语义内从 01 开始。以下顺序作为首版默认值，集中维护并测试。

| 目录 | 类别序号和标签 |
| --- | --- |
| battle | 01 TurnBegin、02 BasicAttack、03 Skill、04 UltimateSelect、05 UltimateCast、06 HitLight、07 HitHeavy、08 ReceiveHealing、09 ReceiveBuff、10 Death、11 Revive、12 Idle |
| battle | 20 BattleVictory、21 LookAtThreat、22 OpenChest、23 OpenPreciousChest、24 SolvePuzzle、25 TownTeleport |
| archive | 01 Growth（细分 Ascension、Eidolon、MaxLevel、Trace）、02 JoinTeam（附目标角色） |
| 两者 | 99 Unknown，无法可靠分类时使用，未知项变体用三位数 |

示例：`battle_Acheron_05_UltimateCast_Breath_01.wem`、`archive_PlayerGirl_02_JoinTeam_Himeko_01.wem`。语义取自触发事件，避免猜测台词。优先匹配具体事件，防止把 ultra_skill_cast 归入普通 Skill。

四语共享同一语义和可验证的变体编号。依据事件、分支及可验证的对应关系对齐，不能按各语言媒体 ID、偏移或遍历顺序强行配对。缺失项留号，不确定项单列。测试 GUI 字典序、同类变体相邻、缺语言、共享媒体和重名冲突。改名后验证 key 和语言集合、音乐数据及无关路径不变，另交付旧路径到新路径的对照表。

## 参考材料与 README

本机存在 `D:\codes\AnimeWwise` 和 `D:\codes\WwiseMapper`，优先只读查阅。旧脚本可能仅存于 AnimeWwise 本地历史，可用 `git show a6dd668:tools/hsr_battle.py` 查看，同提交还有 `tools/hsr_map.py` 和 `tools/hsr_battle_map.py`。旧实现仅供参考，最终兼容性以当前读取器和标准 ESFM 为准。参考 [PR #46](https://github.com/Escartem/AnimeWwise/pull/46)、[Issue #2](https://github.com/Escartem/WwiseMapper/issues/2) 和 [PR #44](https://github.com/Escartem/AnimeWwise/pull/44)。

README 说明安装、输入来源与版本、命令示例、验证方式、命名规范和局限。仿照 AnimeWwise，在末尾设置独立的 `## Credits`，用可点击的项目链接和简短说明列出实际使用的上游，至少包含以下来源。复用源码前检查许可证并保留所需声明。

- [Escartem / AnimeWwise](https://github.com/Escartem/AnimeWwise) — 目标读取器和提取流程，参照 [4.7 mapper.py](https://github.com/ApprenTice-Von/AnimeWwise/blob/52d24e3/mapper.py)。
- [Escartem / WwiseMapper](https://github.com/Escartem/WwiseMapper) — [ESFM 写入格式与路径哈希规则](https://github.com/Escartem/WwiseMapper/blob/6635af6/src/map.zig)。
- [Dimbreath / TurnBasedGameData](https://github.com/DimbreathBot/TurnBasedGameData) — 角色、语音及动画事件配置，记录 [4.7 参考快照](https://github.com/DimbreathBot/TurnBasedGameData/tree/dad9155eb00fdeda31fb8456507c53590d49071f)。
- [bnnm / wwiser](https://github.com/bnnm/wwiser) — Wwise Bank 对象解析，记录[已使用的版本](https://github.com/bnnm/wwiser/tree/24eb88f3b2a99d54c1062d8438a7bd04be88335d)。
- 如使用 [vgmstream](https://github.com/vgmstream/vgmstream) 做解码抽检，也列入 Credits。

缺少真实数据时继续用小型合成样本完成开发和测试。交付时列出已运行的命令、实际通过的验证、尚缺的输入及可复现的下一步命令。不要将未执行的全量验证写成已通过。
