# -*- coding: utf-8 -*-
"""
Настройки кнопки «Создать боксы на пересечениях» (Tools.panel/TrayOpeningBoxes) + их
хранение между запусками (%APPDATA%\\pyRevit\\LowLifeTrayBoxes_settings.json).

Обвязка (хранение, окно, Shift+клик/тихий режим) — общая,
settings_core.TextSettings; здесь только описание полей. Имена параметров
размеров — параметры самого семейства бокса (экземпляра или типа); по
умолчанию — обычные «Ширина»/«Глубина»/«Высота».
"""

from lowlife import settings_core, tray_boxes_core
from lowlife.i18n import tr


HOSTS_ALL = "walls_floors"
HOSTS_WALLS = "walls"
HOSTS_FLOORS = "floors"

ORIGIN_CENTER = "center"
ORIGIN_BOTTOM = "bottom"

# Модель, где искать пересечения: эта модель, все сразу или одна связь
# (значение — имя файла связи, Title её документа).
SOURCE_HOST = "__host__"
SOURCE_ALL = "__all__"


class SourceField(settings_core.ChoiceField):
    u"""Сохранять выбор из модели даже при отсутствии связи или марки в другом проекте."""

    def coerce(self, value):
        return value or self.default


def _source_field(link_titles):
    choices = [(SOURCE_HOST, u"Только эта модель"),
               (SOURCE_ALL, u"Эта модель и все загруженные связи")]
    choices += [(title, tr(u"Связь «{}»").format(title)) for title in link_titles]
    return SourceField(
        "box_source_model",
        u"④ Где искать пересечения",
        u"Модель",
        choices,
        hint=(
            u"В какой модели искать стены, перекрытия и кровли, сквозь которые проходят коммуникации: "
            u"в этой, в одной из загруженных связей (например, АР или КР) или везде."
        ),
        default=SOURCE_ALL,
    )


def _migrate(saved, values):
    u"""Старая настройка «искать в связях: да/нет» → модель."""
    if not saved.get("box_source_model") and saved.get("box_use_links") == "no":
        values["box_source_model"] = SOURCE_HOST


def link_titles(doc):
    u"""Имена файлов загруженных связей (без повторов), по алфавиту."""
    from Autodesk.Revit.DB import FilteredElementCollector, RevitLinkInstance
    titles = set()
    for link in FilteredElementCollector(doc).OfClass(RevitLinkInstance):
        link_doc = link.GetLinkDocument()
        if link_doc is not None and link_doc.Title:
            titles.add(link_doc.Title)
    return sorted(titles, key=lambda t: t.lower())


class BoxSettings(settings_core.TextSettings):
    """Populate loaded tags only when the editor opens, including after import."""
    def __init__(self, *args, **kwargs):
        self.doc = kwargs.pop('doc', None)
        settings_core.TextSettings.__init__(self, *args, **kwargs)

    def show_settings_form(self, values, allow_transfer=True):
        field = next((f for f in self.fields if f.key == 'box_plan_tag'), None)
        if field is not None:
            names = set()
            if self.doc is not None:
                from lowlife import tray_boxes, equipment_tags
                categories = {}
                for _, symbol in tray_boxes.find_box_types(self.doc, values):
                    cat = symbol.Category
                    if cat is not None:
                        categories[tray_boxes._id_int(cat.Id)] = cat
                for cat in categories.values():
                    names.update(equipment_tags.tag_type_label(t)
                                 for t in equipment_tags.tag_types_for_category(self.doc, cat))
            field.choices = field.choices[:1] + [(n, n) for n in sorted(names, key=lambda n:n.lower())]
            saved = values.get(field.key)
            if saved and saved not in names:
                field.choices.append((saved, tr(u'Недоступно в модели — {}',
                                                u'Unavailable in model — {}').format(saved)))
        return settings_core.TextSettings.show_settings_form(self, values, allow_transfer)


def _make_settings(titles, doc=None):
    tokens = u'{Режим}, {Дисциплина}, {Получатель}, {Уровень}, {Этаж}, {Корпус}, {Отметка}, {Комментарий}'
    return BoxSettings(
        doc=doc,
        file_name="LowLifeTrayBoxes_settings.json",
        button_name=u"Создать боксы на пересечениях",
        heading=u"Создать боксы на пересечениях",
        transfer_label=u"кнопки «Создать боксы на пересечениях»",
        fields=[
            settings_core.TextField(
                "box_family_words",
                u"① Семейство бокса",
                u"Слова в имени семейства (через запятую)",
                hint=u"Берутся загруженные семейства, в имени которых есть хотя бы одно слово (без учёта регистра).",
                default=u"бокс",
            ),
            settings_core.TextField(
                "box_type_words",
                u"",
                u"Слова в имени типа (через запятую)",
                hint=u"Из подходящих семейств — типы, в имени которых есть хотя бы одно слово. Несколько — кнопка спросит.",
                default=u"временный",
            ),
            settings_core.TextField(
                "box_workset_words",
                u"",
                u"Рабочий набор боксов — слова в имени (через запятую)",
                hint=(
                    u"Боксы создаются в рабочем наборе, в имени которого есть хотя бы одно слово "
                    u"(без учёта регистра); несколько подходящих — кнопка спросит. Пусто — в "
                    u"активном рабочем наборе. В модели без рабочих наборов не используется."
                ),
                default=u"боксы",
            ),
            settings_core.ChoiceField(
                "box_origin",
                u"",
                u"Точка вставки семейства",
                [(ORIGIN_CENTER, u"В середине бокса"),
                 (ORIGIN_BOTTOM, u"В середине низа бокса")],
                hint=u"Где у семейства бокса точка вставки — от этого зависит, куда его ставить по высоте.",
                default=ORIGIN_CENTER,
            ),
            settings_core.TextField(
                "box_width_param",
                u"② Параметры размеров бокса",
                u"Ширина (вдоль оси X семейства)",
                hint=u"В стене — вдоль стены, в перекрытии — вдоль ширины коммуникации.",
                default=u"Ширина",
            ),
            settings_core.TextField(
                "box_depth_param",
                u"",
                u"Глубина (вдоль оси Y семейства)",
                hint=u"В стене — по толщине стены, в перекрытии — вдоль высоты сечения.",
                default=u"Глубина",
            ),
            settings_core.TextField(
                "box_height_param",
                u"",
                u"Высота (вдоль оси Z семейства)",
                hint=(
                    u"В стене — по высоте сечения, в перекрытии — по толщине перекрытия. "
                    u"Если параметр — параметр типа, кнопка создаёт типоразмер под размер "
                    u"(«<тип> ШxГxВ»)."
                ),
                default=u"Высота",
            ),
            settings_core.TextField(
                "box_host_filter_param",
                u"",
                u"Параметр фильтра по конструкции",
                hint=u"Текстовый параметр экземпляра бокса: в стене записывается «стена», в перекрытии — «перекрытие».",
                default=u"", required=True,
            ),
            settings_core.TextField(
                "coord_discipline", u"", tr(u"Дисциплина для позиции", u"Position discipline"),
                hint=tr(u"Пусто — взять дисциплину из настроек ВИС.", u"Blank uses the VIS discipline."),
                default=u""),
            settings_core.TextField(
                "box_position_param", u"", tr(u"Текстовый параметр позиции", u"Position text parameter"),
                hint=tr(u"Пусто — найти единственный текстовый параметр экземпляра со словами «Позиция» и «Текст» в конце имени.",
                        u"Blank finds the unique text instance field ending in the Russian words for position and text."),
                default=u""),
            settings_core.NumberField(
                "size_extra_mm",
                u"③ Размеры",
                u"Запас по EIR с каждой стороны, мм",
                hint=u"Запас добавляется к габариту элемента ВИС с каждой стороны.",
                default=50.0, minimum=0.0,
            ),
            settings_core.ChoiceField('opening_increase', u'', u'Дополнительно по ЗНП',
                    [('none', u'Без увеличения'), ('auto', u'Автоматически'),
                     ('50', u'+50 мм'), ('100', u'+100 мм'), ('150', u'+150 мм'), ('200', u'+200 мм')],
                    hint=u'Добавка к обоим размерам сечения: +50 мм увеличивает каждый размер на 50 мм, по 25 мм с каждой стороны. Авто: большая сторона до 300 мм — +50, свыше 300 — +100, свыше 600 до 1200 включительно — +150, свыше 1200 — +200. Толщина конструкции не увеличивается.'),
            settings_core.NumberField(
                "depth_extra_mm",
                u"",
                u"Бокс толще стены/перекрытия на, мм",
                hint=u"0 — глубина бокса ровно по толщине стены или перекрытия.",
                default=0.0, minimum=0.0,
            ),
            settings_core.ChoiceField(
                "box_hosts",
                u"⑤ Что пересекать",
                u"Элементы",
                [(HOSTS_ALL, u"Стены, перекрытия и кровли"),
                 (HOSTS_WALLS, u"Только стены"),
                 (HOSTS_FLOORS, u"Перекрытия и кровли")],
                default=HOSTS_ALL,
                hint=tr(u"Для наклонных конструкций бокс охватывает весь проход.",
                        u"For slanted hosts the box encloses the entire passage."),
            ),
            _source_field(titles),
            SourceField(
                'box_plan_tag', tr(u'⑥ Координационные планы', u'⑥ Coordination plans'),
                tr(u'Тип марки бокса', u'Box tag type'),
                [(u'', tr(u'Автоматически по позиции', u'Automatic by position'))],
                hint=tr(u'Список зависит от сохранённого семейства бокса. Выбранная марка показывает данные своего типа. Если она недоступна или пуста, ставится выноска с позицией.',
                        u'Types depend on the saved box family. The selected tag shows its own fields. If unavailable or empty, a text leader shows the position.'),
            ),
            settings_core.TextField('box_coord_mask',u'',tr(u'Маска координационного плана',u'Coordination plan name mask'),
                                    hint=tokens+u', {Конструкция}',default=tray_boxes_core.COORD_MASK+u' - {Конструкция}'),
            settings_core.TextField('box_task_mask',u'',tr(u'Маска плана заданий',u'Task plan name mask'),
                                    hint=tokens+u', {Конструкция}',default=tray_boxes_core.TASK_MASK+u' - {Конструкция}'),
        ],
        width=760, height=640,
        migrate=_migrate,
    )


SETTINGS = _make_settings([])


load_saved_values = SETTINGS.load_saved_values
save_values = SETTINGS.save_values
require = SETTINGS.require
show_settings_form = SETTINGS.show_settings_form


def get_settings_interactive(doc=None):
    u"""Окно настроек; в списке моделей — связи, загруженные в doc (и
    сохранённая связь, даже если сейчас не загружена)."""
    titles = link_titles(doc) if doc is not None else []
    saved = SETTINGS.load_saved_values().get("box_source_model")
    if saved not in (SOURCE_HOST, SOURCE_ALL) and saved and saved not in titles:
        titles.append(saved)
    return _make_settings(titles, doc).get_settings_interactive()


get_settings_silent = SETTINGS.get_settings_silent
