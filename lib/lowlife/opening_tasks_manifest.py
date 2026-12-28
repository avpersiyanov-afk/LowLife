# -*- coding: utf-8 -*-
"""Authoritative ribbon entry points and role-specific opening task actions."""
from lowlife.i18n import N_, tr

VERSION=32
INTERFACES={'VIS':'VISInterface','KR':'KRInterface','AR':'ARInterface'}
INSTALL_DISCIPLINES={u'ОВиК':'VIS',u'ВК':'VIS',u'ЭОМ':'VIS',u'СС':'VIS',u'АК':'VIS',u'КР':'KR',u'АР':'AR'}
COMMON=('highlight','refresh','settings','journal_setup','journal_open','journal_status','parts_refresh',
        'comment','summary','project_code')
VIS_COMMON=('highlight','refresh','settings','parts_refresh','comment','project_code')
ACTIONS={
    'VIS': (
        ('box_kr',N_(u'Проверить правила КР')),
        ('box_move',N_(u'Сместить конфликтные боксы')),
        ('box_fix',N_(u'Зафиксировать и выгрузить DWG')),
        ('box_revision',N_(u'Выдать ревизию задания')),
        ('place',N_(u'Расставить боксы')),
        ('issue',N_(u'Выдать задания ВИС-КР')),
        ('withdraw',N_(u'Отозвать')),
        ('confirm',N_(u'Подтвердить результат')),
        ('remark_show',N_(u'Показать группу')),
        ('focus',N_(u'Бокс в 3D')),
        ('control',N_(u'Виды и реестр')),
        ('neighbors',N_(u'Боксы в соседних стенах')),
        ('delete_boxes',N_(u'Удалить боксы')),
        ('change_part',N_(u'Изменить номер корпуса')),
    ),
    'AR': (
        ('ar_agree',N_(u'Согласовать')),
        ('ar_show',N_(u'Показать конструкцию АР')),
        ('ar_accept',N_(u'Принять задания АР')),
        ('ar_merge',N_(u'Объединить АР')),
        ('ar_reject',N_(u'Замечание группе АР')),
        ('ar_remove',N_(u'Отработать отзыв АР')),
    ),
    'KR': (
        ('agree',N_(u'Согласовать')),
        ('show',N_(u'Показать конструкцию')),
        ('accept',N_(u'Принять задания КР')),
        ('merge',N_(u'Объединить')),
        ('reject',N_(u'Замечание группе')),
        ('remove',N_(u'Отработать отзыв')),
        ('structures',N_(u'Вид конструкций')),
        ('vis_plans',N_(u'Координация всех ВИС')),
        ('kr_plans',N_(u'Планы плит')),
        ('kr_sections',N_(u'Разрезы стен')),
    ),
}


# Ordered workflow groups; action identities and role permissions stay unchanged.
ACTION_GROUPS={
    'VIS': ((N_(u'Задания КР'),('place','box_kr','box_move','issue','box_fix','box_revision','confirm')),
            (N_(u'Контроль'),('remark_show','highlight','focus','control','neighbors','delete_boxes','change_part','withdraw'))),
    'KR': ((N_(u'Принятие'),('vis_plans','show','agree','accept','merge','reject','remove')),
           (N_(u'Виды'),('highlight','structures','kr_plans','kr_sections'))),
    'AR': ((N_(u'Принятие'),('highlight','ar_show','ar_agree','ar_accept','ar_merge','ar_reject','ar_remove')),),
}


def action_groups(role):
    if role=='VIS':
        return ACTION_GROUPS[role]+((N_(u'Настройки'),('settings','project_code','parts_refresh','refresh','comment')),)
    return ACTION_GROUPS[validate_role(role)]+(
        (N_(u'Обмен'),('refresh','comment','summary','journal_open','journal_status')),
        (N_(u'Настройки'),('settings','project_code','parts_refresh','journal_setup')))


def validate_role(role):
    if role not in INTERFACES:
        raise ValueError(tr(u'Неизвестная роль интерфейса: {}',u'Unknown interface role: {}').format(role))
    return role


def actions(role):
    return ACTIONS[validate_role(role)]


def validate_action(role,action):
    allowed=set(key for key,label in actions(role))|set(VIS_COMMON if role=='VIS' else COMMON)
    if action not in allowed:
        raise ValueError(tr(u'Действие «{}» недоступно роли {}.',u'Action {} is not available to role {}.').format(action,role))
    return action


def action_hint(action):
    if action in ('agree','ar_agree'):
        return tr(u'Согласовать текущую ревизию без создания проёма. Для вырезания используйте «Принять».',
                  u'Agree to this revision without cutting an opening. Use Accept to cut it.')
    return {
        'issue':tr(u'Выберите этап для отмеченных боксов. Стены делятся по центру бокса относительно нуля модели. Плиты 1-го этажа входят в первый этап.',
                   u'Choose a stage for selected boxes. Wall boxes use the centre relative to project zero. Stage one includes first-floor slabs.'),
        'box_fix':tr(u'Выберите этап и чистые планы заданий. Выгрузка DWG не меняет ревизии.',
                     u'Select a stage and clean task plans. DWG export does not change task revisions.'),
        'box_revision':tr(u'Сравнить с последней выдачей КР по корпусу и этапу. После подтверждения выдать изменения КР и обновить DWG затронутых планов.',
                          u'Compare this building and stage with the latest KR issue. Confirm to issue changes to KR and export affected task plans.'),
        'vis_plans':tr(u'Обновить отдельные планы стен и перекрытий по заданиям из загруженных связей ВИС. Проёмы создаются при приёме.',
                       u'Refresh separate wall and slab plans from issued tasks in loaded VIS links. Accept tasks to cut openings.'),
        'summary':tr(u'Все выдачи объекта в текущей модели и загруженных связях, решения и переписка.',
                     u'All project releases, decisions and discussion from this model and its loaded links.'),
        'comment':tr(u'Написать по выбранным заданиям без изменения решения. История видна под таблицей.',
                     u'Comment on the selected tasks without changing the decision. History is below the table.'),
        'neighbors':tr(u'Проверить окончательные размеры боксов с запасами на пересечение соседних стен выбранных связей. Открыть отдельный список с подсветкой.',
                       u'Check final box sizes including clearances against neighboring walls in their host links. Open a separate list with highlighting.'),
        'delete_boxes':tr(u'Выбрать собственные боксы в списке и удалить из текущей модели после подтверждения ID. История выпусков сохраняется; это не отзыв задания.',
                          u'Select original boxes from a list and delete them from the current model after confirming IDs. Issue history remains; this does not withdraw tasks.'),
        'remark_show':tr(u'Выберите строку с групповым замечанием: показать все его задания в вашей модели на созданном виде.',
                         u'Select a group remark row to show all its tasks in this model on an existing view.'),
        'reject':tr(u'Одно замечание с общим номером для всех выбранных заданий, в том числе разных разделов.',
                          u'One numbered remark for all selected tasks, including different disciplines.'),
        'ar_reject':tr(u'Назначить общее замечание АР выбранной группе заданий.',
                             u'Assign one AR remark to the selected task group.'),
        'highlight':tr(u'Открыть ранее созданный вид контроля и выделить выбранные боксы или проёмы. Если подходящих видов несколько, предложить выбор.',
                       u'Open an existing control view and select the chosen boxes or openings. Choose a view when several are suitable.'),
        'refresh':tr(u'Перечитать задания и ответы из уже загруженных связей. Перед этим обновите связи штатной командой Revit.',
                     u'Read tasks and responses from the currently loaded links. Reload links in Revit first.'),
        'settings':tr(u'Настройки текущей роли. Под каждым полем есть пояснение; имена параметров выбираются с подсказками.',
                      u'Settings for the current role. Each field has an explanation; parameter names have suggestions.'),
        'journal_setup':tr(u'Подключение Google-журнала: адрес Apps Script и токен отдела. Каждый пользователь настраивает один раз для всех своих моделей. Внутри есть инструкция.',
                           u'Google journal connection: Apps Script URL and department token. Each user configures it once for all their models. Includes a setup guide.'),
        'journal_open':tr(u'Открыть Google-журнал в браузере. Задания отправляются автоматически; для просмотра нужен доступ к таблице.',
                          u'Open the Google journal in your browser. Tasks are sent automatically; viewing requires sheet access.'),
        'journal_status':tr(u'Показать локальную очередь и ошибки добавления снимков для текущей модели и роли.',
                            u'Show local queue entries and enqueue errors for the current model and role.'),
        'parts_refresh':tr(u'Загрузить из Google НЧ/ПЧ и номера корпусов или секций текущего объекта. Без сети используется сохранённый список.',
                           u'Load the current project parts and building or section numbers from Google. Cached choices are used offline.'),
    }.get(action,'')


def canonical_discipline(value):
    value=(value or '').strip()
    return u'ОВиК' if value.upper() in (u'ОВИК',u'ОК') else value
