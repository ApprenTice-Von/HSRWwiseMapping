"""配置只生成候选，新增必须由对应语言的完整 PCK 媒体确认。"""

import json
import re
from collections import defaultdict
from contextlib import ExitStack

from .packages import entries, fnv, packages


def candidates(directory, radius):
    seen = set()
    for file, field in (
        ("VoiceConfig", "VoicePath"),
        ("ResourceDeletionVPList", "Path"),
        ("SFXConfig", "SFXPath"),
    ):
        path = directory / (file + ".json")
        if not path.exists():
            continue
        for row in json.loads(path.read_bytes()):
            stem = row.get(field)
            if not stem:
                continue
            sfx = file == "SFXConfig"
            base = stem.removesuffix("_f").removesuffix("_m")
            folder = base.split("_")[:-1]
            if not sfx:
                folder.insert(0, "voice")
            match = re.fullmatch(r"(.+_)([0-9]+)", base)
            names = [base]
            if match and radius:
                prefix, digits = match.groups()
                n = int(digits)
                names.extend(
                    prefix + str(i).zfill(len(digits))
                    for i in range(max(0, n - radius), n + radius + 1)
                    if i != n
                )
            for name in names:
                if (sfx, name) in seen:
                    continue
                seen.add((sfx, name))
                for suffix in ("", "_f", "_m"):
                    yield sfx, "\\".join([*folder, name + suffix]), file
    if not seen:
        raise ValueError(f"没有配置候选 {directory}")


def update(m, directory, game, radius, emit):
    index = defaultdict(list)
    if game:
        for path in packages(game):
            for kind, item in entries(path):
                if kind == "external":
                    index[item.ident].append(item)
    # 大量候选交错访问多种语言的同一批包，限制同时打开的句柄数。
    with ExitStack() as stack:
        streams = {}

        def complete(item):
            path = item.package
            if path not in streams:
                if len(streams) >= 64:
                    stack.close()
                    streams.clear()
                streams[path] = (
                    stack.enter_context(path.open("rb")),
                    path.stat().st_size,
                )
            return item.complete_in(*streams[path])

        merge(m, candidates(directory, radius), index, complete, emit)


def merge(m, rows, index, complete, emit):
    additions = {}
    conflicts = set()
    for sfx, path, file in rows:
        filename = path.split("\\")[-1] + ".wem"
        for lang in m.languages:
            if (lang == "SFX") != sfx:
                continue
            raw = f"sfx/{filename}" if sfx else f"{lang}/voice/{filename}"
            key = fnv(raw)
            info = {
                "language": lang,
                "path": path,
                "key": f"{key:016x}",
                "config": file,
            }
            if key in m.records:
                old_lang, old = m.records[key]
                if (
                    old_lang != lang
                    or old.split("\\")[-1].lower() != filename[:-4].lower()
                ):
                    emit("conflict", **info, old=old)
                else:
                    emit("historical", **info)
                continue
            valid = [
                item
                for item in index.get(key, ())
                if (
                    item.package.parent.name == lang
                    or (sfx and item.package.parent.name == "Windows")
                )
                and complete(item)
            ]
            if not valid:
                emit("unverified", **info)
                continue
            if additions.setdefault(key, (lang, path)) != (lang, path):
                conflicts.add(key)
                emit("conflict", **info, old=additions[key][1])
            else:
                emit(
                    "verified",
                    **info,
                    package=valid[0].package.name,
                    offset=valid[0].offset,
                    size=valid[0].size,
                )
    for key, (lang, path) in additions.items():
        if key not in conflicts:
            m.add(key, lang, path)
            emit("added", key=f"{key:016x}", language=lang, path=path)
