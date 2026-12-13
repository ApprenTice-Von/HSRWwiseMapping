import argparse
import json
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from .banks import recover
from .esfm import dumps, load
from .external import update
from .naming import evidence, rename
from .verify import changes, diff, independent, verify

DEFAULT = Path("output/maps/hkrpg.map")


def save(m, target, source):
    if target.resolve() == source.resolve() or (
        target.exists() and target.samefile(source)
    ):
        raise ValueError("禁止覆盖基准")
    raw = dumps(m)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    print(target, len(raw))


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
    print(path, dict(counts))


def protect_inputs(args):
    roots = [getattr(args, k, None) for k in ("game", "events", "wwiser", "excel")]
    source = args.source.resolve()
    if source.parent.name == "maps" and (source.parent.parent / "mapper.py").is_file():
        roots.append(source.parent.parent)
    for attr in ("report", "output", "diff"):
        dest = getattr(args, attr, None)
        if dest is None:
            continue
        if any(dest.resolve().is_relative_to(root.resolve()) for root in roots if root):
            raise ValueError(f"输出位于只读输入目录 {dest}")
        for name in ("source", "evidence", "audio", "target", "changes"):
            inp = getattr(args, name, None)
            if inp and (
                dest.resolve() == inp.resolve()
                or (dest.exists() and inp.exists() and dest.samefile(inp))
            ):
                raise ValueError(f"禁止覆盖输入 {dest}")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(required=True, dest="command")
    for name in ("inspect", "rebuild", "verify", "update", "banks", "rename"):
        p = sub.add_parser(name)
        p.add_argument("source", type=Path)
        if name == "rename":
            p.add_argument("evidence", type=Path)
            p.add_argument("--include-new", action="store_true")
            p.add_argument("--report", type=Path, default=Path("output/changes.jsonl"))
            p.add_argument(
                "-o", "--output", type=Path, default=Path("output/named/maps/hkrpg.map")
            )
        if name == "rebuild":
            p.add_argument("-o", "--output", type=Path, default=DEFAULT)
        if name in ("update", "banks"):
            p.add_argument("--game", type=Path, required=name == "banks")
            p.add_argument(
                "--report", type=Path, default=Path("output") / (name + ".jsonl")
            )
        if name == "update":
            p.add_argument("--excel", required=True, type=Path)
            p.add_argument("--radius", type=int, default=0)
            p.add_argument(
                "-o",
                "--output",
                type=Path,
                default=Path("output/updated/maps/hkrpg.map"),
            )
        if name == "banks":
            for option in ("events", "audio", "wwiser"):
                p.add_argument("--" + option, type=Path, required=True)
        if name == "verify":
            p.add_argument("target", type=Path)
            p.add_argument("--animewwise", type=Path)
            p.add_argument("--changes", type=Path)
            p.add_argument("--diff", type=Path)
    args = parser.parse_args()
    try:
        protect_inputs(args)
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
        elif args.command == "rename":
            with report(args.report, args.source, args.output, args.evidence) as emit:
                rename(m, evidence(args.evidence), args.include_new, emit)
            save(m, args.output, args.source)
        elif args.command == "banks":
            with report(args.report, args.source, args.audio) as emit:
                recover(
                    args.game, args.events, args.audio, args.wwiser, m.languages, emit
                )
        elif args.command == "update":
            with report(args.report, args.source, args.output) as emit:
                update(m, args.excel, args.game, args.radius, emit)
            save(m, args.output, args.source)
        elif args.command == "rebuild":
            save(m, args.output, args.source)
        else:
            allowed = changes(args.changes)
            after = load(args.target)
            if args.diff:
                with report(args.diff, args.source, args.target) as emit:
                    diff(m, after, emit)
            verify(m, after, allowed)
            del after
            print("ESFM 语义一致")
            del m
            if args.animewwise:
                independent(args.animewwise, args.source, args.target, allowed)
    except (OSError, ValueError, ImportError) as e:
        parser.error(str(e))
