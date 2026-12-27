# -*- coding: utf-8 -*-
"""投照片定位网格，原始方向跟随影像，位置标识与影像身份分离。"""

from dataclasses import replace

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal

from ._film_scene import FilmScene
from ._render.controls import ActionView
from .films import DentalFilm
from .source import MedicalError


class DentalFilmGrid(FilmScene, ActionView):
    """宿主提交已授权的原片和牙位。仅当前页与右侧所选片参与设备提交。"""

    _preferred = "rhi"
    slot_activated = Signal(object)
    slots_changed = Signal(object)
    tooth_selected = Signal(object)
    measurement_changed = Signal(object)
    region_selected = Signal(object)
    view_changed = Signal(object)

    def __init__(self, parent=None, *, backend="auto", columns=4, linked=True, capacity=256):
        super().__init__(parent, backend=backend)
        if columns not in (2, 4) or type(capacity) is not int or not 1 <= capacity <= 4096:
            raise ValueError("film.layout")
        self._capacity = capacity
        self._columns, self._sync = columns, bool(linked)
        self._tool = "measure"
        self._films = {}
        self._mode = "intraoral"
        self.clear()

    def minimumSizeHint(self):
        return QSize(320, 382)

    @property
    def current(self):
        """选中片位的原片、方向、牙位与标定。"""
        return self._films.get(self._current)

    @property
    def page_count(self):
        """当前排列的可用页数。"""
        return (len(self._keys)+self._per_page-1)//self._per_page

    @property
    def _per_page(self):
        return self._columns*2 if self._mode == "intraoral" else 4

    def _visible(self):
        start = self._page*self._per_page
        return tuple(self._films[k] for k in self._keys[start:start+self._per_page])

    def films(self):
        """按片位原始顺序返回不可变记录。"""
        return tuple(self._films.values())

    def state(self):
        """报告当前选择、缩放、排列、工具和页码。页码从零起算。"""
        return dict(key=self._current, ref=self.current.frame.ref if self.current and self.current.frame else None,
                    tooth=self._tooth, teeth=self.current.teeth if self.current else (), region=self._region,
                    page=self._page, count=self.page_count, columns=self._columns, linked=self._sync,
                    mode=self._mode, zoom=self._zooms.get(self._current, 1.), tool=self._tool,
                    rotation=self.current.rotation if self.current else 0,
                    mirror=self.current.mirror if self.current else False)

    def set_document(self, films, *, selected=None):
        """替换所有片位，拒绝重复片位、重复的帧引用和超出容量的输入。"""
        data, refs = {}, set()
        for film in films if films is not None else ():
            if (not isinstance(film, DentalFilm) or film.key in data or len(data) >= self._capacity
                    or film.frame and film.frame.ref in refs):
                raise MedicalError("film.entries")
            data[film.key] = film
            if film.frame:
                refs.add(film.frame.ref)
        if selected is not None and selected not in data:
            raise MedicalError("film.key")
        self._menu.close()
        self._choices = self._press = self._hover = self._focus = None
        self._buttons.clear()
        self._films = data
        self._images, self._windows = {}, {}
        self._zooms = dict.fromkeys(data, 1.)
        self._mode = "intraoral"
        self._current = self._drag = self._drop = self._measure = self._tooth = self._region = None
        self._regions = False
        self._pan = QPointF()
        self._page = 0
        self._keys = ()
        if data:
            self._focus_slot(selected if selected is not None else next(iter(data)))
        self._layout()
        self.setAccessibleDescription(self._summary())
        self._refresh()

    def clear(self):
        """清空片位、选择、局部标记和已解码图像缓存。"""
        self.set_document(())

    def _summary(self):
        if not self.current:
            return self._text("filmEmpty")
        return self._text("filmSlot", slot=self._current)+"  "+" ".join(self.current.teeth)

    def _focus_slot(self, key):
        item = self._films[key]
        if self._mode != item.mode or not self._keys:
            self._mode = item.mode
            self._keys = tuple(k for k, f in self._films.items() if f.mode == item.mode)
        self._page = self._keys.index(key)//self._per_page
        self._current = key
        self._tooth = item.teeth[0] if item.teeth else None
        self._measure = self._region = self._drag = self._drop = None
        self._pan = QPointF()

    def select(self, key, *, activate=True):
        """按片位键定位到正确页并发出原片标识。可静默同步外部选择。"""
        if key not in self._films:
            raise MedicalError("film.key")
        if key != self._current:
            self._focus_slot(key)
            self._layout()
            self._refresh()
        self.setAccessibleDescription(self._summary())
        if activate:
            self.slot_activated.emit(self.state())

    def set_mode(self, mode):
        """切换 intraoral 或 panoramic。无该种片位时返回 False。"""
        if mode not in ("intraoral", "panoramic"):
            raise MedicalError("film.mode")
        if self._mode != mode:
            key = next((k for k, film in self._films.items() if film.mode == mode), None)
            if key is None:
                return False
            self.select(key)
        return bool(self._keys)

    def set_layout(self, columns):
        """以每行两片或四片排列口内片。"""
        if type(columns) is not int or columns not in (2, 4):
            raise MedicalError("film.layout")
        self._columns = columns
        self._page = self._keys.index(self._current)//self._per_page if self._keys else 0
        self._changed()

    def set_page(self, page):
        """按零基页码切换并选中页内首个片位。"""
        if type(page) is not int or not 0 <= page < self.page_count:
            raise MedicalError("film.page")
        if self._page != page:
            self.select(self._keys[page*self._per_page])

    def select_tooth(self, code):
        """按 FDI 编号定位，当前原片含此牙时保持当前选区。"""
        code = str(code)
        target = self.current if self.current and code in self.current.teeth else next(
            (film for film in self._films.values() if code in film.teeth), None)
        if not target:
            return False
        if target != self.current:
            self.select(target.key, activate=False)
        self._tooth = code
        self._refresh()
        self.tooth_selected.emit(self.state())
        return True

    def swap(self, first, second):
        """对调两个同类片位的内容。方向、选区和牙位跟随原始引用。"""
        if self._readonly or first == second:
            return False
        if first not in self._films or second not in self._films or self._films[first].mode != self._films[second].mode:
            raise MedicalError("film.slot")
        a, b = self._films[first], self._films[second]
        self._films[first], self._films[second] = b.at(first), a.at(second)
        self._zooms[first], self._zooms[second] = self._zooms[second], self._zooms[first]
        self._windows.clear()
        if self._current in (first, second):
            self._current = second if self._current == first else first
            self._page = self._keys.index(self._current)//self._per_page
        self._changed()
        self.setAccessibleDescription(self._summary())
        self.slots_changed.emit(dict(self.state(), first=first, second=second,
                                    refs=tuple(f.frame.ref if f.frame else None for f in (b, a))))
        return True

    def _changed(self):
        self._layout()
        self._refresh()
        self.view_changed.emit(self.state())

    def set_linked(self, enabled):
        """启用联动后，同种片位共享相对适配倍率，原始方向互不改写。"""
        self._sync = bool(enabled)
        self.set_zoom(self._zooms.get(self._current, 1.))

    def set_zoom(self, zoom):
        """调整所选片位的适配倍率。"""
        if not .1 <= zoom <= 64:
            raise MedicalError("film.zoom")
        if self.current:
            old = self._zooms[self._current]
            for key in self._keys if self._sync else (self._current,):
                self._zooms[key] = float(zoom)
            self._pan = self._pan*(zoom/old)
        self._changed()

    def set_orientation(self, rotation, mirror=False):
        """调整当前原片方向，不更改原始像素、牙位编码或测距点。"""
        if self.current:
            self._films[self._current] = replace(self.current, rotation=rotation, mirror=bool(mirror))
            self._pan = QPointF()
            self._changed()

    def fit(self):
        """将当前片或联动组恢复为适配视口。"""
        self._pan = QPointF()
        self.set_zoom(1.)

    def set_tool(self, tool):
        """复核区左键选择 measure、region 或 pan。"""
        if tool not in ("measure", "region", "pan"):
            raise MedicalError("film.tool")
        self._tool = tool
        self._regions = tool == "region"
        self._drag = self._drop = None
        self._changed()

    def measure(self, start, end):
        """在零基原图坐标上计算距离。缺失患者平面校准时只返回像素距离。"""
        if not self.current:
            raise MedicalError("film.empty")
        value, unit, calibration = self.current.distance(start, end)
        return dict(key=self._current, ref=self.current.frame.ref, start=tuple(start), end=tuple(end),
                    value=value, unit=unit, calibration=calibration)

    def slot_rect(self, key):
        """返回可见片位的逻辑矩形，其他页为空矩形。"""
        self._layout()
        return QRectF(self._tiles[key][1]) if key in self._tiles else QRectF()

    def image_to_view(self, x, y):
        """当前原片零基像素坐标投影到复核区。"""
        self._layout()
        return self._full.map(QPointF(x, y)) if self._full is not None else None

    def view_to_image(self, pos):
        """在当前复核区命中原片，拒绝图像外点击。"""
        self._layout()
        if self._full is None or not self._detail.contains(pos):
            return None
        pt = self._full.inverted()[0].map(QPointF(pos))
        h, w = self.current.frame.pixels.shape[:2]
        return pt if -.5 <= pt.x() < w-.5 and -.5 <= pt.y() < h-.5 else None

    def _action(self, key):
        if isinstance(key, tuple):
            {"page": self.set_page, "grid": self.set_layout, "tooth": self.select_tooth}[key[0]](key[1])
        elif key in ("intraoral", "panoramic"):
            self.set_mode(key)
        elif key == "mode":
            self._choice(key, [(mode, self._text("filmPan" if mode == "panoramic" else "filmMode"))
                               for mode in dict.fromkeys(f.mode for f in self._films.values())],
                         self._mode, self.set_mode)
        elif key == "columns":
            self._choice(key, [(2, "2 × 2"), (4, "4 × 2")], self._columns, self.set_layout)
        elif key == "sync":
            self.set_linked(not self._sync)
        elif key == "fit":
            self.fit()
        elif key == "tool":
            self._choice(key, [(k, self._text(t)) for k, t in (
                ("measure", "filmDistance"), ("pan", "filmPanTool"), ("region", "filmArea"))],
                         self._tool, self.set_tool)
        elif key == "rotate" and self.current:
            self.set_orientation(self.current.rotation+90, self.current.mirror)
        elif key == "mirror" and self.current:
            self.set_orientation(self.current.rotation, not self.current.mirror)
        elif key == "teeth" and self.current:
            self._choice(key, [(t, t) for t in self.current.teeth], self._tooth, self.select_tooth)
        elif key == "page":
            self._choice(key, [(i, str(i+1)) for i in range(self.page_count)], self._page, self.set_page)
        elif key in ("prev", "next") and self._keys:
            self.set_page(max(0, min(self.page_count-1, self._page+(1 if key == "next" else -1))))

    def _at(self, pos):
        return next((key for key, (_, box, _) in self._tiles.items() if box.contains(pos)), None)

    def _pick(self, pt):
        candidates = [i for i, r in enumerate(self.current.regions) if QRectF(*r).contains(pt)]
        self._region = min(candidates, key=lambda i: self.current.regions[i][2]*self.current.regions[i][3],
                           default=None)
        self._refresh()
        self.region_selected.emit(self.state())

    def mousePressEvent(self, event):
        self._layout()
        p = event.position()
        self.setFocus(Qt.MouseFocusReason)
        if self._hit(p):
            return super().mousePressEvent(event)
        if event.button() == Qt.LeftButton and (key := self._at(p)):
            self._drag = ("swap", key, p)
            return
        if self.current and self.current.frame and self._detail.contains(p):
            if event.button() == Qt.MiddleButton or self._tool == "pan":
                self._drag = ("pan", self._pan, p)
                return
            if event.button() == Qt.LeftButton and (pt := self.view_to_image(p)) is not None:
                if self._tool == "region":
                    self._pick(pt)
                elif not self._readonly:
                    self._measure = pt.toTuple(), pt.toTuple()
                    self._drag = ("measure", self._current, p)
                    self._refresh()
                return
        super().mousePressEvent(event)

    def _move(self, p):
        tool, key, start = self._drag
        if tool == "swap" and not self._readonly:
            self._drop = self._at(p)
        elif tool == "pan":
            self._pan = key+p-start
        elif tool == "measure" and not self._readonly:
            if (pt := self.view_to_image(p)) is not None:
                self._measure = self._measure[0], pt.toTuple()
        self._refresh()

    def mouseMoveEvent(self, event):
        if self._drag:
            self._move(event.position())
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if not self._drag:
            return super().mouseReleaseEvent(event)
        p = event.position()
        tool, key, start = self._drag
        self._move(p)
        self._drag = self._drop = None
        if tool == "swap":
            dst = self._at(p)
            if dst == key:
                self.select(key)
            elif dst and not self._readonly:
                self.swap(key, dst)
        elif tool == "measure" and not self._readonly and self._measure:
            self.measurement_changed.emit(self.measure(*self._measure))
        self._refresh()

    def wheelEvent(self, event):
        self._layout()
        p = event.position()
        delta = event.angleDelta().y() or event.pixelDelta().y()
        if self.current and delta and self._zone.contains(p):
            key = self._at(p)
            if key and key != self._current:
                self.select(key)
            if not self.current:
                return
            initial = self._zooms[self._current]
            final = min(64., max(.1, initial*2**max(-6, min(6, delta/600))))
            if self._detail.contains(p):
                delta = p-self._detail.center()
                self._pan = self._pan+delta*(initial/final-1)
            self.set_zoom(final)
            event.accept()
            return
        event.ignore()

    def keyPressEvent(self, event):
        key = event.key()
        if not self.current:
            return super().keyPressEvent(event)
        cols = self._columns if self._mode == "intraoral" else 2
        moves = {Qt.Key_Left: -1, Qt.Key_Right: 1, Qt.Key_Down: cols, Qt.Key_Up: -cols,
                 Qt.Key_PageDown: self._per_page, Qt.Key_PageUp: -self._per_page}
        if key in moves:
            self._focus = None
            n = max(0, min(len(self._keys)-1, self._keys.index(self._current)+moves[key]))
            self.select(self._keys[n])
        elif key in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus):
            self.set_zoom(min(64., max(.1, self._zooms[self._current]*(.8 if key == Qt.Key_Minus else 1.25))))
        elif key in (Qt.Key_Return, Qt.Key_Enter) and self._focus not in self._buttons:
            self.select(self._current)
        elif key == Qt.Key_Escape:
            self._measure = self._region = self._drag = self._drop = None
            self._refresh()
        elif key in (Qt.Key_0, Qt.Key_R, Qt.Key_H):
            self._action({Qt.Key_0: "fit", Qt.Key_R: "rotate", Qt.Key_H: "mirror"}[key])
        else:
            super().keyPressEvent(event)

    def leaveEvent(self, event):
        self._drop = None
        super().leaveEvent(event)

    def hideEvent(self, event):
        self._drag = self._drop = self._press = None
        super().hideEvent(event)
