import json
import struct

from hsrmap.banks import event_ids, events
from hsrmap.esfm import Mapping
from hsrmap.external import update
from hsrmap.packages import Entry, bank_key, embedded, fnv


def test_hashes():
    assert fnv("Chinese(PRC)/voice/chapter4_64.5_danfeng_101.wem") == 0x23EE2E30638CB6B7
    assert (
        bank_key("Japanese", r"D:\dir\VoBanks7.pck", "12_34", 512) == 0xB4D4DEA36D614036
    )


def test_external(tmp_path):
    (tmp_path / "VoiceConfig.json").write_text('[{"VoicePath":"chapter4_64.5_a_101"}]')
    folder = tmp_path / "StarRail_Data/Persistent/Audio/AudioPackage/Windows/English"
    folder.mkdir(parents=True)
    key = fnv("english/voice/chapter4_64.5_a_102_f.wem")
    header = struct.pack("<4s6I", b"AKPK", 48, 1, 0, 0, 0, 28)
    index = struct.pack("<IQ4I", 1, key, 1, 12, 56, 0)
    (folder / "test.pck").write_bytes(header + index + b"RIFF\x04\0\0\0WAVE")
    m = Mapping(47, ("Japanese", "English"), {123: ("Japanese", "old")})
    report = []
    update(m, tmp_path, tmp_path, 1, lambda kind, **kw: report.append(kind))
    assert m.records == {
        123: ("Japanese", "old"),
        key: ("English", r"voice\chapter4\64.5\a\chapter4_64.5_a_102_f"),
    }
    assert "unverified" in report and "added" in report


def test_prefetch(tmp_path):
    p = tmp_path / "VoBanks.pck"
    p.write_bytes(
        b"DIDX"
        + struct.pack("<4I", 12, 17, 0, 12)
        + b"DATA\x0c\0\0\0RIFF\x08\0\0\0WAVE"
    )
    (item,) = embedded(Entry(p, 3, 0, p.stat().st_size))
    assert item.bank == 3 and not item.complete()


def test_events(tmp_path):
    (tmp_path / "Avatar_DanHeng_00_Audio_AnimEvent.json").write_text(
        '[{"SoundName":"Ev_vo_avatar_die_danheng"}]'
    )
    config = tmp_path / "AudioConfig.json"
    config.write_text(
        json.dumps(
            {
                "CharacterVOEventMap": {"x": "Ev_vo_avatar_waiting_{0}"},
                "AdventureCharacterVOEventMap": {
                    "x": "Ev_vo_avatar_addtoteam_to{0}_{1}"
                },
            }
        )
    )
    names = events(tmp_path, config)
    assert len(names) == 3
    key = fnv("Ev_vo_avatar_die_danheng", 32)
    raw = b"HIRC" + struct.pack("<IIBII", 13, 1, 4, 4, key)
    assert list(event_ids(raw)) == [key] and names[key][1] == "danheng"


def write_actor(directory, name, *events):
    file = directory / f"Avatar_{name}_Audio_AnimEvent.json"
    file.write_text(
        json.dumps([{"SoundName": "Ev_vo_avatar_" + event} for event in events])
    )
    return file.name


def alias_config(directory):
    config = directory / "AudioConfig.json"
    config.write_text(
        json.dumps(
            {
                "CharacterVOEventMap": {"x": "Ev_vo_avatar_waiting_{0}"},
                "AdventureCharacterVOEventMap": {
                    "x": "Ev_vo_avatar_addtoteam_to{0}_{1}"
                },
            }
        )
    )
    return config


def test_avatar_alias_and_origins(tmp_path):
    source = write_actor(
        tmp_path,
        "Alpha_00",
        "die_beta",
        "hit_heavy_beta",
        "skill_cast_beta_self",
        "die_gamma",
    )
    write_actor(tmp_path, "MissionBattleEvent123", "battleevent02_beta_week")
    config = alias_config(tmp_path)
    origins = {}
    names = events(tmp_path, config, origins)
    for stem in [
        "skill_cast_beta_self",
        "waiting_beta",
        "addtoteam_toalpha_beta",
        "battleevent02_beta_week",
    ]:
        key = fnv("Ev_vo_avatar_" + stem, 32)
        assert names[key][1] == "alpha"
        assert origins[key]["token"] == "beta"
        assert source in origins[key]["configs"]
    assert config.name in origins[fnv("ev_vo_avatar_waiting_beta", 32)]["configs"]
    assert fnv("ev_vo_avatar_waiting_gamma", 32) not in names


def test_ambiguous_and_split_aliases(tmp_path):
    for name in ("Alpha_00", "Bravo_00"):
        write_actor(tmp_path, name, "die_shared", "hit_heavy_shared")
    write_actor(tmp_path, "Charlie_00", "die_partial")
    write_actor(tmp_path, "Charlie_10", "hit_heavy_partial")
    rows = []
    names = events(
        tmp_path,
        alias_config(tmp_path),
        emit=lambda kind, **kw: rows.append((kind, kw)),
    )
    assert rows[0][1]["actors"] == ["alpha", "bravo"]
    assert all(
        fnv("Ev_vo_avatar_waiting_" + token, 32) not in names
        for token in ("shared", "partial")
    )


def test_player_short_form_is_local(tmp_path):
    write_actor(
        tmp_path,
        "PlayerBoy_40",
        "die_playerboy5",
        "hit_heavy_playerboy5",
        "skill_cast01_playboy5",
    )
    write_actor(tmp_path, "PlayerBoy_00", "skill_cast02_playboy5")
    origins = {}
    names = events(tmp_path, alias_config(tmp_path), origins)
    key = fnv("ev_vo_avatar_skill_cast01_playboy5", 32)
    assert names[key][1] == "playerboy"
    assert origins[key]["token"] == "playboy5"
    assert fnv("ev_vo_avatar_waiting_playboy5", 32) not in names
    assert fnv("ev_vo_avatar_skill_cast02_playboy5", 32) not in names
