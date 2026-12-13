import pytest

from hsrmap.cli import save
from hsrmap.esfm import Mapping, dumps, load, sector, uint


def test_roundtrip(tmp_path):
    m = Mapping(
        47,
        ("English", "Japanese", "SFX"),
        root="Music",
        music={0: "曲目", 4294967295: "1"},
    )
    m.add(1, "English", r"voice\64.5\\MiXeD_000_0_01__12345678901234567890")
    m.add(2**64 - 1, "SFX", r"SFX\Fx")
    m.add(0, "SFX", "")
    target = tmp_path / "test.map"
    target.write_bytes(dumps(m))
    assert load(target) == m
    m.records = dict(reversed(m.records.items()))
    assert dumps(m) == target.read_bytes()
    with pytest.raises(ValueError, match="覆盖"):
        save(m, target, target)
    with pytest.raises(ValueError, match="冲突"):
        m.add(1, "Japanese", "other")
    m.add(3, "missing", "p")
    with pytest.raises(ValueError, match="缺少语言"):
        dumps(m)


@pytest.mark.parametrize(
    "key,path,field",
    [
        (2**64, "x", "key"),
        (-1, "x", "key"),
        (1, "a" * 105, "strings"),
        (1, "_" * 255, "words"),
        (1, "\\" * 255, "files"),
    ],
)
def test_limits(key, path, field):
    with pytest.raises(ValueError, match=field):
        dumps(Mapping(47, ("SFX",), {key: ("SFX", path)}))


def test_offsets():
    assert sector(0xFFFFFF) == bytes.fromhex("ffffff00ffffff")
    for width in (2, 3, 4):
        with pytest.raises(ValueError, match="offset"):
            uint(1 << (width * 8), width, "offset")


def test_invalid(tmp_path):
    p = tmp_path / "x.map"
    raw = dumps(Mapping(47, ("English",), {1: ("English", "a")}))
    for data in (
        raw[:-1],
        raw[:-9] + b"\x01" + raw[-8:],
        raw[:-12] + b"\xff" + raw[-11:],
    ):
        p.write_bytes(data)
        with pytest.raises(ValueError):
            load(p)


def test_read_only_and_diff(tmp_path):
    from argparse import Namespace

    from hsrmap.cli import protect_inputs
    from hsrmap.verify import diff

    args = Namespace(
        source=tmp_path / "baseline.map",
        game=tmp_path / "game",
        report=tmp_path / "game/report.jsonl",
    )
    with pytest.raises(ValueError, match="只读"):
        protect_inputs(args)
    before = Mapping(47, ("SFX",), {1: ("SFX", "fx")})
    after = Mapping(47, ("SFX",), {2: ("SFX", "new")})
    result = []
    diff(before, after, lambda kind, **kw: result.append(kind))
    assert result == ["lost", "added"]
