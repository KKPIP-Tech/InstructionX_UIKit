# -*- coding: utf-8 -*-
"""双帧比较的交互和侧栏。分隔线拖动独占鼠标，固定帧只由明确的宿主回执解除。"""

from dataclasses import replace
from math import isfinite

from PySide6.QtCore import QEvent, QPointF, QRectF, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QPainter, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..i18n import bind_text, tr, watch
from ..media._targets import hit_size
from ..media._rows import ToolRow
from ..media._surface import ink
from ..media.comparison import ComparisonFrame, ComparisonMapping
from ..media.edits import identity
from ..media.frames import MediaFrame
from ..media.planes import NV12, cpu_image
from ..theme import T, set_font
from .button import Button
from .checkbox import CheckBox
from .line_edit import LineEdit
from .segmented import SegmentedControl
from .slider import Slider


class PairPanel(QWidget):
    modes = ("wipe", "side_by_side", "difference")

    def __init__(self, viewer):
        super().__init__(viewer)
        self.v = viewer
        self.enabled, self.drag, self.pending = False, None, None
        self.views = (viewer.view, viewer.view)
        self.pair = (None, None)
        self.pinned = self.offline = False
        self.mode, self.split = "wipe", .5
        self.time_lock = self.view_lock = True
        self.last = self.split
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.flush)
        self.setFixedWidth(200)
        self.hide()
        space = T("layout.inline.gap")
        self.tab = SegmentedControl(parent=viewer._bar)
        self.tab.hide()
        bind_text(self.tab, "media.compareTitle", "accessibleName")
        self.tab.currentChanged.connect(self._mode)
        viewer._bar.layout().addWidget(self.tab)
        column = QVBoxLayout(self)
        column.setContentsMargins(space, space, space, space)
        column.setSpacing(space)
        self.names, self.thumbs, self.thumb_keys = [], [], [None, None]
        for i in range(2):
            name = QLabel(self)
            name.setTextFormat(Qt.PlainText)
            set_font(name, "sm")
            thumb = QLabel(self)
            thumb.setFixedSize(176, 84)
            thumb.setAlignment(Qt.AlignCenter)
            column.addWidget(name)
            column.addWidget(thumb, 0, Qt.AlignHCenter)
            self.names.append(name)
            self.thumbs.append(thumb)
        self.pin = Button(parent=self)
        self.pin.clicked.connect(self._pin)
        column.addWidget(self.pin)
        self.time = CheckBox(parent=self)
        self.view = CheckBox(parent=self)
        self.time.setChecked(True)
        self.view.setChecked(True)
        bind_text(self.time, "media.timeLock")
        bind_text(self.view, "media.viewLock")
        self.time.clicked.connect(self._lock)
        self.view.clicked.connect(self._lock)
        locks = QHBoxLayout()
        locks.addWidget(self.time)
        locks.addWidget(self.view)
        column.addLayout(locks)
        row = QHBoxLayout()
        self.number = LineEdit(parent=self)
        self.center = Button(parent=self)
        bind_text(self.center, "media.pairCenter")
        bind_text(self.number, "media.splitRatio", "accessibleName")
        label = self.split_label = QLabel(self)
        label.setBuddy(self.number)
        bind_text(label, "media.splitRatio")
        self.number.setMinimumWidth(60)
        column.addWidget(label)
        row.addWidget(self.number, 1)
        row.addWidget(self.center)
        column.addLayout(row)
        self.slider = Slider(maximum=10000, value=5000, parent=self)
        bind_text(self.slider, "media.splitRatio", "accessibleName")
        column.addWidget(self.slider)
        column.addStretch()
        self.compact = ToolRow(viewer)
        self.compact.hide()
        viewer.layout().insertWidget(viewer.layout().count()-1, self.compact)
        self.only_a = Button(parent=self.compact)
        self.only_b = Button(parent=self.compact)
        self.mid = Button(parent=self.compact)
        self.exact = LineEdit(parent=self.compact)
        self.exact.setMinimumWidth(T("layout.control.h.md")*3)
        self.caption = QLabel(self.compact)
        self.caption.setBuddy(self.exact)
        for widget, key in ((self.only_a, "pairOnlyA"), (self.only_b, "pairOnlyB"),
                            (self.mid, "pairCenter"), (self.caption, "splitRatio")):
            bind_text(widget, "media."+key)
        bind_text(self.exact, "media.splitRatio", "accessibleName")
        for widget in (self.only_a, self.only_b, self.mid, self.caption, self.exact):
            self.compact.addWidget(widget, int(widget is self.exact))
        self.only_a.clicked.connect(self._show_a)
        self.only_b.clicked.connect(self._show_b)
        self.mid.clicked.connect(self._center)
        self.exact.editingFinished.connect(self._enter)
        self.center.clicked.connect(self._center)
        self.number.editingFinished.connect(self._enter)
        self.slider.valueChanged.connect(self._slide)
        self.slider.sliderReleased.connect(self.flush)
        self._controls()
        watch(self)
        self._retranslate()

    def place(self, active):
        wide = self.v.width() >= 680 and self.v.height() >= 442
        if not active or not wide:
            self.hide()
        self.compact.setVisible(active and not wide and self.mode == "wipe")
        self.tab.setVisible(active)
        if active and wide:
            self.show()

    def _show_a(self):
        self.set_split(1, notify=True, final=True)

    def _show_b(self):
        self.set_split(0, notify=True, final=True)

    def _retranslate(self):
        self.tab.set_items([tr(self, "media."+key) for key in self.modes], emit=False)
        self.tab.set_current(self.modes.index(self.mode), animate=False, emit=False)
        self._labels()

    def _labels(self):
        label = "pairWait" if self.pending else "unlockReference" if self.pinned else "pinReference"
        self.pin.setText(tr(self, "media."+label))
        self.pin.setEnabled(bool(self.pair[0] and not self.pending))
        for i, sample in enumerate(self.pair):
            full = "AB"[i]+"  "+(sample.name or sample.frame.source_id if sample else tr(self, "media.pairWait"))
            self.names[i].setToolTip(full)
            self.names[i].setText(self.fontMetrics().elidedText(full, Qt.ElideMiddle, 178))
            if not sample:
                self.thumbs[i].clear()
                self.thumb_keys[i] = None
            elif sample.key != self.thumb_keys[i] or self.thumb_keys[i] is None:
                image = cpu_image(sample.frame.image)
                if image is None:
                    self.thumbs[i].clear()
                    self.thumb_keys[i] = None
                    continue
                if isinstance(image, NV12):
                    # 缩略图直接采样亮度平面，不触发整帧 CPU 色彩转换。
                    from PySide6.QtGui import QImage
                    image = (image.y if isinstance(image.y, QImage) else
                             QImage(image.y, image.width, image.height, image.y_stride, QImage.Format_Grayscale8))
                self.thumbs[i].setPixmap(QPixmap.fromImage(image.scaled(176, 84, Qt.KeepAspectRatio,
                                                                       Qt.FastTransformation)))
                self.thumb_keys[i] = sample.key

    def _controls(self):
        with QSignalBlocker(self.slider):
            self.slider.setValue(round(self.split*10000))
        value = f"{self.split*100:.4f}".rstrip("0").rstrip(".")
        for field in (self.number, self.exact):
            field.setText(value)
        mapping = self.v.comparison()
        self.describe(mapping, self.status(mapping))

    def describe(self, mapping, text):
        if self.mode == "wipe" and mapping and hasattr(mapping, "pair"):
            text = tr(self, "media.pairMix", percent=round(mapping.split*100, 4))+"    "+text
        for item in (self.slider, self.number, self.exact, self.tab):
            if item.accessibleDescription() != text:
                item.setAccessibleDescription(text)

    def _mode(self, index):
        self.set_mode(self.modes[index])
        self.v.comparison_changed.emit(self.mode, self.time_lock, self.view_lock)

    def set_mode(self, mode):
        if mode not in self.modes:
            raise ValueError("未知对比模式")
        if mode != self.mode:
            self.drag = None
        self.mode = mode
        self.place(self.enabled and self.v._controls)
        self.tab.set_current(self.modes.index(mode), animate=False, emit=False)
        for w in (self.center, self.number, self.slider, self.split_label):
            w.setEnabled(mode == "wipe")
        self._update()

    def _lock(self):
        self.locks(self.time.isChecked(), self.view.isChecked())
        self.v.comparison_changed.emit(self.mode, self.time_lock, self.view_lock)

    def locks(self, time, view):
        self.time_lock, self.view_lock = bool(time), bool(view)
        self.time.setChecked(self.time_lock)
        self.view.setChecked(self.view_lock)
        if self.view_lock:
            self.views = (self.views[0],)*2
        self._update()

    def set_pair(self, left, right, request_id=None):
        if request_id is not None and (self.pending is None or request_id != self.pending):
            return False
        if self.pinned and request_id is None:
            left = self.pair[0]
        pair = tuple(ComparisonFrame(s) if isinstance(s, MediaFrame) else s for s in (left, right))
        if any(s is not None and not isinstance(s, ComparisonFrame) for s in pair):
            raise TypeError("需要比较帧或媒体帧")
        for old, new in zip(self.pair, pair):
            if old and new and old.frame.source_id == new.frame.source_id and old.frame.epoch > new.frame.epoch:
                return False
        if request_id is not None and left is None:
            return False
        if request_id is not None:
            self.pinned, self.pending, self.offline = False, None, False
        if pair != self.pair:
            self.drag = None
        self.pair = pair
        if not self.enabled:
            self.v._wait_for_textures(())
            self.v._stop_delivery()
            self.v._single = self.v._frame, self.v._state
            self.views = (self.v.view, self.v.view)
        self.enabled = True
        self.v.set_tool("compare")
        self._labels()
        self._update()
        return True

    def _update(self):
        if not self.enabled:
            return
        s = self.pair[0] or self.pair[1]
        self.v._frame = s.frame if s else None
        self.v._state = "ready" if s else "loading"
        if self.v._missing_textures:
            self.v._wait_for_textures(tuple(
                item for item in self.v._missing_textures
                if (side := self.pair[int(item[0] == "B")]) and side.frame is item[1]))
        if not s:
            self.v._shown = self.v._confirmed = None
            self.v._show_probe(None)
        self.v._revision += 1
        self.v._refresh()

    def close_mode(self):
        self.enabled, self.pending, self.drag = False, None, None
        self.timer.stop()
        self.pair = (None, None)
        self.pinned = self.offline = False
        self._labels()
        self.place(False)

    def mapping(self, viewport):
        if not any(self.pair):
            return None
        return ComparisonMapping(self.pair, (viewport.width(), viewport.height()), mode=self.mode,
                                 views=self.views, split=self.split, dpr=viewport.devicePixelRatioF(),
                                 revision=self.v._revision, time_lock=self.time_lock)

    def _pin(self):
        if self.pinned:
            self.pin_reference(False)
            return
        if self.v._ready() and hasattr(self.v._shown, "pair") and self.v._shown.pair[0]:
            self.pinned = True
            self._labels()
            self.v.reference_changed.emit(self.pair[0])

    def pin_reference(self, pinned):
        if pinned and self.pair[0] and not self.pending:
            self.pinned = True
            self._labels()
            return True
        if not pinned and self.pinned and not self.pending:
            self.pending = identity()
            self._labels()
            self.v.reference_requested.emit(self.pending, self.pair[1], self.pair[0])
            return True
        return False

    def _center(self):
        self.set_split(.5, notify=True, final=True)

    def _slide(self, index):
        self.set_split(index/10000, notify=True)

    def _enter(self):
        field = self.exact if self.sender() is self.exact else self.number
        try:
            self.set_split(float(field.text())/100, notify=True, final=True)
        except ValueError:
            pass
        self._controls()

    def set_split(self, ratio, *, notify=False, final=False):
        if not isfinite(ratio):
            raise ValueError("分隔比例须为有限数")
        value = max(0., min(1., ratio))
        if value != self.split:
            self.split = value
            self._controls()
            self._update()
            if notify and not self.timer.isActive():
                self.timer.start(16)
        if not notify:
            self.last = value
            self.timer.stop()
        elif final:
            self.flush()

    def flush(self):
        self.timer.stop()
        if self.last != self.split:
            self.last = self.split
            self.v.split_changed.emit(self.split)

    def status(self, mapping):
        if self.offline:
            return tr(self, "media.pairOffline")
        if not mapping or not hasattr(mapping, "pair"):
            return tr(self, "media.missingPair")
        a, b = mapping.pair
        summary = "     ".join(f"{side}  {float(c.frame.pts):.4f} s" if c else side+"  —"
                               for side, c in zip("AB", mapping.pair))
        if a and b:
            summary += f"     Δ {float(b.project_time-a.project_time):+.4f} s"
        if mapping.reason:
            summary += "     "+tr(self, "media."+mapping.reason)
        return summary

    def paint_layer(self, p, m):
        w, h = m.viewport
        p.setRenderHint(QPainter.Antialiasing)
        for i, sample in enumerate(m.pair):
            if not sample:
                left, right = (m.cut, w) if i else (0, m.cut)
                p.setPen(ink("text.secondary"))
                status = tr(self, "media.textureMissing" if getattr(m, "unavailable", ()) else "media.pairWait")
                if waiting := self.pair[i] or self.pair[1-i]:
                    status += "\n"+tr(self, "media.valueSeconds", value=f"{float(waiting.project_time):.4f}")
                if right > left:
                    p.drawText(QRectF(left, 0, right-left, h),
                               Qt.AlignCenter | Qt.TextWordWrap, status)
                continue
            if m.mode == "wipe" and m.split == i:
                continue
            text = p.fontMetrics().elidedText("AB"[i]+"  "+sample.name, Qt.ElideRight, max(0, w//2-56))
            width = p.fontMetrics().horizontalAdvance(text)+22
            rect = QRectF(w-width-12 if i else 12, 12, width, 26)
            p.setBrush(ink("text.primary", .86))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(rect, 5, 5)
            p.setPen(ink("bg.base"))
            p.drawText(rect, Qt.AlignCenter, text)
        if m.mode == "wipe":
            x, y = m.divider, m.bounds.center().y()
            p.setPen(QPen(ink("bg.base"), 2))
            p.drawLine(QPointF(x, m.bounds.top()), QPointF(x, m.bounds.bottom()))
            center = QPointF(min(w-16, max(16, x)), y)
            p.setBrush(ink("bg.base"))
            p.drawEllipse(center, 15, 15)
            p.setPen(ink("text.primary"))
            p.drawText(QRectF(center.x()-14, y-14, 28, 28), Qt.AlignCenter, "↔")

    def _move_view(self, i, view):
        views = list(self.views)
        views[i] = view
        self.views = (view, view) if self.view_lock else tuple(views)
        self._update()
        self.v.comparison_view_changed.emit("AB"[i], view)

    def handle_input(self, obj, event):
        if not self.enabled:
            return False
        typ = event.type()
        if typ in (QEvent.UngrabMouse, QEvent.Hide, QEvent.WindowDeactivate, QEvent.FocusOut):
            self.drag = None
            return False
        if typ not in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick, QEvent.MouseMove,
                       QEvent.MouseButtonRelease, QEvent.Wheel):
            return False
        mapping = self.v._shown
        if not mapping or not hasattr(mapping, "pair") or not mapping.valid:
            return True
        pos = event.position()
        x, y = pos.toTuple()
        side = int(x >= mapping.cut)
        ox = (side+.5)*obj.width()/2 if self.mode == "side_by_side" else obj.width()/2
        near = self.mode == "wipe" and abs(x-min(obj.width()-16, max(16, mapping.divider))) <= hit_size(obj)/2
        if typ == QEvent.Wheel:
            scale = 1.2**max(-6, min(6, (event.angleDelta().y() or event.pixelDelta().y())/120))
            old = self.views[side]
            zoom = min(64, max(1/32, old.zoom*scale))
            dx, dy = x-ox, y-obj.height()/2
            new = (dx-(dx-old.pan[0])*zoom/old.zoom, dy-(dy-old.pan[1])*zoom/old.zoom)
            self._move_view(side, replace(old, zoom=zoom, pan=new))
        elif typ == QEvent.MouseButtonDblClick and near:
            self.drag = None
            self._center()
        elif typ == QEvent.MouseButtonPress:
            if event.button() in (Qt.LeftButton, Qt.MiddleButton):
                obj.setFocus(Qt.MouseFocusReason)
                kind = "pan" if event.button() == Qt.MiddleButton else "split" if near else "sample"
                self.drag = kind, pos, side, self.views[side], mapping
        elif typ == QEvent.MouseMove and not self.drag:
            obj.setCursor(Qt.SizeHorCursor if near else Qt.ArrowCursor)
        elif self.drag and typ in (QEvent.MouseMove, QEvent.MouseButtonRelease):
            final = typ == QEvent.MouseButtonRelease
            kind, start, i, old, before = self.drag
            if final:
                if event.button() != (Qt.MiddleButton if kind == "pan" else Qt.LeftButton):
                    return True
                self.drag = None
            if kind == "split" and before.bounds.width() > 0:
                self.set_split((x-before.bounds.left())/before.bounds.width(), notify=True, final=final)
            elif kind == "pan":
                delta = pos-start
                self._move_view(i, replace(old, pan=(old.pan[0]+delta.x(), old.pan[1]+delta.y())))
            elif (final and before is mapping and (pos-start).manhattanLength() <= 5 and self.v._ready()
                  and (hits := mapping.hits(x, y))):
                side = hits[0].side if len(hits) == 1 else "AB"
                self.v.sample_requested.emit(side, hits)
        return True
