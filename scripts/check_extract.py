"""发布前抽检。只读取本地安装和指定的可信 AnimeWwise 源码。"""

import argparse
import json
import subprocess
import sys
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

from hsrmap.esfm import load
from hsrmap.packages import entries, packages


def samples(game, root, mapping):
    paths = sorted(packages(game), key=lambda p: p.stat().st_size)
    # 大型报告只保留有变更的键，优先抽检新增和改名。
    changed = set()
    with (root / "changes.jsonl").open(encoding="utf8") as stream:
        for line in stream:
            if '"added"' in line or '"renamed"' in line:
                row = json.loads(line)
                if row["kind"] in ("added", "renamed"):
                    changed.add(int(row["key"], 16))
    selected = {}
    for p in paths:
        lang = p.parent.name
        if lang == "Windows":
            lang = "SFX"
        if lang not in mapping.languages or (
            lang in selected and selected[lang][1] in changed
        ):
            continue
        for kind, entry in entries(p):
            if kind != "external" or entry.ident not in mapping.records:
                continue
            language, name = mapping.records[entry.ident]
            if (
                language == lang
                and (lang == "SFX" or name.startswith("voice\\chapter"))
                and (lang not in selected or entry.ident in changed)
                and entry.complete()
            ):
                selected[lang] = (p, entry.ident, entry.offset, entry.size)
                if entry.ident in changed:
                    break
    with (root / "banks.jsonl").open(encoding="utf8") as f:
        for line in f:
            row = json.loads(line)
            if row["kind"] != "bank":
                continue
            key = int(row["key"], 16)
            if key not in mapping.records:
                continue
            lang, name = mapping.records[key]
            if not name.startswith(("voice\\battle\\", "voice\\archive\\")):
                continue
            group = name.split("\\")[1]
            category = (group, row["embedded"] is not None)
            if category in selected and (
                key not in changed or selected[category][1] in changed
            ):
                continue
            matches = [
                p for p in paths if p.name == row["package"] and p.parent.name == lang
            ]
            if len(matches) == 1:
                selected[category] = (matches[0], key, row["offset"], row["size"])
    for category in [
        *mapping.languages,
        *(
            (group, embedded)
            for group in ("battle", "archive")
            for embedded in (True, False)
        ),
    ]:
        if category not in selected:
            print("skip", category, "无匹配的完整样本或包不唯一")
    return selected.values()


def files(tree, parts=()):
    for name, meta in tree["files"]:
        yield Path(*parts, name), meta
    for folder, child in tree["folders"].items():
        yield from files(child, (*parts, folder))


def check(reader, decoder, package, offset, size, expected, directory, result):
    raw = package.read_bytes()
    reader.file_structure = {"folders": {}, "files": []}
    reader.get_wems(raw, package.name, None, package.name, source_path=str(package))
    ((path, meta),) = [
        (p, m)
        for p, m in files(reader.file_structure)
        if m["offset"] == offset and m["size"] == size
    ]
    result["actual"] = str(path)
    if str(path) != expected or path.is_absolute() or path.drive or ".." in path.parts:
        raise ValueError("导出路径异常")
    reader.extract_wem(
        str(package.parent),
        [dict(meta, path=list(path.parts[:-1]), name=path.name)],
        str(directory),
    )
    wem = directory / path
    if wem.read_bytes() != raw[offset : offset + size]:
        raise ValueError("WEM 与包内区段不同")
    wav = directory / "sample.wav"
    subprocess.run([decoder, "-o", wav, wem], check=True, stdout=subprocess.DEVNULL)
    with wave.open(str(wav)) as audio:
        rate = audio.getframerate()
        frames = audio.getnframes()
        if min(rate, frames) <= 0 or not audio.readframes(1):
            raise ValueError("无效 WAV")
        result.update(rate=rate, seconds=frames / rate)


def main():
    parser = argparse.ArgumentParser()
    for name in ("game", "animewwise", "build"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(args.animewwise.resolve()))
    from extract import WwiseExtract
    from mapper import Mapper

    target = args.build / "maps/hkrpg.map"
    mapping = load(target)
    reader = WwiseExtract()
    reader.mapper = Mapper(target)
    reader.steps = 1
    reader.progress = lambda _: None
    decoder = args.animewwise / "tools/vgmstream/vgmstream-cli.exe"
    failed = 0
    picked = samples(args.game, args.build, mapping)
    if not picked:
        raise SystemExit("没有可抽检的样本")
    Path("output").mkdir(exist_ok=True)
    for package, key, offset, size in picked:
        language, name = mapping.records[key]
        result = {
            "version": mapping.version,
            "language": language,
            "key": f"{key:016x}",
            "package": str(package),
            "expected": name + ".wem",
        }
        try:
            with TemporaryDirectory(dir="output") as folder:
                check(
                    reader,
                    decoder,
                    package,
                    offset,
                    size,
                    result["expected"],
                    Path(folder),
                    result,
                )
        except (
            OSError,
            ValueError,
            wave.Error,
            EOFError,
            subprocess.CalledProcessError,
        ) as exc:
            failed += 1
            result["error"] = repr(exc)
        print(json.dumps(result, ensure_ascii=False), flush=True)
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
