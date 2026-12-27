# -*- coding: utf-8 -*-
"""跨组件密度应用器。

``DensityManager`` 只调整调用方提供的 QWidget 树的视觉密度和点击区域，
不创建数据、不改变业务状态。普通桌面控件沿用现有 ``sm/md/lg`` 组件尺寸，
Touch 档额外把交互目标提升到 44px。
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QWidget
from shiboken6 import isValid

from .theme import set_property
from .tokens import DENSITY_PROFILES, DensitySpec

__all__ = ["DensityManager"]


class DensityManager(QObject):
    """把统一的 Compact、Standard、Touch 档位应用到宿主 QWidget 树。"""

    density_changed = Signal(str)

    def __init__(self, root: QWidget, parent: QObject | None = None) -> None:
        if not isinstance(root, QWidget):
            raise TypeError("DensityManager 的 root 必须是 QWidget")
        super().__init__(parent or root)
        self._root = root
        self._density = "standard"

    @property
    def root(self) -> QWidget:
        """返回被管理的根控件。"""
        return self._root

    @property
    def density(self) -> str:
        """返回当前密度名。"""
        return self._density

    @property
    def spec(self) -> DensitySpec:
        """返回当前密度规格。"""
        return DENSITY_PROFILES[self._density]

    def set_density(self, density: str) -> None:
        """切换密度并更新当前根控件及其后代。"""
        density = self._validate_density(density)
        if density == self._density and self._root.property("density") == density:
            return
        self._density = density
        self._apply_current()
        self.density_changed.emit(density)

    def apply(self, density: str | None = None) -> None:
        """按当前或指定密度重新扫描根控件树。"""
        if density is not None:
            name = self._validate_density(density)
            if name != self._density or self._root.property("density") != name:
                self.set_density(name)
                return
        self._apply_current()

    def _apply_current(self) -> None:
        spec = DENSITY_PROFILES[self._density]
        # 分页等复合控件会在换档时重建子项，必须在父级换档后再读取后代。
        pending = [self._root]
        while pending:
            widget = pending.pop()
            if not isValid(widget):
                continue
            self._apply_widget(widget, spec)
            pending.extend(widget.findChildren(
                QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly,
            ))

    @staticmethod
    def _validate_density(density: str) -> str:
        value = str(density).strip().lower()
        if value not in DENSITY_PROFILES:
            raise ValueError(
                f"未知密度: {value!r}，应为 {tuple(DENSITY_PROFILES)}"
            )
        return value

    def _apply_widget(self, widget: QWidget, spec: DensitySpec) -> None:
        from .components import Avatar, NavMenu, Pagination, ProgressBar, Spinner, Steps
        from .components._mixin import SizeMixin

        # 只在触控覆盖期间由控件自身保存尺寸，移除控件不会被管理器保活。
        # 离开触控档要先恢复约束，再由目标档位重算固定宽高。
        original = getattr(widget, "_uik_touch_constraints", None)
        if original is not None:
            widget.setMinimumSize(original[0])
            widget.setMaximumSize(original[1])
            del widget._uik_touch_constraints
        previous = widget.property("density")
        set_property(widget, "density", spec.name)
        if isinstance(widget, NavMenu) and previous != spec.name:
            widget._reload_style()
        if isinstance(widget, (SizeMixin, Avatar, Pagination, ProgressBar, Spinner, Steps)):
            widget.set_size(spec.size)
            if spec.name == "touch" and isinstance(widget, SizeMixin):
                widget._uik_touch_constraints = (
                    widget.minimumSize(), widget.maximumSize(),
                )
                widget.setMinimumSize(
                    max(widget.minimumWidth(), spec.hit_target),
                    max(widget.minimumHeight(), spec.hit_target),
                )
                widget.setMaximumSize(
                    max(widget.maximumWidth(), spec.hit_target),
                    max(widget.maximumHeight(), spec.hit_target),
                )
        if isinstance(widget, QAbstractItemView):
            set_row_height = getattr(widget, "set_row_height", None)
            if callable(set_row_height):
                set_row_height(spec.row_height)
                return
            vertical_header = getattr(widget, "verticalHeader", None)
            header = vertical_header() if callable(vertical_header) else None
            if header is not None:
                header.setDefaultSectionSize(spec.row_height)
