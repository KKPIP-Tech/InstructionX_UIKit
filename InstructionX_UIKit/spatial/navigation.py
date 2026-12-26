# -*- coding: utf-8 -*-
"""Qt 鼠标和触控适配。一次手势只使用按下快照，直接消费释放坐标。"""

from __future__ import annotations

from dataclasses import dataclass
import math

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtGui import QEventPoint
from PySide6.QtWidgets import QWidget

from .camera import Camera


@dataclass(slots=True)
class Drag:
    camera: Camera
    start: tuple[float, float]
    action: str
    button: object
    moved: bool = False
    spread: float = 0.
    previous: object = None
    staged: bool = False


class Navigation:
    def _init_navigation(self):
        self._drag = None
        self._gain = 1
        self._reverse_wheel = False
        self._touch_start = None
        self._touch_ids = ()
        self._hover_point = self._hover_hit = None
        self._hover_timer = QTimer(self)
        self._hover_timer.setSingleShot(True)
        self._hover_timer.setTimerType(Qt.PreciseTimer)
        self._hover_timer.timeout.connect(self._preview_measurement)
        self.setAttribute(Qt.WA_AcceptTouchEvents)

    def set_navigation(self, *, sensitivity=1, reverse_wheel=False):
        """灵敏度为 0、1 或 2，分别对应慢、标准、快。"""
        if type(sensitivity) is not int or sensitivity not in (0, 1, 2):
            raise ValueError("sensitivity")
        self._gain = sensitivity
        self._reverse_wheel = bool(reverse_wheel)

    def _hide_preview(self):
        self._hover_timer.stop()
        self._hover_point = None
        if self._hover_hit is not None:
            self._hover_hit = None
            self._refresh()

    def _preview_measurement(self):
        pos = self._hover_point
        self._hover_point = None
        if pos is None or self._drag or not self._active or self._anchor is None:
            return
        if self._tool == "ground":
            point = self.camera.ground(*pos, self._plane_z)
            if point is not None and not self._depth_visible(point):
                point = None
        else:
            hit = self.pick(*pos)
            point = hit.point if hit and not hit.approximate else None
        if self._hover_hit != point:
            self._hover_hit = point
            self._refresh()

    def _cancel_navigation(self, restore=False):
        drag, self._drag = self._drag, None
        saved, self._touch_start = self._touch_start, None
        self._touch_ids = ()
        if drag is not None:
            if QWidget.mouseGrabber() is self:
                self.releaseMouse()
            if restore:
                if drag.action == "target" and drag.staged:
                    self.undo_draft()
                else:
                    self.set_camera(saved or drag.camera)
            return True
        return False

    def _move_navigation(self, point, spread=0.):
        drag = self._drag
        if drag is None:
            return
        x, y = drag.start
        dx, dy = point[0]-x, point[1]-y
        threshold = 4 if drag.button is None else (0 if drag.button == Qt.MiddleButton else 2)
        if not drag.moved and math.hypot(dx, dy) <= threshold:
            return
        drag.moved = True
        start = drag.camera
        if drag.action == "target":
            self._move_target(drag, point)
            return
        if drag.action == "pinch":
            factor = max(1., spread)/drag.spread
            cam = start.zoom_at(factor, x, y).pan(dx, dy)
        elif drag.action == "pan":
            cam = start.pan(dx, dy)
        elif drag.action == "zoom":
            cam = start.drag_zoom(dy, x, y)
        else:
            cam = start.orbit(dx, dy, self._gain)
        if cam.camera == 2:
            cam = cam.follow((*self.camera.robot_xy, self.camera.robot_z))
        self.set_camera(cam)

    def mousePressEvent(self, event):
        if self._drag is not None:
            event.accept()
            return
        button, mods = event.button(), event.modifiers()
        if button not in (Qt.LeftButton, Qt.MiddleButton, Qt.RightButton):
            return super().mousePressEvent(event)
        self._hide_preview()
        self.setFocus(Qt.MouseFocusReason)
        action = "rotate"
        if button == Qt.RightButton or mods & Qt.ShiftModifier:
            action = "pan"
        elif button == Qt.MiddleButton and mods & Qt.ControlModifier:
            action = "zoom"
        elif button == Qt.LeftButton and self._tool == "target" and self._pending is None:
            action = "target"
        self._drag = Drag(self.camera, event.position().toTuple(), action, button, previous=self._draft)
        # Qt 原生按下时自动捕获鼠标，直到最后一个按键释放。
        event.accept()

    def mouseMoveEvent(self, event):
        if self._drag is None:
            if self._anchor is not None:
                self._hover_point = event.position().toTuple()
                if not self._hover_timer.isActive():
                    self._hover_timer.start(16)
            return super().mouseMoveEvent(event)
        if self._drag.button is not None:
            if event.buttons() & self._drag.button:
                self._move_navigation(event.position().toTuple())
            else:
                self._cancel_navigation()
        event.accept()

    def mouseReleaseEvent(self, event):
        drag = self._drag
        if drag is None:
            return super().mouseReleaseEvent(event)
        if drag.button == event.button():
            pos = event.position().toTuple()
            self._move_navigation(pos)
            self._cancel_navigation()
            if not drag.moved and drag.action in ("rotate", "target"):
                self._click(pos, drag.button == Qt.MiddleButton)
        event.accept()

    def wheelEvent(self, event):
        if self._drag is None:
            delta = event.pixelDelta().y() or event.angleDelta().y() * (100./120)
            if delta:
                # Qt 已对自然滚动应用方向，仅按本组件的反向设置再调整一次。
                self.set_camera(self.camera.wheel(-delta, *event.position().toTuple(),
                                ctrl=bool(event.modifiers() & Qt.ControlModifier),
                                reverse=self._reverse_wheel))
        event.accept()

    def keyPressEvent(self, event):
        k = event.key()
        if k == Qt.Key_Escape:
            if not self._cancel_navigation(restore=True):
                self._cancel_tool()
        elif self._drag is not None:
            event.accept()
            return
        elif k in (Qt.Key_Enter, Qt.Key_Return) and self._tool == "target":
            if not event.isAutoRepeat():
                self.submit_intent()
        elif k == Qt.Key_Z and event.modifiers() & Qt.ControlModifier and self._tool == "target":
            self.undo_draft()
        elif k == Qt.Key_C:
            self.set_camera(self.camera.with_pin(None))
        elif k == Qt.Key_R:
            self.set_camera("orbit")
        elif k == Qt.Key_F:
            self.set_camera("follow")
        elif k == Qt.Key_Period:
            self.focus_selection()
        elif k == Qt.Key_M:
            self.set_tool("measure")
        elif k in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Space):
            self.playback_requested.emit({Qt.Key_Left: "previous", Qt.Key_Right: "next",
                                          Qt.Key_Space: "toggle"}[k])
        elif k in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus):
            self.set_camera(self.camera.zoom_at(1/1.2 if k == Qt.Key_Minus else 1.2,
                                                self.width()/2, self.height()/2))
        else:
            return super().keyPressEvent(event)
        event.accept()

    def _touch(self, points, end=False, *, rebase=False):
        """第二个触点加入和退出时重建基准，避免捏合结束产生选择。"""
        drag = self._drag
        if drag is not None and drag.button is not None:
            return
        if not points:
            self._cancel_navigation()
            return
        if end:
            if drag is not None:
                if drag.action == "pinch":
                    if len(points) >= 2:
                        self._touch(points)
                else:
                    self._move_navigation(points[0])
                    if not drag.moved:
                        self._click(points[0], False)
            self._cancel_navigation()
            return
        if drag is None:
            self.setFocus(Qt.MouseFocusReason)
            self._touch_start = self.camera
        if len(points) > 1:
            a, b = points[:2]
            mid = ((a[0]+b[0])*.5, (a[1]+b[1])*.5)
            distance = max(1., math.dist(a, b))
            if rebase or drag is None or drag.action != "pinch":
                self._drag = Drag(self.camera, mid, "pinch", None, True, distance)
            else:
                self._move_navigation(mid, distance)
        elif rebase or drag is None or drag.action == "pinch":
            mode = "target" if self._tool == "target" and not drag else "rotate"
            self._drag = Drag(self.camera, points[0], mode, None, drag is not None, previous=self._draft)
        else:
            self._move_navigation(points[0])

    def _touch_event(self, event):
        """按触点编号保留双指基准。先消费旧手势终点，再以仍按住的触点重新起算。"""
        if self._drag is not None and self._drag.button is not None:
            return
        previous = self._touch_ids
        if not previous and event.type() != QEvent.TouchBegin:
            return
        points = {pt.id(): pt.position().toTuple() for pt in event.points()}
        down = {pt.id() for pt in event.points() if pt.state() != QEventPoint.State.Released}
        # 第三个触点不抢占原来的双指，Qt 改变列表顺序也不会替换手势。
        keep = tuple(k for k in previous if k in down)
        current = (keep + tuple(sorted(down.difference(keep))))[:2]
        last = [points[k] for k in previous if k in points]
        if not current or event.type() == QEvent.TouchEnd:
            self._touch(last, end=True)
            return
        if len(previous) == 2 and previous != current and len(last) == 2:
            self._touch(last)
        self._touch_ids = current
        self._touch([points[k] for k in current], rebase=bool(previous and previous != current))

    def _navigation_event(self, event):
        kind = event.type()
        if kind in (QEvent.FocusOut, QEvent.WindowDeactivate, QEvent.EnabledChange) and hasattr(self, "_grant"):
            self.revoke_intents()
        if kind in (QEvent.Leave, QEvent.FocusOut, QEvent.Hide):
            self._hide_preview()
        if kind in (QEvent.UngrabMouse, QEvent.WindowDeactivate, QEvent.FocusOut,
                    QEvent.EnabledChange, QEvent.TouchCancel, QEvent.Hide):
            self._cancel_navigation()
        if kind in (QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd):
            self._touch_event(event)
            event.accept()
            return True
        return False
