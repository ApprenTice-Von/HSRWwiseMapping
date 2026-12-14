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


def events(directory, config, origins=None, emit=None):
    names = {}
    owners = defaultdict(set)
    sources = defaultdict(set)
    animations = []

    def add(name, token, source, *, spelling=None):
        key = fnv(name, 32)
        actor = actors[token]
        if names.setdefault(key, (name, actor)) != (name, actor):
            raise ValueError(f"事件或角色冲突 {name}")
        if origins is not None:
            info = origins.setdefault(key, {"token": spelling or token, "configs": []})
            for item in [source, *sorted(sources[token])]:
                if item not in info["configs"]:
                    info["configs"].append(item)

    for file in sorted(directory.glob("Avatar_*_Audio_AnimEvent.json")):
        match = re.fullmatch(
            r"Avatar_(.+?)_\d\d(?:_[a-zA-Z]+)?_Audio_AnimEvent", file.stem
        )
        sounds = set(sound_names(json.loads(file.read_bytes())))
        if not sounds:
            continue
        if not match:
            if file.name.startswith("Avatar_MissionBattleEvent"):
                animations.append((file.name, None, sounds))
            continue
        actor = match[1].lower()
        animations.append((file.name, actor, sounds))
        tokens = {actor}
        for name in sounds:
            # 同一动画文件内两种独立事件共同确认别名，保留形态编号。
            token = name.removeprefix("ev_vo_avatar_die_")
            if (
                token != name
                and re.fullmatch("[a-z0-9_]+", token)
                and "ev_vo_avatar_hit_heavy_" + token in sounds
            ):
                tokens.add(token)
            if name.endswith("_" + actor.replace("_", "")):
                tokens.add(actor.replace("_", ""))
        for token in tokens:
            owners[token].add(actor)
            sources[token].add(file.name)
    if emit:
        for token, group in sorted(owners.items()):
            if len(group) > 1:
                emit(
                    "unresolved",
                    reason="ambiguous actor",
                    token=token,
                    actors=sorted(group),
                    configs=sorted(sources[token]),
                )
    actors = {
        token: next(iter(group))
        for token, group in sorted(owners.items())
        if len(group) == 1
    }
    for file, actor, sounds in animations:
        for name in sorted(sounds):
            if actor is None:
                match = re.fullmatch(
                    r"ev_vo_avatar_battleevent\d*_(.+?)(?:_week|_all)?", name
                )
                if match and match[1] in actors:
                    add(name, match[1], file)
                continue
            # 只匹配完整角色片段，允许角色后有分支标记。
            matches = [
                t
                for t, a in actors.items()
                if a == actor and re.search(rf"_{re.escape(t)}(?:_[^_]+)?$", name)
            ]
            if matches:
                add(name, max(matches, key=len), file)
            elif actor in ("playerboy", "playergirl"):
                # 部分技能动画写作 playboy5 / playgirl5，不扩展到其他模板。
                short = name.rsplit("_", 1)[-1]
                full = short.replace("play", "player", 1)
                if (
                    re.fullmatch(r"play(?:boy|girl)\d+", short)
                    and actors.get(full) == actor
                    and file in sources[full]
                ):
                    add(name, full, file, spelling=short)
    templates = json.loads(config.read_bytes())
    for group in ("CharacterVOEventMap", "AdventureCharacterVOEventMap"):
        for template in templates[group].values():
            for token in actors:
                if "{1}" in template:
                    for other in actors:
                        add(template.format(other, token).lower(), token, config.name)
                else:
                    add(template.format(token).lower(), token, config.name)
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

    origins = {}
    names = events(directory, config, origins, emit)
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
        emit(
            "unresolved",
            event=names[event][0],
            **origins[event],
            reason="no play action",
        )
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
                    **origins[event],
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
