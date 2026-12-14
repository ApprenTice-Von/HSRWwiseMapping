# 开发验收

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

## 本地构建与命令行抽检

先按 [README](../README.md) 设置 PowerShell 变量。两个入口均可在构建时加 `--animewwise ../AnimeWwise`，直接把上游 Mapper 返回的语言表、键数、逐键路径与语言、音乐关系和写盘前的计划比较。增量版还可在生成后用对照表核对历史保留情况。

~~~powershell
uv run hsrmap verify $map output/incremental/maps/hkrpg.map --changes output/incremental/changes.jsonl --animewwise ../AnimeWwise
uv run python -B scripts/check_extract.py --game $game --animewwise ../AnimeWwise --build output/fresh
uv run python -B scripts/check_extract.py --game $game --animewwise ../AnimeWwise --build output/incremental
~~~

抽检需要可信的上游源码及其 `tools/vgmstream/vgmstream-cli.exe`。脚本显式加载所选构建目录中的 MAP，从每种语音的剧情包、SFX、战斗和档案的独立与嵌入媒体中选样，优先变更键。无可用样本的类别输出 skip。用原版 get_wems 查询包内名称，比较路径和区段，调用 extract_wem 后核对字节，最后解码检查采样率、帧数和可读性。每个样本向控制台输出 JSON，包含版本、包、语言、键、预期和实际路径、采样率与秒数或错误。临时音频在 output 下自动清理。抽检失败或完全无样本时返回非零。

按样本键回查 banks.jsonl 中的事件、Action、Bank、Switch、对象链、source 和媒体位置。相同媒体可能有多个事件别名。音频可播放无法证明事件分类正确。

## 4.7 实测快照（扩展别名前）

Windows 游戏 config.ini 为 4.7.0，TurnBasedGameData 本地树为 `dad9155eb00fdeda31fb8456507c53590d49071f`，wwiser 目录为 `24eb88f3b2a99d54c1062d8438a7bd04be88335d`，AnimeWwise 基准与原版 Mapper 为 `52d24e3`。未修改 ESFM 编解码器。

| 构建 | 中文 | 英语 | 日语 | 韩语 | SFX | 合计 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 从零 | 103,227 | 99,891 | 101,278 | 101,401 | 636 | 406,433 |
| 增量（保护旧名） | 281,121 | 281,049 | 281,063 | 281,057 | 1,907 | 1,126,197 |

增量版按 changes.jsonl 与基准逐键比对，原 1,126,125 键全部保留，改名 0，新增 72，音乐表仍为空。56 个普通候选未验证。新增来自 18 组四语 Bank 记录。按新增键复查 banks.jsonl，同组的事件、Action、Bank、Switch 和对象链一致。

两种模式均有 20,625 条 Bank 关联，涉及 20,554 个键。8,264 条 unresolved 包含未命中的事件模板，12 组 uncertain 为语言覆盖不齐。以新增键 `9868619874d4ba16` 为例，事件 `ev_vo_avatar_addtoteam_todrratio_aventurine` 的 Action 为 537178658，Bank 为 3354702620，直达 Sound 95803077，sourceID 748415362。中文 VoBanks24.pck 内嵌区段长度为 101,271 字节，导出路径末尾为 `archive_aventurine_02_JoinTeam_Drratio_01.wem`，解码 48 kHz、约 4.71 秒。

从零版有 385,939 个普通媒体键通过完整性检查，其中 60 个键的配置路径仅大小写不同，按冲突跳过。其余 385,879 个普通键加 20,554 个 Bank 键共 406,433 个，均在增量版找到同语言键。715,166 条 unverified 包含性别后缀等推测组合，不能作为缺失媒体数。复用只读包句柄前后各生成一次，MAP、变更报告和事件报告的 SHA-256 分别一致。

两种模式均通过内置回读及原版 Mapper 全量比对，分别通过 9 个提取与解码样本，覆盖四语剧情、SFX、战斗和档案的独立及嵌入媒体。上游扫描部分包时报告 DIDX 签名警告，所选样本的路径和媒体字节全部一致。抽检范围不代表包内全部媒体。

## 4.7 角色别名与 PR 迁移验收

沿用上述快照，以 AnimeWwise 分支 `feat/hsr-4.7-audio` 的 `52d24e3` 为基准，按 README 的迁移命令生成候选。所有数字均按键统计，同一媒体的多条事件关联只计一次。

| 项目 | 中文 | 英语 | 日语 | 韩语 | SFX | 合计 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 新增 | 413 | 411 | 411 | 412 | 0 | 1,647 |
| 同目录改名 | 5,865 | 5,863 | 5,859 | 5,860 | 0 | 23,447 |
| 合并后 | 281,516 | 281,442 | 281,456 | 281,451 | 1,907 | 1,127,772 |

本轮 3,190 个事件命中 Play Action，25,642 条事件关联对应 25,094 个 Bank 键。其中包含前一轮的 20,554 个键，新增覆盖 4,540 个。2,965 个在历史表中已有名称，另外 1,575 个为新键。加上前一轮已有证据的 72 个新增键，本次相对 PR 基准共新增 1,647 个键，战斗 1,513 个，档案 134 个。改名分为战斗 18,775 条和档案 4,672 条。20 组分支语言不全，保留缺口。56 个普通候选未验证。

本轮未扩大普通语音编号搜索范围，未放宽重复媒体限制。不同包、不同事件快照或不同版本的编号可能变化，发布前要检查对照表。

验收时用原版 Mapper 对照写盘前的计划，逐键检查 1,127,772 条。用变更清单回放后与候选版一致，语言表、音乐、无关路径均保持不变。用同一份 Bank 证据对候选版分别启用和关闭改名再跑一次，两次都没有新增或改名。通过 9 个常规抽检样本和 8 个角色别名专项样本，专项覆盖四语各一个新增和改名键，均检查导出路径、WEM 字节和解码结果。

另用上次从零构建已验证的 385,879 条普通映射，重新合并本轮全部 Bank 证据，共 410,973 键，通过回读及原版 Mapper 逐键比对。该项复用了普通映射，未重新扫描普通候选。
