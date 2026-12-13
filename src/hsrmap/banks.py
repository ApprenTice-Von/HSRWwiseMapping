"""从配置事件追踪至完整 Wwise 媒体，按语言隔离对象。"""

import json
import re
import struct
import sys
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .packages import chunks, embedded, entries, fnv, packages


def sound_names(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if (
                k == "SoundName"
                and isinstance(v, str)
                and v.lower().startswith("ev_vo_avatar_")
            ):
                yield v.lower()
            else:
                yield from sound_names(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from sound_names(v)


def events(directory, config):
    names = {}
    actors = {}

    def add(name, actor):
        key = fnv(name, 32)
        if names.setdefault(key, (name, actor))[0] != name:
            raise ValueError(f"事件哈希冲突 {name}")

    for file in sorted(directory.glob("Avatar_*_Audio_AnimEvent.json")):
        match = re.fullmatch(
            r"Avatar_(.+?)_\d\d(?:_[a-zA-Z]+)?_Audio_AnimEvent", file.stem
        )
        if not match:
            continue
        actor = match[1].lower()
        sounds = set(sound_names(json.loads(file.read_bytes())))
        if not sounds:
            continue
        actors[actor] = actor
        for name in sorted(sounds):
            for i in range(3, len(name.split("_"))):
                alias = "_".join(name.split("_")[i:])
                if alias.replace("_", "") == actor.replace("_", ""):
                    actors[alias] = actor
                    add(name, actor)
                    break
    templates = json.loads(config.read_bytes())
    for group in ("CharacterVOEventMap", "AdventureCharacterVOEventMap"):
        for template in templates[group].values():
            for token, actor in actors.items():
                if "{1}" in template:
                    for other in actors:
                        add(template.format(other, token).lower(), actor)
                else:
                    add(template.format(token).lower(), actor)
    if not names:
        raise ValueError("未发现角色事件")
    return names


def event_ids(raw):
    for tag, (start, n) in chunks(raw):
        if tag != b"HIRC":
            continue
        i = start + 4
        for _ in range(int.from_bytes(raw[start:i], "little")):
            if i + 9 > start + n:
                raise ValueError("HIRC 对象截断")
            kind, length, ident = struct.unpack_from("<BII", raw, i)
            i += 5 + length
            if i > start + n or length < 4:
                raise ValueError("HIRC 对象越界")
            if kind == 4:
                yield ident


def fields(node, name):
    return [f.get_attr("value") for f in node.finds(name=name)]


def one(node, name):
    items = fields(node, name)
    if len(items) != 1:
        raise ValueError(f"{name} 数量异常 {len(items)}")
    return items[0]


def parse(raw, parser):
    with TemporaryDirectory() as directory:
        path = Path(directory) / "voice.bnk"
        path.write_bytes(raw)
        reader = parser()
        if not reader.parse_bank(str(path)):
            raise ValueError("wwiser 无法读取 Bank")
        bank = reader.get_banks()[0]
        if bank.get_error_count() or bank.get_version() < 112:
            raise ValueError("Bank 解析错误或版本过低")
        items = bank.find(name="listLoadedItem")
        return (
            {one(x, "ulID"): x for x in items.get_children() or [] if fields(x, "ulID")}
            if items
            else {}
        )


def trace(objects, ident, chain=(), switches=()):
    if ident in chain:
        raise ValueError("容器循环引用")
    node = objects[ident]
    chain = (*chain, ident)
    kind = node.get_name()
    if kind == "CAkSound":
        mode = one(node, "StreamType")
        if one(node, "ulPluginID") & 15 != 2 and mode in (0, 1, 2):
            yield one(node, "sourceID"), mode, chain, switches
        return
    if kind not in ("CAkSwitchCntr", "CAkRanSeqCntr", "CAkLayerCntr", "CAkActorMixer"):
        raise ValueError(f"不支持的容器 {kind}")
    children = node.find(name="Children")
    if children is None:
        raise ValueError("无子节点")
    for child in fields(children, "ulChildID"):
        if one(objects[child], "DirectParentID") != ident:
            raise ValueError("父节点不一致")
        branches = switches
        if kind == "CAkSwitchCntr":
            matches = sorted(
                one(s, "ulSwitchID")
                for s in node.finds(name="CAkSwitchPackage")
                if child in fields(s, "NodeID")
            )
            if not matches:
                continue
            branches = (*switches, tuple(matches))
        yield from trace(objects, child, chain, branches)


def recover(game, directory, config, wwiser, languages, emit):
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(wwiser.resolve()))
    from wwiser.parser.wparser import Parser

    names = events(directory, config)
    paths = packages(game)
    actions = defaultdict(list)
    seen = set()
    for path in paths:
        if not path.name.lower().startswith("banks"):
            continue
        for kind, entry in entries(path):
            if kind != "bank":
                continue
            raw = entry.read()
            matches = set(event_ids(raw)).intersection(names)
            if not matches:
                continue
            objects = parse(raw, Parser)
            for event in sorted(matches):
                for aid in fields(objects[event], "ulActionID"):
                    action = objects.get(aid)
                    if action and action.get_name() == "CAkActionPlay":
                        actions[one(action, "bankID")].append(
                            (event, aid, one(action, "idExt"), entry.ident)
                        )
                        seen.add(event)
    for event in sorted(names.keys() - seen):
        emit("unresolved", event=names[event][0], reason="no play action")
    print("events", len(seen), "banks", len(actions), flush=True)
    for lang in languages:
        if lang == "SFX":
            continue
        banks = defaultdict(list)
        media = defaultdict(list)
        for path in paths:
            if path.parent.name != lang or not path.name.lower().startswith("vobanks"):
                continue
            for kind, entry in entries(path):
                if kind == "bank":
                    banks[entry.ident].append(entry)
                    for item in embedded(entry):
                        media[item.ident, True].append(item)
                elif kind == "sound":
                    media[entry.ident, False].append(entry)
        print(lang, len(banks), len(media), flush=True)
        for bid, plays in actions.items():
            objects = (
                parse(banks[bid][0].read(), Parser) if len(banks[bid]) == 1 else {}
            )
            for event, aid, target, public in plays:
                name, actor = names[event]
                info = {
                    "event": name,
                    "actor": actor,
                    "language": lang,
                    "action": aid,
                    "bank": bid,
                    "public": public,
                }
                try:
                    found = False
                    for source, mode, chain, switches in trace(objects, target):
                        locations = [
                            e for e in media[source, mode == 0] if e.complete()
                        ]
                        if len(locations) != 1:
                            emit(
                                "unresolved",
                                **info,
                                source=source,
                                reason=f"complete media: {len(locations)}",
                            )
                            continue
                        e = locations[0]
                        emit(
                            "bank",
                            **info,
                            chain=chain,
                            switches=switches,
                            source=source,
                            mode=mode,
                            package=e.package.name,
                            embedded=e.bank,
                            size=e.size,
                            offset=e.offset,
                            key=f"{e.key(lang):016x}",
                        )
                        found = True
                    if not found:
                        emit("unresolved", **info, reason="no playable source")
                except (KeyError, ValueError) as error:
                    emit("unresolved", **info, reason=str(error))
