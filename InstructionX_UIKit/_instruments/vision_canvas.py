# -*- coding: utf-8 -*-
"""外部投影视景与大屏标注的局部 Canvas 后端。键盘和读屏仍归原仪表。"""

from PySide6.QtCanvasPainter import QCanvasLinearGradient, QCanvasPainterWidget, QCanvasPath
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QRegion
from shiboken6 import isValid

from .drawing import ink
from .panel_canvas import _DialPainter
from .viewport import SurfaceUpdate, report_failure


class SceneSurface(QCanvasPainterWidget):
    """使用所在窗口的图形设备绘制已通过配准的外部图面。"""

    failed = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self._failed = False
        self.painted_scene = None
        self._sync = SurfaceUpdate(self)
        self.renderFailed.connect(self._fail)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setSharedPainter(True)
        self.setFillColor(ink("bg.base"))

    def graphicsResourcesInvalidated(self):
        super().graphicsResourcesInvalidated()
        self.painted_scene = None
        self._sync.painted = self._sync.pending = None
        self._sync.submitted = False

    def _fail(self, reason=None):
        report_failure(self, "vision_unavailable", reason)

    def showEvent(self, event):
        super().showEvent(event)
        self._sync.attach()

    def hideEvent(self, event):
        if (sync := getattr(self, "_sync", None)) is not None and isValid(sync):
            sync.detach()
        self.painted_scene = None
        super().hideEvent(event)

    def paint(self, painter):
        if self._failed:
            return
        owner = self.parentWidget()
        scene = owner._projected_scene()
        self.painted_scene = None
        painter.save()
        try:
            if scene is not None:
                area = QRectF(owner.rect()).adjusted(2, 2, -2, -2)
                face = owner._layout_scene()[0]
                if not owner._frame_in_foreground(face):
                    painter.setClipRect(area.intersected(face))
                painter.translate(face.topLeft())
                painter.setFillStyle(QColor(scene.background))
                painter.fillRect(0, 0, face.width(), face.height())
                painter.scale(face.width()/scene.size[0], face.height()/scene.size[1])
                previous = None
                for points, fill, opacity in scene.polygons:
                    if points is not previous:
                        path = QCanvasPath(len(points)+1)
                        path.moveTo(*points[0])
                        for x, y in points[1:]:
                            path.lineTo(x, y)
                        path.closePath()
                        previous = points
                    if isinstance(fill, str):
                        brush = QColor(fill)
                    else:
                        start, end, c0, c1 = fill
                        brush = QCanvasLinearGradient(*start, *end)
                        brush.setColorAt(0, QColor(c0))
                        brush.setColorAt(1, QColor(c1))
                    painter.setFillStyle(brush)
                    painter.setGlobalAlpha(opacity)
                    painter.fill(path)
                tint = owner._scene_tint()
                if tint is not None:
                    painter.setGlobalAlpha(1.)
                    painter.setFillStyle(tint)
                    painter.fillRect(0, 0, *scene.size)
                if owner._foreground.isHidden():
                    # 切回设备表面的原始坐标。同一帧直接叠加读数、俯仰梯与投影指引。
                    painter.resetClipping()
                    painter.resetTransform()
                    painter.setGlobalAlpha(1.)
                    marks = _DialPainter(self, painter)
                    try:
                        owner._paint_foreground(marks, QRegion(owner.rect()))
                        marks.flush()
                    finally:
                        for _ in marks.stack:
                            painter.restore()
                self.painted_scene = scene
            self._sync.painted = (self.size(), self.devicePixelRatioF())
        except Exception as error:
            self._fail(error)
        finally:
            painter.restore()
