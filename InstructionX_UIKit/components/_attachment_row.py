# -*- coding: utf-8 -*-
"""附件快照及标签和预览卡共用的横向列表，组件不访问文件系统。"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from itertools import chain

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget
from shiboken6 import isValid

from ..i18n import bind_text, tr, watch
from ..icons import get_pixmap
from ..theme import T, set_property
from ..tokens import DENSITY_PROFILES, TokenState
from ._motion import MotionMixin, Spring, blend, unit


@dataclass(frozen=True, slots=True)
class Attachment:
    """附件的展示数据，缩略图由宿主准备。attachment_id 是不透明的稳定标识。"""

    attachment_id: str
    name: str
    title: str = ""
    detail: str = ""
    tag: str = ""
    icon: str = "page"
    color: str = "primary"
    thumbnail: QImage | None = field(default=None, repr=False)

    def __post_init__(self):
        for name in ("attachment_id", "name", "title", "detail", "tag", "icon"):
            if not isinstance(getattr(self, name), str):
                raise TypeError(f"附件字段 {name} 必须是字符串")
        if not self.attachment_id.strip() or not self.name.strip():
            raise ValueError("附件标识和名称不能为空")
        if self.color not in ("primary", "success", "warning", "danger", "text.secondary"):
            raise ValueError("请使用主题中的附件颜色角色")
        if self.thumbnail is not None:
            if not isinstance(self.thumbnail, QImage):
                raise TypeError("缩略图应为 QImage")
            object.__setattr__(self, "thumbnail", QImage(self.thumbnail))


def attachments(items: Iterable[Attachment | Mapping]) -> tuple[Attachment, ...]:
    """先完整验证，再替换视图。QImage 使用 Qt 的写时复制隔离外部修改。"""
    result = []
    keys = set()
    for item in items:
        if isinstance(item, Mapping):
            item = Attachment(**item)
        elif isinstance(item, Attachment):
            item = replace(item)
        else:
            raise TypeError("附件必须是 Attachment 或字段映射")
        if item.attachment_id in keys:
            raise ValueError(f"附件标识重复 {item.attachment_id!r}")
        keys.add(item.attachment_id)
        result.append(item)
    return tuple(result)


@dataclass(slots=True)
class _Tile:
    item: Attachment
    x: Spring = field(default_factory=Spring)
    width: Spring = field(default_factory=Spring)
    alpha: Spring = field(default_factory=lambda: Spring(damping=32, stiffness=450))
    lift: Spring = field(default_factory=Spring)
    delay: float = 0.0
    removing: bool = False


class AttachmentRow(MotionMixin, QWidget):
    """只有进入视口的项参与绘制和命中，离场项从数据中立即移除。"""

    activated = Signal(str)
    removed = Signal(str)
    changed = Signal()

    def __init__(self, presentation, reduced_motion, parent):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        set_property(self, "role", "plain")
        bind_text(self, "attachment.list", "accessibleName")
        self._init_motion(reduced_motion)
        self._items = ()
        self._tiles = []
        self._icons = {}
        self._hot = self._current = ""
        self._pressed = None
        self._offset = Spring()
        self._following = False
        self._total = 0
        self._rail = 0
        self._presentation = ""
        self.set_presentation(presentation)
        self.setFixedHeight(0)
        self.hide()
        self._describe()
        watch(self, "_describe")

    def sizeHint(self):  # noqa: N802
        return QSize(self._tile_w * 2, self.height())

    def _motion_theme(self, _key):
        self._icons.clear()
        self.update()

    def set_presentation(self, value):
        if value not in ("chips", "cards"):
            raise ValueError("附件展示应为 chips 或 cards")
        self._presentation = value
        cards = value == "cards"
        self._touch = self.property("density") == "touch"
        self._target = DENSITY_PROFILES["touch"].hit_target if self._touch else T("space.6")
        self._tile_w = T("space.16") * 2 + (T("space.6") if cards else T("space.3"))
        self._tile_h = T("space.16") * 2 if cards else max(self._target, T("layout.control.h.lg"))
        self._gap = T("layout.inline.gap")
        self._pad = T("layout.inset.pad_y")
        self._offset.snap(0)
        self._sync(False)
        if self._current:
            self._ensure_visible(self._current)
        self.updateGeometry()

    def presentation(self):
        return self._presentation

    def items(self):
        return tuple(replace(item) for item in self._items)

    def append_items(self, items):
        self.set_items(chain(self._items, items), follow=True)

    def set_items(self, items, *, animate=True, follow=False):
        new = attachments(items)
        if new == self._items:
            return
        old = {tile.item.attachment_id: tile for tile in self._tiles}
        ids = {item.attachment_id for item in new}
        current = self._current
        index = next((i for i, item in enumerate(self._items)
                      if item.attachment_id == current), 0)
        self._items = new
        if follow and new:
            self._current = new[-1].attachment_id
        elif current not in ids:
            self._current = new[min(index, len(new) - 1)].attachment_id if new else ""
        self._hot = self._hot if self._hot in ids else ""
        self._pressed = None
        self._following = follow
        visible = self.parentWidget().isVisible() if self.parentWidget() else self.isVisible()
        animate = animate and visible and not self._reduced_motion
        tiles = []
        for i, item in enumerate(new):
            tile = old.pop(item.attachment_id, None)
            if tile is None:
                tile = _Tile(item)
                tile.x.snap(i * (self._tile_w + self._gap))
            tile.item = item
            tile.removing = False
            tile.delay = 0
            tile.alpha.target = 1
            tile.width.target = self._tile_w
            tiles.append(tile)
        if animate:
            # 连续替换大批附件时只保留少量在屏幕上的离场图像。
            for tile in old.values():
                if (tile.x.value + self._tile_w < self._offset.value
                        or tile.x.value > self._offset.value + self.width()
                        or len(tiles) >= len(new) + 16):
                    continue
                if not tile.removing:
                    tile.delay = min(0.18, (len(tiles) - len(new)) * 0.045)
                tile.removing = True
                tile.alpha.target = tile.width.target = tile.lift.target = 0
                tiles.append(tile)
        self._tiles = tiles
        self._sync(animate)
        self._describe()
        self.changed.emit()

    def _sync(self, animate):
        step = self._tile_w + self._gap
        self._total = max(0, len(self._items) * step - self._gap)
        for i, tile in enumerate(self._tiles):
            if not tile.removing:
                tile.x.target = i * step
                tile.width.target = self._tile_w
            if not animate:
                tile.x.snap(tile.x.target)
                tile.width.snap(tile.width.target)
                tile.alpha.snap(tile.alpha.target)
                tile.delay = 0
        if not animate:
            self._tiles = [tile for tile in self._tiles if not tile.removing]
        self._scroll_limits()
        if not animate:
            self._offset.snap(self._offset.target)
        self._fit()
        if animate:
            self._wake()
        self.update()

    def _fit(self):
        wanted = self._tile_h + self._pad * 2 if self._tiles else 0
        if not wanted:
            self._offset.snap(0)
        if wanted != self.height():
            self.setFixedHeight(wanted)
        self.setVisible(bool(self._tiles))

    def _scroll_limits(self):
        self._rail = self._target if self._total > self.width() else 0
        self._maximum = max(0, self._total - self.width() + 2 * self._rail)
        self._offset.target = (self._maximum if self._following
                               else min(self._maximum, max(0, self._offset.target)))

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._scroll_limits()
        if self._offset.value != self._offset.target:
            self._wake()

    def remove(self, key):
        if not any(item.attachment_id == key for item in self._items):
            return False
        self.set_items(it for it in self._items if it.attachment_id != key)
        if isValid(self):
            self.removed.emit(key)
        return True

    def _advance(self, seconds):
        reduced = self._reduced_motion
        moving = self._offset.advance(seconds, reduced)
        for tile in self._tiles:
            if tile.delay > 0 and not reduced:
                tile.delay -= seconds
                moving = True
                continue
            for motion in (tile.width, tile.alpha, tile.x, tile.lift):
                moving |= motion.advance(seconds, reduced)
        self._tiles = [t for t in self._tiles if not t.removing or t.alpha.value > 0.001]
        self._fit()
        return moving

    def _suspend(self):
        super()._suspend()
        self._pressed = None
        self._hot = ""
        for tile in self._tiles:
            tile.lift.snap(0)

    def _rect(self, tile):
        return QRectF(self._rail + tile.x.value - self._offset.value,
                      self._pad - 2 * unit(tile.lift.value),
                      max(0, tile.width.value), self._tile_h)

    def _close_rect(self, rect):
        if self._touch:
            return QRectF(rect.right() - self._target, rect.top(), self._target, self._target)
        y = (rect.top() + 14 if self._presentation == "cards" else rect.center().y())
        return QRectF(rect.right() - 26, y - 12, 24, 24)

    def _hit(self, pos):
        if self._rail:
            if pos.x() < self._rail:
                return "", "prev"
            if pos.x() >= self.width() - self._rail:
                return "", "next"
        for tile in self._tiles:
            if tile.removing:
                continue
            box = self._rect(tile)
            if box.contains(pos):
                mode = "remove" if self._close_rect(box).contains(pos) else "open"
                return tile.item.attachment_id, mode
        return "", ""

    def _set_hot(self, key):
        if key != self._hot:
            self._hot = key
            for tile in self._tiles:
                tile.lift.target = int(key == tile.item.attachment_id)
            self._wake()

    def _move_scroll(self, delta):
        self._following = False
        value = min(self._maximum, max(0, self._offset.target + delta))
        if value == self._offset.target:
            return False
        self._offset.target = value
        self._wake()
        return True

    def _ensure_visible(self, key):
        for tile in self._tiles:
            if tile.item.attachment_id == key:
                left = tile.x.target - self._offset.target
                right = left + tile.width.target - (self.width() - 2 * self._rail)
                if left < 0 or right > 0:
                    self._move_scroll(left if left < 0 else right)
                break

    def _describe(self):
        item = next((f for f in self._items if f.attachment_id == self._current), None)
        self.setAccessibleDescription(
            tr(self, "attachment.item", name=item.name) if item else tr(self, "attachment.empty"))

    def wheelEvent(self, event):  # noqa: N802
        pixels, degrees = event.pixelDelta(), event.angleDelta()
        distance = pixels.x() or pixels.y() or (degrees.x() or degrees.y()) * self._tile_w / 120
        event.setAccepted(self._move_scroll(-distance))

    def mouseMoveEvent(self, event):  # noqa: N802
        key, mode = self._hit(event.position())
        self.setCursor(Qt.PointingHandCursor if mode else Qt.ArrowCursor)
        self._set_hot(key)

    def leaveEvent(self, event):  # noqa: N802
        self._set_hot("")
        super().leaveEvent(event)

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._pressed = self._hit(event.position())
            self._set_hot(self._pressed[0])
            self.update()
        else:
            event.ignore()

    def mouseReleaseEvent(self, event):  # noqa: N802
        action, self._pressed = self._pressed, None
        self.update()
        if event.button() != Qt.LeftButton or action != self._hit(event.position()):
            return
        key, mode = action
        if key:
            self._current = key
            self._describe()
        if mode in ("prev", "next"):
            self._move_scroll((1 if mode == "next" else -1) * (self._tile_w + self._gap))
        elif mode == "remove":
            self.remove(key)
        elif mode == "open":
            self.activated.emit(key)

    def keyPressEvent(self, event):  # noqa: N802
        keys = [f.attachment_id for f in self._items]
        if not keys:
            event.ignore()
            return
        key = event.key()
        if key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End):
            if key in (Qt.Key_Home, Qt.Key_End):
                pos = 0 if key == Qt.Key_Home else -1
            else:
                pos = keys.index(self._current) + (1 if key == Qt.Key_Right else -1)
                pos = min(len(keys) - 1, max(0, pos))
            self._current = keys[pos]
            self._ensure_visible(self._current)
            self._describe()
            self.update()
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.activated.emit(self._current)
        elif key in (Qt.Key_Delete, Qt.Key_Backspace):
            if not event.isAutoRepeat():
                self.remove(self._current)
        else:
            super().keyPressEvent(event)

    def event(self, event):
        if (event.type() == QEvent.DynamicPropertyChange and event.propertyName() == b"density"
                and hasattr(self, "_touch") and self._touch != (self.property("density") == "touch")):
            self.set_presentation(self._presentation)
        if event.type() in (QEvent.WindowDeactivate, QEvent.UngrabMouse):
            self._pressed = None
        if event.type() == QEvent.ToolTip:
            key, mode = self._hit(event.pos())
            item = next((f for f in self._items if f.attachment_id == key), None)
            if item is not None:
                text = tr(self, "attachment.remove", name=item.name) if mode == "remove" else item.name
                # 文件名是调用方数据，防止 Qt 把尖括号解释为富文本。
                QToolTip.showText(event.globalPos(), text.replace("<", "＜"), self)
                return True
        return super().event(event)

    def _icon(self, p, name, x, y, key="text.secondary", size=16):
        index = (name, key, size)
        if index not in self._icons:
            if len(self._icons) >= 64:
                self._icons.clear()
            try:
                self._icons[index] = get_pixmap(name, size, T("color." + key))
            except ValueError:
                self._icons[index] = get_pixmap("page", size, T("color." + key))
        p.drawPixmap(QPointF(x, y - size / 2), self._icons[index])

    @staticmethod
    def _text(p, box, text, role="text.primary", *, middle=False):
        p.setPen(QColor(T("color." + role)))
        mode = Qt.ElideMiddle if middle else Qt.ElideRight
        p.drawText(box, Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(text, mode, max(0, int(box.width()))))

    @staticmethod
    def _thumbnail(p, image, box):
        # 按中心裁切，原始像素交给 Qt 在当前 DPR 下采样。
        ratio = box.width() / box.height()
        w, h = min(image.width(), image.height() * ratio), min(image.height(), image.width() / ratio)
        crop = QRectF((image.width() - w) / 2, (image.height() - h) / 2, w, h)
        path = QPainterPath()
        r = T("radius.sm")
        path.addRoundedRect(box, r, r)
        p.save()
        p.setClipPath(path, Qt.IntersectClip)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(box, image, crop)
        p.restore()

    def _paint_tile(self, p, tile, box):
        item = tile.item
        key = item.attachment_id
        cards = self._presentation == "cards"
        selected = self.hasFocus() and self._current == key and not tile.removing
        active = self._hot == key or selected
        border = QColor(T("color.focus" if selected else "color.border"))
        surface = QColor(T("color.bg.base"))
        if not selected:
            border = blend(border, QColor(T("color.primary")), unit(tile.lift.value) * 0.65)
        if self._pressed == (key, "open"):
            surface = QColor(T("color.primary.subtle"))
        p.save()
        p.setOpacity(unit(tile.alpha.value) * (1.0 if self.isEnabled() else 0.55))
        p.setPen(QPen(border, 1.6 if selected else 1))
        p.setBrush(surface)
        radius = T("radius.md" if cards else "radius.lg")
        p.drawRoundedRect(box.adjusted(1, 1, -1, -1), radius, radius)
        p.setClipRect(box.adjusted(2, 1, -2, -1), Qt.IntersectClip)
        pad = T("layout.card.pad_x")
        x, y = box.x() + pad - 16 * (1 - unit(tile.alpha.value)), box.y()
        width = self._tile_w - 2 * pad
        thumbnail = item.thumbnail
        image = thumbnail is not None and not thumbnail.isNull()
        ts = TokenState.instance()
        if cards:
            p.setFont(ts.font("md", "medium"))
            if image:
                self._thumbnail(p, thumbnail, QRectF(x, y + pad, width, 76))
            else:
                title = item.title or item.name
                # 首行和次行按字形宽度折行，第二行省略超长尾部。
                fm = p.fontMetrics()
                room = width - (self._target - pad if self._touch else 8)
                first = fm.elidedText(title, Qt.ElideRight, room)
                second = ""
                if first != title:
                    first = first.rstrip("…")
                    second = title[len(first):]
                self._text(p, QRectF(x, y + 10, room, 20), first)
                top = y + 32
                if second:
                    self._text(p, QRectF(x, y + 30, width, 20), second)
                    top += 20
                p.setFont(ts.font("sm"))
                for i, line in enumerate(item.detail.splitlines()[:2]):
                    self._text(p, QRectF(x, top + i * 18, width, 18), line, "text.secondary")
            p.setFont(ts.font("sm", "medium"))
            label = item.tag or item.name
            label_w = min(p.fontMetrics().horizontalAdvance(label) + 32, width)
            tag = QRectF(x, box.bottom() - 32, label_w, 22)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T("color.bg.muted")))
            p.drawRoundedRect(tag, T("radius.sm"), T("radius.sm"))
            self._icon(p, item.icon, x + 4, tag.center().y(), item.color, 14)
            self._text(p, tag.adjusted(22, 0, -4, 0), label, middle=True)
        else:
            cy = box.center().y()
            if image:
                self._thumbnail(p, thumbnail, QRectF(x, cy - 8, 16, 16))
            else:
                self._icon(p, item.icon, x, cy, item.color)
            p.setFont(ts.font("md", "medium"))
            room = self._tile_w - pad - 26 - self._target
            self._text(p, QRectF(x + 22, cy - 12, room, 24), item.name, middle=True)

        if not cards or self._touch or active or tile.lift.value > 0.02:
            center = self._close_rect(box).center()
            if cards and not self._touch:
                p.setOpacity(p.opacity() * (1 if selected else unit(tile.lift.value)))
            if cards or self._pressed == (key, "remove"):
                p.setPen(QPen(QColor(T("color.border")), 1))
                p.setBrush(QColor(T("color.bg.elevated")))
                p.drawEllipse(center, 10, 10)
            self._icon(p, "xmark", center.x() - 7, center.y(),
                       "text.primary" if active else "text.secondary", 14)
        p.restore()

    def paintEvent(self, event):  # noqa: N802
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.save()
            area = QRectF(self.rect()).adjusted(self._rail, 0, -self._rail, 0)
            p.setClipRect(area)
            for tile in reversed(self._tiles):
                rect = self._rect(tile)
                if rect.width() > 4 and rect.intersects(area):
                    self._paint_tile(p, tile, rect)
            p.restore()
            if self._rail:
                for left, icon, enabled in ((0, "nav-arrow-left", self._offset.target > 0),
                                            (self.width() - self._rail, "nav-arrow-right",
                                             self._offset.target < self._maximum)):
                    self._icon(p, icon, left + (self._rail - 16) / 2, self.height() / 2,
                               "text.primary" if enabled else "text.disabled")
