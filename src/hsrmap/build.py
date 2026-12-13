import json
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from .banks import recover
from .esfm import Mapping, dumps, load
from .external import update
from .naming import evidence, rename
from .packages import entries, packages
from .verify import check_mapper


@contextmanager
def report(path, *inputs):
    if any(
        path.resolve() == p.resolve()
        or (path.exists() and p.exists() and path.samefile(p))
        for p in inputs
    ):
        raise ValueError("报告路径与输入或输出重叠")
    path.parent.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    with path.open("w", encoding="utf-8") as stream:

        def emit(kind, **values):
            counts[kind] += 1
            print(json.dumps({"kind": kind, **values}, ensure_ascii=False), file=stream)

        yield emit
    print(path.name, dict(counts), flush=True)


LANGUAGES = ("Chinese(PRC)", "English", "Japanese", "Korean", "SFX")


def outputs(root):
    return [root / name for name in ("banks.jsonl", "changes.jsonl", "maps/hkrpg.map")]


def inventory(game):
    counts = Counter()
    for path in packages(game):
        folder = path.parent.name
        for kind, _ in entries(path):
            if folder in LANGUAGES and (
                kind == "external" or path.name.lower().startswith("vobanks")
            ):
                counts[folder] += 1
            elif folder == "Windows" and kind == "external":
                counts["SFX"] += 1
    if not counts:
        raise ValueError("未找到可用语言索引")
    return counts


def build(args):
    if args.source:
        m = load(args.source)
        if args.version is not None and args.version != m.version:
            raise ValueError("禁止修改基准版本")
    elif args.version is None or not 1 <= args.version <= 127:
        raise ValueError("从零生成需要 --version 1..127，例如 47")
    counts = inventory(args.game)
    local = tuple(lang for lang in LANGUAGES if lang in counts)
    if not args.source:
        m = Mapping(args.version, local)
    active = tuple(lang for lang in m.languages if lang in counts)
    if not active:
        raise ValueError("本地包与基准语言无交集")
    print(
        "hkrpg", m.version, "本地索引", dict(counts), "输出", args.out_dir, flush=True
    )
    targets = outputs(args.out_dir)
    for path in targets:
        if path.exists() and not path.is_file():
            raise ValueError(f"输出不是文件 {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out_dir) as tmp:
        banks, changes, target = outputs(Path(tmp))
        with report(banks) as emit:
            recover(args.game, args.events, args.audio, args.wwiser, active, emit)
        with report(changes) as emit:
            emit(
                "coverage",
                version=m.version,
                languages=m.languages,
                local_index=counts,
                missing=sorted((set(LANGUAGES) | set(m.languages)) - counts.keys()),
                excluded=sorted(counts.keys() - set(m.languages)),
            )

            def external(kind, **row):
                if kind == "added":
                    row["old"] = None
                    row["new"] = row.pop("path")
                emit(kind, **row)

            update(m, args.excel, args.game, 0, external)
            rename(m, evidence(banks), True, emit, rename_existing=args.rename)
            emit(
                "result",
                keys=len(m.records),
                by_language=Counter(lang for lang, _ in m.records.values()),
                music=len(m.music),
            )
        if not m.records:
            raise ValueError("没有可写入的映射")
        target.parent.mkdir()
        target.write_bytes(dumps(m))
        if load(target) != m:
            raise ValueError("MAP 回读不一致")
        if args.animewwise:
            check_mapper(args.animewwise, target, m)
        for staged, dest in zip((banks, changes, target), targets, strict=True):
            staged.replace(dest)
    print(targets[-1], len(m.records))
