# -*- coding: utf-8 -*-
"""WPF list drags local to one window. Subclasses resolve each drop to a callback and arguments."""
from System.Windows import (DataObject, DragDrop, DragDropEffects, LogicalTreeHelper,
                            SystemParameters)
from System.Windows.Controls import ListBoxItem
from System.Windows.Input import MouseButtonState
from System.Windows.Media import Visual, VisualTreeHelper


def _container(listbox, source):
    """Строка ListBox (ListBoxItem), над которой элемент source, или None — пустое место списка."""
    el = source
    while el is not None and el is not listbox:
        if isinstance(el, ListBoxItem):
            return el
        try:
            el = VisualTreeHelper.GetParent(el) if isinstance(el, Visual) else LogicalTreeHelper.GetParent(el)
        except Exception:
            return None
    return None


def _index(listbox, item):
    return listbox.ItemContainerGenerator.IndexFromContainer(item) if item is not None else -1


class ListDragDrop(object):
    def __init__(self):
        self.start = self.source = None

    def _target(self, control):
        control.DragOver += self.on_drag_over
        control.Drop += self.on_drop

    def _source(self, listbox, kind):
        def down(sender, e):
            item = _container(listbox, e.OriginalSource)
            self.start = (listbox, kind, _index(listbox, item), e.GetPosition(listbox)) if item else None

        def move(sender, e):
            if self.start is None or e.LeftButton != MouseButtonState.Pressed:
                return
            box, kind_, index, point = self.start
            if box is not listbox or index < 0:
                return
            pos = e.GetPosition(listbox)
            if (abs(pos.X - point.X) < SystemParameters.MinimumHorizontalDragDistance
                    and abs(pos.Y - point.Y) < SystemParameters.MinimumVerticalDragDistance):
                return
            self.start = None
            self.source = (kind_, index)
            try:
                DragDrop.DoDragDrop(listbox, DataObject(self.FORMAT, kind_), DragDropEffects.Move)
            finally:
                self.source = None

        listbox.PreviewMouseLeftButtonDown += down
        listbox.PreviewMouseMove += move

    def on_drag_over(self, sender, e):
        # DragDropEffects.None нельзя написать в Python 2 — None там ключевое слово
        e.Effects = DragDropEffects.Move if self._action(sender, e) else getattr(DragDropEffects, "None")
        e.Handled = True

    def on_drop(self, sender, e):
        action = self._action(sender, e)
        e.Handled = True
        if action:
            fn, args = action
            fn(*args)
