# -*- coding: utf-8 -*-
"""空间点位编辑器。扬声器是只读参照，原始坐标和自动化时间不依赖屏幕投影。"""

from bisect import bisect_left
from dataclasses import replace
from math import ceil, cos, hypot, pi, sin

from PySide6.QtCore import QEvent, QPointF, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QImage, QPainter, QPen
from PySide6.QtWidgets import QBoxLayout, QGridLayout, QHBoxLayout, QLabel, QMenu, QVBoxLayout, QWidget

from ..i18n import bind_text, tr, watch
from ..media._position_readouts import PositionReadouts
from ..media._rows import ToolRow
from ..media._targets import hit_size
from ..media._surface import Surface, ink
from ..media.edits import EditSession, MediaEdit
from ..media.levels import ChannelLayout
from ..media.sequence import EditConflict
from ..media.spatial_audio import SoundObject, SoundProjection, move_sound_objects
from ..theme import T, set_font
from .button import Button
from .checkbox import CheckBox
from .combo_box import ComboBox
from .segmented import SegmentedControl
from .spin_box import DoubleSpinBox


def _dashes(x0, y0, x1, y1):
    n = max(1, round(hypot(x1-x0, y1-y0)/8))
    dx, dy = (x1-x0)/n, (y1-y0)/n
    return [(x0+i*dx, y0+i*dy, x0+(i+.5)*dx, y0+(i+.5)*dy) for i in range(n)]


class _Room(Surface):
    def __init__(self, owner, backend):
        super().__init__(owner, backend=backend)
        self.owner = owner
        self._cache = self._key = None
        self._hits, self._hit_key = {}, None
        self._coordinates = {}
        self._badge_key = self._badges = None
        self.drag = None
        self._overlap = QMenu(self)
        self._overlap.triggered.connect(self._pick_one)
        self.setMinimumSize(280, 244)

    def geometry_map(self):
        w = self.width() - (140 if self.width() >= 486 else 74)
        origin = (w/2, self.height()/2)
        scale = max(20, min(w/2-36, self.height()/2-20))
        if self.owner.projection.kind == "perspective":
            scale *= .71
        return origin, scale, w, self.width()-36, 52, self.height()-34

    def to_screen(self, xyz):
        return QPointF(*self.owner.projection.project(xyz, *self.geometry_map()[:2]))

    def _environment(self, p, origin, scale, w):
        v, proj = self.owner, self.owner.projection
        key = (self.size(), proj, v._layout)
        if key != self._key:
            rings, speakers = [], []
            for step in (.25, .5, .75, 1.):
                xy = [(step*cos(i*pi/48), step*sin(i*pi/48)) for i in range(96)]
                points = [(x, 0., (y+1)/2) if proj.kind == "xz" else (x, y, 0.) for x, y in xy]
                rings.append([proj.project(q, origin, scale) for q in points])
            for c in v._layout.channels:
                if c.role.upper() == "LFE" or c.position is None:
                    continue
                x, y = proj.project(c.position, origin, scale)
                speakers.append((max(16, min(w-16, x)), max(14, min(self.height()-14, y)), c))
            self._cache, self._key = (rings, speakers), key
        rings, speakers = self._cache
        x, y = proj.project((0., 0., 0.), origin, scale)
        for points in rings:
            p.polygon(points, border="border.strong")
        p.lines(_dashes(16, y, w-16, y)+_dashes(x, 16, x, self.height()-16), "border.strong")
        if proj.kind == "xy":
            for key, h in (("speakerFront", 0), ("speakerRear", self.height()-20)):
                p.text(QRectF(x-40, h, 80, 20), tr(v, "media."+key), "text.secondary", "center")
        for u, t, c in speakers:
            if c.position[2] > 0:
                p.dot(u, t, 5, "bg.base", border="text.secondary")
                side = u > x
                r = QRectF(u+10 if side else u-64, t-10, 54, 20)
                p.text(r, c.name, "text.secondary", "left" if side else "right")
            else:
                r = QRectF(u-16, t-10, 32, 20)
                p.box(r, "bg.base", 4, border="border.strong")
                p.text(r, c.name, "text.secondary", "center")
        p.dot(x, y, 9, "bg.base", border="text.secondary")
        p.polygon(((x-5, y+1), (x, y-5), (x+5, y+1)), border="text.secondary", closed=False)
        p.text(QRectF(x+16, y-10, 80, 20), tr(v, "media.listener"), "text.secondary")
        return x, y

    def _static_key(self):
        return self.owner.projection, self.owner._layout, self.hasFocus()

    def _draw_static(self, p):
        v = self.owner
        origin, scale, w, axis, top, bottom = self.geometry_map()
        p.box(QRectF(self.rect()), "bg.base")
        p.box(QRectF(1, 1, w-2, self.height()-2), "bg.subtle", T("radius.md"),
              border="primary" if self.hasFocus() else None)
        with p.clip(QRectF(2, 2, w-4, self.height()-4)):
            self._environment(p, origin, scale, w)
        p.box(QRectF(w+T("layout.inline.gap"), 1, self.width()-w-T("layout.inline.gap"), self.height()-2),
              "bg.subtle", T("radius.md"))
        full = self.width() >= 486
        p.text(QRectF(w+16, 12, self.width()-w-20, 20), tr(v, "media.height") if full else "Z", "text.secondary")
        p.line(axis, top, axis, bottom, "border.strong", 4)
        for i in range(5):
            y = bottom-(bottom-top)*i/4
            if full:
                p.text(QRectF(w+8, y-10, 52, 20), f"{i/4:.2f}", "text.secondary", "right")
            p.line(axis-26, y, axis-14, y, "text.secondary")

    def _icons(self, p, items):
        """同一批声对象的位置可逐帧变化，图标与编号只在内容、主题或物理尺度改变时生成。"""
        if not p.gpu or not 8 <= len(items) <= 256:
            self._badge_key = self._badges = None
            return None
        dpr = self.devicePixelRatioF()
        side = 2*ceil(13*dpr)
        width = min(len(items), 16)
        height = ceil(len(items)/width)
        if side*max(width, height) > 1024:
            self._badge_key = self._badges = None
            return None
        font, metrics = p._font("sm", False)
        key = (dpr, font, T("color.bg.base"), T("color.primary"), T("color.text.secondary"),
               tuple((o.id, o.locked) for o in items))
        if self._badge_key != key:
            # 对每次换帧都重排或改名的流只绘制本帧图元，不反复生成整张图集。
            self._badge_key, self._badges = key, None
            return None
        if self._badges:
            return self._badges
        image = QImage(width*side, height*side, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        tiles = {}
        background = ink("bg.base")
        with QPainter(image) as painter:
            painter.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
            painter.scale(dpr, dpr)
            painter.setFont(font)
            painter.setBrush(background)
            for i, obj in enumerate(items):
                row, col = divmod(i, width)
                tiles[obj.id] = QRectF(col*side, row*side, side, side)
                x, y = (col+.5)*side/dpr, (row+.5)*side/dpr
                color = ink("text.secondary" if obj.locked else "primary")
                painter.setPen(QPen(color, 1))
                painter.drawEllipse(QPointF(x, y), 11, 11)
                text = metrics.elidedText(obj.id, Qt.ElideRight, 22)
                painter.drawText(QRectF(x-11, y-10, 22, 20), Qt.AlignCenter | Qt.TextSingleLine, text)
        self._badges = image, tiles, side, dpr
        return self._badges

    def _draw(self, p):
        v, items = self.owner, self.owner.display_objects()
        origin, scale, w, axis, top, bottom = self.geometry_map()
        p.static_layer()
        with p.clip(QRectF(2, 2, w-4, self.height()-4)):
            cx, cy = v.projection.project((0., 0., 0.), origin, scale)
            self._index(items)
            badges = self._icons(p, items)
            if badges:
                image, tiles, side, dpr = badges
                extent = side/dpr
                texture = p.canvas.texture(p.p, image)
            seen = {}
            for o in sorted(items, key=lambda a: a.id == v._primary):
                active = o.id in v._selection
                x, y = self._coordinates[o.id]
                if active and o.trajectory and v._window:
                    a, b = v._window
                    l = bisect_left(o.trajectory, (a,))
                    r = bisect_left(o.trajectory, (b,))
                    line = [v.projection.project(q, origin, scale) for _, q in o.trajectory[l:r]]
                    p.polygon(line, border=ink("primary", .58), closed=False)
                if o.id == v._primary:
                    p.lines(_dashes(cx, cy, x, y), "primary", 1.4)
                    p.dot(x, y, 17+o.spread*48, ink("primary", .13))
                if badges and not active:
                    rect = QRectF((round(x*dpr)-side//2)/dpr, (round(y*dpr)-side//2)/dpr, extent, extent)
                    p.p.drawImage(texture, tiles[o.id], rect)
                else:
                    radius = 15 if active else 11
                    color = "text.secondary" if o.locked else "primary"
                    p.dot(x, y, radius, color if active else "bg.base", border="bg.base" if active else color,
                          width=2 if active else 1)
                    p.text(QRectF(x-radius, y-10, radius*2, 20), o.id,
                           "on.primary" if active else color, "center", bold=active)
                tag = (round(x/5), round(y/5))
                seen[tag] = seen.get(tag, 0)+1
            for (i, j), count in seen.items():
                if count > 1:
                    p.box(QRectF(i*5+6, j*5-25, 24, 18), "primary", 8)
                    p.text(QRectF(i*5+6, j*5-25, 24, 18), str(count), "on.primary", "center")
        primary = next((o for o in items if o.id == v._primary), None)
        if primary:
            y = bottom-primary.xyz[2]*(bottom-top)
            p.lines(_dashes(w+14, y, self.width()-8, y), "primary")
            p.dot(axis, y, 8, "primary", border="bg.base", width=2)

    def _index(self, items):
        projection = self.owner.projection
        origin, scale = self.geometry_map()[:2]
        key = projection, origin, scale, items
        if self._hit_key != key:
            self._hits.clear()
            self._coordinates.clear()
            for o in items:
                x, y = projection.project(o.xyz, origin, scale)
                self._coordinates[o.id] = x, y
                cell = int(x//32), int(y//32)
                self._hits.setdefault(cell, []).append((x, y, o.id))
            self._hit_key = key

    def candidates(self, pos):
        self._index(self.owner.display_objects())
        x, y = pos.x(), pos.y()
        i, j = int(x//32), int(y//32)
        radius = hit_size(self)/2
        return tuple(sorted(k for a in range(i-1, i+2) for b in range(j-1, j+2)
                            for u, v, k in self._hits.get((a, b), ()) if hypot(x-u, y-v) <= radius))

    def _pick_one(self, action):
        self.owner.select((action.data(),))

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        v, pos = self.owner, event.position()
        origin, scale, w, axis, top, bottom = self.geometry_map()
        height = abs(pos.x()-axis) <= 24 and top-12 <= pos.y() <= bottom+12
        if not height:
            keys = self.candidates(pos)
            if len(keys) > 1:
                self._overlap.clear()
                for key in keys:
                    action = self._overlap.addAction(key+"   "+v._objects[key].name)
                    action.setData(key)
                self._overlap.popup(event.globalPosition().toPoint())
                v._note(tr(v, "media.panOverlap", count=len(keys)))
                return
            if not keys:
                return
            key = keys[0]
            if key not in v._selection:
                v._choose_id(key)
            elif key != v._primary:
                v.select(v._selection, key)
        if not v._editable():
            return
        main = v._objects[v._primary]
        point = self.to_screen(main.xyz)
        offset = pos-QPointF(axis, bottom-main.xyz[2]*(bottom-top)) if height else pos-point
        if height and abs(offset.y()) > 10:
            offset = QPointF()
        self.valid = True
        self.drag = (height, offset, main.xyz, v._begin())
        self._move(pos)

    def _move(self, pos):
        if not self.drag:
            return
        height, offset, anchor, edit = self.drag
        v, pos = self.owner, pos-offset
        origin, scale, w, axis, top, bottom = self.geometry_map()
        if height:
            xyz = anchor[0], anchor[1], (bottom-pos.y())/(bottom-top)
        else:
            xyz = v.projection.unproject(pos.toTuple(), anchor, origin, scale)
        if xyz is None:
            v._note(tr(v, "media.panDegenerate"))
            self.valid = False
            return
        if not self.valid:
            v._feedback()
            self.valid = True
        delta = tuple(d-a if abs(d-a) > 1e-10 else 0 for d, a in zip(xyz, anchor))
        edits = move_sound_objects(edit.before, delta)
        v._session.preview(replace(edit, after=edits))
        v._refresh_values()

    def mouseMoveEvent(self, event):
        self._move(event.position())

    def mouseReleaseEvent(self, event):
        if self.drag and event.button() == Qt.LeftButton:
            self._move(event.position())
            self.drag = None
            if self.valid:
                self.owner._commit(self.owner._session.draft)
            else:
                self.owner.cancel_edit()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.redraw()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.redraw()

    def event(self, event):
        if event.type() in (QEvent.UngrabMouse, QEvent.WindowDeactivate, QEvent.Hide) and getattr(self, "drag", None):
            self.owner.cancel_edit()
        return super().event(event)


class SpatialAudioPanner(QWidget):
    """独立的声对象检查器，所有写入都由宿主按项目修订、布局版本和对象 ID 确认。"""

    selection_changed = Signal(object, object)
    position_requested = Signal(object)
    position_previewed = Signal(object)
    preview_cancelled = Signal(object)
    edit_rejected = Signal(object, str)

    def __init__(self, parent=None, *, backend="auto"):
        super().__init__(parent)
        self._session = EditSession(self)
        self._session.previewed.connect(self.position_previewed)
        self._session.requested.connect(self.position_requested)
        self._session.cancelled.connect(self.preview_cancelled)
        self._session.rejected.connect(self.edit_rejected)
        self._objects, self._selection, self._primary = {}, (), None
        self._layout, self.projection = ChannelLayout(0, ()), SoundProjection()
        self._window, self._frame, self._write, self._readonly = None, None, False, False
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(T("layout.gutter"))
        top = ToolRow(self)
        self._title = QLabel(self)
        set_font(self._title, "title.sm", "semibold")
        bind_text(self._title, "media.spatialAudio")
        top.addWidget(self._title)
        self._list = ComboBox(parent=self)
        bind_text(self._list, "media.audioObject", "accessibleName")
        self._list.activated.connect(self._choose)
        top.addWidget(self._list, 1)
        self._multi = CheckBox(parent=self)
        bind_text(self._multi, "media.panGroup")
        top.addWidget(self._multi)
        self._views = SegmentedControl(parent=self)
        self._views.currentChanged.connect(self._set_view)
        bind_text(self._views, "media.panFocus", "accessibleName")
        top.addWidget(self._views)
        root.addWidget(top)
        self._body = QHBoxLayout()
        self._body.setSpacing(T("layout.gutter"))
        root.addLayout(self._body, 1)
        self._room = _Room(self, backend)
        bind_text(self._room, "media.spatialAudio", "accessibleName")
        self._body.addWidget(self._room, 1)
        self._readouts = PositionReadouts(self)
        self._panel = QWidget(self)
        self._body.addWidget(self._panel)
        self._grid = QGridLayout(self._panel)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(T("layout.inline.gap"))
        self._grid.setAlignment(Qt.AlignVCenter)
        self._heading = QLabel(self._panel)
        set_font(self._heading, "sm", "semibold")
        bind_text(self._heading, "media.objectCoords")
        self._plane = ComboBox(parent=self._panel)
        bind_text(self._plane, "media.panPlane", "accessibleName")
        self._plane.activated.connect(self._set_plane)
        self._labels, self._fields = [], []
        specs = [("X", -1, 1, .01), ("Y", -1, 1, .01), ("Z", 0, 1, .01),
                 ("spread", 0, 100, 1), ("gain", -1e5, 1e5, .5)]
        for i, (name, low, high, step) in enumerate(specs):
            label = QLabel(self._panel)
            field = DoubleSpinBox(low, high, 0, step=step, decimals=0 if i == 3 else 2, parent=self._panel)
            field.setKeyboardTracking(False)
            field.valueChanged.connect(self._field_changed)
            if i >= 3:
                bind_text(label, "media."+name)
                bind_text(field, "media."+name, "accessibleName")
            else:
                label.setText(name)
                field.setAccessibleName(name)
            label.setBuddy(field)
            self._labels.append(label)
            self._fields.append(field)
        self._fields[3].setSuffix("%")
        self._home = Button(parent=self._panel)
        self._home.clicked.connect(self.center_selected)
        bind_text(self._home, "media.toCenter")
        self._narrow = None
        self._arrange()
        self._status = QLabel(self)
        self._status.setTextFormat(Qt.PlainText)
        self._status.setWordWrap(True)
        root.addWidget(self._status)
        watch(self)
        self._retranslate()

    def _arrange(self):
        narrow = self.width() < 632
        self._title.setVisible(not narrow)
        self._panel.setMaximumWidth(16777215 if narrow else 174)
        self._multi.setVisible(self.width() >= 370)
        if narrow == self._narrow:
            return
        self._narrow = narrow
        self._body.setDirection(QBoxLayout.TopToBottom if narrow else QBoxLayout.LeftToRight)
        for w in (self._heading, self._plane, *self._labels, *self._fields, self._home):
            self._grid.removeWidget(w)
        self._heading.setVisible(not narrow)
        self._grid.addWidget(self._heading, 0, 0, 1, 2)
        self._grid.addWidget(self._plane, 1, 0, 1, 2)
        for i, (label, field) in enumerate(zip(self._labels, self._fields)):
            r, c = (2+i//2, i%2*2) if narrow else (2+i, 0)
            self._grid.addWidget(label, r, c)
            self._grid.addWidget(field, r, c+1)
        self._grid.addWidget(self._home, 4 if narrow else 7, 2 if narrow else 0, 1, 2)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()

    def _retranslate(self):
        self._views.set_items([tr(self, "media."+key) for key in ("viewTop", "viewFront", "viewPerspective")],
                              emit=False)
        self._plane.set_items([tr(self, "media.panPlane"), "XY", "XZ", "YZ"])
        self._fields[4].setSuffix(tr(self, "media.panDecibels"))
        self._sync_projection()
        self._room.invalidate_layer()
        self._refresh()

    def viewport(self):
        return self._room

    def set_layout(self, layout):
        if not isinstance(layout, ChannelLayout):
            raise TypeError("请传入 ChannelLayout")
        if layout == self._layout:
            return
        active = self._invalidate()
        self._layout = layout
        self._refresh()
        if active:
            self._note(tr(self, "media.panConflict"))

    def set_objects(self, objects, revision, *, operation_id=None, reset=False, readonly=False):
        """先校验整份快照，再替换。项目修订随任一对象变化推进。"""
        items = tuple(objects)
        if not all(isinstance(o, SoundObject) for o in items) or len({o.id for o in items}) != len(items):
            raise EditConflict("object")
        by_id = {o.id: o for o in items}
        if (not reset and self._objects and self._session.revision == revision and self._objects != by_id):
            return False
        if (not reset and any(o.id in self._objects and o.version < self._objects[o.id].version for o in items)):
            return False
        gesture = self._room.drag
        if not self._session.sync(revision, operation_id=operation_id, reset=reset):
            return False
        rebuild = (reset or tuple(self._objects) != tuple(by_id)
                   or any(o.name != self._objects[o.id].name for o in items))
        self._room.drag = None
        self._session.cancel()
        self._objects, self._readonly = by_id, readonly
        if rebuild:
            self._room._overlap.hide()
            selection = tuple(k for k in self._selection if k in by_id) if not reset else ()
            with QSignalBlocker(self._list):
                self._list.clear()
                for o in items:
                    self._list.addItem(f"{o.id}   {o.name}", o.id)
            self.select(selection, self._primary if self._primary in selection else None)
        else:
            continuous = (self._room._canvas is not None and self.isVisible() and not gesture
                          and operation_id is None)
            self._refresh(continuous)
        if gesture:
            self._note(tr(self, "media.panConflict"))
        return True

    def objects(self):
        return tuple(self._objects.values())

    def display_objects(self):
        edit = self._session.draft or self._session.pending
        if edit:
            changed = {o.id: o for o in edit.after}
            return tuple(changed.get(k, obj) for k, obj in self._objects.items())
        return self.objects()

    def set_automation(self, frame=None, *, write=False, window=None):
        if ((write or frame is not None) and type(frame) is not int) or (
                window is not None and (len(window) != 2 or window[1] <= window[0])):
            raise EditConflict("time")
        self._frame, self._write, self._window = frame, write, tuple(window) if window is not None else None
        self._room.redraw()
        if not self._room.drag:
            self._feedback()

    def set_projection(self, kind, *, plane=None, elevation=32):
        projection = SoundProjection(kind, plane, elevation)
        if self.projection != projection:
            self.cancel_edit()
            self.projection = projection
        self._sync_projection()
        self._refresh()

    def _sync_projection(self):
        proj = self.projection
        self._views.set_current(("xy", "xz", "perspective").index(proj.kind), animate=False, emit=False)
        self._plane.setVisible(proj.kind == "perspective")
        self._plane.setCurrentIndex((None, "xy", "xz", "yz").index(proj.plane))

    def _set_view(self, index):
        self.set_projection(("xy", "xz", "perspective")[index], plane=self.projection.plane,
                            elevation=self.projection.elevation)

    def _set_plane(self, index):
        self.set_projection("perspective", plane=(None, "xy", "xz", "yz")[index],
                            elevation=self.projection.elevation)

    def _choose(self, index):
        self._choose_id(self._list.itemData(index))

    def _choose_id(self, key):
        if self._multi.isChecked():
            if key in self._selection:
                self.select(tuple(k for k in self._selection if k != key))
            else:
                self.select((*self._selection, key), key)
        else:
            self.select((key,))

    def selection(self):
        return self._selection, self._primary

    def select(self, ids, primary=None):
        ids = tuple(dict.fromkeys(ids))
        if primary is None and ids:
            primary = ids[0]
        if any(k not in self._objects for k in ids) or (primary is not None and primary not in ids):
            raise EditConflict("selection")
        was = self.selection()
        self._room.drag = None
        self._session.cancel()
        self._selection, self._primary = ids, primary
        self._list.setCurrentIndex(self._list.findData(primary) if primary is not None else -1)
        self._refresh()
        if was != self.selection():
            self.selection_changed.emit(ids, primary)

    def _editable(self):
        return self._primary and not (self._readonly or self._session.pending
                                      or any(self._objects[k].locked for k in self._selection))

    def _begin(self):
        before = tuple(self._objects[k] for k in self._selection)
        return MediaEdit("position", self._session.revision, self._selection, before, before,
                         context={"layout": self._layout.version, "frame": self._frame, "write": self._write,
                                  "versions": tuple(o.version for o in before), "primary": self._primary})

    def _field_changed(self, value):
        if not self._editable() or self._room.drag:
            return
        i = self._fields.index(self.sender())
        edit = self._begin()
        original = self._objects[self._primary]
        if i < 3:
            delta = [0., 0., 0.]
            delta[i] = value-original.xyz[i]
            after = move_sound_objects(edit.before, delta)
        else:
            values = {"spread": value/100} if i == 3 else {"gain_db": value}
            after = tuple(replace(o, **values) for o in edit.before)
        self._commit(replace(edit, after=after))

    def center_selected(self):
        if self._editable():
            edit = self._begin()
            xyz = self._objects[self._primary].xyz
            self._commit(replace(edit, after=move_sound_objects(edit.before, tuple(-d for d in xyz))))

    def _commit(self, edit):
        if edit:
            self._session.submit(edit)
        self._refresh()

    def reject_edit(self, operation_id, reason):
        if self._session.reject(operation_id, reason):
            self._refresh()
            self._note(str(reason))
            return True
        return False

    def cancel_edit(self):
        self._room.drag = None
        self._session.cancel()
        self._refresh_values()

    def _invalidate(self):
        active = bool(self._room.drag or self._session.pending)
        self.cancel_edit()
        if self._session.pending:
            self._session.reject(self._session.pending.operation_id, tr(self, "media.panConflict"))
        return active

    def _refresh_values(self, continuous=False):
        if continuous:
            self._readouts.broadcast()
        else:
            self._readouts.stop()
        item = next((o for o in self.display_objects() if o.id == self._primary), None)
        values = (*item.xyz, item.spread*100, item.gain_db) if item else (0.,)*5
        for w, value in zip(self._fields, values):
            # QDoubleSpinBox 即使舍入后的文字没变也会请求重绘。临界点仍由 Qt 执行舍入。
            if abs(w.value()-value) >= .5*10**(-w.decimals())-1e-12:
                if continuous:
                    self._readouts.prepare(w)
                with QSignalBlocker(w):
                    w.setValue(value)
        self._room.redraw()

    def _note(self, text):
        if self._status.text() != text:
            self._status.setText(text)
            self._status.setToolTip(text)

    def _feedback(self):
        pieces = [self._layout.name] if self._layout.name else []
        if not self._layout.channels:
            pieces.append(tr(self, "media.speakerMissing"))
        elif lfe := [c.name for c in self._layout.channels if c.role.upper() == "LFE"]:
            pieces.append(tr(self, "media.panLfe", name=", ".join(lfe)))
        if not self._selection:
            pieces.append(tr(self, "media.empty") if not self._objects else tr(self, "media.audioObject"))
        elif self._session.pending:
            pieces.append(tr(self, "media.pending"))
        elif self._readonly or any(self._objects[k].locked for k in self._selection):
            pieces.append(tr(self, "media.locked"))
        else:
            pieces.append(tr(self, "media.panSelection", count=len(self._selection)) if len(self._selection) > 1
                          else tr(self, "media.panHint"))
            if self._write:
                pieces.append(tr(self, "media.panWrite", frame=self._frame))
        self._note("   ·   ".join(pieces))

    def _refresh(self, continuous=False):
        enabled = bool(self._editable())
        for field in (*self._fields, self._home):
            field.setEnabled(enabled)
        self._refresh_values(continuous)
        self._feedback()

    def hideEvent(self, event):
        self._readouts.stop()
        super().hideEvent(event)

    def on_ui_deactivated(self):
        self.cancel_edit()
