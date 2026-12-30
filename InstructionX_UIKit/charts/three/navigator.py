# -*- coding: utf-8 -*-
"""独立的三维视角导航器。端点按钮与绘制使用同一套正交投影。"""

from math import hypot, radians
import numpy as np

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from ...theme import T, ThemeManager
from ..axes import chart_font
from .camera import ChartCamera, FACES, Gesture, opposite


def handle_key(camera, event):
    """仅由拥有焦点的视口或导航器分发，宿主快捷键优先。"""
    key = event.key()
    mods = event.modifiers()
    if key == Qt.Key_Home or (key in (Qt.Key_Period, Qt.Key_Comma) and mods & Qt.KeypadModifier):
        camera.reset()
        return True
    if mods & Qt.KeypadModifier:
        if key == Qt.Key_5:
            if not event.isAutoRepeat():
                camera.switch_projection()
            return True
        face = {Qt.Key_1: "-Y", Qt.Key_3: "+X", Qt.Key_7: "+Z"}.get(key)
        if face:
            camera.align(opposite(face) if mods & Qt.ControlModifier else face, flip=False)
            return True
    step = radians(1 if mods & Qt.ShiftModifier else 15)
    if key in (Qt.Key_Left, Qt.Key_Right):
        rev = -1 if np.cos(camera.pose.tilt) < 0 else 1
        camera._orbit(camera.pose, {"yaw": camera.pose.yaw + rev * (
            step if key == Qt.Key_Left else -step)}, camera._anchor)
        return True
    if key in (Qt.Key_Down, Qt.Key_Up):
        camera._orbit(camera.pose, {"tilt": camera.pose.tilt + (
            step if key == Qt.Key_Down else -step)}, camera._anchor)
        return True
    return False


def positions(pose):
    """按深度排序，仅移动端点的显示位置，保留真实方向。"""
    basis = pose.basis()
    items = []
    for face in FACES:
        v = basis[:, "XYZ".index(face[-1])] * (1 if face[0] == "+" else -1)
        if v[2] <= -1 + 1.e-8:
            continue
        items.append([float(v[2]), face, QPointF(*v[:2]) * 47])
    items.sort()
    for _ in range(4):
        for i, a in enumerate(items):
            for b in items[i+1:]:
                d = a[2] - b[2]
                length = hypot(d.x(), d.y())
                if length >= 26.5:
                    continue
                n = d / length if length > .01 else QPointF(0., 1.)
                for item, sign in ((a, 1), (b, -1)):
                    item[2] += n * ((26.5 - length) * .5 * sign)
                    size = hypot(item[2].x(), item[2].y())
                    if size > 50:
                        item[2] *= 50 / size
    return items


class _Handle(QAbstractButton):
    def __init__(self, owner, face):
        super().__init__(owner)
        self.face = face
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(self._activate)

    def _activate(self):
        self.parentWidget().activate(self.face)

    def mousePressEvent(self, e):
        owner = self.parentWidget()
        if e.button() == Qt.RightButton:
            owner.cancel()
        elif e.button() == Qt.LeftButton:
            self.setFocus(Qt.MouseFocusReason)
            self.setDown(True)
            owner.begin(e.position() + QPointF(self.pos()), self.face)

    def mouseMoveEvent(self, e):
        self.parentWidget().move_gesture(e.position() + QPointF(self.pos()))

    def mouseReleaseEvent(self, e):
        self.setDown(False)
        self.parentWidget().finish(e.position() + QPointF(self.pos()))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Enter, Qt.Key_Return):
            self.click()
        elif event.key() == Qt.Key_Escape:
            self.parentWidget().cancel()
        else:
            super().keyPressEvent(event)

    def focusOutEvent(self, event):
        self.parentWidget().cancel()
        super().focusOutEvent(event)

    def paintEvent(self, event):
        owner = self.parentWidget()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        focus = self.hasFocus() or self.underMouse() or self.isDown()
        if self.face:
            color = owner.axis_color(self.face)
            selected = self.face == owner.camera.pose.face()
            solid = self.face[0] == "+" or selected
            p.setBrush(color if solid else QColor(T("color.bg.elevated")))
            p.setPen(QPen(color, 1.6))
            p.drawEllipse(r)
            if selected or focus:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(T("color.text.primary")), 1.2))
                p.drawEllipse(r.adjusted(-1.5, -1.5, 1.5, 1.5))
            text = T("color.bg.base") if solid else T("color.text.primary")
        else:
            p.setPen(QPen(QColor(T("color.primary" if focus else "color.border.strong")), 1.))
            p.setBrush(QColor(T("color.bg.elevated")))
            p.drawRoundedRect(r, 6, 6)
            text = T("color.text.primary")
        p.setPen(QColor(text))
        p.setFont(chart_font(T("font.xs")))
        p.drawText(r, Qt.AlignCenter, self.text())
        p.end()


class ChartViewNavigator(QWidget):
    """无需单独图形设备。可绑定任意 ChartCamera，相机回写不触发用户意图。"""

    action = Signal(object)

    def __init__(self, parent=None, *, camera=None, labels=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents)
        self._own = ChartCamera(self)
        self.camera = None
        self._gesture = None
        self._press_face = None
        self._preferred = 128
        self._projection = True
        self._buttons = {f: _Handle(self, f) for f in FACES}
        self._toggle = _Handle(self, None)
        self._labels = dict(labels or {})
        self._positions = []
        self._center = QPointF()
        self.bind_camera(camera)
        ThemeManager.instance().theme_changed.connect(self._theme)

    def set_labels(self, labels):
        self._labels = dict(labels or {})
        self._reposition()

    def configure(self, *, size=128, show_projection=True, labels=None):
        self._preferred = max(96, min(260, int(size)))
        self._projection = bool(show_projection)
        if labels is not None:
            self._labels = dict(labels)
        self.updateGeometry()
        self._reposition()

    def sizeHint(self):
        s = self._preferred
        return QSize(s, s + (28 if self._projection else 0))

    def minimumSizeHint(self):
        return QSize(96, 124 if self._projection else 96)

    def bind_camera(self, camera):
        if camera is not None and not isinstance(camera, ChartCamera):
            raise TypeError("camera 需要 ChartCamera")
        if self.camera is not None:
            self.cancel()
            self.camera.changed.disconnect(self._reposition)
        self.camera = self._own if camera is None else camera
        self.camera.changed.connect(self._reposition)
        self._reposition()

    @staticmethod
    def axis_color(face):
        return QColor(T({"X": "color.danger", "Y": "color.success", "Z": "color.primary"}[face[-1]]))

    def _theme(self, *_):
        self.update()
        for button in (*self._buttons.values(), self._toggle):
            button.update()

    def _reposition(self, *_):
        side = max(1., min(self.width(), self.height() - (28 if self._projection else 0)))
        factor = side / 132.
        self._center = QPointF(self.width() * .5, side * .5)
        self._positions = positions(self.camera.pose)
        diameter = max(20, min(36, round(26 * factor)))
        current = self.camera.pose.face()
        for f, button in self._buttons.items():
            button.setVisible(f != (opposite(current) if current else None))
        for depth, face, v in self._positions:
            button = self._buttons[face]
            c = self._center + v * factor
            button.setGeometry(round(c.x()-diameter/2), round(c.y()-diameter/2), diameter, diameter)
            button.setText(self._labels.get(face, face.replace("+", "").replace("-", "−")))
            target = opposite(face) if current == face else face
            button.setAccessibleName(self._labels.get("align" + target, target))
            button.raise_()
            button.update()
        mode = self.camera.pose.projection
        other = "orthographic" if mode == "perspective" else "perspective"
        self._toggle.setGeometry(0, round(side), self.width(), 28)
        self._toggle.setVisible(self._projection)
        self._toggle.setText(self._labels.get(mode, mode.title()))
        self._toggle.setAccessibleName(self._labels.get("switch" + other, other.title()))
        self.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._reposition()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for _, face, _ in self._positions:
            target = QPointF(self._buttons[face].geometry().center())
            p.setPen(QPen(self.axis_color(face), 1.6, Qt.DashLine if face[0] == "-" else Qt.SolidLine))
            p.drawLine(self._center, target)
        p.end()

    def activate(self, face):
        if face is None:
            self.camera.switch_projection()
            self.action.emit({"action": "projection", "value": self.camera.pose.projection})
        else:
            self.camera.align(face)
            self._buttons[self.camera.pose.face()].setFocus(Qt.OtherFocusReason)
            self.action.emit({"action": "align", "value": self.camera.pose.face()})

    def begin(self, point, face="", pointer=None):
        if self._gesture is None:
            self._gesture = Gesture(self.camera.pose, point, pointer=pointer,
                                    anchor=self.camera._anchor)
            self._press_face = face

    def move_gesture(self, point):
        if self._gesture is not None and self._press_face is not None:
            if self._gesture.drag(self.camera, point):
                self.action.emit({"action": "orbit", "value": self.camera.snapshot()})

    def finish(self, point):
        if self._gesture is None:
            return
        self.move_gesture(point)
        gesture, self._gesture = self._gesture, None
        if gesture and not gesture.dragged and self._press_face != "":
            self.activate(self._press_face)

    def cancel(self):
        gesture, self._gesture = self._gesture, None
        if gesture:
            for button in (*self._buttons.values(), self._toggle):
                button.setDown(False)
            gesture.cancel(self.camera)
            self.action.emit({"action": "cancel"})

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.cancel()
        elif e.button() in (Qt.LeftButton, Qt.MiddleButton):
            self.begin(e.position())

    def mouseMoveEvent(self, e):
        self.move_gesture(e.position())

    def mouseReleaseEvent(self, e):
        self.finish(e.position())

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.cancel()
        elif not handle_key(self.camera, e):
            super().keyPressEvent(e)

    def event(self, e):
        kind = e.type()
        if kind in (QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd):
            for point in e.points():
                if kind == QEvent.TouchBegin:
                    child = self.childAt(point.position().toPoint())
                    self.begin(point.position(), getattr(child, "face", ""), point.id())
                elif self._gesture and point.id() == self._gesture.pointer:
                    if kind == QEvent.TouchUpdate:
                        self.move_gesture(point.position())
                    else:
                        self.finish(point.position())
            e.accept()
            return True
        if kind in (QEvent.TouchCancel, QEvent.WindowDeactivate, QEvent.UngrabMouse,
                    QEvent.Hide, QEvent.FocusOut) and getattr(self, "_gesture", None):
            self.cancel()
        return super().event(e)
