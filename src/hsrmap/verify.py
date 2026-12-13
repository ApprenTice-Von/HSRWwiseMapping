"""只允许对照表中声明的变化。"""

import json
import sys


def changes(path):
    result = {}
    if path:
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                if row["kind"] not in ("added", "renamed"):
                    continue
                key = int(row["key"], 16)
                if key in result:
                    raise ValueError(f"重复变更 {key:016x}")
                result[key] = row
    return result


def verify(before, after, allowed):
    lost = before.records.keys() - after.records.keys()
    if lost:
        raise ValueError(f"丢失 {len(lost)} 个键，首个 {min(lost):016x}")
    for key, row in allowed.items():
        lang = row["language"]
        if row["kind"] == "added":
            before.add(key, lang, row.get("new") or row["path"])
        else:
            old = row["old"]
            new = row["new"]
            if (
                before.records.get(key) != (lang, old)
                or not old.startswith(("voice\\battle\\", "voice\\archive\\"))
                or old.rsplit("\\", 1)[0] != new.rsplit("\\", 1)[0]
            ):
                raise ValueError(f"无效改名 {key:016x}")
            before.records[key] = (lang, new)
    if before != after:
        raise ValueError("版本、语言表、键、路径或音乐不同")


def independent(directory, source, target, allowed):
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(directory.resolve()))
    from mapper import Mapper

    a, b = Mapper(source), Mapper(target)
    expect = set(a.keys) | {f"{k:016x}" for k in allowed}
    if (
        a.languages != b.languages
        or a.music_keys != b.music_keys
        or expect != b.keys.keys()
    ):
        raise ValueError("Mapper 语言表、音乐或键集合不同")
    for key in b.keys:
        row = allowed.get(int(key, 16))
        if row:
            expected = [row.get("new") or row["path"], row["language"]]
            if row["kind"] == "renamed" and a.get_key(key, True) != [
                row["old"],
                row["language"],
            ]:
                raise ValueError(f"Mapper 原路径差异 {key}")
        else:
            expected = a.get_key(key, True)
        if expected != b.get_key(key, True):
            raise ValueError(f"Mapper 差异 {key}")
    print(f"AnimeWwise Mapper 逐键一致 {len(b.keys)}")


def diff(before, after, emit):
    for key in sorted(before.records.keys() | after.records.keys()):
        old = before.records.get(key)
        new = after.records.get(key)
        if old == new:
            continue
        if old is None:
            kind = "added"
        elif new is None:
            kind = "lost"
        elif old[0] != new[0]:
            kind = "conflict"
        else:
            kind = "renamed"
        emit(kind, key=f"{key:016x}", old=old, new=new)


def check_mapper(directory, target, expected):
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(directory.resolve()))
    from mapper import Mapper

    actual = Mapper(target)
    music = {str(k): f"{expected.root}\\{v}" for k, v in expected.music.items()}
    if (
        tuple(actual.languages) != expected.languages
        or actual.music_keys != music
        or len(actual.keys) != len(expected.records)
    ):
        raise ValueError("Mapper 语言表、音乐或键数不同")
    for key, (lang, name) in expected.records.items():
        token = f"{key:016x}"
        if token not in actual.keys or actual.get_key(token, True) != [name, lang]:
            raise ValueError(f"Mapper 差异 {token}")
    print("AnimeWwise Mapper 逐键一致", len(actual.keys))
