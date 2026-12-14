# HSRWwiseMapping

[中文](README.md)

Recover Honkai: Star Rail audio names from configuration and local packages. The CLI writes AnimeWwise-compatible `maps/hkrpg.map` files in pure Python. Use Python 3.12+ and [uv](https://docs.astral.sh/uv/).

## Recover from a local installation

Use matching snapshots from the sources below. The CLI imports code from the supplied AnimeWwise and wwiser directories. Use trusted checkouts.

| Local path | Input |
| --- | --- |
| `data/ExcelOutput/` | VoiceConfig, ResourceDeletionVPList and SFXConfig JSON files from TurnBasedGameData’s ExcelOutput |
| `data/events/` | Avatar animation JSON files from `Config/ConfigAnimEvents/Avatar/Audio/` |
| `data/AudioConfig.json` | `Config/AudioConfig.json` with both battle and adventure templates |
| `$game` | Windows game root containing StarRail_Data |
| `$wwiser` | Source directory containing wwiser/parser/wparser.py, required by build and banks |

~~~powershell
uv sync
$game = "D:/software/miHoYo Launcher/games/Star Rail Game"
$wwiser = "data/wwiser-24eb88f3b2a99d54c1062d8438a7bd04be88335d"
$inputs = @("--game", $game, "--excel", "data/ExcelOutput", "--events", "data/events", "--audio", "data/AudioConfig.json", "--wwiser", $wwiser)

# Fresh map
uv run hsrmap build @inputs --version 47 --out-dir output/fresh

# Incremental update
$map = "../AnimeWwise/maps/hkrpg.map"
uv run hsrmap build @inputs --base $map --out-dir output/incremental
~~~

Choose one command. A fresh build takes an explicit ESFM version (47 for 4.7, range 1–127). It uses indexed local voice languages and SFX, with an empty music table. Historical entries absent from local evidence cannot be recovered. No AnimeWwise checkout is required.

With `--base`, the original version, language table, keys, names and music survive missing packages. A different version is rejected and extra languages are skipped. Add `--rename` to allow supported character renames. Both modes add verified external and Bank records. Check snapshot compatibility yourself.

Each run checks the saved map against the in-memory plan before replacing `maps/hkrpg.map`, `banks.jsonl` and `changes.jsonl` under `--out-dir` (default `output/build`). Use separate directories for separate builds. Add `--animewwise ../AnimeWwise` for an independent full Mapper check. The changes report includes local index counts, missing and excluded languages, candidate evidence, changes and final totals. See [developer validation](docs/validation.md) for round trips and extraction tests.

## Migrating existing voice names

For the initial migration of a PR based on a map with numbered character voices, use the PR's current map as the base and write to a separate directory. Review `changes.jsonl` and check the candidate before replacing any file.

~~~powershell
uv run hsrmap build @inputs --base $map --rename --out-dir output/pr-update --animewwise ../AnimeWwise
uv run hsrmap verify $map output/pr-update/maps/hkrpg.map --changes output/pr-update/changes.jsonl
~~~

After the migration, use the merged map as the base and omit `--rename`. New keys still get event-based names. Use the flag again only for a deliberate naming migration or correction. New events, missing packages and rule changes can shift variant numbers. Fresh builds have no existing names to migrate.

The Bank report includes the actor, event token and configuration filenames. A death event and a heavy hit in the same animation file can establish an alias for runtime templates. Ambiguous aliases are skipped. Category labels and branch markers such as Self and Team come from the event. Historical character directories are preserved.

## Individual diagnostic steps

~~~powershell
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
