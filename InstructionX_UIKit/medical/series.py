# -*- coding: utf-8 -*-
"""按需请求缩略图的原生序列条。滚出、换组、换源及关闭时撤销过期请求。"""

from collections import OrderedDict
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QObject, QRunnable, QRectF, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QScrollBar, QWidget
from shiboken6 import isValid

from .._draw import draw_arc
from ..i18n import watch
from ..theme import T, ThemeManager
from ._panel import caption, layout
from ._render.controls import box
from ._render.view import ink, label, pen
from ._wave_scene import line
from .source import CancelToken, MedicalError


@dataclass(frozen=True, slots=True)
class SeriesEntry:
    """缩略条摘要，图像由宿主提供者按需返回。"""

    key: str
    title: str
    count: int
    group: str = ""
    revision: int = 0
    thumbnail: QImage | None = None

    def __post_init__(self):
        if (not self.key or self.count < 0 or self.revision < 0
                or self.thumbnail is not None and not isinstance(self.thumbnail, QImage)):
            raise ValueError("series.entry")


class _Queue(QObject):
    ready = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.jobs = {}

    def abort(self):
        for cancel in self.jobs.values():
            cancel.cancel()


class _Read(QRunnable):
    def __init__(self, queue, job, entry, provider, size):
        super().__init__()
        self.queue, self.job = queue, job
        self.entry, self.provider, self.shape = entry, provider, size
        self.cancel = queue.jobs[job]

    def run(self):
        try:
            self.cancel.check()
            result = self.provider(self.entry, self.shape, self.cancel)
            self.cancel.check()
            if not isinstance(result, QImage) or result.isNull():
                raise ValueError("thumbnail")
            image = result.scaled(self.shape, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        except Exception:
            image = None
        if isValid(self.queue):
            self.queue.ready.emit(self.job, image)


class _Row(QWidget):
    def paintEvent(self, event):
        p = QPainter(self)
        try:
            p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
            self.parent()._paint(p)
        finally:
            p.end()

    def mousePressEvent(self, event):
        self.parent()._click(event)

    def wheelEvent(self, event):
        bar = self.parent()._scroll
        delta = event.pixelDelta()
        step = delta.x() or delta.y() or event.angleDelta().x() or event.angleDelta().y()
        bar.setValue(bar.value()-step)
        event.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.parent()._arrange()


class SeriesStrip(QWidget):
    """带分组筛选和多选的虚拟横向列表。缩略图工作线程只交付 QImage。"""

    selection_changed = Signal(object)
    thumbnail_failed = Signal(str)

    def __init__(self, parent=None, *, cache_size=96, concurrency=3):
        super().__init__(parent)
        if not 1 <= cache_size <= 1024 or not 1 <= concurrency <= 16:
            raise ValueError("series.capacity")
        self._capacity, self._parallel = cache_size, concurrency
        self._queue = _Queue()
        self.destroyed.connect(self._queue.abort)
        self._queue.ready.connect(self._loaded, Qt.QueuedConnection)
        self._cache = OrderedDict()
        self._all, self._rows, self._by_key = (), (), {}
        self._provider = self._group = self._current = None
        self._epoch = 0
        self._selected = set()
        self._step = 124
        self._body = layout(self, margin=T("layout.gutter"), gap="layout.card.gap")
        self._preview = None
        top = QWidget(self)
        bar = layout(top, True)
        self._title = caption(top, scale="title.sm", weight="bold")
        self._count = caption(top, scale="sm", weight="medium", role="secondary")
        self._summary = caption(top, scale="sm", role="secondary")
        bar.addWidget(self._title)
        bar.addWidget(self._count)
        bar.addStretch()
        bar.addWidget(self._summary)
        self._body.addWidget(top)
        self._line = _Row(self)
        self._line.setFixedHeight(146)
        self._body.addWidget(self._line)
        self._scroll = QScrollBar(Qt.Horizontal, self)
        self._body.addWidget(self._scroll)
        self._scroll.valueChanged.connect(self._schedule)
        self._spin = QTimer(self)
        self._spin.setInterval(60)
        self._spin.timeout.connect(self._advance)
        self._angle = 0.
        self.setFocusPolicy(Qt.StrongFocus)
        self._texts = {}
        ThemeManager.instance().theme_changed.connect(self._refresh)
        watch(self, "_refresh")
        self._refresh()

    def _text(self, name, **values):
        from ..i18n import tr
        if name in self._texts:
            return self._texts[name].format(**values)
        return tr(self, "medical."+name, **values)

    def set_texts(self, texts):
        """替换标题、计数、选中、等待及失败提示。"""
        self._texts = dict(texts or {})
        self._refresh()

    def _refresh(self):
        self._title.setText(self._text("series"))
        self._count.setText(self._text("groups", count=len(self._rows)))
        self._summary.setText(self._text("selectedSeries", count=len(self._selected)))
        self._line.update()

    def sizeHint(self):
        return QSize(960, 550 if self._preview is not None else 226)

    def set_preview(self, widget):
        """在序列条上方装配宿主视口，返回解除所有权后的旧视口。"""
        old = self._preview
        if old is widget:
            return None
        if old is not None:
            self._body.removeWidget(old)
            old.hide()
            old.setParent(None)
        self._preview = widget
        if widget is not None:
            self._body.insertWidget(0, widget, 1)
            widget.show()
        self.updateGeometry()
        return old

    def set_entries(self, entries, *, provider=None):
        """替换摘要，provider(entry, physical_size, cancel) 在工作线程按需生成缩略图。"""
        rows = tuple(entries)
        if len({e.key for e in rows}) != len(rows):
            raise ValueError("series.duplicate")
        self._all, self._provider = rows, provider
        self.set_group(None)

    def set_group(self, key=None):
        """筛选分组。传 None 时列出全部序列。"""
        self._epoch += 1
        self._queue.abort()
        self._cache.clear()
        self._group = key
        self._rows = tuple(e for e in self._all if key is None or e.group == key)
        self._by_key = {e.key: i for i, e in enumerate(self._rows)}
        self._selected.clear()
        self._current = None
        self._scroll.setValue(0)
        self._arrange()
        self._refresh()
        self.selection_changed.emit(self.selection())

    def selection(self):
        """返回当前键、稳定顺序的选中键以及分组。"""
        keys = tuple(sorted(self._selected, key=self._by_key.get))
        return dict(current=self._current, keys=keys, group=self._group)

    def select(self, key, *, extend=False, toggle=False):
        """按稳定键选择，支持连续范围及单项切换。"""
        i = self._by_key[key]
        if extend and self._current is not None:
            a, b = sorted((self._by_key[self._current], i))
            self._selected.update(e.key for e in self._rows[a:b+1])
        elif toggle:
            self._selected.symmetric_difference_update((key,))
        else:
            self._selected = {key}
        self._current = key if key in self._selected else next(iter(self.selection()["keys"]), None)
        if self.isVisible():
            self._reveal(i)
        self._refresh()
        self.selection_changed.emit(self.selection())

    def _reveal(self, i):
        left, width = self._scroll.value(), self._line.width()
        if i*self._step < left:
            self._scroll.setValue(i*self._step)
        elif (i+1)*self._step-6 > left+width:
            self._scroll.setValue((i+1)*self._step-6-width)

    def _arrange(self):
        w = self._line.width()
        fit = max(1, (w+6)//120)
        self._step = max(108, min(148, (w+6)//fit))
        self._scroll.setPageStep(w)
        self._scroll.setSingleStep(self._step)
        self._scroll.setRange(0, max(0, len(self._rows)*self._step-6-w))
        self._summary.setVisible(w >= 390)
        self._schedule()

    def _range(self):
        start = self._scroll.value()
        return range(start//self._step, min(len(self._rows), (start+self._line.width())//self._step+1))

    def _job(self, e):
        return self._epoch, e.key, e.revision, self._step, self.devicePixelRatioF()

    def _schedule(self):
        self._line.update()
        if not self.isVisible() or self._provider is None:
            self._spin.stop()
            return
        visible = {self._job(self._rows[i]): self._rows[i] for i in self._range()}
        for job, token in self._queue.jobs.items():
            if job not in visible:
                token.cancel()
        pending = False
        for job, entry in visible.items():
            if entry.thumbnail is not None or job in self._cache:
                continue
            pending = True
            if job not in self._queue.jobs and len(self._queue.jobs) < self._parallel:
                self._queue.jobs[job] = CancelToken(30000)
                shape = QSize(self._step-18, 86)*self.devicePixelRatioF()
                QThreadPool.globalInstance().start(_Read(self._queue, job, entry, self._provider, shape))
        if pending and not self._spin.isActive():
            self._spin.start()
        elif not pending:
            self._spin.stop()

    def _loaded(self, job, image):
        token = self._queue.jobs.pop(job, None)
        try:
            if token is None:
                return
            token.check()
        except MedicalError as exc:
            if exc.code == "cancelled":
                self._schedule()
                return
            image = None
        index = self._by_key.get(job[1])
        if index in self._range() and job == self._job(self._rows[index]):
            self._cache[job] = image
            limit = max(self._capacity, len(self._range()))
            if len(self._cache) > limit:
                visible = {self._job(self._rows[i]) for i in self._range()}
                for key in tuple(self._cache):
                    if key not in visible:
                        del self._cache[key]
                        if len(self._cache) <= limit:
                            break
            if image is None:
                self.thumbnail_failed.emit(job[1])
        self._schedule()

    def _advance(self):
        self._angle = (self._angle+20)%360
        self._line.update()

    def _click(self, event):
        if event.button() != Qt.LeftButton:
            return
        self.setFocus(Qt.MouseFocusReason)
        i = int((event.position().x()+self._scroll.value())//self._step)
        if i in self._range():
            self.select(self._rows[i].key, extend=bool(event.modifiers() & Qt.ShiftModifier),
                        toggle=bool(event.modifiers() & Qt.ControlModifier))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End) and self._rows:
            i = self._by_key.get(self._current, -1)
            target = {Qt.Key_Left: i-1, Qt.Key_Right: i+1, Qt.Key_Home: 0, Qt.Key_End: len(self._rows)-1}
            self.select(self._rows[max(0, min(len(self._rows)-1, target[event.key()]))].key,
                        extend=bool(event.modifiers() & Qt.ShiftModifier))
            return
        super().keyPressEvent(event)

    def event(self, event):
        if event.type() == QEvent.DevicePixelRatioChange and hasattr(self, "_spin"):
            self._arrange()
        return super().event(event)

    def showEvent(self, event):
        super().showEvent(event)
        self._arrange()
        if self._current is not None:
            self._reveal(self._by_key[self._current])

    def hideEvent(self, event):
        if (timer := getattr(self, "_spin", None)) is not None and isValid(timer):
            self._spin.stop()
            self._queue.abort()
        super().hideEvent(event)

    def _paint(self, p):
        if not self._rows:
            label(p, QRectF(self._line.rect()), self._text("emptySeries"), "medical.muted")
            return
        for i in self._range():
            entry = self._rows[i]
            x = i*self._step-self._scroll.value()
            width = self._step-6
            selected = entry.key in self._selected
            rect = QRectF(x+1, 1, width-2, 143)
            box(p, rect, "primary.subtle" if selected else "bg.base",
                "primary" if selected else "border", 5)
            if selected:
                p.setPen(pen("primary", 1.6))
                p.drawRoundedRect(rect, 5, 5)
            job = self._job(entry)
            image = entry.thumbnail if entry.thumbnail is not None else self._cache.get(job)
            waiting = self._provider is not None and image is None and job not in self._cache
            thumb = QRectF(x+6, 6, width-12, 86)
            box(p, thumb, "medical.image" if image is not None else "bg.muted", radius=3)
            if image is not None and not image.isNull():
                sz = image.size().scaled(thumb.size().toSize(), Qt.KeepAspectRatio)
                target = QRectF(0, 0, sz.width(), sz.height())
                target.moveCenter(thumb.center())
                p.drawImage(target, image)
            elif waiting:
                spinner = QRectF(0, 0, 22, 22)
                spinner.moveCenter(thumb.center())
                draw_arc(p, spinner, 0, 360, pen("border.strong", 1.6))
                draw_arc(p, spinner, -self._angle, 100, pen("primary", 2))
            else:
                key = "readFailed" if job in self._cache else "noThumbnail"
                label(p, thumb, self._text(key), "medical.muted", "sm")
            if selected:
                r = QRectF(thumb.right()-22, 12, 16, 16)
                box(p, r, "medical.check", radius=4)
                p.setPen(pen("medical.bright", 1.8))
                line(p, r.x()+3, 20, r.x()+7, 24)
                line(p, r.x()+7, 24, r.x()+13, 16)
            align = Qt.AlignVCenter | Qt.AlignLeft
            label(p, QRectF(x+8, 96, width-16, 22), entry.title,
                  "primary" if selected else "medical.ink", "sm", align=align, weight="semibold")
            detail = self._text("reading") if waiting else self._text("frames", count=entry.count)
            label(p, QRectF(x+8, 118, width-16, 20), detail, "medical.muted", "sm", align=align)
