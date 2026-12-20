# -*- coding: utf-8 -*-

try:
    unicode  # noqa: F821 — IronPython/Python 2
except NameError:  # Python 3
    unicode = str

__title__ = u"Проверка\nорфографии"
__doc__ = (
    u"Проверяет орфографию, грамматику и пунктуацию в названиях листов, "
    u"штампах, ручных спецификациях и аннотациях "
    u"модели с помощью ИИ (Claude или ChatGPT — подключение то же, что у "
    u"«Задач из почты»). Найденные исправления показываются списком "
    u"«было → стало», записываются только отмеченные; меняются только "
    u"исправленные слова, форматирование заметки сохраняется.\n\n"
    u"Область: выделенные элементы, текущий вид, выбранные листы (имена листов "
    u"и все элементы на листах и в размещённых на них видах) или вся модель.\n\n"
    u"Shift+клик — настройки: способ подключения ИИ, модель, промпт."
)
__author__ = "Pipers"

import os
from lowlife.i18n import tr
import io
import datetime

import clr
clr.AddReference("System.Windows.Forms")
from System.Windows.Forms import Application

from lowlife.dialogs import Forms
from pyrevit import revit, script, EXEC_PARAMS
forms = Forms()
from lowlife import select_list

from lowlife import spellcheck_core as core
from lowlife import spellcheck, spellcheck_settings, spellcheck_ui, email_ai

TITLE = tr(u"Проверка орфографии")
BUNDLE_DIR = os.path.dirname(__file__)
PROMPT_FILE = os.path.join(BUNDLE_DIR, "prompt.txt")

try:
    config_mode = bool(EXEC_PARAMS.config_mode)
except Exception:
    config_mode = False


def _read_default_prompt():
    try:
        with io.open(PROMPT_FILE, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return u""


default_prompt = _read_default_prompt()

if config_mode:
    saved = spellcheck_settings.edit_interactive(default_prompt)
    forms.alert(tr(u"Настройки сохранены.") if saved else tr(u"Отменено, настройки не изменены."))
    script.exit()


doc = revit.doc
uidoc = revit.uidoc

settings = spellcheck_settings.load()
prompt_text = spellcheck_settings.effective_prompt(settings, default_prompt)
if not prompt_text.strip():
    forms.alert(tr(u"Промпт пуст: в настройках нет своего текста, а стандартный "
                u"файл не прочитался:\n{}\n\nВпишите промпт в настройках "
                u"(Shift+клик по кнопке).").format(PROMPT_FILE),
                exitscript=True)

try:
    engine = email_ai.prepare(settings, system_prompt=core.SYSTEM_PROMPT)
except email_ai.AIError as ex:
    forms.alert(ex.message, title=TITLE, exitscript=True)


# --- 1. Источники текста и область
sources = [(tr(u"Текстовые заметки", u"Text notes"), "note"),
           (tr(u"Названия листов", u"Sheet names"), "sheet"),
           (tr(u"Названия видов", u"View names"), "view_name"),
           (tr(u"Названия спецификаций", u"Schedule names"), "schedule_name"),
           (tr(u"Штампы", u"Title blocks"), "titleblock"),
           (tr(u"Типовые аннотации", u"Generic annotations"), "annotation"),
           (tr(u"Ручные спецификации", u"Manual schedules"), "schedule")]
picked_sources = select_list.SelectFromList.show(
    [label for label, kind in sources], title=tr(u"Что проверить?", u"What should be checked?"),
    button_name=tr(u"Продолжить", u"Continue"), multiselect=True)
if not picked_sources:
    script.exit()
kinds = [kind for label, kind in sources if label in picked_sources]
selected = [doc.GetElement(eid) for eid in uidoc.Selection.GetElementIds()]
selected = [e for e in selected if e is not None]
scopes = []
if selected:
    scopes.append((tr(u"Выделенные ({})").format(len(selected)), spellcheck.SCOPE_SELECTION))
scopes.append((tr(u"Текущий вид"), spellcheck.SCOPE_VIEW))
scopes.append((tr(u"Выбранные листы", u"Selected sheets"), spellcheck.SCOPE_SHEETS))
scopes.append((tr(u"Вся модель"), spellcheck.SCOPE_MODEL))
choice = forms.alert(tr(u"Где проверить текст?", u"Where should text be checked?"), title=TITLE,
                     options=[label for label, _scope in scopes])
if not choice:
    script.exit()
scope = dict(scopes)[choice]

picked_sheets = []
if scope == spellcheck.SCOPE_SHEETS:
    picked_sheets = select_list.select_sheets(
        title=tr(u"Какие листы проверить?", u"Which sheets should be checked?"),
        button_name=tr(u"Продолжить", u"Continue"), doc=doc)
    if not picked_sheets:
        script.exit()

all_notes = spellcheck.collect_targets(doc, scope, doc.ActiveView, selected, kinds,
                                       sheets=picked_sheets)
if "titleblock" in kinds or "annotation" in kinds:
    fields = sorted(set(note.field for note in all_notes if note.kind in ("instance", "type")))
    if fields:
        picked_fields = select_list.SelectFromList.show(
            fields,
            title=tr(u"Выберите параметры. Правка типа затронет все его экземпляры.",
                     u"Choose parameters. Type edits affect all instances of that type."),
            button_name=tr(u"Продолжить", u"Continue"), multiselect=True, width=900)
        if not picked_fields:
            script.exit()
        all_notes = [note for note in all_notes
                     if note.kind not in ("instance", "type") or note.field in picked_fields]
notes = []
skipped = []  # (заметка, причина)
for note in all_notes:
    reason = spellcheck.skip_reason(doc, note)
    if reason:
        skipped.append((note, reason))
    else:
        notes.append(note)

items = core.collect_items([(i, spellcheck.plain_text(note)) for i, note in enumerate(notes)])
if not items:
    forms.alert(tr(u"Нет текста для проверки ({}).{}", u"No text to check ({}).{}").format(
        choice.lower(),
        tr(u"\n\nПропущено источников текста: {}", u"\n\nSkipped text sources: {}").format(len(skipped)) if skipped else u""),
        title=TITLE, exitscript=True)


def _pump():
    """Дать окну прогресса перерисоваться и обработать «Отмена»."""
    try:
        Application.DoEvents()
    except Exception:
        pass


def _set_indeterminate(pb, value):
    # Свойство есть не во всех версиях pyRevit
    try:
        pb.indeterminate = value
    except Exception:
        pass


def _save_raw_answer(part, text):
    folder = os.path.join(os.environ.get("TEMP") or os.path.expanduser("~"), u"LowLifeSpellCheck")
    if not os.path.isdir(folder):
        os.makedirs(folder)
    path = os.path.join(folder, u"answer_{}_part{}.txt".format(
        datetime.datetime.now().strftime("%Y%m%d_%H%M%S"), part))
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


# --- 2. Проверка в ИИ, пачками
items_by_id = dict((item["id"], item) for item in items)
proposals = []   # {"item", "new_body", "changes"}
rejected = []    # (item, исправление ИИ) — ИИ переписал текст, а не исправил
batch_errors = []
fatal_error = None
cancelled = False

with forms.ProgressBar(title=tr(u"Проверка орфографии…"), cancellable=True) as pb:
    batches = core.make_batches(items)
    total = len(batches)
    for part, batch in enumerate(batches, start=1):
        pb.title = tr(u"Проверка текста в {}: часть {} из {} (надписей: {})").format(
            engine.name, part, total, len(batch))
        pb.update_progress(part - 1, total)
        _set_indeterminate(pb, True)
        _pump()

        def ai_tick():
            _pump()
            return pb.cancelled

        try:
            answer = engine.run(core.build_request(prompt_text, batch), tick=ai_tick)
        except email_ai.Cancelled:
            cancelled = True
            break
        except email_ai.AIError as ex:
            text = ex.message
            if ex.details:
                text += tr(u"\n\nПодробности:\n") + ex.details[:1500]
            if ex.fatal:
                fatal_error = text
                break
            batch_errors.append(tr(u"Часть {} из {}: {}").format(part, total, text))
            continue

        try:
            fixes = core.parse_fixes(answer)
        except core.ParseError as ex:
            raw_path = _save_raw_answer(part, answer)
            batch_errors.append(tr(u"Часть {} из {}: не удалось разобрать ответ {} ({}). "
                                u"Ответ сохранён: {}").format(part, total, engine.name, ex, raw_path))
            continue

        batch_ids = set(item["id"] for item in batch)
        for item_id, new_text in sorted(fixes.items()):
            if item_id not in batch_ids:
                continue
            item = items_by_id[item_id]
            status, new_body = core.review_fix(item["text"], new_text)
            if status == core.FIX_OK:
                proposals.append({"item": item, "new_body": new_body,
                                  "changes": core.describe_changes(item["text"], new_body)})
            elif status == core.FIX_REWRITE:
                rejected.append((item, new_body))

    _set_indeterminate(pb, False)
    pb.update_progress(total, total)

if cancelled:
    forms.alert(tr(u"Отменено пользователем. В модели ничего не изменено."), title=TITLE, exitscript=True)
if fatal_error:
    forms.alert(fatal_error, title=TITLE, exitscript=True)


# --- 3. Сравнение в двух столбцах и выбор исправлений
chosen = []
if proposals:
    picked = spellcheck_ui.review(proposals, notes)
    if picked is None:
        forms.alert(tr(u"Отменено. В модели ничего не изменено."), title=TITLE, exitscript=True)
    chosen = picked


# --- 4. Запись
applied = []      # (proposal, [ElementId], [подпись источника])
plain_notes = []  # ElementId, где форматирование сброшено
failed = []       # (ElementId, причина)
commit_error = None

if chosen:
    try:
        with revit.Transaction(TITLE):
            for proposal in chosen:
                ids = []
                labels = []
                for index, old_plain in proposal["item"]["notes"]:
                    note = notes[index]
                    new_plain = core.full_text(old_plain, proposal["new_body"])
                    try:
                        how = spellcheck.apply_fix(note, old_plain, new_plain)
                    except Exception as ex:
                        failed.append((note.Id, u"{}: {}".format(note.label, ex)))
                        continue
                    ids.append(note.Id)
                    labels.append(note.label)
                    if how == spellcheck.APPLIED_PLAIN:
                        plain_notes.append(note.Id)
                if ids:
                    applied.append((proposal, ids, labels))
    except Exception as ex:
        commit_error = unicode(ex)
        applied, plain_notes = [], []


# --- Отчёт
output = script.get_output()
output.print_md(tr(u"## Проверка орфографии — {}").format(
    datetime.datetime.now().strftime("%d.%m.%Y %H:%M")))
output.print_md(tr(u"Область: **{}**, источников текста: **{}**, уникальных надписей: **{}**, "
                u"с исправлениями: **{}**. ИИ: {}.",
                u"Scope: **{}**, text sources: **{}**, unique texts: **{}**, "
                u"with corrections: **{}**. AI: {}.").format(
                    choice, len(all_notes), len(items), len(proposals), engine.description))

if commit_error:
    output.print_md(tr(u"> ⚠ Revit не сохранил изменения, модель не изменена: ") + commit_error)
    forms.alert(tr(u"Revit не сохранил изменения, модель не изменена:\n\n") + commit_error, title=TITLE)

if applied:
    output.print_md(tr(u"### Исправлено"))
    rows = []
    for proposal, ids, labels in applied:
        rows.append([proposal["changes"], proposal["new_body"].replace(u"\n", u" ↵ "),
                     u"; ".join(labels), output.linkify(ids)])
    output.print_table(table_data=rows, columns=[tr(u"Что исправлено"), tr(u"Текст"),
                       tr(u"Источник текста", u"Text source"), tr(u"Элементы")])
elif not proposals and not batch_errors:
    output.print_md(tr(u"Ошибок не найдено."))
elif proposals and not chosen:
    output.print_md(tr(u"Ни одно исправление не отмечено — модель не изменена."))

if plain_notes:
    output.print_md(tr(u"> ⚠ В этих заметках текст записан целиком, форматирование "
                    u"(жирный/курсив/списки) сброшено: ") + output.linkify(plain_notes))

if failed:
    output.print_md(tr(u"### Не удалось записать"))
    for element_id, reason in failed:
        output.print_md(u"- {} — {}".format(output.linkify(element_id), reason))

if skipped:
    output.print_md(tr(u"### Пропущены, не проверялись"))
    for note, reason in skipped:
        output.print_md(u"- {} — {} — {}".format(output.linkify(note.Id), note.label, reason))

if rejected:
    output.print_md(tr(u"### Отклонено: ИИ переписал текст, а не исправил ошибки"))
    for item, new_body in rejected:
        output.print_md(u"- «{}» → «{}»".format(item["text"], new_body))

if batch_errors:
    output.print_md(tr(u"### Ошибки"))
    for err in batch_errors:
        output.print_md(u"- " + err.replace(u"\n", u" "))
    if not proposals:
        forms.alert(tr(u"Не удалось проверить текст:\n\n") + u"\n\n".join(batch_errors)[:3000],
                    title=TITLE)
