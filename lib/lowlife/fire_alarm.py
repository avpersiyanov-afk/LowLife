# -*- coding: utf-8 -*-
"""
Константы и логика, специфичные для СПС и СОУЭ (пожарная сигнализация и
оповещение).

Отличие от СКС/СКУД: здесь нет отдельных маркеров узлов маршрута — узлом
шлейфа выступает само устройство. Устройства соединяются в шлейф по
адресу (панель.шлейф.номер), длина считается по координатам соседних
устройств, а изоляторы (ответвители) начинают ветвь, которая назад к
магистрали не возвращается.

Адресация:
    панель     Обозначение = "ARK", Адрес устройства = "3"  -> ARK3
    устройство Обозначение = "BTH", Адрес устройства = "3.1.2"
                                                    панель 3, шлейф 1, №2
"""

from lowlife.element_ids import id_value
try:
    unicode  # noqa: F821 — IronPython/Python 2
except NameError:  # Python 3
    unicode = str


from lowlife.scs import classify_element

# Ключевое слово изолятора/ответвителя в имени семейства — от такого
# устройства уходит ветвь.
ISOLATOR_KEYWORD = u"изолятор"

# Ключевое слово стояка в имени семейства — переход шлейфа между этажами
# считается через ближайший экземпляр такого семейства на каждом из двух
# этажей (fire_alarm_loops._edge_length_ft), а не напрямую по координатам.
RISER_KEYWORD = u"стояк"


def parse_device_address(address, allow_prefix=False):
    """
    "3.1.2" -> (3, 1, 2) — (номер панели, номер шлейфа, порядковый номер).

    Возвращает None, если адрес не разбирается: лишние/недостающие части
    или нечисловые значения. Пробелы вокруг чисел допускаются.
    """
    if not address:
        return None

    parts = [p.strip() for p in unicode(address).rsplit(u".", 2)]

    if len(parts) != 3:
        return None

    try:
        panel = parse_panel_address(parts[0], allow_prefix=allow_prefix)
        return (panel, int(parts[1]), int(parts[2])) if panel is not None else None
    except (ValueError, TypeError):
        return None


def parse_panel_address(address, allow_prefix=False):
    """
    "3" -> 3 — номер панели из её параметра адреса устройства.

    При allow_prefix=True «Е.3» даёт пару («Е», 3), чтобы не смешать корпуса.
    По умолчанию принимается только целое число.
    """
    if not address:
        return None

    value = unicode(address).strip()
    if allow_prefix:
        prefix, sep, number = value.partition(u".")
        if sep and prefix.isalpha() and number.isdigit():
            return prefix.upper(), int(number)

    try:
        return int(value)
    except:
        return None


def make_full_mark(designation, address):
    """"ARK" + "3" -> "ARK3"; "BTH" + "3.1.2" -> "BTH3.1.2"."""
    if designation and address:
        return u"{}{}".format(designation, address)
    if designation:
        return unicode(designation)
    if address:
        return unicode(address)
    return None


def is_isolator(el, isolator_keyword=ISOLATOR_KEYWORD):
    """Изолятор/ответвитель — по ключевому слову в имени семейства/типа."""
    if not isolator_keyword:
        return False
    return classify_element(el, [("isolator", [isolator_keyword], [])]) == "isolator"


def is_riser(el, riser_keyword=RISER_KEYWORD):
    """Стояк — по ключевому слову в имени семейства/типа."""
    if not riser_keyword:
        return False
    return classify_element(el, [("riser", [riser_keyword], [])]) == "riser"


def group_devices_by_loop(devices, address_by_id):
    """
    Группирует устройства по (панель, шлейф).

    devices — список элементов, address_by_id — {element_id: (panel, loop,
    index)}. Возвращает {(panel, loop): [элементы, отсортированные по
    порядковому номеру]}.
    """
    loops = {}

    for el in devices:
        parsed = address_by_id.get(id_value(el.Id))
        if parsed is None:
            continue
        panel_num, loop_num, _index = parsed
        loops.setdefault((panel_num, loop_num), []).append(el)

    for key in loops:
        loops[key].sort(key=lambda e: address_by_id[id_value(e.Id)][2])

    return loops


def address_suffix(raw_address):
    """Последнее число в адресе вида "3.1.2" -> 2, либо None."""
    if not raw_address:
        return None
    parts = unicode(raw_address).strip().split(u".")
    try:
        return int(parts[-1])
    except:
        return None
