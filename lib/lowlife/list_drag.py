# -*- coding: utf-8 -*-
"""WPF list drags local to one window. Subclasses resolve each drop to a callback and arguments."""
from System.Windows import (DataObject, DragDrop, DragDropEffects, LogicalTreeHelper,
                            SystemParameters)
from System.Windows.Controls import ListBoxItem
from System.Windows.Input import MouseButtonState
from System.Windows.Media import Visual, VisualTreeHelper


def _container(listbox, source, item_type=ListBoxItem):
    """Find the item under the pointer, including clicks on nested icons and text."""
    el = source
    while el is not None and el is not listbox:
        if isinstance(el, item_type):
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

    def _source(self, listbox, kind, item_type=ListBoxItem):
        def down(sender, e):
            item = _container(listbox, e.OriginalSource, item_type)
            self.start = None
            if item is not None:
                index = (_index(listbox, item) if item_type is ListBoxItem
                         else listbox.Children.IndexOf(item))
                self.start = (listbox, kind, index, e.GetPosition(listbox))

        def up(sender, e):
            self.start = None

        def move(sender, e):
            if e.LeftButton != MouseButtonState.Pressed:
                self.start = None
            if self.start is None:
                return
            box, kind_, index, point = self.start
            if box is not listbox or index < 0:
                return
            pos = e.GetPosition(listbox)
            if (abs(pos.X - point.X) < SystemParameters.MinimumHorizontalDragDistance
                    and abs(pos.Y - point.Y) < SystemParameters.MinimumVerticalDragDistance):
                return
            self.start = None
            if item_type is not ListBoxItem:
                # ButtonBase captured the press. Cancel its click even if the drag is aborted.
                listbox.Children[index].ReleaseMouseCapture()
                e.Handled = True
            self.source = (kind_, index)
            try:
                DragDrop.DoDragDrop(listbox, DataObject(self.FORMAT, kind_), DragDropEffects.Move)
            finally:
                self.source = None

        listbox.PreviewMouseLeftButtonDown += down
        listbox.PreviewMouseLeftButtonUp += up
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
