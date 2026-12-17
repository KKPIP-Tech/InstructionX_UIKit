# -*- coding: utf-8 -*-
"""跨组件密度应用器。

``DensityManager`` 只调整调用方提供的 QWidget 树的视觉密度和点击区域，
不创建数据、不改变业务状态。普通桌面控件沿用现有 ``sm/md/lg`` 组件尺寸，
Touch 档额外把交互目标提升到 44px。
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QAbstractItemView, QWidget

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
        self._original_constraints: dict[
            QWidget, tuple[int, int, int, int]
        ] = {}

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
        if density == self._density and self._root.property("uikdensity") == density:
            return
        self._density = density
        self._apply_current()
        self.density_changed.emit(density)

    def apply(self, density: str | None = None) -> None:
        """按当前或指定密度重新扫描根控件树。"""
        if density is not None:
            self._density = self._validate_density(density)
        self._apply_current()

    def _apply_current(self) -> None:
        spec = DENSITY_PROFILES[self._density]
        for widget in (self._root, *self._root.findChildren(QWidget)):
            self._apply_widget(widget, spec)

    @staticmethod
    def _validate_density(density: str) -> str:
        value = str(density).strip().lower()
        if value not in DENSITY_PROFILES:
            raise ValueError(
                f"未知密度: {value!r}，应为 {tuple(DENSITY_PROFILES)}"
            )
        return value

    def _apply_widget(self, widget: QWidget, spec: DensitySpec) -> None:
        if widget not in self._original_constraints:
            self._original_constraints[widget] = (
                widget.minimumWidth(),
                widget.minimumHeight(),
                widget.maximumWidth(),
                widget.maximumHeight(),
            )
        set_property(widget, "density", spec.name)
        set_size = getattr(widget, "set_size", None)
        if callable(set_size):
            set_size(spec.size)
            if spec.name == "touch":
                widget.setMinimumSize(
                    max(widget.minimumWidth(), spec.hit_target),
                    max(widget.minimumHeight(), spec.hit_target),
                )
                widget.setMaximumSize(
                    max(widget.maximumWidth(), spec.hit_target),
                    max(widget.maximumHeight(), spec.hit_target),
                )
            else:
                minimum_width, minimum_height, maximum_width, maximum_height = (
                    self._original_constraints[widget]
                )
                widget.setMinimumSize(minimum_width, minimum_height)
                widget.setMaximumSize(maximum_width, maximum_height)
        if isinstance(widget, QAbstractItemView):
            vertical_header = getattr(widget, "verticalHeader", None)
            header = vertical_header() if callable(vertical_header) else None
            if header is not None:
                header.setDefaultSectionSize(spec.row_height)
