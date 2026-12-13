import argparse
import sys
from collections import Counter
from pathlib import Path

from .esfm import dumps, load

DEFAULT = Path("output/maps/hkrpg.map")


def independent(directory, source, target):
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(directory.resolve()))
    from mapper import Mapper

    a, b = Mapper(source), Mapper(target)
    if (
        a.languages != b.languages
        or a.music_keys != b.music_keys
        or a.keys.keys() != b.keys.keys()
    ):
        raise ValueError("Mapper 语言表、音乐或键集合不同")
    for key in a.keys:
        if a.get_key(key, True) != b.get_key(key, True):
            raise ValueError(f"Mapper 差异 {key}")
    print(f"AnimeWwise Mapper 逐键一致 {len(a.keys)}")


def save(m, target, source):
    if target.resolve() == source.resolve() or (
        target.exists() and target.samefile(source)
    ):
        raise ValueError("禁止覆盖基准")
    raw = dumps(m)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    print(target, len(raw))


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(required=True, dest="command")
    for name in ("inspect", "rebuild", "verify"):
        p = sub.add_parser(name)
        p.add_argument("source", type=Path)
        if name == "rebuild":
            p.add_argument("-o", "--output", type=Path, default=DEFAULT)
        if name == "verify":
            p.add_argument("target", type=Path)
            p.add_argument("--animewwise", type=Path)
    args = parser.parse_args()
    try:
        m = load(args.source)
        print(
            "hkrpg",
            m.version,
            "keys",
            len(m.records),
            "music",
            len(m.music),
            m.languages,
        )
        if args.command == "inspect":
            print(dict(Counter(lang for lang, _ in m.records.values())))
        elif args.command == "rebuild":
            save(m, args.output, args.source)
        else:
            if m != load(args.target):
                raise ValueError("版本、语言表、键、路径或音乐不同")
            print("ESFM 语义一致")
            del m
            if args.animewwise:
                independent(args.animewwise, args.source, args.target)
    except (OSError, ValueError, ImportError) as e:
        parser.error(str(e))
