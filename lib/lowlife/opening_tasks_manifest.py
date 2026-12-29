# -*- coding: utf-8 -*-
"""Authoritative ribbon entry points and role-specific opening task actions."""
from lowlife.i18n import N_, tr

VERSION=35
INTERFACES={'VIS':'VISInterface','KR':'KRInterface','AR':'ARInterface'}
INSTALL_DISCIPLINES={u'ОВиК':'VIS',u'ВК':'VIS',u'ЭОМ':'VIS',u'СС':'VIS',u'АК':'VIS',u'КР':'KR',u'АР':'AR'}
COMMON=('highlight','refresh','settings','journal_setup','journal_open','journal_status','parts_refresh',
        'comment','summary','project_code')
VIS_COMMON=('highlight','refresh','settings','parts_refresh','comment')
VIS_CONTEXT=('remark_show','confirm','withdraw','comment')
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
        ('box_report',N_(u'Открыть HTML-отчёт')),
        ('delete_boxes',N_(u'Удалить боксы')),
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


# Ordered tabs. The VIS preview and building editor are row gestures.
ACTION_GROUPS={
    'VIS': ((N_(u'Выдача заданий'),('place','box_kr','box_move','issue','box_fix','box_revision','confirm')),
            (N_(u'Контроль'),('highlight','box_report','delete_boxes','refresh','remark_show','withdraw','comment'))),
    'KR': ((N_(u'Принятие'),('vis_plans','show','agree','accept','merge','reject','remove')),
           (N_(u'Виды'),('highlight','structures','kr_plans','kr_sections'))),
    'AR': ((N_(u'Принятие'),('highlight','ar_show','ar_agree','ar_accept','ar_merge','ar_reject','ar_remove')),),
}


def action_groups(role):
    if role=='VIS':
        return ACTION_GROUPS[role]+((N_(u'Настройки'),('settings','parts_refresh')),)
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
    if role=='VIS':
        allowed.update(('focus','change_part'))  # double-click and building cell/menu
    if action not in allowed:
        raise ValueError(tr(u'Действие «{}» недоступно роли {}.',u'Action {} is not available to role {}.').format(action,role))
    return action


def vis_context(rows):
    """Actions applicable to the entire selection, independent of translated labels."""
    visible=set()
    if not rows:
        return visible
    gid=rows[0].get('remark_group_id')
    if gid and all(row.get('remark_group_id')==gid for row in rows):
        visible.add('remark_show')
    if all((row.get('record') or {}).get('status')=='issued' for row in rows):
        visible.update(('withdraw','comment'))
        if all(row.get('review_state')=='accepted' and not row.get('missing_box') for row in rows):
            visible.add('confirm')
    return visible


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
        'box_report':tr(u'Открыть все координационные планы ВИС–КР в HTML с текущими боксами без изменения модели.',
                        u'Open all VIS–KR coordination plans in HTML with current boxes without changing the model.'),
        'delete_boxes':tr(u'Выбрать собственные боксы в списке и удалить из текущей модели после подтверждения ID. История выпусков сохраняется; это не отзыв задания.',
                          u'Select original boxes from a list and delete them from the current model after confirming IDs. Issue history remains; this does not withdraw tasks.'),
        'remark_show':tr(u'Выберите строку с замечанием КР. Если группа занимает несколько планов, выберите нужный план.',
                         u'Select a KR remark row. If the group spans multiple plans, choose a plan.'),
        'reject':tr(u'Одно замечание с общим номером для всех выбранных заданий, в том числе разных разделов.',
                          u'One numbered remark for all selected tasks, including different disciplines.'),
        'ar_reject':tr(u'Назначить общее замечание АР выбранной группе заданий.',
                             u'Assign one AR remark to the selected task group.'),
        'highlight':tr(u'ВИС открывает координационный план и приближает выбранные боксы. КР и АР показывают проёмы на виде контроля.',
                       u'VIS opens the coordination plan and zooms to selected boxes. KR and AR show openings in a control view.'),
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
