# -*- coding: utf-8 -*-
"""Revision-specific review, discussion and history across read-only RVT links."""
from lowlife import opening_tasks_core as core
from lowlife.i18n import tr


def record_review(registry, records, project, role, model, action, text, author, when, user):
    """Validate the entire selection before adding any event. Only the local registry is writable."""
    text = text.strip()
    if not records or action not in ('comment', 'agreed') or (action == 'comment' and not text):
        raise ValueError(tr(u'Выберите задания и заполните комментарий.', u'Select tasks and enter a comment.'))
    if role == 'VIS':
        if action != 'comment' or any(registry['tasks'].get(t['task_id']) != t or
                                      t['project'] != project for t in records):
            raise ValueError(tr(u'Обновите список выданных заданий.', u'Refresh the issued task list.'))
    else:
        core.check_recipient(records, role, project, model)
    if any(t['status'] != 'issued' for t in records):
        raise ValueError(tr(u'Выберите только действующие задания.', u'Select active tasks only.'))
    if action == 'agreed':
        receipts = core.receipts(registry, role)
        for task in records:
            previous = receipts.get(core.task_key(task), {})
            if previous.get('opening_uid'):
                raise ValueError(tr(u'Проём уже создан. Проверьте его и используйте «Принять» или оставьте комментарий.',
                                    u'An opening already exists. Review it and use Accept or add a comment.'))
    for task in records:
        key = core.task_key(task)
        event = dict(project=project, recipient=task.get('recipient', 'KR'), author=author,
                     revit_user=author, windows_user=user, at=when, comment=text,
                     object_part=task.get('object_part', ''), revisions={key:task['revision']})
        if action == 'comment':
            event.update(id=core.guid(), role=role, model=task['source_model'] if role=='VIS' else model)
            registry.setdefault('comments', []).append(event)
        elif core.incoming_state(task, receipts.get(key)) != 'agreed':
            event.update(schema=core.VERSION, status=action)
            receipts[key] = event
            registry.setdefault('decisions' if role == 'KR' else 'ar_decisions', []).append(event)


def events(registry, project, role):
    """Index once per loaded model and role. Keep old revisions in the timeline."""
    result = {}

    def add(key, record, revision, action):
        result.setdefault(key, []).append((record.get('at', ''), role, revision, action,
                                           record.get('author', ''), record.get('comment', '')))

    if role == 'VIS':
        for issue in registry.get('issues', []):
            for task in issue['tasks']:
                if task['project'] == project:
                    add(core.task_key(task), issue, task['revision'], issue['action'])
        for item in registry.get('confirmations', []):
            task = registry['tasks'].get(item['task_id'])
            if task and task['project'] == project:
                add(core.task_key(task), item, item['revision'], 'confirmed')
    else:
        for item in registry.get('decisions' if role == 'KR' else 'ar_decisions', []):
            if item.get('project') == project:
                for key, revision in item['revisions'].items():
                    add(key, item, revision, item['status'])
    for item in registry.get('comments', []):
        if item['project'] == project and item['role'] == role:
            for key, revision in item['revisions'].items():
                add(key, item, revision, 'comment')
    return result


def timeline(first, second, key):
    history = sorted(first.get(key, []) + second.get(key, []), key=lambda e:e[0])
    return dict(history=history, discussion=next((u'{} · {}'.format(e[4], e[5])
                for e in reversed(history) if e[3] == 'comment'), ''))


def history_text(history):
    labels = {'issue':tr(u'Выдача', u'Issue'), 'withdraw':tr(u'Отзыв', u'Withdrawal'),
              'agreed':tr(u'Согласовано', u'Agreed'), 'accepted':tr(u'Принято', u'Accepted'),
              'rejected':tr(u'Замечание', u'Remark'), 'withdrawn':tr(u'Отзыв отработан', u'Withdrawal processed'),
              'confirmed':tr(u'Подтверждено ВИС', u'Confirmed by VIS'), 'comment':tr(u'Комментарий', u'Comment')}
    return u'\n'.join(u'{}  ·  {}  ·  {}  ·  r{}  ·  {}  {}'.format(
        at, role, author, revision, labels.get(action, action), comment)
        for at, role, revision, action, author, comment in reversed(history))
