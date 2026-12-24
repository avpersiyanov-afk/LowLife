# -*- coding: utf-8 -*-
"""Shared versioned JSON storage for Revit elements."""
import json
from System import String
from Autodesk.Revit.DB.ExtensibleStorage import Schema, SchemaBuilder, Entity, AccessLevel
from lowlife.cloud_io import dumps_ascii
from lowlife.i18n import tr

try:
    unicode
except NameError:
    unicode = str


def schema(schema_id, name):
    value = Schema.Lookup(schema_id)
    if value is None:
        builder = SchemaBuilder(schema_id)
        builder.SetSchemaName(name)
        builder.SetReadAccessLevel(AccessLevel.Public)
        builder.SetWriteAccessLevel(AccessLevel.Public)
        builder.AddSimpleField('Json', String)
        value = builder.Finish()
    return value


def read(element, definition):
    entity = element.GetEntity(definition)
    if not entity.IsValid():
        return None
    data = json.loads(entity.Get[String](definition.GetField('Json')))
    if data.get('version') != 1:
        raise ValueError(tr(u'Неизвестная версия данных LL.', u'Unknown LL data version.'))
    return data


def write(element, definition, data):
    entity = Entity(definition)
    entity.Set[String](definition.GetField('Json'), unicode(dumps_ascii(dict(data, version=1))))
    element.SetEntity(entity)
