# -*- coding: utf-8 -*-
"""按已确认的像素间距、方向及显示变换绘制方向和标尺。"""

from math import isfinite

from PySide6.QtCore import QRectF, Qt, Signal

from ._image_geometry import draw_compass, ruler_size
from ._layer import Layer
from ._render.view import label


class OrientationLayer(Layer):
    """接管影像视口默认方向和标尺。拆除后恢复宿主默认显示。"""

    orientation_changed = Signal(object)

    def __init__(self, view=None, *, directions=True, ruler=True, length=None, badges=False):
        super().__init__()
        self._directions, self._ruler = bool(directions), bool(ruler)
        self._badges = bool(badges)
        self._title = ""
        self.set_length(length)
        if view is not None:
            view.add_layer(self)

    def _attach(self, view):
        if getattr(view, "_axis", False) is not None:
            raise ValueError("orientation.host")
        super()._attach(view)
        self._connect(view.view_changed, self._sync)
        view._axis = self

    def _detach(self, view):
        view._axis = None
        super()._detach(view)

    def set_caption(self, title):
        """设定比较视图左上角标题，右上角显示相对缩放。空标题关闭两者。"""
        self._title = str(title)
        self._refresh()

    def set_length(self, length=None):
        """给定固定的物理标尺长度，或用 None 随视口选择合适的刻度。"""
        if length is not None and (not isfinite(length) or length <= 0):
            raise ValueError("orientation.length")
        self._length = length
        self._sync()

    def set_parts(self, *, directions=True, ruler=True):
        """独立控制方向文字和标尺。未知标定或方向时自动省略。"""
        self._directions, self._ruler = bool(directions), bool(ruler)
        self._sync()

    def state(self):
        """返回同一帧的方向、标定状态、单位、标尺长度与屏幕长度。"""
        view = self.parent()
        if view is None:
            return None
        if hasattr(view, "active_plane"):
            from ._mpr_scene import compass
            part = view._part(view.active_plane)
            if not part:
                return None
            marks, ratio = compass(view._grid, part, view._text)
            rect = part.rect
            frame = view.volume
        else:
            marks, ratio = view._orientation()
            rect = view.image_rect()
            frame = view.frame
        span = ruler_size(ratio, min(94, rect.width()*.19), self._length)
        return dict(ref=frame.ref if frame else None, marks=marks,
                    valid=ratio is not None, units_per_pixel=ratio,
                    unit=frame.geometry.unit if frame and ratio else "",
                    length=span[0] if span else None, pixels=span[1] if span else None,
                    directions_visible=bool(self.visible and self._directions and marks and
                                            rect.width() >= 90 and rect.height() >= 90),
                    ruler_visible=bool(self.visible and self._ruler and span and
                                       span[1] <= rect.width()*.46 and rect.width() >= 180
                                       and rect.height() >= 122))

    def set_visible(self, enabled):
        """切换本层方向、标尺和标题。"""
        super().set_visible(enabled)
        self._sync()

    def _sync(self, *_):
        if self.parent():
            self.orientation_changed.emit(self.state())
            self._refresh()

    def _slice(self, p, part, state):
        if self.visible:
            draw_compass(p, part.rect, state, self.parent().volume.geometry.unit, badges=self._badges,
                         show=(self._directions, self._ruler), fixed=self._length)

    def _draw(self, p, rect):
        view = self.parent()
        if not self.visible or not view.frame:
            return
        draw_compass(p, rect, view._orientation(), view.frame.geometry.unit, badges=self._badges,
                     show=(self._directions, self._ruler), fixed=self._length)
        if self._title and rect.width() > 168:
            r = QRectF(rect.x()+12, rect.y()+6, rect.width()*.5-38, 24)
            label(p, r, self._title, "medical.bright", "sm", weight="semibold",
                  align=Qt.AlignLeft | Qt.AlignVCenter)
            r.moveRight(rect.right()-12)
            label(p, r, f"{view.view_state()['zoom']*100:.0f}%", "medical.caption", "sm",
                  align=Qt.AlignRight | Qt.AlignVCenter)
