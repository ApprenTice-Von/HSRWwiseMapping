import json
import struct
import sys

import pytest

from hsrmap import build
from hsrmap.cli import main
from hsrmap.esfm import Mapping, dumps, load
from hsrmap.packages import bank_key, fnv
from hsrmap.verify import changes, verify

VOICE = fnv("english/voice/a_1.wem")
BANK = bank_key("English", "VoBanks.pck", 1, 12)


@pytest.fixture
def run(tmp_path, monkeypatch):
    game = tmp_path / "game"
    folder = game / "StarRail_Data/Persistent/Audio/AudioPackage/Windows/English"
    folder.mkdir(parents=True)
    (folder / "voice.pck").write_bytes(
        struct.pack("<4s7IQ4I", b"AKPK", 48, 1, 0, 0, 0, 28, 1, VOICE, 1, 12, 56, 0)
        + b"RIFF\x04\0\0\0WAVE"
    )
    config = tmp_path / "config"
    config.mkdir()
    (config / "VoiceConfig.json").write_text('[{"VoicePath":"a_1"}]')

    def recover(game, events, audio, wwiser, languages, emit):
        assert languages == ("English",)
        for event in ("die", "passive"):
            emit(
                "bank",
                language="English",
                actor="a",
                event=f"ev_vo_avatar_{event}_a",
                source=1,
                package="VoBanks.pck",
                size=12,
                embedded=None,
                key=f"{BANK:016x}",
                chain=[3],
                action=1,
                bank=2,
                switches=[],
            )

    monkeypatch.setattr(build, "recover", recover)

    def invoke(*args):
        options = ["hsrmap", "build", "--game", game, "--out-dir", tmp_path / "out"]
        for option in ("excel", "events", "audio", "wwiser"):
            options.extend(["--" + option, config])
        monkeypatch.setattr(sys, "argv", list(map(str, [*options, *args])))
        main()
        return build.outputs(tmp_path / "out")

    return invoke


def test_fresh(run, monkeypatch):
    banks, report, target = run("--version", 47)
    expected = load(target)
    assert expected.languages == ("English",)
    assert expected.records.keys() == {VOICE, BANK}
    assert "10_Death" in expected.records[BANK][1]
    assert len(banks.read_text().splitlines()) == 2
    verify(Mapping(47, expected.languages), expected, changes(report))
    previous = [p.read_bytes() for p in (banks, report, target)]
    run("--version", 47)
    assert previous == [p.read_bytes() for p in (banks, report, target)]
    monkeypatch.setattr(build, "load", lambda p: None)
    with pytest.raises(SystemExit):
        run("--version", 48)
    assert previous == [p.read_bytes() for p in (banks, report, target)]


@pytest.mark.parametrize("rename", [True, False])
def test_incremental(tmp_path, run, rename):
    base = tmp_path / "base.map"
    old = Mapping(
        47,
        ("Japanese", "English"),
        {9: ("Japanese", "story"), BANK: ("English", r"voice\battle\a\old")},
        "root",
        {2: "song"},
    )
    base.write_bytes(dumps(old))
    _, report, target = run("--base", base, *(["--rename"] if rename else []))
    result = load(target)
    assert (result.records[BANK] != old.records[BANK]) == rename
    assert VOICE in result.records
    assert "Japanese" in json.loads(report.read_text().splitlines()[0])["missing"]
    verify(load(base), result, changes(report))
    assert load(base) == old
    with pytest.raises(SystemExit):
        run("--base", target)


def test_collision(tmp_path, run):
    base = tmp_path / "old.map"
    m = Mapping(47, ("English",), {VOICE: ("English", "protected")})
    base.write_bytes(dumps(m))
    _, report, target = run("--base", base)
    assert load(target).records[VOICE] == m.records[VOICE]
    assert '"conflict"' in report.read_text()
    with pytest.raises(SystemExit):
        run("--base", base, "--version", 48)
    with pytest.raises(SystemExit):
        run("--version", 47, "--out-dir", tmp_path / "game")


def test_sfx_and_prefetch(tmp_path, run, monkeypatch):
    windows = tmp_path / "game/StarRail_Data/Persistent/Audio/AudioPackage/Windows"
    sfx = fnv("sfx/fx_1.wem")
    (tmp_path / "config/SFXConfig.json").write_text('[{"SFXPath":"fx_1"}]')
    data = struct.pack("<4s7IQ4I", b"AKPK", 48, 1, 0, 0, 0, 28, 1, sfx, 1, 12, 56, 0)
    (windows / "English/wrong.pck").write_bytes(data + b"RIFF\x04\0\0\0WAVE")
    package = windows / "sound.pck"
    package.write_bytes(data + b"RIFF\x08\0\0\0WAVE")
    monkeypatch.setattr(build, "recover", lambda *args: None)
    _, _, target = run("--version", 47)
    assert load(target).languages == ("English", "SFX")
    assert sfx not in load(target).records
    package.write_bytes(data + b"RIFF\x04\0\0\0WAVE")
    run("--version", 47)
    assert load(target).records[sfx] == ("SFX", r"fx\fx_1")
    base = tmp_path / "base.map"
    base.write_bytes(dumps(Mapping(47, ("English",), {9: ("English", "story")})))
    _, report, target = run("--base", base)
    assert load(target).languages == ("English",)
    assert json.loads(report.read_text().splitlines()[0])["excluded"] == ["SFX"]


def test_fresh_protects_animewwise_without_base(tmp_path, run):
    repo = tmp_path / "upstream"
    (repo / "maps").mkdir(parents=True)
    (repo / "mapper.py").touch()
    target = repo / "maps/hkrpg.map"
    target.write_bytes(b"old")
    with pytest.raises(SystemExit):
        run("--version", 47, "--out-dir", repo)
    assert target.read_bytes() == b"old"
