# HSRWwiseMapping

[中文](README.md)

Recover Honkai: Star Rail audio names from configuration and local packages. The CLI writes AnimeWwise-compatible `maps/hkrpg.map` files in pure Python. Rebuilding an existing ESFM 32 map requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

## Rebuild and verify

These PowerShell examples assume a sibling AnimeWwise checkout. The 4.7 baseline at `52d24e3` has 1,126,125 keys, four voice languages, SFX and an empty music table. Counts vary across snapshots.

~~~powershell
uv sync
$map = "../AnimeWwise/maps/hkrpg.map"
uv run hsrmap inspect $map
uv run hsrmap rebuild $map
uv run hsrmap verify $map output/maps/hkrpg.map --animewwise ../AnimeWwise
~~~

Rebuilding preserves explicit keys, version, paths, language assignments and music. Binary layout can change. The default destination is `output/maps/hkrpg.map`. Use `-o` for a different file. Repeat runs replace previous outputs. Verify the chosen file before using it with AnimeWwise.

By default, `verify` uses the internal reader. The `--animewwise` option also loads both files with the original Mapper and checks every key. Only additions and renames listed in `--changes` are allowed. Use `--diff` to save key differences, including missing records and language conflicts, before verification. A mismatch returns a nonzero exit code.

## Recover from a local installation

Use matching snapshots from the sources below. The CLI imports code from the supplied AnimeWwise and wwiser directories. Use trusted checkouts.

| Local path | Input |
| --- | --- |
| `data/ExcelOutput/` | VoiceConfig, ResourceDeletionVPList and SFXConfig JSON files from TurnBasedGameData’s ExcelOutput |
| `data/events/` | Avatar animation JSON files from `Config/ConfigAnimEvents/Avatar/Audio/` |
| `data/AudioConfig.json` | `Config/AudioConfig.json` with both battle and adventure templates |
| `$game` | Windows game root containing StarRail_Data |
| `$wwiser` | Source directory containing wwiser/parser/wparser.py, required only by banks |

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

- `update` looks up ordinary voice and SFX candidates using HSR’s 64-bit FNV-1 hash. It preserves decimal chapter tokens and tests gender suffixes. Use `--radius 2` to probe two adjacent numeric IDs on each side. Only complete local WAVE matches are added. Without packages the command retains history and reports candidates. To chain both workflows, set `$map` to `output/updated/maps/hkrpg.map` after this step.
- `banks` resolves 32-bit FNV-1 event IDs through Play Actions, localized containers, Switches and Sounds. It searches for source IDs across banks and derives BLAKE2b keys from language, package, identifier and size. Generated sources, prefetch fragments and ambiguous locations are excluded.
- `rename` changes existing character voice paths. Use `--include-new` for additional verified keys. Map paths use backslashes without the language prefix or extension. An example exported file is `voice/battle/acheron/battle_acheron_05_UltimateCast_Breath_01.wem`.

## Reports and limitations

Each JSONL line represents one record. `update.jsonl` distinguishes historical matches, verified media and unverified candidates. `banks.jsonl` keeps all event aliases. Unresolved entries include speculative template combinations with no Play Action. Their count does not measure missing audio. `changes.jsonl` lists 16-digit hexadecimal keys, languages and old/new paths. It also flags candidates, conflicts and incomplete language coverage.

[naming.py](src/hsrmap/naming.py) defines fixed two-digit categories. Original battle/archive directories and actor spelling are preserved. Variants align by event, Action, Bank, Switch and object chain. Missing languages leave gaps. Ambiguous branches with multiple keys in one language are skipped. Unknowns use `99_Unknown_001`. Each shared medium gets one name, preferring known categories.

Only hkrpg ESFM 32 and little-endian Windows AKPK are supported. Common containers and cross-bank media references are covered. Some runtime events and cross-bank object jumps remain unresolved. Names describe triggers and may differ from original filenames. Media checks validate bounds and RIFF/RIFX lengths without decoding.

## Credits

- [Escartem / AnimeWwise](https://github.com/Escartem/AnimeWwise) — Target reader and audio extraction tool. See [PCK media indexing](src/hsrmap/packages.py) and [Bank event tracing](src/hsrmap/banks.py) in this repository.
- [Escartem / WwiseMapper](https://github.com/Escartem/WwiseMapper) — ESFM layout and path hashing · [map.zig](https://github.com/Escartem/WwiseMapper/blob/6635af6/src/map.zig)
- [Dimbreath / TurnBasedGameData](https://github.com/DimbreathBot/TurnBasedGameData) — Character, voice and animation configuration · [4.7](https://github.com/DimbreathBot/TurnBasedGameData/tree/dad9155eb00fdeda31fb8456507c53590d49071f)
- [bnnm / wwiser](https://github.com/bnnm/wwiser) — Wwise Bank object parser · [24eb88f](https://github.com/bnnm/wwiser/tree/24eb88f3b2a99d54c1062d8438a7bd04be88335d)
