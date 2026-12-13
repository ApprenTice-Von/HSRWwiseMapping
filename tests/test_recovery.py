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
