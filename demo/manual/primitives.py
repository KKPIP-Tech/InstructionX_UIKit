# -*- coding: utf-8 -*-
"""手册共用的文档页面、文本、分隔线和键盘可用的跳转控件。"""

from PySide6.QtCore import QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QFrame, QLabel, QLayout, QScrollArea, QSizePolicy,
    QVBoxLayout, QWidget,
)

from InstructionX_UIKit import get_icon
from InstructionX_UIKit.theme import T, ThemeManager, set_font, set_property
from InstructionX_UIKit.tokens import TokenState


def ink(role: str) -> QColor:
    return QColor(T("color." + role))


def icon(name: str, side: int, role="text.secondary"):
    return get_icon(name, size=side, color=T("color." + role))


class _Text(QLabel):
    """按真实文本宽度锁定所需行高，避免滚动容器压住最后一行。"""

    def setText(self, text):  # noqa: N802
        super().setText(text)
        if self.isVisible():
            self.reflow()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.oldSize().width() != event.size().width():
            self.reflow()

    def reflow(self):
        if self.wordWrap() and self.width() > 0:
            # QLabel.heightForWidth 包含原最小高度。首次展示或窄屏换行后
            # 必须先清空该限制，才能在更宽的页面重新测得较少的行数。
            if self.minimumHeight():
                self.setMinimumHeight(0)
            wanted = self.heightForWidth(self.width())
            if wanted > 0:
                self.setMinimumHeight(wanted)


def label(parent, text, scale="lg", weight="regular", role="primary", *, wrap=False):
    line = _Text(text, parent)
    line.setTextFormat(Qt.PlainText)
    line.setTextInteractionFlags(Qt.TextSelectableByMouse)
    set_property(line, "role", role)
    set_font(line, scale, weight)
    if wrap:
        line.setWordWrap(True)
        line.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
    else:
        line.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
    return line


def column(widget, gap="layout.gutter"):
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(T(gap))
    return layout


class Rule(QWidget):
    """不受全局 QFrame 主题边框影响的细分隔线。"""

    def __init__(self, parent, *, vertical=False):
        super().__init__(parent)
        if vertical:
            self.setFixedWidth(1)
        else:
            self.setFixedHeight(1)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), ink("border"))
        painter.end()


class Paper(QWidget):
    """与主题同步的阅读底色，不把局部样式下发给示例控件。"""

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(event.rect(), ink("bg.base"))
        painter.end()


class Link(QAbstractButton):
    """支持键盘、焦点环和可访问名称的页内链接。"""

    requested = Signal(str)

    def __init__(self, text, target="", parent=None, *, symbol="", after="", tone="primary",
                 scale="lg", weight="medium", pad="space.1", height="layout.nav.row_h",
                 wrap_before=""):
        super().__init__(parent)
        self.target = target
        self.symbol, self.after = symbol, after
        self.tone = tone
        self._scale, self._weight = scale, weight
        self._pad = T(pad)
        self._side = T("space.4")
        self._wrap_before = wrap_before
        self._row_height = T(height)
        self.setText(text)
        self.setAccessibleName(text)
        self.setAttribute(Qt.WA_Hover)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(self._row_height)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.clicked.connect(self._choose)
        ThemeManager.instance().theme_changed.connect(self.update)

    def _choose(self):
        self.requested.emit(self.target)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
            return
        super().keyPressEvent(event)

    def _font(self):
        return TokenState.instance().font(self._scale, self._weight)

    def sizeHint(self):
        width = QFontMetrics(self._font()).horizontalAdvance(self.text())
        gap = T("layout.icon.gap") if self.text() else 0
        width += (self._side + gap) * (bool(self.symbol) + bool(self.after))
        return QSize(width + self._pad * 2 + T("space.05"), self.height())

    def minimumSizeHint(self):
        width = min(self.sizeHint().width(), T("space.12")) if self.text() else self.sizeHint().width()
        return QSize(width, self.height())

    def _text_lines(self):
        # 只在指定的词边界换行，保留原始文字供检索与读屏使用。
        if self._wrap_before and self.width() < self.sizeHint().width():
            first, word, last = self.text().partition(self._wrap_before)
            if first and word:
                return first, word + last
        return (self.text(),)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._wrap_before and event.oldSize().width() != self.width():
            height = self._row_height
            if len(self._text_lines()) > 1:
                height = max(T("space.12"), 2 * QFontMetrics(self._font()).height())
            if self.height() != height:
                self.setFixedHeight(height)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.isChecked() or self.isDown()
        hot = self.underMouse() and self.isEnabled()
        color = "text.disabled" if not self.isEnabled() else (
            "primary" if active or hot else self.tone)
        focus = self.hasFocus() and self.window().isActiveWindow()
        bounds = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if active or hot or focus:
            p.setPen(QPen(ink("focus"), 1) if focus else Qt.NoPen)
            p.setBrush(ink("primary.subtle" if active else "bg.muted") if active or hot else Qt.NoBrush)
            p.drawRoundedRect(bounds, T("radius.md"), T("radius.md"))
        gap = T("layout.icon.gap")
        rect = self.rect().adjusted(self._pad, 0, -self._pad, 0)
        if self.symbol:
            area = QRect(rect.left(), 0, self._side, self.height())
            if not self.text():
                area.moveCenter(self.rect().center())
            icon(self.symbol, self._side, color).paint(p, area)
            rect.adjust(self._side + gap, 0, 0, 0)
        if self.after:
            right = QRect(rect.right() - self._side + 1, 0, self._side, self.height())
            icon(self.after, self._side, color).paint(p, right)
            rect.adjust(0, 0, -self._side - gap, 0)
        if self.text():
            p.setPen(ink(color))
            p.setFont(self._font())
            text = "\n".join(p.fontMetrics().elidedText(line, Qt.ElideRight, max(0, rect.width()))
                             for line in self._text_lines())
            p.drawText(rect, Qt.AlignLeft | Qt.AlignVCenter, text)
        p.end()


class Document(QScrollArea):
    """可定位章节的滚动页面。只限制文档版心，不干涉独立画布的大小。"""

    navigate_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.anchors = []
        self.setFrameShape(QFrame.NoFrame)
        self.setWidgetResizable(True)
        self.paper = Paper(self)
        self.body = column(self.paper, "space.4")
        self.body.setSizeConstraint(QLayout.SetMinimumSize)
        self.setWidget(self.paper)
        self._reflow()

    def section(self, text):
        self.body.addSpacing(T("space.2"))
        heading = label(self.paper, text, "title.lg", "semibold")
        self.body.addWidget(heading)
        self.anchors.append((text, heading))
        return heading

    def link(self, text, target, **kwargs):
        widget = Link(text, target, self.paper, **kwargs)
        widget.requested.connect(self.navigate_requested)
        return widget

    def _reflow(self):
        width = self.viewport().width()
        default = T("space.8") if width >= 820 else T("layout.page.pad")
        inset = max(default, (width - 1040) // 2)
        self.body.setContentsMargins(inset, T("space.7"), inset, T("space.12"))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow()
