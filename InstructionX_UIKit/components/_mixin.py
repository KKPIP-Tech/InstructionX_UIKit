# -*- coding: utf-8 -*-
"""组件私有共享混入（不进组件包 ``__init__`` 导出）。

``SizeMixin`` 统一输入组件的 ``set_size`` / ``size_name``
逻辑：尺寸档校验（``ValueError``）、动态属性 ``size``（映射
``uiksize``）设置与尺寸名查询；尺寸相关的附加动作（固定几何、图标
边长、文本边距等）由子类覆写 ``_apply_size`` 钩子实现。

``QWIDGETSIZE_MAX`` 集中于此，供需要「恢复默认最大尺寸」的控件使用，
替代魔法数 16777215。
"""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter

from ..i18n import tr
from ..theme import T, _INPUT_HEIGHTS, set_property
from ..tokens import DENSITY_PROFILES

__all__ = []  # 私有模块：不导出任何符号

#: Qt 的控件尺寸上限哨兵值 QWIDGETSIZE_MAX（(1<<24)-1）。PySide6 未把
#: 该 C++ 宏导出到 Python，这里按 Qt 源码值定义同名常量以替代魔法数。
QWIDGETSIZE_MAX = 16777215


def _draw_button_focus(widget) -> None:
    """填充色与焦点色接近时，在 QSS 焦点边框内侧加一条对比线。"""
    if not (widget.hasFocus() and widget.isEnabled()
            and widget.property("variant") in ("primary", "danger")):
        return
    frame = QRectF(widget.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
    radius = (frame.height() / 2 if widget.property("shape") in ("round", "circle")
              else max(0.0, float(T("radius.md")) - 1.5))
    with QPainter(widget) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QColor(T("color.on.primary")))
        painter.drawRoundedRect(frame, radius, radius)


class SizeMixin:
    """尺寸档共享逻辑。

    约定:
        子类定义类属性 ``_SIZES``（合法尺寸档元组）与 ``_size_label``
        （对应的组件名称键，用于生成尺寸校验提示）。

    参数:
        size: ``_SIZES`` 中的尺寸档名，非法值抛 ``ValueError``。
    """

    _SIZES = ("sm", "md", "lg")
    _size_label = "control.widget"

    def set_size(self, size: str) -> None:
        """设置尺寸档（合法取值见子类 ``_SIZES``）。"""
        if size not in self._SIZES:
            raise ValueError(tr(self, "control.invalid_size",
                                control=tr(self, self._size_label), size=repr(size)))
        set_property(self, "size", size)
        self._apply_size(size)

    def _apply_size(self, size: str) -> None:
        """动态属性设置后的附加动作钩子（子类按需覆写）。"""

    def _control_height(self, size: str) -> int:
        """供带实例样式或内部点击目标的控件计算实际高度。"""
        touch = DENSITY_PROFILES["touch"]
        if size == touch.size and self.property("density") == touch.name:
            return touch.control_height
        return _INPUT_HEIGHTS[size]

    def size_name(self) -> str:
        """当前尺寸档名。"""
        return self.property("uiksize") or "md"
