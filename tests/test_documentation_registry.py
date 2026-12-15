# -*- coding: utf-8 -*-
"""Registry snapshot, set membership and project-independent criteria."""

from lowlife import documentation_registry_core as registry
from lowlife.documentation_check_core import CheckOption


def test_accepted_ids_in_registry_order_and_no_overlap():
    expected = """
    SKUD-013 SPS-004 SPS-023 SPA-003 SPA-004 SPA-005
    SPA-010 SPA-011 SPA-012 SPA-013 SPA-014 SPA-017
    SPA-018 SPA-019 SPA-026 SPA-030 SPA-031 SPA-039
    SPA-041 SOUE-003 SOUE-004 SOUE-006 SOUE-007 SOUE-014
    SOUE-020 SOUE-022 SOUE-025 GEN-049 GEN-012 SKS-030
    GEN-028 KNS-002 KNS-019 SKS-018 SKS-025 SOT-005
    SOTS-001
    """.split()
    assert [key for key, _, _ in registry.REGISTRY] == expected
    assert registry.SKIPPED == {"SPA-005", "SPA-010", "SPA-026"}
    assert registry.PENDING == {"SKUD-013", "SPA-003", "SPA-018", "SPA-030", "SPA-031",
                                "SOUE-020", "SOUE-022", "SKS-030", "SOTS-001"}
    assert len(registry.MODEL_CHECKS | registry.SCOPED) == 25
    assert [option.key for option in registry.options()] == [key for key in expected if key not in registry.SKIPPED]
    assert len(set(expected)) == 37
    assert registry.MODEL_CHECKS | registry.SCOPED | registry.PENDING == set(expected) - registry.SKIPPED
    assert not registry.MODEL_CHECKS & registry.SCOPED
    assert all(registry.clarification(key) for key in registry.PENDING)


def test_one_topic_per_check_with_the_same_checkbox_in_all():
    checks = list(registry.options()) + [CheckOption("custom:test", "Test", ())]
    groups = list(registry.grouped(checks).values())
    assert groups[0] == checks
    assert len(groups) == 14  # All, 8 topics, 4 fire safety systems, custom
    assert sum(map(len, groups[1:])) == len(checks)
    for check in checks:
        assert sum(item is check for group in groups[1:] for item in group) == 1


def test_only_sheet_checks_require_sheet_settings():
    assert not registry.needs_sheets(registry.PENDING | registry.MODEL_CHECKS | registry.CIRCUIT_CHECKS)
    assert registry.needs_sheets(["KNS-002", "GEN-049"])
    assert registry.needs_sheets(["numbering"])
    assert registry.needs_sheets(["custom:q"])


def test_full_word_required_in_supply_type():
    assert not registry.non_addressable(u"Блок · АДРЕСНЫЕ (тип 2)")
    assert not registry.non_addressable(u"Блок_адресные")
    assert registry.non_addressable(u"Неадресные")
    assert registry.non_addressable(u"адресныеХ")
    assert registry.non_addressable(u"")


def test_room_and_device_classification_are_independent():
    assert registry.room_checks(u"СУ  МГН", u"7 Тех.пространство") == {"SOUE-003", "SOUE-014"}
    assert registry.room_checks(u"Помещение СС", u"техническое пространство") == {"SOUE-003", "SOT-005"}
    assert registry.room_checks(u"Касса", u"уровень 1") == set()
    assert registry.room_checks(u"Кроссовая 2", u"") == {"SOT-005"}
    assert registry.room_devices(u"Видеокамера", u"Тип") == set()
    assert registry.room_devices(u"Камера", u"Видеокамера IP") == {"SOT-005"}
    assert registry.room_devices(u"Оповещатель звуковой", u"Тип") == {"SOUE-003"}
    assert registry.room_devices(u"Оповещатель световой", u"Тип") == set()
    assert registry.room_devices(u"ССМГН_панель", u"Тип") == {"SOUE-014"}


def test_roof_reference_and_type():
    assert registry.roof_tray_problem(u"Этаж 8 · КРОВЛЯ", u"Тип 01")
    assert not registry.roof_tray_problem(u"Этаж 8 · Кровля", u"Лоток_гц")
    assert not registry.roof_tray_problem(u"Этаж 8", u"Кровля")


def test_capacity_and_panel_names():
    assert registry.loop_size({1, 2}, {2: [1, 3, 4], 4: [2, 5], 6: [7]}) == 5
    assert not registry.overloaded_loop(168)
    assert registry.overloaded_loop(169)
    assert registry.overloaded_loop(241)
    assert registry.control_panel(u"Прибор приёмно-контрольный", u"")
    assert not registry.control_panel(u"Изолятор шлейфа", u"")


def test_lots_use_the_condition_not_the_title_and_count_the_hall_separately():
    assert registry.residential(u"Квартира ", u"ЖИЛОЕ")
    assert not registry.residential(u"Квартира", u"Нежилое")
    assert not registry.residential(u"Офис", u"Жилое")
    assert not registry.lot_issues(150.0, 1, [1])
    assert registry.lot_issues(150.01, 1, [1]) == {"SOUE-006"}
    assert registry.lot_issues(151, 2, [0]) == {"SOUE-007"}
    assert registry.lot_issues(151, 2, [2]) == {"SOUE-007"}
    assert registry.lot_issues(151, 0, []) == {"SOUE-006", "SOUE-007"}
    assert not registry.lot_issues(151, 2, [1])


def test_technical_room_variants():
    for value in (u"Тех. помещение", u"тех.помещение", u"Техническое помещение", u"Технические помещения"):
        assert registry.technical_room(value)
    assert not registry.technical_room(u"Офисы")
    assert not registry.technical_room(None)
