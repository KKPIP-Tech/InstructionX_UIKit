# -*- coding: utf-8 -*-
"""分箱与多选素材浏览。扫描、解析、重链和磁盘操作只由宿主执行。"""

from dataclasses import replace
from math import ceil

from PySide6.QtCore import QEvent, QPersistentModelIndex, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QDrag, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..i18n import bind_text, tr, watch
from ..media._rows import ToolRow
from ..media._surface import Surface, ink
from ..media.assets import MediaAsset, MediaImport, ThumbnailRequest, Thumbnails, range_mime
from ..media.timing import rational
from ..theme import T, set_font
from .button import Button
from .line_edit import LineEdit
from .segmented import SegmentedControl
from .tree import Tree


def _frame_at(asset, fraction):
    # 代理或变帧率素材一律以原片的实际呈现时刻定位，排除端永远不作为缩略图请求。
    start = asset.at(asset.start)
    return min(asset.end-1, asset.frame_at(start+rational(fraction)*(asset.at(asset.end)-start)))


class _Folders(Tree):
    """只标明落点，拖入文件时不改变当前分箱与选择。"""

    def __init__(self, parent):
        super().__init__(parent=parent)
        self._target = QPersistentModelIndex()

    def mark(self, item=None):
        target = QPersistentModelIndex(self.indexFromItem(item)) if item else QPersistentModelIndex()
        if self._target != target:
            self._target = target
            self.viewport().update()

    def drawRow(self, painter, option, index):
        super().drawRow(painter, option, index)
        if index == self._target:
            painter.save()
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(ink("primary"), 2))
            radius = T("radius.sm")
            painter.drawRoundedRect(QRectF(option.rect).adjusted(1, 1, -1, -1), radius, radius)
            painter.restore()


class _Shelf(Surface):
    def __init__(self, owner, backend):
        super().__init__(owner, backend=backend)
        self.owner = owner
        self.offset = self.maximum = 0
        self.hits = []
        self.down = self.hover = self._last = None
        self._offline = {}
        self._relink_down = self._tag_hover = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._sample)
        self.setMinimumHeight(206)

    def grid(self):
        gap = T("layout.gutter")
        n = 1 if self.owner._compact else max(1, int((self.width()+gap)/(188+gap)))
        return n, (self.width()-(n-1)*gap)/n, 148 if n > 1 else 82, gap

    def _draw(self, p):
        v = self.owner
        items = v._shown
        columns, w, h, gap = self.grid()
        step = h+gap
        total = len(items)+v._pending_count()
        self.maximum = max(0, ceil(total/columns)*step-gap-self.height())
        self.offset = min(self.maximum, self.offset)
        self.hits = []
        self._offline.clear()
        requested = []
        if not total:
            p.text(QRectF(self.rect()), v._empty_message(), "text.secondary", "center")
        row0 = max(0, self.offset//step-1)
        end = min(total, columns*(ceil((self.height()+self.offset)/step)+1))
        for i in range(row0*columns, end):
            y = (i//columns)*step-self.offset
            x = (i % columns)*(w+gap)
            r = QRectF(x+1, y+1, max(1, w-2), h-2)
            visible = r.intersects(QRectF(self.rect()))
            hero = QRectF(x+6, y+6, max(1, w-12) if columns > 1 else min(124, w*.4), 94 if columns > 1 else 70)
            if i >= len(items):
                if visible:
                    p.box(r, "bg.subtle", T("radius.md"), border="border.subtle")
                    p.box(hero, "bg.muted", T("radius.sm"))
                    p.text(r, tr(v, "media.scanning"), "text.secondary", "center")
                continue
            key = items[i]
            a = v._assets[key]
            selected = key in v._selected
            frame = self.hover[1] if self.hover and self.hover[0] == key else _frame_at(a, .5)
            dpr = self.devicePixelRatioF()
            size = max(1, round(hero.width()*dpr)), max(1, round(hero.height()*dpr))
            can_show = a.online or a.proxy
            req = ThumbnailRequest.for_asset(a, frame, size, int(not visible))
            if can_show:
                requested.append(req)
            if not visible:
                continue
            self.hits.append((r, hero, key))
            p.box(r, "primary.subtle" if selected else "bg.subtle", T("radius.md"),
                  border="primary" if selected else "border.subtle", width=2 if selected else 1)
            image = v._images.get(req)
            if image:
                p.image(hero, image)
            else:
                p.box(hero, "bg.muted", T("radius.sm"))
                msg = "offline" if not can_show else "decodeError" if req.key in v._images.failed else "loading"
                p.text(hero, tr(v, "media."+msg), "text.secondary", "center")
            if selected and hero.width() >= 28:
                cx, cy = hero.right()-12, hero.top()+12
                p.dot(cx, cy, 9, "primary", border="on.primary")
                p.line(cx-4, cy, cx-1, cy+3, "on.primary", 2)
                p.line(cx-1, cy+3, cx+4, cy-3, "on.primary", 2)
            if a.proxy or not a.online:
                name = "proxy" if a.online else "offlineProxy" if a.proxy else "relink"
                label = tr(v, "media."+name)
                available = hero.width()-(28 if selected else 8)
                if name == "offlineProxy" and p.text_width(label, "xs")+16 > available:
                    label = tr(v, "media.proxyOnly")
                width = min(p.text_width(label, "xs")+16, available)
                if width > 0:
                    tag = QRectF(hero.x()+4, hero.y()+4, width, 20)
                    p.box(tag, ink("bg.base", .94), 4)
                    p.text(tag, label, "primary", "center", "xs")
                    if not a.online:
                        self._offline[key] = tag
            seconds = float(a.at(a.end)-a.at(a.start))
            time = a.clock.timecode(frame) if self.hover and self.hover[0] == key else f"{seconds:.2f} s"
            badge_w = min(86, hero.width()-4)
            badge = QRectF(hero.right()-badge_w-2, hero.bottom()-22, badge_w, 20)
            p.box(badge, ink("bg.base", .94), 4)
            p.text(badge, time, "text.primary", "center", "xs")
            ox, oy = (x+8, y+102) if columns > 1 else (hero.right()+gap, y+18)
            tw = max(0, x+w-ox-8)
            p.text(QRectF(ox, oy, tw, 20), a.title, "primary" if selected else "text.primary", bold=True)
            meta = [" × ".join(map(str, a.dimensions))] if a.dimensions else []
            if a.kind == "video":
                meta.append(f"{float(a.frame_rate):g} fps")
            meta.append(" + ".join(a.groups) or tr(v, "media.noAudio"))
            p.text(QRectF(ox, oy+20, tw, 20), "  ·  ".join(meta), "text.secondary", scale="xs")
        v._images.update(requested)
        if self.maximum:
            size = max(16, self.height()**2/(self.height()+self.maximum))
            p.box(QRectF(self.width()-5, self.offset*(self.height()-size)/self.maximum, 4, size),
                  ink("text.secondary", .64), 2)

    def _at(self, pos):
        return next(((key, hero) for rect, hero, key in self.hits if rect.contains(pos)), (None, None))

    def _offline_at(self, key, pos):
        if key in self._offline and self._offline[key].contains(pos):
            asset = self.owner._assets.get(key)
            if asset and not asset.online:
                return key, asset.revision
        return None

    def mousePressEvent(self, event):
        key, _ = self._at(event.position())
        if event.button() == Qt.LeftButton and key:
            self.down = None
            self._relink_down = self._offline_at(key, event.position())
            if self._relink_down:
                self._end_preview()
                return
            v = self.owner
            keys = list(v._selected) if event.modifiers() & Qt.ControlModifier else []
            if key in keys:
                keys.remove(key)
            else:
                keys.append(key)
            v.set_selection(keys, primary=key if key in keys else None)
            self.down = (key, event.position()) if key in keys else None
            v.selection_changed.emit(v._selected, v._primary)

    def mouseReleaseEvent(self, event):
        self.down = None
        pressed, self._relink_down = self._relink_down, None
        if pressed and event.button() == Qt.LeftButton:
            key, _ = self._at(event.position())
            if pressed == self._offline_at(key, event.position()):
                self.owner.relink_requested.emit(key)

    def mouseDoubleClickEvent(self, event):
        key, _ = self._at(event.position())
        if key and not self._offline_at(key, event.position()):
            self.owner.asset_activated.emit(key)

    def mouseMoveEvent(self, event):
        if self.down and event.buttons() & Qt.LeftButton:
            key, start = self.down
            if (event.position()-start).manhattanLength() >= 8:
                self.down = None
                span = self.owner._confirm_range(key)
                if span is not None:
                    drag = QDrag(self)
                    drag.setMimeData(range_mime(span))
                    drag.exec(Qt.CopyAction)
                    drag.deleteLater()
            return
        key, hero = self._at(event.position())
        if self._relink_down or self._offline_at(key, event.position()):
            if self._tag_hover != key:
                self._end_preview()
                self._tag_hover = key
                self.setToolTip(tr(self.owner, "media.relink"))
                self.setCursor(Qt.PointingHandCursor)
            return
        if self._tag_hover is not None:
            self._end_preview()
        if key and hero.contains(event.position()):
            a = self.owner._assets[key]
            if not (a.online or a.proxy):
                self._end_preview()
                return
            t = min(1, max(0, (event.position().x()-hero.x())/hero.width()))
            self._last = key, _frame_at(a, t)
            self.setToolTip(a.title)
        else:
            self._end_preview()
            return
        if not self.timer.isActive():
            self.timer.start(16)

    def _sample(self):
        if self.hover != self._last:
            self.hover = self._last
            self.owner.preview_requested.emit(self.hover)
            self.redraw()

    def _end_preview(self):
        self.timer.stop()
        if self._tag_hover is not None:
            self._tag_hover = None
            self.unsetCursor()
        self.setToolTip("")
        self._last = None
        self._sample()

    def invalidate_cards(self):
        # 布局更新后，下一次完成绘制前不得命中上版素材的区域。
        self.hits.clear()
        self._offline.clear()
        self._relink_down = self.down = None
        self._end_preview()

    def event(self, event):
        if event.type() in (QEvent.WindowDeactivate, QEvent.Hide, QEvent.UngrabMouse) and hasattr(self, "timer"):
            self._relink_down = self.down = None
            self._end_preview()
        return super().event(event)

    def resizeEvent(self, event):
        self.invalidate_cards()
        super().resizeEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self.redraw()

    def leaveEvent(self, event):
        self._end_preview()
        super().leaveEvent(event)

    def wheelEvent(self, event):
        delta = event.pixelDelta().y() or event.angleDelta().y()
        pos = max(0, min(self.maximum, self.offset-delta))
        if pos != self.offset:
            self.offset = pos
            self.invalidate_cards()
            self.redraw()
            event.accept()
        else:
            event.ignore()


class MediaBin(QWidget):
    """分箱、缩略图和源取段。导入和重链均由宿主授权并回填。"""

    thumbnail_requested = Signal(object)
    request_cancelled = Signal(object)
    selection_changed = Signal(object, object)
    preview_requested = Signal(object)
    insert_requested = Signal(object)
    asset_activated = Signal(str)
    relink_requested = Signal(str)
    remove_requested = Signal(str, int)
    browse_requested = Signal(str)
    import_requested = Signal(object)
    _kinds = ("allMedia", "video", "audio", "caption")

    def __init__(self, parent=None, *, backend="auto", compact=False):
        super().__init__(parent)
        self._compact = bool(compact)
        self._assets, self._ranges = {}, {}
        self._folder = ""
        self._revision = -1
        self._selected = self._shown = ()
        self._primary = self._batch = None
        self._results = {}
        self._batch_paths = frozenset()
        self._failed = 0
        self._accept = None
        self._import_hint = self._base_status = ""
        self._folders = ()
        self._images = Thumbnails(self)
        self._images.requested.connect(self.thumbnail_requested)
        self._images.cancelled.connect(self.request_cancelled)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(T("layout.inline.gap"))
        row = self._head = ToolRow(self)
        title = QLabel(self)
        set_font(title, "title.sm", "semibold")
        bind_text(title, "media.mediaBin")
        row.addWidget(title)
        row.addStretch(1)
        self._filter = SegmentedControl(parent=self)
        bind_text(self._filter, "media.mediaBin", "accessibleName")
        row.addWidget(self._filter)
        self._browse = Button(variant="primary", parent=self)
        bind_text(self._browse, "media.addFiles")
        row.addWidget(self._browse)
        col.addWidget(row)
        body = QHBoxLayout()
        body.setSpacing(T("layout.gutter"))
        panel = QWidget(self)
        panel.setMaximumWidth(164)
        left = QVBoxLayout(panel)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(T("layout.inline.gap"))
        self._query = LineEdit(parent=panel)
        bind_text(self._query, "media.assetSearch", "placeholderText")
        bind_text(self._query, "media.assetSearch", "accessibleName")
        self._query.setAcceptDrops(False)
        self._tree = _Folders(panel)
        bind_text(self._tree, "media.bins", "accessibleName")
        self._hint = QLabel(panel)
        bind_text(self._hint, "media.dropFiles")
        self._hint.setWordWrap(True)
        set_font(self._hint, "sm")
        left.addWidget(self._query)
        left.addWidget(self._tree, 1)
        left.addWidget(self._hint)
        self._clear_filter = Button(parent=panel)
        bind_text(self._clear_filter, "media.clearFilter")
        self._clear_filter.clicked.connect(self._reset_filter)
        left.addWidget(self._clear_filter)
        self._view = _Shelf(self, backend)
        self._images.ready.connect(self._view.redraw)
        bind_text(self._view, "media.mediaBin", "accessibleName")
        body.addWidget(panel)
        body.addWidget(self._view, 1)
        col.addLayout(body, 1)
        row = self._foot = ToolRow(self)
        self._field_key = None
        self._fields = []
        for key in ("firstFrame", "lastFrame"):
            edit = LineEdit(parent=self)
            bind_text(edit, "media."+key, "accessibleName")
            bind_text(edit, "media."+key, "placeholderText")
            bind_text(edit, "media."+key, "toolTip")
            row.addWidget(edit, 1)
            edit.setAcceptDrops(False)
            edit.textEdited.connect(self._refresh)
            self._fields.append(edit)
        self._buttons = {}
        for key, callback in (("insert", self._send), ("relink", self._relink),
                              ("remove", self._remove), ("retry", self.retry_failed)):
            button = Button(parent=self)
            bind_text(button, "media."+key)
            button.clicked.connect(callback)
            self._buttons[key] = button
            row.addWidget(button)
        col.addWidget(row)
        self._summary = QLabel(self)
        self._summary.setTextFormat(Qt.PlainText)
        self._summary.setWordWrap(True)
        set_font(self._summary, "sm")
        col.addWidget(self._summary)
        self._query.textChanged.connect(self._filter_items)
        self._filter.currentChanged.connect(self._filter_items)
        self._tree.currentItemChanged.connect(self._choose_folder)
        self._browse.clicked.connect(self._import)
        self._chrome = (self._head, panel, self._foot, self._summary)
        self.set_compact(compact)
        watch(self)
        self._retranslate()

    def set_compact(self, compact):
        """只保留单列素材卡片。仍可由宿主选择、设置源区间并接收拖放请求。"""
        self._compact = bool(compact)
        for item in self._chrome:
            item.setVisible(not compact)
        self._clear_target()
        self.setAcceptDrops(not compact)
        self._view.offset = 0
        self._view.invalidate_cards()
        self._view.redraw()

    def _retranslate(self):
        i = self._filter.current()
        self._filter.set_items([tr(self, "media."+k) for k in ("all", *self._kinds[1:])], emit=False)
        self._filter.set_current(max(0, i), animate=False, emit=False)
        self._rebuild_tree()
        self._filter_items()

    def _rebuild_tree(self):
        self._clear_target()
        self._tree.blockSignals(True)
        self._tree.clear()
        root = self._tree.add_item(tr(self, "media.allMedia"))
        root.setData(0, Qt.UserRole, "")
        self._tree.setCurrentItem(root)
        for folder in self._folders:
            item = self._tree.add_item(folder, parent=root)
            item.setData(0, Qt.UserRole, folder)
            if folder == self._folder:
                self._tree.setCurrentItem(item)
        root.setExpanded(True)
        self._tree.blockSignals(False)

    def _choose_folder(self, item, previous):
        if item:
            self._folder = item.data(0, Qt.UserRole)
            self._filter_items()

    def _filtered(self):
        return self._filter.current() > 0 or bool(self._query.text())

    def _empty_message(self):
        if self._filtered():
            return tr(self, "media.nothingFound")
        return (self._folder or tr(self, "media.allMedia"))+"  ·  "+tr(self, "media.emptyBin")

    def _reset_filter(self):
        self._filter.set_current(0, animate=False, emit=False)
        if self._query.text():
            self._query.clear()
        else:
            self._filter_items()

    def _pending_count(self):
        # 宿主尚未给出元数据。不能把路径当成素材标识，也不能猜测它匹配哪个筛选。
        if (not self._batch or self._filtered() or
                (self._folder and self._folder != self._batch.folder)):
            return 0
        return len(self._batch.paths)-len(self._results)

    def _filter_items(self):
        self._clear_target()
        kind = self._kinds[self._filter.current()]
        q = self._query.text().casefold()
        self._shown = tuple(a.id for a in self._assets.values() if
                            (not self._folder or a.folder == self._folder) and
                            (kind == "allMedia" or a.kind == kind) and q in a.title.casefold())
        reset = self._filtered() and not self._shown
        self._clear_filter.setVisible(reset)
        self._hint.setVisible(not reset)
        self._view.offset = 0
        self._view.invalidate_cards()
        self._images.clear()
        self._refresh()
        self._view.redraw()

    def set_assets(self, assets, *, revision, folders=()):
        """接收完整快照并恢复仍然存在的选择、源范围与可见锚点。"""
        if revision < self._revision:
            return False
        assets = tuple(assets)
        index = {a.id: a for a in assets}
        if len(assets) != len(index):
            raise ValueError("素材 ID 重复")
        if any(k in self._assets and self._assets[k].revision > v.revision for k, v in index.items()):
            return False
        hits = self._view.hits
        anchor = hits[0][2] if hits else None
        self._assets, self._revision = index, revision
        self._folders = tuple(dict.fromkeys((*folders, *(a.folder for a in assets if a.folder))))
        if self._folder not in self._folders:
            self._folder = ""
        self._ranges = {key: pair for key, pair in self._ranges.items() if key in index
                        and index[key].start <= pair[0] < pair[1] <= index[key].end}
        self._rebuild_tree()
        self.set_selection([k for k in self._selected if k in index],
                           primary=self._primary if self._primary in index else None)
        self._filter_items()
        if anchor in self._shown:
            n, _, h, gap = self._view.grid()
            self._view.offset = (self._shown.index(anchor)//n)*(h+gap)
        return True

    def set_selection(self, ids, *, primary=None):
        ids = tuple(dict.fromkeys(ids))
        if any(k not in self._assets for k in ids) or (primary is not None and primary not in ids):
            raise ValueError("选区含未知素材")
        self._selected = ids
        self._primary = primary if primary else (ids[-1] if ids else None)
        self._refresh()
        self._view.redraw()

    def selection(self):
        return self._selected

    def viewport(self):
        return self._view

    def set_proxy_state(self, key, proxy, *, mapped=False, online=None, revision):
        asset = self._assets[key]
        if revision <= asset.revision:
            return False
        updated = replace(asset, proxy=proxy, proxy_mapped=mapped, revision=revision,
                          online=asset.online if online is None else online)
        self._assets[key] = updated
        self._view._offline.pop(key, None)
        if self._view._relink_down and self._view._relink_down[0] == key:
            self._view._relink_down = None
        if self._view._tag_hover == key or any(item and item[0] == key for item in
                                                (self._view.hover, self._view._last, self._view.down)):
            self._view.down = None
            self._view._end_preview()
        self._images.clear(reset=True)
        self._refresh()
        self._view.redraw()
        return True

    def set_asset_range(self, key, first, last):
        """输入包含两端的可见帧，内部与对外的源范围均为左闭右开。"""
        asset = self._assets[key]
        if not asset.editable:
            return False
        r = asset.source_range(first, last+1)
        self._ranges[key] = r.start, r.end
        if key == self._primary:
            self._field_key = None
        self._refresh()
        return True

    def asset_range(self, key):
        return self._assets[key].source_range(*self._ranges.get(key, ()))

    def put_thumbnail(self, request, image, *, actual_pts=None):
        return self._images.put(request, image, actual_pts=actual_pts)

    def _draft_range(self, asset):
        try:
            first, last = (int(f.text()) for f in self._fields)
            return asset.source_range(first, last+1)
        except ValueError:
            return None

    def _refresh(self):
        asset = self._assets.get(self._primary)
        span = self.asset_range(asset.id) if asset else None
        # 重新点选、代理更新和翻译不应丢弃尚未插入的取段。源时间轴变化则重新填入。
        key = (asset.id, asset.start, asset.end, asset.clock, asset.end_pts,
               span.start, span.end) if asset else None
        if key != self._field_key:
            self._field_key = key
            self._fields[0].setText(str(span.start) if span else "")
            self._fields[1].setText(str(span.end-1) if span else "")
        if asset and asset.editable:
            span = self._draft_range(asset)
        self._buttons["insert"].setEnabled(bool(asset and asset.editable and span))
        for k in ("relink", "remove"):
            self._buttons[k].setEnabled(bool(asset))
        desc = [tr(self, "media.sourceSummary", shown=len(self._shown), selected=len(self._selected))]
        if not self._shown and not self._pending_count():
            desc.append(self._empty_message())
        for field in self._fields:
            field.setEnabled(bool(asset and asset.editable))
        if asset:
            desc.append(asset.title)
            if span:
                desc.append(f"{float(asset.at(span.end)-asset.at(span.start)):.3f} s")
                desc.append(" + ".join(span.channels) or tr(self, "media.noAudio"))
                desc.append(tr(self, "media.sourceHandles", head=span.start-asset.start, tail=asset.end-span.end))
            else:
                desc.append(tr(self, "media.invalidRange"))
            desc.append(tr(self, "media.references", count=asset.references))
            if not asset.online:
                desc.append(tr(self, "media.offlineProxy" if asset.proxy else "media.offline"))
                if asset.proxy and not asset.proxy_mapped:
                    desc.append(tr(self, "media.noMapping"))
        if self._batch and (self._failed or len(self._results) < len(self._batch.paths)):
            desc.append(self._import_status())
        self._set_status("  ·  ".join(desc))

    def _set_status(self, text):
        self._base_status = text
        message = self._import_hint or text
        self._summary.setText(message)
        self._view.setAccessibleDescription(message)

    def _clear_target(self):
        self._tree.mark()
        if self._import_hint:
            self._import_hint = ""
            self._set_status(self._base_status)

    def _confirm_range(self, key):
        asset = self._assets.get(key)
        if key != self._primary or not asset or not asset.editable:
            return None
        span = self._draft_range(asset)
        if span is None:
            self._refresh()
            return None
        self.set_asset_range(key, span.start, span.end-1)
        return span

    def _send(self):
        span = self._confirm_range(self._primary)
        if span is not None:
            self.insert_requested.emit(span)

    def _import(self):
        self.browse_requested.emit(self._folder)

    def _relink(self):
        if self._primary:
            self.relink_requested.emit(self._primary)

    def check_relink(self, key, replacement, mapping=None):
        """仅列出差异。宿主明确确认后才能通过 set_assets 发布新版。"""
        issues = self._assets[key].relink_issues(replacement, mapping)
        if issues:
            self._set_status(tr(self, "media.unmappedGroups")+"  ·  "+
                             " / ".join(f"{k} {v}" for k, v in issues))
        return issues

    def _remove(self):
        if self._primary:
            asset = self._assets[self._primary]
            self.remove_requested.emit(asset.id, asset.references)

    def set_import_filter(self, accept):
        """传入路径判定函数。路径读取和目录扫描由宿主处理。"""
        self._accept = accept
        self._clear_target()

    def _accepted(self, paths):
        return tuple(p for p in dict.fromkeys(paths) if p and (not self._accept or self._accept(p)))

    def _target(self, event, *, drop=False):
        # 组件没有权限移动源文件。筛选以实际落点事件为准，每条路径只判断一次。
        paths = ()
        if self.acceptDrops() and event.possibleActions() & Qt.CopyAction:
            paths = tuple(dict.fromkeys(u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()))
        accepted = self._accepted(paths)
        if not accepted:
            self._clear_target()
            event.ignore()
            return
        tree = self._tree
        pos = tree.viewport().mapFrom(self, event.position().toPoint())
        item = tree.itemAt(pos) if tree.viewport().rect().contains(pos) else None
        item = item or tree.currentItem()
        folder = item.data(0, Qt.UserRole) if item else self._folder
        event.setDropAction(Qt.CopyAction)
        event.accept()
        if drop:
            self._clear_target()
            self._start_import(accepted, folder)
            return
        tree.mark(item)
        counts = tr(self, "media.importPreview", accepted=len(accepted), rejected=len(paths)-len(accepted))
        self._import_hint = tr(self, "media.importFolder", folder=folder or tr(self, "media.allMedia"),
                               counts=counts)
        self._set_status(self._base_status)

    def dragEnterEvent(self, event):
        self._target(event)

    def dragMoveEvent(self, event):
        self._target(event)

    def dragLeaveEvent(self, event):
        self._clear_target()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._target(event, drop=True)

    def request_import(self, paths, folder=None):
        accepted = self._accepted(paths)
        if not accepted:
            return None
        return self._start_import(accepted, self._folder if folder is None else folder)

    def _start_import(self, paths, folder):
        batch = self._batch = MediaImport(paths, folder)
        self._results.clear()
        self._failed = 0
        self._batch_paths = frozenset(paths)
        self._set_status(self._import_status())
        self._view.redraw()
        self.import_requested.emit(batch)
        return batch

    def _import_status(self):
        return tr(self, "media.importStatus", completed=len(self._results),
                  total=len(self._batch.paths), failed=self._failed)

    def report_import(self, batch_id, results):
        """以路径合并宿主反馈。空错误文本表示单项成功，过期批次不会回写。"""
        if not self._batch or self._batch.batch_id != batch_id:
            return False
        for path, error in results.items():
            if path in self._batch_paths:
                self._failed += bool(error)-bool(self._results.get(path))
                self._results[path] = error
        self._set_status(self._import_status())
        self._view.redraw()
        return True

    def retry_failed(self):
        self._images.retry()
        paths = tuple(p for p, error in self._results.items() if error)
        if paths and self._batch and len(self._results) == len(self._batch.paths):
            return self.request_import(paths, self._batch.folder)
        return None

    def hideEvent(self, event):
        self._clear_target()
        self._view.invalidate_cards()
        self._images.clear()
        super().hideEvent(event)
