# -*- coding: utf-8 -*-
"""跨组件焦点顺序和焦点变化通知。"""

from __future__ import annotations

from collections.abc import Iterable

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QApplication, QWidget

__all__ = ["FocusManager"]


class FocusManager(QObject):
    """为宿主提供确定的 QWidget 焦点顺序。

    管理器只保存调用方传入的控件引用，不创建页面，也不解释业务状态。
    ``set_focus_order`` 会同步 Qt 的 Tab 顺序，``focus_next`` 和
    ``focus_previous`` 可用于命令、菜单或自定义键盘导航。
    """

    focus_changed = Signal(object)
    order_changed = Signal(object)

    def __init__(self, root: QWidget, parent: QObject | None = None) -> None:
        if not isinstance(root, QWidget):
            raise TypeError("root 必须是 QWidget")
        super().__init__(parent or root)
        self._root = root
        self._order: tuple[QWidget, ...] = ()
        self._application = QApplication.instance()
        if self._application is not None:
            self._application.focusChanged.connect(self._on_focus_changed)

    @property
    def root(self) -> QWidget:
        """返回焦点管理的根控件。"""
        return self._root

    @property
    def focus_order(self) -> tuple[QWidget, ...]:
        """返回当前焦点顺序快照。"""
        return self._order

    @property
    def current_widget(self) -> QWidget | None:
        """返回当前顺序中拥有焦点的控件。"""
        return self._match_widget(
            self._application.focusWidget() if self._application is not None else None
        )

    def set_focus_order(self, widgets: Iterable[QWidget]) -> tuple[QWidget, ...]:
        """设置顺序并同步相邻控件的 Qt Tab 顺序。"""
        if isinstance(widgets, (str, bytes, bytearray)):
            raise TypeError("widgets 必须是 QWidget 序列")
        try:
            values = tuple(widgets)
        except TypeError as exc:
            raise TypeError("widgets 必须是可迭代对象") from exc
        if any(not isinstance(widget, QWidget) for widget in values):
            raise TypeError("focus_order 中的成员必须是 QWidget")
        if len(set(values)) != len(values):
            raise ValueError("focus_order 不允许重复控件")
        self._order = values
        for first, second in zip(values, values[1:]):
            QWidget.setTabOrder(first, second)
        self.order_changed.emit(self._order)
        self.focus_changed.emit(self.current_widget)
        return self._order

    def clear(self) -> None:
        """清空焦点顺序。"""
        self._order = ()
        self.order_changed.emit(self._order)
        self.focus_changed.emit(None)

    def focus(self, index: int) -> bool:
        """聚焦指定顺序项。"""
        try:
            widget = self._order[int(index)]
        except (IndexError, TypeError, ValueError):
            return False
        if not self._is_focusable(widget):
            return False
        widget.setFocus(Qt.FocusReason.TabFocusReason)
        return True

    def focus_next(self, *, wrap: bool = True) -> bool:
        """聚焦下一个可用控件。"""
        return self._focus_relative(1, wrap=wrap)

    def focus_previous(self, *, wrap: bool = True) -> bool:
        """聚焦上一个可用控件。"""
        return self._focus_relative(-1, wrap=wrap)

    def close(self) -> None:
        """解除应用级焦点监听。"""
        if self._application is not None:
            try:
                self._application.focusChanged.disconnect(self._on_focus_changed)
            except (RuntimeError, TypeError):
                pass
        self._application = None
        self._order = ()

    def _focus_relative(self, step: int, *, wrap: bool) -> bool:
        if not self._order or step not in (-1, 1):
            return False
        current = self.current_widget
        start = self._order.index(current) if current in self._order else (
            0 if step > 0 else len(self._order) - 1
        )
        indices = range(start + step, len(self._order), step) if step > 0 else range(
            start + step, -1, step
        )
        for index in indices:
            if self._focusable_at(index):
                return self.focus(index)
        if wrap:
            indices = range(0, len(self._order)) if step > 0 else range(
                len(self._order) - 1, -1, -1
            )
            for index in indices:
                if self._focusable_at(index):
                    return self.focus(index)
        return False

    def _focusable_at(self, index: int) -> bool:
        return 0 <= index < len(self._order) and self._is_focusable(
            self._order[index]
        )

    @staticmethod
    def _is_focusable(widget: QWidget) -> bool:
        return (
            widget.isEnabled()
            and widget.isVisible()
            and widget.focusPolicy() != Qt.FocusPolicy.NoFocus
        )

    def _match_widget(self, widget: QWidget | None) -> QWidget | None:
        if widget is None:
            return None
        for candidate in self._order:
            if widget is candidate or candidate.isAncestorOf(widget):
                return candidate
        return None

    def _on_focus_changed(
        self,
        _old: QWidget | None,
        new: QWidget | None,
    ) -> None:
        self.focus_changed.emit(self._match_widget(new))
