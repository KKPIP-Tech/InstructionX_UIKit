# -*- coding: utf-8 -*-
"""同一世界路径的原切面编辑、弧长展开、横断面与反定位。"""

from dataclasses import replace
from math import isfinite

import numpy as np
from PySide6.QtCore import Qt, Signal

from .arch import ArchPath
from ._curved_scene import ArchScene
from ._render.controls import ActionView
from ._render.curved import slab
from ._render.sections import Grid
from .models import readonly
from .source import MedicalError


class CurvedReformatView(ArchScene, ActionView):
    """从已核验的规则体和路径构建三视区。医学参数完全由宿主指定。"""

    _preferred = "rhi"
    path_changed = Signal(object)
    position_changed = Signal(object)
    locate_requested = Signal(object)
    location_rejected = Signal(str)

    def __init__(self, parent=None, *, backend="auto"):
        super().__init__(parent, backend=backend)
        self._reset()

    def _reset(self):
        self._scene = self._grid = self._path = self._initial = None
        self._drawn = -1
        self._button_clear()
        self._mode = "unfold"
        self._fault = self._title = ""
        self._selected = self._control = 0
        self._s = self._height_at = self._offset = 0.

    def _button_clear(self):
        self._buttons.clear()
        self._focus = self._press = self._hover = self._drag = None

    @property
    def path(self):
        """当前有效的不可变路径。"""
        return self._path

    @property
    def volume(self):
        """所用的已校准体，空态返回 None。"""
        return self._grid.volume if self._grid else None

    def clear(self):
        """丢弃当前引用、选区、拖动与设备画面。"""
        self._reset()
        self._refresh()

    def set_document(self, volume, path, *, fractions, visible, height, span, thickness,
                     projection, window, title="", selected=0, linear=True, invert=False):
        """传入递增弧长比例、可见截面数、展开高度、截面宽度、厚度、投影和窗。"""
        self._reset()
        try:
            grid = Grid(volume)
            if not isinstance(path, ArchPath) or path.ref != volume.ref:
                raise MedicalError("arch.binding")
            self._validate_points(grid, path)
            f = readonly(fractions, dtype=float, ndim=1)
            if (not 1 <= f.size <= 4096 or not np.isfinite(f).all() or f[0] < 0 or f[-1] > 1
                    or (np.diff(f) <= 0).any() or type(visible) is not int or not 1 <= visible <= 16
                    or type(selected) is not int or not 0 <= selected < f.size):
                raise MedicalError("arch.sections")
            if not all(isfinite(x) and 0 < x <= grid.diameter*2 for x in (height, span)):
                raise MedicalError("arch.extent")
            self._set_window(*window)
            self._sampling = slab(grid, thickness, projection)
        except (ValueError, TypeError, OverflowError):
            self._reject("arch.invalid")
            raise
        self._grid, self._initial, self._path = grid, path, path
        self._fractions, self._visible = f, min(visible, len(f))
        self._height, self._span = float(height), float(span)
        self._thickness, self._projection = float(thickness), projection
        self._default = selected
        self._linear, self._invert = bool(linear), bool(invert)
        self._title = str(title)
        self._select(selected)

    @staticmethod
    def _validate_points(grid, path):
        index = grid.index(path.points)
        if np.any(index < -1.e-6) or np.any(index > grid.shape-1.+1.e-6):
            raise MedicalError("arch.outside")

    def _set_window(self, center, width):
        if not isfinite(center) or not isfinite(width) or width <= 0:
            raise MedicalError("arch.window")
        self._center, self._width = float(center), float(width)

    def set_window(self, center, width, *, invert=False):
        """调整投影后的灰阶映射，不改变原始值。"""
        self._set_window(center, width)
        self._invert = bool(invert)
        self._refresh()

    def set_projection(self, mode, thickness):
        """按原空间单位设置中心面、均值、最大或最小值采样厚度。"""
        if self._grid:
            self._sampling = slab(self._grid, thickness, mode)
            self._thickness, self._projection = float(thickness), mode
            self._refresh()

    def set_mode(self, value):
        """edit、unfold 或 sections 分别强调路径、展开、断面区。"""
        if value not in ("edit","unfold","sections"):
            raise ValueError("arch.mode")
        self._mode = value
        self._drag = None
        self._refresh()

    def set_path(self, path):
        """仅接收当前来源更新的修订。保留所选截面的弧长比例。"""
        if (not self._path or not isinstance(path, ArchPath) or self._path.ref != path.ref
                or self._path.revision >= path.revision):
            return False
        self._validate_points(self._grid, path)
        self._path = path
        self._control = min(self._control, len(path.points)-1)
        self._select(self._selected, edit=True)
        return True

    def reset_view(self):
        """回到最初的截面和显示模式。可写时同时以新修订恢复路径。"""
        if self._path:
            self.set_mode("unfold")
            changed = not self._readonly and self._path is not self._initial
            if changed:
                self._path = replace(self._initial, revision=self._path.revision+1)
                self._control = 0
            self._select(self._default, edit=changed)

    def _reject(self, code):
        self._fault = code
        self._refresh()
        self.location_rejected.emit(code)
        return False

    def position(self):
        """返回来源、修订、零基截面、弧长、竖向高度、横向偏移、世界和连续体素坐标。"""
        if not self._path or self._fault:
            return None
        world = self._path.world(self._s, self._height_at, self._offset)
        index = self._grid.index(world)
        return dict(ref=self._path.ref, revision=self._path.revision, section=self._selected,
                    distance=self._s, elevation=self._height_at, offset=self._offset,
                    world=tuple(map(float, world)), index=tuple(map(float, index)),
                    voxel=tuple(map(int, np.floor(index+.5))))

    def _set_location(self, s, height, offset, *, edit=False):
        try:
            world = self._path.world(s, height, offset)
            uv = self._grid.texture(world)
            if ((uv < 0).any() or (uv >= 1.).any()
                    or abs(height) > self._height*.5+self._path._tol
                    or abs(offset) > self._span*.5+self._path._tol):
                return self._reject("arch.outside")
            if abs(offset) > self._path._tol:
                self._path.locate(world, max_offset=self._span*.5)
        except MedicalError as exc:
            return self._reject(exc.code)
        self._s, self._height_at, self._offset = map(float, (s, height, offset))
        self._selected = int(np.abs(self._fractions*self._path.length-s).argmin())
        self._fault = ""
        self._refresh()
        state = self.position()
        if edit:
            self.path_changed.emit(dict(state, path=self._path))
        if state == self.position():
            self.position_changed.emit(state)
        return True

    def _select(self, index, *, edit=False):
        return self._set_location(self._fractions[index]*self._path.length, 0., 0., edit=edit)

    def select_section(self, index):
        """按零基序号联动三视区。"""
        if not self._path or type(index) is not int or not 0 <= index < len(self._fractions):
            return False
        return self._select(index)

    def locate_world(self, world, *, ref, revision):
        """按当前参考与修订反定位，拒绝过期结果和多解。"""
        if not self._path or ref != self._path.ref or revision != self._path.revision:
            return False
        try:
            point = self._path.locate(world, max_offset=self._span*.5)
        except MedicalError as exc:
            return self._reject(exc.code)
        return self._set_location(*point)

    def request_location(self):
        """把当前有效位置交给宿主；厚层投影回报中心面，不推断极值所在深度。"""
        pos = self.position()
        if pos:
            self.locate_requested.emit(pos)
        return pos

    def _action(self, key):
        if key == "reset":
            self.reset_view()
        elif key == "locate":
            self.request_location()
        else:
            self.set_mode(key)

    def _move_control(self, world):
        if self._readonly:
            return False
        try:
            return self.set_path(self._path.moved(self._control, world))
        except MedicalError as exc:
            return self._reject(exc.code)

    def _pick(self, point, *, start=False):
        strip, original, *sections = self._layer().parts
        if self._drag == "point":
            return self._move_control(original.world(point))
        if self._drag == "slider" or start and self._track.adjusted(-8,-10,8,10).contains(point):
            self._drag = "slider"
            t = (point.x()-self._track.left())/self._track.width()
            return self._select(int(np.abs(self._fractions-t).argmin()))
        if self._drag == "strip" or start and strip.rect.contains(point):
            self._drag = "strip"
            r = strip.rect
            f = np.clip((point.x()-r.left())/r.width(), 0., 1.)
            h = np.clip((r.center().y()-point.y())/r.height(), -.5, .5)
            return self._set_location(f*self._path.length, h*self._height, 0.)
        if not start:
            return False
        if original.rect.contains(point):
            if self._mode == "edit" and not self._readonly:
                distances = [(original.screen(p)-point).manhattanLength() for p in self._path.points]
                self._control = int(np.argmin(distances))
                if distances[self._control] <= 14:
                    self._drag = "point"
                    self._refresh()
                    return True
            centers, _ = self._path.sample(self._fractions*self._path.length)
            delta = centers-original.world(point)
            return self._select(int(np.sum(delta**2, axis=1).argmin()))
        for plane in sections:
            if plane.rect.contains(point):
                r = plane.rect
                height = (r.center().y()-point.y())/r.height()*self._height
                offset = (point.x()-r.center().x())/r.width()*self._span
                return self._set_location(self._fractions[plane.name]*self._path.length, height, offset)
            if plane.rect.adjusted(0,0,0,20).contains(point):
                return self._select(plane.name)
        return False

    def mousePressEvent(self, event):
        if (event.button() == Qt.LeftButton and self._path and not self._hit(event.position())
                and self._layer() and self._pick(event.position(), start=True)):
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag and self._path and self._layer():
            self._pick(event.position())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag and event.button() == Qt.LeftButton:
            self._drag = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _step(self, step):
        self._select(min(len(self._fractions)-1, max(0, self._selected+step)))

    def wheelEvent(self, event):
        dy = event.angleDelta().y()
        if self._path and dy:
            self._step(-1 if dy > 0 else 1)
            event.accept()
            return
        super().wheelEvent(event)

    def keyPressEvent(self, event):
        k = event.key()
        delta = {Qt.Key_Left: (-1,0), Qt.Key_Right: (1,0), Qt.Key_Up: (0,-1), Qt.Key_Down: (0,1)}
        if not self._path:
            return super().keyPressEvent(event)
        if k in delta and self._mode == "edit" and not self._readonly:
            if event.modifiers() & Qt.ControlModifier and self._layer():
                plane = self._layer().parts[1]
                n = self._control
                u,v = delta[k]
                dp = u*plane.u/np.linalg.norm(plane.u) + v*plane.v/np.linalg.norm(plane.v)
                self._move_control(self._path.points[n]+dp*self._grid.minimum)
            else:
                self._control = (self._control+sum(delta[k])) % len(self._path.points)
                self._refresh()
        elif k in delta:
            self._step(sum(delta[k]))
        elif k in (Qt.Key_Home, Qt.Key_End):
            self._select(0 if k == Qt.Key_Home else len(self._fractions)-1)
        elif k == Qt.Key_Escape:
            self.set_mode("unfold")
            self._select(self._selected)
        elif k in (Qt.Key_Return, Qt.Key_Enter) and self._focus is None:
            self.request_location()
        else:
            return super().keyPressEvent(event)
        event.accept()
