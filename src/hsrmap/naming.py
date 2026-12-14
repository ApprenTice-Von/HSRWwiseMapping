"""按共同的事件和 Wwise 对象链编号，不使用媒体 ID 或包内位置。"""

import json
import re
from collections import defaultdict

from .packages import bank_key

BATTLE = {
    "turn_begin": "01_TurnBegin",
    "advantage": "01_TurnBegin_Advantage",
    "high_threat": "01_TurnBegin_HighThreat",
    "atk_cast": "02_BasicAttack",
    "skill_cast": "03_Skill",
    "skill_select": "03_SkillSelect",
    "ultra_skill_select": "04_UltimateSelect",
    "ultra_skill_cast": "05_UltimateCast",
    "ultra_skill_cast_breath": "05_UltimateCast_Breath",
    "ultra_skill_cast_axe": "05_UltimateCast_Axe",
    "ultra_skill_cast_fist": "05_UltimateCast_Fist",
    "ultra_skill_cg": "05_UltimateCG",
    "hit_light": "06_HitLight",
    "hit_heavy": "07_HitHeavy",
    "hit_special": "07_HitSpecial",
    "healing": "08_ReceiveHealing",
    "receive_buff": "09_ReceiveBuff",
    "die": "10_Death",
    "revive": "11_Revive",
    "waiting": "12_Idle",
    "passive_skill": "13_PassiveSkill",
    "passive_enhance_skill": "13_PassiveEnhanceSkill",
    "hold_cast": "14_HoldCast",
    "battleevent": "15_BattleEvent",
    "guangzhui_dlc": "16_GuangzhuiDLC",
    "battle_victory_maze": "20_BattleVictory",
    "lookat_threat_maze": "21_LookAtThreat",
    "open_chest_maze": "22_OpenChest",
    "open_preciouschest_maze": "23_OpenPreciousChest",
    "solve_puzzle_maze": "24_SolvePuzzle",
    "town_teleport_maze": "25_TownTeleport",
}
GROWTH = {
    "ascension": "Ascension",
    "eidolon": "Eidolon",
    "maxlevel": "MaxLevel",
    "trace": "Trace",
}


def classify(event, actor):
    stem = event.lower().removeprefix("ev_vo_avatar_")
    # 角色后缀有时还带分支名。仅识别已知格式，不能误删角色本身的数字。
    token = re.escape(actor.lower())
    compact = re.escape(actor.lower().replace("_", ""))
    match = re.fullmatch(
        rf"(.+)_(?:{token}|{compact})(?:_(a|b|again|self|team|failed|success|end|all|week|v?\d+))?",
        stem,
    )
    if not match:
        return "battle", "99_Unknown"
    stem, variant = match.groups()
    if stem.startswith("addtoteam_to"):
        target = stem.removeprefix("addtoteam_to")
        if re.fullmatch("[a-z0-9_]+", target):
            return "archive", "02_JoinTeam_" + target.capitalize()
    for name, label in GROWTH.items():
        if stem == f"growth_{name}_unlock":
            return "archive", "01_Growth_" + label
    stem = re.sub(r"_?\d+", "", stem).replace("ulltra_", "ultra_")
    label = BATTLE.get(stem, "99_Unknown")
    if variant and label != "99_Unknown":
        label += "_" + variant.capitalize()
    return "battle", label


def evidence(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["kind"] != "bank":
                continue
            ident = row["source"]
            if row["embedded"] is not None:
                ident = f"{row['embedded']}_{ident}"
            key = bank_key(row["language"], row["package"], ident, row["size"])
            if f"{key:016x}" != row["key"]:
                raise ValueError(f"媒体键不匹配 {row['key']}")
            yield key, row


def rename(m, rows, include_new, emit, *, rename_existing=True):
    # 同一个媒体的所有别名都保存在证据文件中。优先使用能分类的事件。
    aliases = defaultdict(list)
    for key, row in rows:
        lang = row["language"]
        group, label = classify(row["event"], row.get("token", row["actor"]))
        actor = row["actor"]
        if key in m.records:
            old_lang, old = m.records[key]
            parts = old.split("\\")
            if (
                old_lang != lang
                or len(parts) != 4
                or parts[0] != "voice"
                or parts[1] not in ("archive", "battle")
            ):
                emit("conflict", key=row["key"], old=old)
                continue
            if group != parts[1]:
                label = "99_Unknown"
            group, actor = parts[1:3]
        if lang not in m.languages or not re.fullmatch("[A-Za-z0-9_]+", actor):
            emit("conflict", key=row["key"], actor=actor, language=lang)
            continue
        branch = (
            row["event"],
            row["action"],
            row["bank"],
            tuple(map(tuple, row["switches"])),
            tuple(row["chain"]),
        )
        aliases[key].append((label, group, actor, branch, lang))

    # 同分支若只有一种历史角色目录，缺语言的新键沿用该目录。
    directories = defaultdict(set)
    for key, options in aliases.items():
        if key in m.records:
            for _, group, actor, branch, _ in options:
                directories[group, branch].add(actor)
    groups = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
    for key, options in aliases.items():
        languages = {option[-1] for option in options}
        if len(languages) > 1:
            emit("conflict", key=f"{key:016x}", languages=sorted(languages))
            continue
        label, group, actor, branch, lang = min(options)
        known = directories.get((group, branch))
        if key not in m.records and known:
            if len(known) != 1:
                emit("conflict", key=f"{key:016x}", language=lang, actors=sorted(known))
                continue
            (actor,) = known
        groups[group, actor, label][branch][lang].add(key)
    occupied = {
        (lang, path.casefold())
        for lang, path in m.records.values()
        if path.startswith(("voice\\archive\\", "voice\\battle\\"))
    }
    for (group, actor, label), branches in sorted(groups.items()):
        width = 3 if label == "99_Unknown" else 2
        for number, (branch, by_lang) in enumerate(sorted(branches.items()), 1):
            if any(len(keys) != 1 for keys in by_lang.values()) or number >= 10**width:
                emit(
                    "uncertain",
                    actor=actor,
                    branch=branch,
                    keys=[
                        f"{k:016x}" for keys in by_lang.values() for k in sorted(keys)
                    ],
                )
                continue
            if set(m.languages) - {"SFX"} - by_lang.keys():
                emit("uncertain", actor=actor, branch=branch, languages=list(by_lang))
            name = f"{group}_{actor}_{label}_{number:0{width}d}"
            new = f"voice\\{group}\\{actor}\\{name}"
            for lang, keys in sorted(by_lang.items()):
                (key,) = keys
                old = m.records.get(key, (lang, None))[1]
                info = {"key": f"{key:016x}", "language": lang, "old": old, "new": new}
                if old == new or (old is not None and not rename_existing):
                    continue
                if old is None and not include_new:
                    emit("candidate", **info)
                    continue
                if (lang, new.casefold()) in occupied:
                    emit("conflict", **info)
                    continue
                occupied.add((lang, new.casefold()))
                m.records[key] = (lang, new)
                emit("added" if old is None else "renamed", **info)
