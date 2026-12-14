from hsrmap.esfm import Mapping
from hsrmap.naming import classify, rename


def row(key, lang, event, child):
    return key, {
        "language": lang,
        "event": "Ev_vo_avatar_" + event + "_Acheron",
        "actor": "Acheron",
        "action": 1,
        "bank": 2,
        "chain": [3, child],
        "switches": [[4]],
        "key": f"{key:016x}",
    }


def test_order():
    assert classify("Ev_vo_avatar_ultra_skill_cast_breath_01_acheron", "Acheron") == (
        "battle",
        "05_UltimateCast_Breath",
    )
    assert classify("Ev_vo_avatar_addtoteam_tohimeko_playergirl", "PlayerGirl") == (
        "archive",
        "02_JoinTeam_Himeko",
    )
    assert classify("Ev_vo_avatar_growth_trace_unlock_a", "a") == (
        "archive",
        "01_Growth_Trace",
    )


def test_aliases_and_gaps():
    m = Mapping(47, ("English", "Japanese"))
    rows = [
        row(20, "English", "skill_cast", 5),
        row(10, "English", "skill_cast", 6),
        row(99, "Japanese", "skill_cast", 6),
        row(20, "English", "passive", 7),
        row(1, "English", "atk_cast", 1),
        row(2, "English", "other", 9),
    ]
    report = []
    rename(m, reversed(rows), True, lambda kind, **kw: report.append(kind))
    assert len(m.records) == 5
    assert m.records[99][1] == m.records[10][1]
    assert m.records[10][1].endswith("03_Skill_02")
    assert sorted(m.records, key=lambda k: m.records[k][1])[:2] == [1, 20]
    assert m.records[2][1].endswith("99_Unknown_001")
    assert "uncertain" in report


def test_collisions_and_unrelated():
    m = Mapping(
        47,
        ("English",),
        {
            1: ("English", r"voice\battle\Acheron\battle_Acheron_03_Skill_01"),
            2: ("English", r"voice\story\Acheron\x"),
        },
    )
    old = m.records.copy()
    report = []
    rename(
        m,
        [row(2, "English", "atk_cast", 1), row(3, "English", "skill_cast", 2)],
        True,
        lambda kind, **kw: report.append(kind),
    )
    assert m.records == old
    assert report.count("conflict") == 2


def test_allowed_changes():
    import pytest

    from hsrmap.verify import verify

    old = r"voice\battle\A\battle_A_1"
    new = r"voice\battle\A\battle_A_03_Skill_01"
    before = Mapping(47, ("English",), {1: ("English", old)})
    after = Mapping(47, ("English",), {1: ("English", new)})
    verify(
        before,
        after,
        {1: {"kind": "renamed", "language": "English", "old": old, "new": new}},
    )
    with pytest.raises(ValueError, match="丢失"):
        verify(before, Mapping(47, ("English",)), {})


def test_shared_key_across_languages_is_not_an_alias():
    m = Mapping(47, ("English", "Japanese"))
    rows = [row(1, lang, "skill_cast", 5) for lang in m.languages]
    report = []
    rename(m, rows, True, lambda kind, **kw: report.append(kind))
    assert not m.records
    assert report == ["conflict"]


def test_branch_and_actor_digits():
    assert classify("ev_vo_avatar_skill_cast02_beta5_self", "beta5") == (
        "battle",
        "03_Skill_Self",
    )
    assert classify("ev_vo_avatar_passive_skill_beta5", "beta5") == (
        "battle",
        "13_PassiveSkill",
    )
    assert classify("ev_vo_avatar_skill_cast_beta5", "beta") == ("battle", "99_Unknown")
    assert classify("ev_vo_avatar_skill_cast_beta5_extra", "beta5") == (
        "battle",
        "99_Unknown",
    )
    assert classify("ev_vo_avatar_battleevent02_beta5_week", "beta5") == (
        "battle",
        "15_BattleEvent_Week",
    )


def test_alias_migration_is_repeatable():
    m = Mapping(
        47, ("English", "Japanese"), {1: ("English", r"voice\battle\ArchiveName\old")}
    )
    rows = []
    for key, lang in enumerate(m.languages, 1):
        _, item = row(key, lang, "skill_cast", 5)
        item.update(
            actor="ConfigName", token="beta5", event="ev_vo_avatar_skill_cast_beta5"
        )
        rows.append((key, item))
    kinds = []

    def emit(kind, **kw):
        kinds.append(kind)

    rename(m, rows, True, emit)
    assert sorted(kinds) == ["added", "renamed"]
    assert m.records[1][1] == r"voice\battle\ArchiveName\battle_ArchiveName_03_Skill_01"
    assert m.records[2][1] == r"voice\battle\ArchiveName\battle_ArchiveName_03_Skill_01"
    kinds.clear()
    rename(m, reversed(rows), True, emit)
    assert kinds == []
