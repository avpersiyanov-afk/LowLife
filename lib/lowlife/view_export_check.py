# -*- coding: utf-8 -*-
"""Check the exact current export artifact before publishing it."""
try:
    unicode
except NameError:
    unicode = str

import os
import re

from lowlife import dwg_export_check, good_export_dwg
from lowlife.file_names import valid_name
from lowlife.i18n import tr


class CheckedFile(object):
    def __init__(self, filename, snapshot, details, warnings=(), unchecked=False):
        self.filename = filename
        self.snapshot = snapshot
        self.details = details
        self.warnings = list(warnings)
        self.unchecked = unchecked

    def final_path(self, folder):
        """Check that the published artifact still matches the staged file."""
        path = os.path.join(folder, self.filename)
        if not os.path.isfile(path) or os.path.islink(path) or _snapshot(path) != self.snapshot:
            raise IOError(tr(u"Опубликованный файл отсутствует или изменился: {}",
                             u"Published file is missing or changed: {}").format(path))
        return path


def _snapshot(path):
    stat = os.stat(path)
    return stat.st_size, stat.st_mtime


class DwgInspector(object):
    """One discovery and one profile read per batch."""
    def __init__(self):
        self.executable = dwg_export_check.find_core_console()
        self._mapped = None
        self._console_error = None

    def check(self, path):
        # PR #543 exports exclusively AutoCAD 2013 DWG (AC1027).
        with open(path, "rb") as stream:
            signature = stream.read(6)
        if signature != b"AC1027" or os.path.getsize(path) <= 6:
            raise IOError(tr(u"Неверный заголовок DWG 2013 (AC1027).",
                             u"Invalid DWG 2013 header (AC1027)."))
        if not self.executable:
            return (tr(u"DWG 2013; заголовок проверен.", u"DWG 2013; header checked."),
                    [tr(u"AutoCAD Core Console не найден: слои и Xref НЕ проверены.",
                        u"AutoCAD Core Console not found: layers and Xrefs NOT checked.")], True)
        if self._console_error is not None:
            raise IOError(tr(u"Проверка AutoCAD остановлена после сбоя запуска: {}",
                             u"AutoCAD verification stopped after a launch failure: {}")
                          .format(self._console_error))
        try:
            layers, references, entities = dwg_export_check.inspect_dwg(path, self.executable)
        except dwg_export_check.ConsoleLaunchError as exc:
            self._console_error = unicode(exc)
            raise IOError(tr(u"Не удалось запустить или дождаться AutoCAD: {}",
                             u"Could not start or wait for AutoCAD: {}").format(exc))
        except Exception as exc:
            raise IOError(tr(u"Не удалось подтвердить содержимое DWG через AutoCAD: {}",
                             u"Could not verify DWG contents with AutoCAD: {}").format(exc))
        if references:
            # A single Xref can contribute hundreds of dependent layers.
            sources = [ref for ref in references if not ref.startswith("LAYER:")]
            sample = (sources or references)[:10]
            raise IOError(tr(u"Внешние определения DWG ({}), в том числе {}.",
                             u"External DWG definitions ({}), including {}.")
                          .format(len(references), u", ".join(sample)))
        if self._mapped is None:
            self._mapped = good_export_dwg.profile_layer_names()
        warnings = []
        unexpected = sorted(name for name in layers if not self._known_layer(name))
        if unexpected:
            warnings.append(tr(u"Слои вне таблицы Good_Export ({}): {}. Проверьте модификаторы и переопределения.",
                               u"Layers outside Good_Export table ({}): {}. Check modifiers and overrides.")
                            .format(len(unexpected), u", ".join(unexpected[:15])))
        if not entities:
            warnings.append(tr(u"AutoCAD не обнаружил выбираемых объектов.", u"AutoCAD found no selectable entities."))
        return (tr(u"DWG 2013; слоёв: {}; Xref/растры/подложки: не обнаружены.",
                   u"DWG 2013; layers: {}; Xrefs/raster/underlay definitions: none found.")
                .format(len(layers)), warnings, False)

    def _known_layer(self, name):
        key = name.lower()
        if key in self._mapped or key in ("0", "defpoints"):
            return True
        # The bundled profile marks non-plot layers with the NPLT suffix.
        return key.endswith("nplt") and key[:-4].rstrip(u"-_ ") in self._mapped


def _pdf_check(path):
    """Reuse the PDF library bundled for pdf_merge; one page per export call."""
    from lowlife._vendor.PyPDF2 import PdfFileReader
    from lowlife._vendor.PyPDF2.generic import ArrayObject

    warnings = []
    try:
        with open(path, "rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise ValueError(tr(u"Неверный заголовок PDF.", u"Invalid PDF header."))
            stream.seek(0)
            reader = PdfFileReader(stream, strict=False)
            if reader.isEncrypted:
                raise ValueError(tr(u"PDF зашифрован.", u"Encrypted PDF."))
            count = reader.getNumPages()
            if count != 1:
                raise ValueError(tr(u"Ожидалась одна страница, получено {}.",
                                    u"Expected one page, found {}.").format(count))
            contents = reader.getPage(0).getContents()
            parts = contents if isinstance(contents, ArrayObject) else ([] if contents is None else [contents])
            # Decode every stream, even after finding content. PyPDF2 1.26's
            # ContentStream can loop forever on a comment ending at EOF or
            # an unterminated inline image. Do not tokenize a whole drawing.
            has_content = False
            for part in parts:
                data = part.getObject().getData()
                if not has_content and re.search(br"(?:^|[\r\n])[ \t\f\0]*[^% \t\f\0\r\n]", data):
                    has_content = True
            if not has_content:
                warnings.append(tr(u"Потоки содержимого страницы PDF пусты или содержат только комментарии.",
                                   u"PDF page content streams are empty or contain only comments."))
    except Exception as exc:
        raise IOError(tr(u"Некорректный PDF: {}", u"Invalid PDF: {}").format(exc))
    return tr(u"PDF; страниц: 1.", u"PDF; pages: 1."), warnings, False


def check_staged(work, stem, format_name, inspector=None):
    """Require one exact filename; DWG may additionally emit its own PCP.

    Inspect only new files in the isolated export directory. Never use an
    existing PDF/DWG in the destination as evidence for this invocation.
    """
    if format_name not in ("PDF", "DWG"):
        raise ValueError("Unsupported export format")
    expected = stem + u"." + format_name.lower()
    entries = os.listdir(work)
    if format_name == "DWG":
        entries = [name for name in entries if not (
            name.lower() == (stem + u".pcp").lower() and
            os.path.isfile(os.path.join(work, name)) and
            not os.path.islink(os.path.join(work, name)))]
    extra = [name for name in entries if name.lower() != expected.lower()]
    if extra:
        raise IOError(tr(u"Ожидался один файл {}; дополнительные или неверные имена: {}",
                         u"Expected one file {}; extra or incorrect names: {}")
                      .format(expected, u", ".join(sorted(extra))))
    if len(entries) != 1 or not valid_name(entries[0]):
        raise IOError(tr(u"Не создан единственный файл с именем {}.",
                         u"Exactly one file named {} was not created.").format(expected))
    name = entries[0]
    path = os.path.join(work, name)
    if not os.path.isfile(path) or os.path.islink(path):
        raise IOError(tr(u"Результат не является обычным файлом: {}.",
                         u"Output is not a regular file: {}.").format(name))
    snapshot = _snapshot(path)
    if not snapshot[0]:
        raise IOError(tr(u"Пустой файл: {}.", u"Empty file: {}.").format(name))
    if format_name == "PDF":
        details, warnings, unchecked = _pdf_check(path)
    else:
        details, warnings, unchecked = (inspector or DwgInspector()).check(path)
    if _snapshot(path) != snapshot:
        raise IOError(tr(u"Файл изменился во время проверки: {}.",
                         u"File changed during verification: {}.").format(name))
    return CheckedFile(name, snapshot, details, warnings, unchecked)
