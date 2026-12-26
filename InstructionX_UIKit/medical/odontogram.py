# -*- coding: utf-8 -*-
"""按患者侧别与原始编码选择牙位和牙面。"""

from PySide6.QtCore import QRectF, Qt, Signal

from ._render.controls import ActionView
from ._teeth import Tooth, SETS, arrangement, surfaces
from ._tooth_scene import ToothScene
from .models import DocumentRef
from .source import MedicalError
from ..theme import T


class Odontogram(ToothScene, ActionView):
    """Canvas 牙位图。映射和镜像独立，可显示同一位置的两套牙列。"""

    teeth_selected = Signal(object)
    view_changed = Signal(object)

    def __init__(self, parent=None, *, backend="auto", dentition="mixed", mirrored=False, roots=True):
        super().__init__(parent, backend=backend)
        if dentition not in SETS:
            raise MedicalError("teeth.dentition")
        self._dentition = dentition
        self._mirror, self._roots = bool(mirrored), bool(roots)
        self._box = self._original = self._drawer = self._second = False
        self._ref = self._start = self._drag = self._current_fdi = self._hovered = None
        self._data, self._selected, self._cells, self._areas = {}, {}, {}, {}
        self._palette = {}
        self._mouse_mods = Qt.NoModifier

    @property
    def reference(self):
        """当前装入的来源和版本。"""
        return self._ref

    def set_document(self, ref, teeth=(), *, system="FDI", palette=None):
        """显式切源。牙位可用编号或含 code、system、fdi、state、label、areas、role 的映射。"""
        if ref is not None and not isinstance(ref, DocumentRef):
            raise MedicalError("teeth.ref")
        data = {}
        for row in teeth:
            item = Tooth.parse(row, system)
            if item.fdi in data or ref is None:
                raise MedicalError("teeth.duplicate")
            data[item.fdi] = item
        if len({(t.system, t.code) for t in data.values()}) != len(data):
            raise MedicalError("teeth.duplicate")
        colors = dict(palette or {})
        for role in (*colors.values(), *(v for t in data.values() for v in (t.role, *t.areas.values()))):
            if role:
                try:
                    if not isinstance(role, str) or not isinstance(T("color."+role), str):
                        raise TypeError("color")
                except (KeyError, TypeError):
                    raise MedicalError("teeth.color") from None
        self._ref, self._data, self._palette = ref, data, colors
        self._current_fdi = self._drag = self._start = self._hovered = None
        self._focus = self._press = self._hover = None
        self._cells.clear()
        self._areas.clear()
        self._buttons.clear()
        self._selected.clear()
        self._second = self._drawer = False
        self._notify()

    def update_teeth(self, ref, teeth, *, system="FDI", palette=None):
        """安装同源的新全量修订。拒绝旧版本与切源后迟到的更新。"""
        if (not isinstance(ref, DocumentRef) or not self._ref or ref.token != self._ref.token
                or ref.key != self._ref.key or ref.revision <= self._ref.revision):
            return False
        self.set_document(ref, teeth, system=system, palette=self._palette if palette is None else palette)
        return True

    def view_state(self):
        """当前牙列、显示编号、镜像与根部显示设置。"""
        return dict(dentition=self._dentition, mirrored=self._mirror, roots=self._roots,
                    numbering="source" if self._original else "FDI", marquee=self._box)

    def set_view(self, *, dentition=None, mirrored=None, roots=None, numbering=None, marquee=None):
        """切换牙列或患者视向。numbering 可为 FDI 或 source，选择保留原始编号。"""
        if dentition is not None and dentition not in SETS or numbering not in (None, "source", "FDI"):
            raise MedicalError("teeth.view")
        if dentition is not None:
            self._dentition = dentition
        if mirrored is not None:
            self._mirror = bool(mirrored)
        if roots is not None:
            self._roots = bool(roots)
        if numbering is not None:
            self._original = numbering == "source"
        if marquee is not None:
            self._box = bool(marquee)
        self._start = self._drag = self._hovered = None
        self._cells.clear()
        self._areas.clear()
        self._refresh()
        self.view_changed.emit(self.view_state())

    def selection(self):
        """返回来源修订、原始牙位、编号体系、FDI 映射与已选牙面。"""
        return dict(ref=self._ref, teeth=tuple(self._data[k].selected(v) for k, v in self._selected.items()),
                    active=self._current_fdi)

    def set_selection(self, values):
        """宿主按 FDI 字符串到牙面键序列设置选择。传空映射清除。"""
        result = {}
        for code, names in values.items():
            fdi = str(code)
            chosen = frozenset(names)
            if fdi not in self._data or not chosen <= set(surfaces(fdi)):
                raise MedicalError("teeth.selection")
            if chosen and self._data[fdi].state in ("missing", "unerupted", "unknown"):
                raise MedicalError("teeth.unavailable")
            result[fdi] = chosen
        self._selected = result
        self._current_fdi = next(reversed(result), None)
        self._notify()

    def set_read_only(self, value):
        """禁止用户修改选择。镜像、显示编号和牙列仍可切换。"""
        super().set_read_only(value)
        self._start = self._drag = None

    def _notify(self):
        self._areas.pop("focus", None)
        self._access()
        self._refresh()
        self.teeth_selected.emit(self.selection())

    def leaveEvent(self, event):
        self._hovered = None
        self._refresh()
        super().leaveEvent(event)

    def _rows(self):
        return arrangement(self._data, self._dentition, self._mirror)

    def _choose(self, code, *, face=None, append=False):
        if self._readonly or code not in self._data:
            return
        chosen = self._selected.copy() if append or face is not None else {}
        if face is not None and self._data[code].state not in ("unknown", "missing", "unerupted"):
            chosen[code] = chosen.get(code, frozenset()) ^ {face}
        elif append and code in chosen:
            del chosen[code]
        else:
            chosen[code] = self._selected.get(code, frozenset())
        self._selected = chosen
        self._current_fdi = code if code in chosen else next(reversed(chosen), None)
        self._notify()

    def _action(self, key):
        if key in SETS:
            self.set_view(dentition=key)
        elif key == "set":
            self._choice(key, [(name, self._text("tooth"+name.title())) for name in SETS],
                         self._dentition, self._action)
        elif key in ("source", "FDI"):
            self.set_view(numbering=key)
        elif key == "number":
            self.set_view(numbering="FDI" if self._original else "source")
        elif key == "mirror":
            self.set_view(mirrored=not self._mirror)
        elif key == "roots":
            self.set_view(roots=not self._roots)
        elif key == "box":
            self.set_view(marquee=not self._box)
        elif key == "clear" and not self._readonly:
            self.set_selection({})
        elif key in ("drawer", "second"):
            if key == "drawer":
                self._drawer = not self._drawer
            else:
                self._second = not self._second
            self._cells.clear()
            self._areas.clear()
            self._refresh()
        elif key.startswith("active."):
            self._current_fdi = key[7:]
            self._access()
            self._refresh()
        elif key == "more":
            opts = [(name, self._text(text)) for name, text in (
                ("roots", "toothRoots"), ("number", "toothFDI" if self._original else "toothOriginal"),
                ("box", "toothBox"), ("clear", "toothClear"))]
            self._choice(key, opts, None, self._action)

    def _face_at(self, fdi, pt):
        return next((k for k, poly in self._areas.get(fdi, {}).items()
                     if poly.containsPoint(pt, Qt.OddEvenFill)), None)

    def _at(self, pt):
        return next((k for k, r in self._cells.items() if r.contains(pt) and k in self._data), None)

    def mousePressEvent(self, event):
        pt = event.position()
        if event.button() != Qt.LeftButton or self._hit(pt) or self._readonly:
            return super().mousePressEvent(event)
        self.setFocus(Qt.MouseFocusReason)
        self._focus = None
        if self._current_fdi and (surface := self._face_at("focus", pt)):
            self._choose(self._current_fdi, face=surface)
            return
        if self._panel_rect().contains(pt):
            return
        self._start, self._drag = pt, None
        self._mouse_mods = event.modifiers()

    def mouseMoveEvent(self, event):
        pt = event.position()
        if self._start is not None and (self._box or self._mouse_mods & Qt.ShiftModifier):
            self._drag = QRectF(self._start, pt).normalized()
            self._refresh()
            return
        code = self._at(pt)
        if self._hovered != code:
            self._hovered = code
            self._refresh()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._start is None:
            return super().mouseReleaseEvent(event)
        start, area = self._start, self._drag
        self._start = self._drag = None
        append = bool(self._mouse_mods & (Qt.ControlModifier | Qt.MetaModifier))
        if area and max(area.width(), area.height()) > 4:
            chosen = self._selected.copy() if append else {}
            for key, r in self._cells.items():
                if r.intersects(area) and key in self._data:
                    chosen[key] = self._selected.get(key, frozenset())
            self.set_selection(chosen)
        elif (code := self._at(start)) and code == self._at(event.position()):
            self._choose(code, face=self._face_at(code, start), append=append)
        self._refresh()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Escape:
            self._drag = self._start = None
            self._drawer = False
            self._refresh()
        elif self._readonly:
            super().keyPressEvent(event)
        elif key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            codes = [k for k in self._cells if k in self._data]
            if self._current_fdi not in codes:
                if codes:
                    self._choose(codes[0])
                return
            here = self._cells[self._current_fdi].center()
            moves = []
            for k in codes:
                dx, dy = (self._cells[k].center()-here).toTuple()
                if ((key == Qt.Key_Left and dx < 0 and abs(dy) < 1.) or
                        (key == Qt.Key_Right and dx > 0 and abs(dy) < 1.) or
                        (key == Qt.Key_Up and dy < -1.) or (key == Qt.Key_Down and dy > 1.)):
                    moves.append((abs(dx)+abs(dy), k))
            if moves:
                self._choose(min(moves)[1], append=bool(event.modifiers() & Qt.ShiftModifier))
        elif self._current_fdi and key in (Qt.Key_1, Qt.Key_2, Qt.Key_3, Qt.Key_4, Qt.Key_5):
            self._choose(self._current_fdi, face=surfaces(self._current_fdi, self._mirror)[key-Qt.Key_1])
        elif key in (Qt.Key_Delete, Qt.Key_Backspace):
            self.set_selection({})
        else:
            super().keyPressEvent(event)
