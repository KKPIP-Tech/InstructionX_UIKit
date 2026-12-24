# -*- coding: utf-8 -*-
"""附件编辑器内部的多行输入、工具按钮和模型选择，使用 Qt 原生事件。"""

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QMenu, QPlainTextEdit, QSizePolicy

from ..i18n import bind_text, tr, watch
from .._screen import window_screen
from .._shadow import PathShadow, shadow_inset
from ..icons import get_icon, get_pixmap
from ..theme import T, set_font, set_property
from ._mixin import SizeMixin
from ._motion import Spring, unit
from ._popup_anchor import PopupAnchor
from .segmented import SegmentedControl


def local_files(mime):
    """识别本地文件 URL，不访问路径。"""
    return tuple(url.toLocalFile() for url in mime.urls() if url.isLocalFile() and url.toLocalFile())


class DraftEdit(QPlainTextEdit):
    """保留系统输入法与原生选择，支持粘贴或拖入本地路径。"""

    submit = Signal()
    files = Signal(object)
    metrics_changed = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.placeholder = ""
        self.fade = Spring(1)
        self._preedit = False
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setTabChangesFocus(True)
        self.setObjectName("composerDraft")
        bind_text(self, "composer.editor", "accessibleName")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(0)
        self.setStyleSheet(
            f"QPlainTextEdit#composerDraft {{ background: transparent; border: none; "
            f"padding: 0; font-size: {T('font.md')}px; }}")
        self.document().documentLayout().documentSizeChanged.connect(self._metrics)

    def _metrics(self, *_):
        self.metrics_changed.emit()

    def preferred_height(self):
        rows = max(3, min(8, self.document().size().height()))
        return round(rows * self.fontMetrics().lineSpacing() + T("space.1"))

    def keyPressEvent(self, event):  # noqa: N802
        if (not self._preedit and event.key() in (Qt.Key_Enter, Qt.Key_Return)
                and event.modifiers() & Qt.ControlModifier):
            event.accept()
            if not event.isAutoRepeat():
                self.submit.emit()
        else:
            super().keyPressEvent(event)

    def inputMethodEvent(self, event):  # noqa: N802
        self._preedit = bool(event.preeditString())
        super().inputMethodEvent(event)
        self.viewport().update()

    def canInsertFromMimeData(self, source):  # noqa: N802
        return source.hasText() or bool(local_files(source))

    def insertFromMimeData(self, source):  # noqa: N802
        if paths := local_files(source):
            self.files.emit(paths)
        elif source.hasText():
            self.insertPlainText(source.text())

    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
        if (self._preedit or not self.document().isEmpty()
                or not self.placeholder or self.fade.value <= 0.01):
            return
        with QPainter(self.viewport()) as p:
            amount = unit(self.fade.value)
            p.setOpacity(amount)
            p.setPen(QColor(T("color.text.tertiary")))
            box = QRectF(self.viewport().rect()).adjusted(2, -6 * (1 - amount), -2, 0)
            p.drawText(box, Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, self.placeholder)


class ModeControl(SegmentedControl):
    """沿用组件库的滑块和键盘行为。"""

    reduced = False

    def set_current(self, index, animate=True, emit=True):
        super().set_current(index, animate=animate and not self.reduced, emit=emit)


class ToolAction(SizeMixin, QAbstractButton):
    """由宿主组件统一驱动悬停、按下、旋转、切换和完成反馈。"""

    def __init__(self, kind, name_key, host, parent):
        super().__init__(parent)
        self.kind = kind
        self._host = host
        self._icons = {}
        self._hover = Spring()
        self._scale = Spring(1, stiffness=560, damping=24)
        self._angle = Spring(-16 if kind == "assist" else 0, stiffness=340, damping=25)
        self._change = Spring()
        self._old = ""
        self._check = Spring()
        self._returning = False
        self._icon = {"add": "plus", "assist": "magic-wand",
                      "submit": "arrow-up", "model": "cube"}[kind]
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        if kind == "model":
            watch(self, "_update_model_name")
            self._update_model_name()
        else:
            bind_text(self, name_key, "accessibleName")
            bind_text(self, name_key, "toolTip")
        self.setCheckable(kind == "assist")
        set_property(self, "role", "plain")
        self.set_size("md")
        if self.kind == "model":
            self.setMinimumWidth(66)
            self.setMaximumWidth(184)
            self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.pressed.connect(self._press)
        self.released.connect(self._release)
        self.toggled.connect(self._toggle)

    def _apply_size(self, size):
        self.setFixedHeight(self._control_height(size))
        if self.kind != "model":
            self.setFixedWidth(self.height())
        set_font(self, size, "medium")
        self.updateGeometry()

    def sizeHint(self):  # noqa: N802
        if self.kind == "model":
            return QSize(min(184, self.fontMetrics().horizontalAdvance(self.text()) + 58), self.height())
        return QSize(self.height(), self.height())

    def _press(self):
        self._scale.target = 0.86
        self._host._wake()

    def _release(self):
        self._scale.target = 1
        self._host._wake()

    def _toggle(self, checked):
        self._angle.target = 0 if checked else -16
        self._host._wake()

    def enterEvent(self, event):  # noqa: N802
        self._hover.target = 1
        self._host._wake()
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        self._hover.target = 0
        self._host._wake()
        super().leaveEvent(event)

    def add_feedback(self):
        self._angle.target += 90
        self._scale.snap(1.24)
        self._scale.target = 1
        self._host._wake()

    def confirm(self, show):
        self._returning = not show
        self._check.target = int(show)
        self._scale.snap(0.82 if show else 1.1)
        self._scale.target = 1
        self._host._wake()

    def advance(self, seconds, reduced):
        moving = False
        for spring in (self._hover, self._scale, self._angle, self._change, self._check):
            moving |= spring.advance(seconds, reduced)
        if self.kind == "add" and self._angle.value == self._angle.target:
            self._angle.snap(self._angle.value % 360)
        self.update()
        return moving

    def settle(self):
        self._hover.snap(0)
        self._scale.snap(1)
        self._angle.snap(self._angle.target)
        self._change.snap(1)
        self._check.snap(self._check.target)

    def _update_model_name(self):
        name = self.text()
        label = tr(self, "composer.model_name", name=name) if name else tr(self, "composer.model")
        self.setAccessibleName(label)
        self.setToolTip(name.replace("<", "＜") if name else label)

    def set_value(self, name):
        if name != self.text():
            self._old = self.text()
            self.setText(name)
            self._update_model_name()
            self._change.snap(0 if self.isVisible() and self._old else 1)
            self._change.target = 1
            self.updateGeometry()
            self._host._wake()

    def _glyph(self, p, name, x, y, ink, angle=0, size=16):
        key = name, ink, size
        if key not in self._icons:
            self._icons[key] = get_pixmap(name, size, T("color." + ink), 1.8)
        p.save()
        p.translate(x, y)
        p.rotate(angle)
        p.drawPixmap(QPointF(-size / 2, -size / 2), self._icons[key])
        p.restore()

    def _draw_model(self, p, rect, ink):
        y = rect.center().y()
        self._glyph(p, "cube", 15, y, ink, size=14)
        self._glyph(p, "nav-arrow-down", rect.right() - 13, y, ink, self._angle.value, 12)
        area = rect.adjusted(28, 2, -22, -2)
        p.setClipRect(area)
        phase = unit(self._change.value)
        for label, amount, dy in ((self._old, 1 - phase, -phase), (self.text(), phase, 1 - phase)):
            if amount:
                p.setOpacity(amount)
                p.setPen(QColor(T("color." + ink)))
                clipped = p.fontMetrics().elidedText(label, Qt.ElideRight, int(area.width()))
                p.drawText(area.translated(0, dy * 22), Qt.AlignVCenter | Qt.AlignLeft, clipped)

    def paintEvent(self, event):  # noqa: N802
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            r = QRectF(self.rect())
            x, y = r.center().x(), r.center().y()
            send = self.kind == "submit"
            confirming = send and self._check.value > 0.01
            enabled = self.isEnabled() or confirming
            hot = unit(self._hover.value) if enabled else 0
            face = "primary.subtle" if self.isChecked() or hot > 0.5 else "bg.base"
            ink = "primary" if self.isChecked() else "text.primary"
            if send:
                face = ("success" if confirming else "primary.hover" if hot > 0.5 else "primary")
                ink = "on.primary"
            if not enabled:
                face, ink = "bg.muted", "text.disabled"
            p.setBrush(QColor(T("color." + face)))
            key = "focus" if self.hasFocus() else "primary" if self.isChecked() else "border"
            p.setPen(QPen(QColor(T("color." + key)), 1.6 if self.hasFocus() else 1))
            radius = T("radius.md")
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), radius, radius)
            if not self._host.reduced_motion():
                p.translate(x, y)
                p.scale(self._scale.value, self._scale.value)
                p.translate(-x, -y)
            if self.kind == "model":
                self._draw_model(p, r, ink)
            elif send:
                p.setClipRect(r.adjusted(2, 2, -2, -2))
                t = unit(self._check.value)
                direction = -1 if self._returning else 1
                p.setOpacity(1 - t)
                self._glyph(p, self._icon, x, y - 20 * t * direction, ink)
                p.setOpacity(t)
                self._glyph(p, "check", x, y + 20 * (1 - t) * direction, ink)
            else:
                self._glyph(p, self._icon, x, y, ink, self._angle.value)


class _ModelMenu(QMenu):
    """保留 QMenu 的键盘和命中，圆角面板与阴影只绘制一次。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowFlags(self.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setObjectName("composerModelMenu")
        self._shadow = PathShadow("md")
        self.refresh_panel()

    def refresh_panel(self):
        self.inset = shadow_inset("md")
        padding = self.inset + T("space.1")
        self.setStyleSheet("QMenu#composerModelMenu { background: transparent; border: none; "
                           f"padding: {padding}px; }}")
        self.update()

    def _panel(self):
        m = self.inset
        return QRectF(self.rect()).adjusted(m, m, -m, -m)

    def mousePressEvent(self, event):  # noqa: N802
        if self.rect().contains(event.position().toPoint()) and not self._panel().contains(event.position()):
            self.close()
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event):  # noqa: N802
        panel = self._panel()
        radius = T("radius.lg")
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            self._shadow.draw_panel(painter, panel, radius)
            painter.setPen(QPen(QColor(T("color.border")), 1))
            painter.setBrush(QColor(T("color.bg.elevated")))
            painter.drawRoundedRect(panel.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
        super().paintEvent(event)


class ModelButton(ToolAction):
    """使用原生 QMenu 处理焦点、键盘、桌面边界和外部点击。"""

    changed = Signal(str)

    def __init__(self, host, parent):
        super().__init__("model", "composer.model", host, parent)
        self.menu = _ModelMenu(self)
        self._follow = PopupAnchor(self.menu, self._reposition)
        self.menu.triggered.connect(self._picked)
        self.menu.aboutToHide.connect(self._closed)
        self.clicked.connect(self._open)
        self._options = ()

    def set_options(self, options, current):
        self.menu.hide()
        self._options = tuple(options)
        self.menu.clear()
        for text in self._options:
            action = self.menu.addAction(text.replace("&", "&&"))
            action.setData(text)
        self.set_value(current)
        self.theme_icons()
        self.setVisible(bool(self._options))

    def _picked(self, action):
        self.changed.emit(action.data())

    def _closed(self):
        self._angle.target = 0
        self._host._wake()

    def theme_icons(self):
        checked = get_icon("check", 16, T("color.primary"))
        normal = get_icon("cube", 16, T("color.text.secondary"))
        for action in self.menu.actions():
            action.setIcon(checked if action.data() == self.text() else normal)

    def _open(self):
        if not self._options:
            return
        self._angle.target = 180
        self._host._wake()
        self.menu.popup(self._menu_position())
        if self.menu.isVisible():
            self._follow.follow(self)

    def _reposition(self):
        if self.menu.isVisible():
            self.menu.move(self._menu_position())

    def _menu_position(self):
        m = self.menu.inset
        self.menu.setMinimumWidth(self.width() + m * 2)
        target = QGuiApplication.screenAt(self.mapToGlobal(self.rect().center())) or window_screen(self)
        screen = target.availableGeometry()
        origin = self.mapToGlobal(QPoint())
        gap = T("space.1")
        size = self.menu.sizeHint().expandedTo(self.menu.minimumSize())
        x = max(screen.left(), min(origin.x() - m, screen.right() + 1 - size.width()))
        y = origin.y() - size.height() + m - gap
        below = origin.y() + self.height() + gap - m
        if y < screen.top() and below + size.height() <= screen.bottom() + 1:
            y = below
        return QPoint(x, max(screen.top(), min(y, screen.bottom() + 1 - size.height())))
