# -*- coding: utf-8 -*-
'''Catalog snapshots, embedded previews and read-only version comparison.'''
try:
    unicode
except NameError:
    unicode = str

import os
import time
import clr
from lowlife import family_catalog as fc
from lowlife.i18n import tr
from lowlife.params import param_to_text
from lowlife.settings_core import JsonStore
from Autodesk.Revit.DB import FamilyInstanceFilter
from System.IO import MemoryStream
from System.Windows.Media.Imaging import BitmapImage, BitmapCacheOption

_cache = JsonStore('LowLifeFamilyIndex.json', share=False)
_preferences = JsonStore('LowLifeFamilyLibrary_settings.json', share=False)


def snapshot(root, refresh=False):
    data = _cache.read()
    if (not refresh and data.get('root') == root and data.get('files')
            and 0 <= time.time() - data.get('time', 0) < 600):
        return [fc.CatalogEntry(os.path.join(root, rel), root, (epoch, iso))
                for rel, epoch, iso in data['files']], True
    entries = fc.scan_catalog(root)
    _cache.write(dict(root=root, time=time.time(),
                      files=[[unicode(e.rel), float(e.mtime), unicode(e.mtime_iso)]
                             for e in entries if e.mtime is not None]), notify=False)
    return entries, False


def current(entry):
    epoch = fc.file_mtime(entry.path)[0]
    return (epoch is not None and entry.mtime is not None and
            abs(epoch - entry.mtime) <= fc.STALE_TOLERANCE_SEC)


def preview(entry):
    if hasattr(entry, 'image'):
        return entry.image
    entry.image = None
    try:
        clr.AddReference('OpenMcdf')
        import OpenMcdf as ole
        if hasattr(ole, 'RootStorage'):
            with ole.RootStorage.OpenRead(entry.path, ole.StorageModeFlags(0)) as store:
                with store.OpenStream('RevitPreview4.0') as stream:
                    if stream.Length > 8388608:
                        return None
                    with MemoryStream() as buf:
                        stream.CopyTo(buf)
                        data = buf.ToArray()
        else:
            file_ = ole.CompoundFile(entry.path)
            try:
                data = file_.RootStorage.GetStream('RevitPreview4.0').GetData()
            finally:
                file_.Close()
        for i in range(min(4096, len(data) - 7)):
            if data[i] == 137 and list(data[i:i+8]) == [137, 80, 78, 71, 13, 10, 26, 10]:
                with MemoryStream(data, i, len(data)-i, False) as source:
                    image = BitmapImage()
                    image.BeginInit()
                    image.CacheOption = BitmapCacheOption.OnLoad
                    image.DecodePixelWidth = 240
                    image.StreamSource = source
                    image.EndInit()
                    image.Freeze()
                    entry.image = image
                break
    except Exception:
        # Some RFA versions have no saved preview or no compatible reader.
        return None
    return entry.image


def _txt_values(path, model, lines):
    # Compare display strings only. Revit and the TXT may use different units.
    from System.IO import StringReader
    clr.AddReference("Microsoft.VisualBasic")
    from Microsoft.VisualBasic.FileIO import TextFieldParser
    with fc.io.open(path, 'rb') as stream:
        text = fc._decode_type_catalog(stream.read())
    if not text:
        raise ValueError(tr(u"Пустой или нечитаемый TXT", u"Empty or unreadable TXT"))
    values = []
    missing = set()
    names = set()
    with TextFieldParser(StringReader(text)) as parser:
        parser.SetDelimiters(text[0])
        header = list(parser.ReadFields())
        while not parser.EndOfData:
            fields = list(parser.ReadFields())
            name = fields[0].strip()
            names.add(name)
            if name not in model:
                continue
            for key, value in zip(header[1:], fields[1:]):
                param = key.split('##')[0].strip()
                if not param:
                    continue
                matches = list(model[name].GetParameters(param))
                if len(matches) != 1:
                    missing.add(param)
                    continue
                before = param_to_text(matches[0])
                if before != value:
                    values.append(u"{}  \xb7  {}    {} \u2192 {}".format(name, key, before, value))
    lines.append(tr(u"TXT. Сравнение по тексту, единицы и округление могут различаться.",
                    u"TXT display strings. Units and rounding may differ."))
    if missing:
        lines.append(tr(u"Столбцы без однозначного параметра в проекте  ·  {}",
                        u"Columns without a unique project parameter  \xb7  {}").format(
                            u", ".join(sorted(missing))))
    return names, values


def compare(doc, family, entry):
    symbols = [doc.GetElement(s) for s in family.GetFamilySymbolIds()]
    count = sum(fc.FilteredElementCollector(doc).WherePasses(
        FamilyInstanceFilter(doc, sym.Id)).GetElementCount() for sym in symbols)
    model = {fc._safe_element_name(s): s for s in symbols}
    lines = [tr(u"Экземпляров в проекте  ·  {}", u"Placed instances  \xb7  {}").format(count)]
    txt = os.path.splitext(entry.path)[0] + '.txt'
    differences = []
    if os.path.isfile(txt):
        names, differences = _txt_values(txt, model, lines)
    else:
        source = doc.Application.OpenDocumentFile(entry.path)
        try:
            manager = source.FamilyManager
            names = set()
            params = [p for p in manager.Parameters if not p.IsInstance and
                      p.StorageType != fc.StorageType.ElementId]
            for typ in manager.Types:
                names.add(typ.Name)
                if typ.Name not in model:
                    continue
                symbol = model[typ.Name]
                for param in params:
                    key = param.Definition.Name
                    matches = list(symbol.GetParameters(key))
                    if len(matches) != 1 or matches[0].StorageType != param.StorageType:
                        continue
                    target = matches[0]
                    if not typ.HasValue(param):
                        continue
                    method = {fc.StorageType.Integer: 'AsInteger', fc.StorageType.Double: 'AsDouble',
                              fc.StorageType.String: 'AsString'}.get(param.StorageType)
                    if not method:
                        continue
                    before = getattr(target, method)()
                    after = getattr(typ, method)(param)
                    if before == after or (method == 'AsDouble' and abs(before-after) < 1e-8):
                        continue
                    shown = after if method == 'AsString' else typ.AsValueString(param)
                    differences.append(u"{}  \xb7  {}    {} \u2192 {}".format(
                        typ.Name, key, param_to_text(target), shown or unicode(after)))
        finally:
            source.Close(False)
        lines.append(tr(u"Совпадающие параметры типов без ссылок на элементы",
                        u"Common type parameters excluding element references"))
    if not names:
        raise ValueError(tr(u"Типоразмеры не прочитаны", u"Cannot read types"))
    for title, items in [(tr(u"Только в файле", u"File only"), names - set(model)),
                         (tr(u"Только в модели", u"Project only"), set(model) - names)]:
        lines.append(u"\n{} ({})\n{}".format(title, len(items), u", ".join(sorted(items)) or u"\u2014"))
    lines.append(tr(u"\nОтличия значений ({})", u"\nDifferent values ({})").format(len(differences)))
    return u"\n".join(lines + sorted(differences))
