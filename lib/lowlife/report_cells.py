# -*- coding: utf-8 -*-
"""Plain text for Markdown tables in the pyRevit output window."""


def table_cell(value):
    return (u" ".join((value or u"\u2014").splitlines()).replace(u"|", u"/")
            .replace(u"<", u"&lt;").replace(u">", u"&gt;"))
