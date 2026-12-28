# -*- coding: utf-8 -*-
"""Deterministic level matching and vertical-hit selection, without Revit."""
import re
from lowlife.i18n import source_text, tr
from lowlife.level_name_template import LevelNameTemplate, DEFAULT_TEMPLATE


# В АР корпус ПЧ обозначается уровнем как 0. Сопоставляем только эти два
# обозначения, сохраняя исходные имена уровней и сообщения пользователю.
BUILDING_ALIASES = {source_text(u'пч'): u'0', u'0': u'0'}
_BUILDING_GROUP = re.compile(source_text(u'^(\\d+)\\s*и\\s*(\\d+)$'), re.UNICODE)


def _building_key(value, fallback=False):
    value = (value or u'').strip().lower()
    if fallback:
        value = _BUILDING_GROUP.sub(source_text(u'\\1 и \\2'), value)
    return BUILDING_ALIASES.get(value, value)


def level_pairs(text):
    """Explicit, model-specific exceptions. Never infer a different floor."""
    pairs = {}
    for pair in (text or u'').split(';'):
        if not pair.strip():
            continue
        names = [name.strip() for name in pair.split('=>')]
        if len(names) != 2 or not all(names) or names[0] in pairs:
            raise ValueError(tr(u'Проверьте соответствие уровней «{}». Укажите каждую пару один раз в формате «уровень связи => уровень ВИС».',
                                u'Check level mapping "{}". Use each linked level once in the form "linked level => VIS level".').format(pair))
        pairs[names[0]] = names[1]
    return pairs


def match_level(levels,name,elevation,tolerance=1.0/304.8,template=None,identity_only=False,pairs=None):
    if pairs and name in pairs:
        exact = [lv for lv in levels if lv['name'] == pairs[name]]
        if len(exact) != 1:
            raise ValueError(tr(u'Проверьте соответствие уровней. Требуется один уровень ВИС с именем «{}».',
                                u'Check the level mapping. Exactly one VIS level named "{}" is required.').format(pairs[name]))
        return exact[0]
    template=template if isinstance(template,LevelNameTemplate) else LevelNameTemplate(template or DEFAULT_TEMPLATE)
    if template.error:
        raise ValueError(template.error)
    source=template.parse(name,with_discipline=True)
    if source is not None:
        source_identity = template.identity(name, ignore_auxiliary=True) if identity_only else source[:2]
        source_key = (_building_key(source_identity[0],identity_only), source_identity[1])
        matched=[]
        for level in levels:
            parts=template.parse(level['name'],with_discipline=True)
            if parts is None:
                continue
            candidate_identity = (template.identity(level['name'], ignore_auxiliary=True)
                                  if identity_only else parts[:2])
            key = (_building_key(candidate_identity[0],identity_only), candidate_identity[1])
            if key==source_key:
                matched.append((level,parts))
        if not matched:
            raise ValueError(tr(u'По маске уровней не найден этаж «{}» корпуса «{}» в текущей модели. Проверьте имена и маску; другой этаж автоматически не выбирается.',
                                u'No level matches floor "{}" in building "{}" in the current model. Check names and the level mask; another floor is not selected automatically.').format(source_key[1],source_key[0]))
        ar=[item for item in matched if item[1][3] in (source_text(u'ар'),'ar')]
        matched=ar or matched
        if identity_only:
            primary=[item for item in matched if not item[1][2].strip() and
                     template.identity(item[0]['name'])==template.identity(item[0]['name'],ignore_auxiliary=True)]
            matched=primary or matched
            if len(matched)==1:
                return matched[0][0]
            raise ValueError(tr(u'Для корпуса «{}» и этажа «{}» найдено несколько основных уровней. Уточните маску или имена уровней: {}',
                                u'Multiple primary levels match building "{}", floor "{}". Refine the mask or names: {}').format(source[0],source[1],u'; '.join(item[0]['name'] for item in matched)))
        levels=[level for level,parts in matched]
    else:
        exact=[level for level in levels if name and level['name']==name]
        if identity_only:
            if len(exact)==1:
                return exact[0]
            raise ValueError(tr(u'Имя уровня «{}» не удалось разобрать по маске «{}». Проверьте маску корпуса и этажа.',
                                u'Level name "{}" does not match mask "{}". Check the building/floor mask.').format(name,template.template))
        levels=exact or levels
    if levels:
        distance=min(abs(level['elevation']-elevation) for level in levels)
        nearest=[level for level in levels
                 if abs(abs(level['elevation']-elevation)-distance)<=tolerance]
        if len(nearest)==1:
            return nearest[0]
        named=[level for level in nearest if level['name']==name]
        if len(named)==1:
            return named[0]
    raise ValueError(tr(u'Нельзя однозначно выбрать ближайший уровень текущей модели к отметке конструкции «{}». Проверьте уровни и корпуса.',
                        u'Cannot uniquely select the current-model level nearest to host elevation {}. Check levels and buildings.').format(name or elevation))


def issue_stage(data, template=None, zero_mm=0.0):
    """VIS model coordinates only. Walls use box centres, slabs use KR levels."""
    from lowlife.documentation_check_core import floor_number
    geometry = data.get('geometry') or {}
    kind = data.get('kind') or geometry.get('kind')
    if kind not in ('wall', 'floor'):
        return None
    center = geometry.get('center_mm')
    z = center[2] if center else None
    if kind == 'floor':
        level = data.get('level') or {}
        if level.get('elevation_mm') is not None:
            z = level['elevation_mm']
        if (data.get('host_category') or geometry.get('host_category')) != 'roof':
            template = template or LevelNameTemplate(DEFAULT_TEMPLATE)
            for name in (level.get('source_name'), level.get('name')):
                identity = template.identity(name, ignore_auxiliary=True)
                floor = identity[1] if identity else name
                if not floor:
                    continue
                number = floor_number(floor)
                if number == 1:
                    return 'below'
                if number is not None or identity:
                    break
    if z is None:
        return None
    return 'below' if z < zero_mm - 1e-6 else 'above'


def first_hit(hits,tolerance=1.0/304.8,allow_missing_level=False):
    hits=[h for h in hits if h['distance']>=-tolerance]
    if not hits:
        raise ValueError(tr(u'Луч вниз не пересёк перекрытие или фундамент в выбранной модели конструкции.',
                            u'The downward ray did not intersect a floor or foundation in the selected host model.'))
    hits.sort(key=lambda h:(h['distance'],h['host_uid']))
    first=hits[0]
    tied=[h for h in hits if abs(h['distance']-first['distance'])<=tolerance]
    if len(set(h.get('level_uid') for h in tied))>1:
        raise ValueError(tr(u'Под отверстием пересекаются конструкции разных уровней на одной отметке. Нужна проверка.',
                            u'Below the opening, structures assigned to different levels overlap at the same elevation. Review required.'))
    if not first.get('level_uid') and not allow_missing_level:
        raise ValueError(tr(u'У конструкции под отверстием не задан уровень.',
                            u'The structure below the opening has no level.'))
    return first
