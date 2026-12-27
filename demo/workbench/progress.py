# -*- coding: utf-8 -*-
"""组合工作台的属性面板与进度预览。滑杆、圆环和进度条都使用真实控件。"""

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QButtonGroup, QFrame, QGraphicsScene, QGraphicsView,
    QGraphicsProxyWidget, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QSizePolicy,
    QVBoxLayout, QWidget,
)

from InstructionX_UIKit.components import CircleProgress, ProgressBar, Slider, Switch
from InstructionX_UIKit.icons import get_icon
from InstructionX_UIKit.theme import T, ThemeManager, set_font, set_property


def caption(parent, text, scale="md", weight="medium", role="primary"):
    line = QLabel(text, parent)
    line.setTextFormat(Qt.PlainText)
    set_font(line, scale, weight)
    set_property(line, "role", role)
    return line


def divider(parent):
    rule = QFrame(parent)
    rule.setFixedHeight(1)
    rule.setProperty("separator", True)
    return rule


class Swatch(QAbstractButton):
    """令牌色块支持鼠标、键盘和读屏。"""

    def __init__(self, parent, token, title):
        super().__init__(parent)
        self.token = token
        self.setAccessibleName(title)
        self.setToolTip(f"{title} · {token}")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(T("layout.control.h.lg"))
        ThemeManager.instance().theme_changed.connect(self.update)

    def paintEvent(self, event):
        pad = T("space.1")
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            rect = QRectF(self.rect()).adjusted(pad, pad, -pad, -pad)
            painter.setBrush(QColor(T(self.token)))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(rect, T("radius.sm"), T("radius.sm"))
            if self.isChecked() or self.hasFocus() or self.underMouse():
                name = "color.primary" if self.isChecked() else "color.border.strong"
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(QColor(T(name)), 2 if self.hasFocus() else 1))
                painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1),
                                        T("radius.md"), T("radius.md"))


class ProgressInspector(QScrollArea):
    """左右分离后仍编辑同一组参数。面板变矮时可以滚动。"""

    changed = Signal()

    def __init__(self, parent, en=False):
        super().__init__(parent)
        self.en = en
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMinimumWidth(T("layout.sidebar.w") - T("space.12"))
        body = QWidget(self)
        self.setWidget(body)
        layout = QVBoxLayout(body)
        margin = T("space.4")
        layout.setContentsMargins(margin, margin - T("space.05"), margin, margin)
        layout.setSpacing(0)
        head = QHBoxLayout()
        head.setSpacing(T("layout.nav.pad_x"))
        self.badge = QLabel(body)
        self.badge.setAlignment(Qt.AlignCenter)
        side = T("layout.control.h.lg")
        self.badge.setFixedSize(side, side)
        head.addWidget(self.badge)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(caption(body, "CircleProgress", "title.sm", "semibold"))
        titles.addWidget(caption(body, "Component" if en else "组件", "xs", "regular", "secondary"))
        head.addLayout(titles, 1)
        layout.addLayout(head)
        layout.addSpacing(T("space.6"))
        self.value, self.diameter, self.stroke = (
            self._field(layout, title, low, high, start, unit)
            for title, low, high, start, unit in (
                ("Value" if en else "进度值", 0, 100, 47, "%"),
                ("Diameter" if en else "直径", 64, 196, 148, " px"),
                ("Stroke" if en else "线宽", 2, 21, 12, " px"),
            )
        )
        layout.addSpacing(T("space.05"))
        self.preview = self._toggle(layout, "Preview" if en else "预览", True)
        self.enabled = self._toggle(layout, "Enabled" if en else "启用", True)
        self.readonly = self._toggle(layout, "Read only" if en else "只读", False)
        layout.addSpacing(T("space.2"))
        layout.addWidget(divider(body))
        layout.addSpacing(T("space.6"))
        layout.addWidget(caption(body, "Status colors" if en else "状态颜色", weight="semibold"))
        layout.addSpacing(T("space.3"))
        colors = QHBoxLayout()
        colors.setSpacing(T("space.05"))
        colors.setContentsMargins(0, 0, 0, 0)
        self.colors = QButtonGroup(self)
        for index, (token, zh, english) in enumerate((
            ("primary", "默认", "Normal"), ("success", "成功", "Success"),
            ("warning", "警告", "Warning"), ("danger", "错误", "Error"),
        )):
            swatch = Swatch(body, "color." + token, english if en else zh)
            swatch.setObjectName("status-" + token)
            self.colors.addButton(swatch, index)
            colors.addWidget(swatch)
        self.colors.button(0).setChecked(True)
        self.colors.idClicked.connect(self.changed)
        layout.addLayout(colors)
        layout.addSpacing(T("space.5"))
        layout.addWidget(caption(body, "Theme tokens" if en else "主题令牌",
                                 "sm", "regular", "secondary"))
        layout.addStretch()
        ThemeManager.instance().theme_changed.connect(self._colors)
        self._colors()

    def sizeHint(self):
        return QSize(T("layout.sidebar.w") - T("space.8"), self.widget().sizeHint().height())

    def _field(self, layout, title, low, high, start, unit):
        box = QWidget(self.widget())
        box.setFixedHeight(T("space.16"))
        field = QVBoxLayout(box)
        field.setSpacing(T("space.05"))
        field.setContentsMargins(0, 0, 0, 0)
        header = QHBoxLayout()
        header.addWidget(caption(box, title, weight="semibold"))
        header.addStretch()
        number = caption(box, f"{start}{unit}", weight="semibold" if unit == "%" else "medium",
                         role="secondary")
        number.setProperty("progressValue", unit == "%")
        header.addWidget(number)
        field.addLayout(header)
        slider = Slider(minimum=low, maximum=high, value=start, parent=box)
        slider.setAccessibleName(title)
        slider.valueChanged.connect(lambda v: number.setText(f"{v}{unit}"))
        slider.valueChanged.connect(self.changed)
        field.addWidget(slider)
        field.addStretch()
        layout.addWidget(box)
        return slider

    def _toggle(self, layout, title, checked):
        layout.addWidget(divider(self.widget()))
        row = QWidget(self.widget())
        row.setFixedHeight(T("space.10") + T("space.1"))
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(caption(row, title, weight="semibold"), 1)
        control = Switch(checked=checked, size="sm", parent=row)
        control.setAccessibleName(title)
        control.toggled.connect(self.changed)
        line.addWidget(control)
        layout.addWidget(row)
        return control

    def _colors(self):
        size = T("space.5")
        badge = get_icon("check-circle", size, T("color.primary"))
        self.badge.setPixmap(badge.pixmap(QSize(size, size), self.devicePixelRatioF()))
        self.badge.setStyleSheet(
            f"background: {T('color.primary.subtle')}; border-radius: {T('radius.md')}px;")
        self.setStyleSheet(
            f'QFrame[separator="true"] {{ background: {T("color.border")}; }}'
            f'QLabel[progressValue="true"] {{ color: {T("color.primary")}; }}')

    @property
    def status(self):
        return ("normal", "success", "warning", "error")[self.colors.checkedId()]


class Magnifier(QGraphicsView):
    """按预览倍率直接绘制控件，保持构造尺寸、字阶和线宽的比例。"""

    def __init__(self, parent, factor):
        super().__init__(parent)
        self.factor = factor
        self.setScene(QGraphicsScene(self))
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.NoFocus)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.proxy = QGraphicsProxyWidget()
        self.scene().addItem(self.proxy)
        self.setRenderHint(QPainter.Antialiasing)

    def display(self, control):
        previous = self.proxy.widget()
        self.proxy.setWidget(control)
        if previous is not None:
            previous.hide()
            previous.deleteLater()
        self.proxy.setVisible(self.isVisible())
        self._fit()

    def showEvent(self, event):
        super().showEvent(event)
        self.proxy.show()
        self._fit()

    def hideEvent(self, event):
        self.proxy.hide()
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        if not self.proxy.widget():
            return
        bounds = self.proxy.boundingRect()
        self.setSceneRect(bounds)
        self.resetTransform()
        factor = min(self.factor, self.viewport().width() / max(1, bounds.width()),
                     self.viewport().height() / max(1, bounds.height()))
        if factor > 0:
            self.scale(factor, factor)


class SampleCard(QFrame):
    """标题固定在左上，右侧显示数值或单位。"""

    def __init__(self, parent, title, detail="", *, accent=False):
        super().__init__(parent)
        self.setProperty("accent", accent)
        self.setProperty("role", "card")
        self.body = QVBoxLayout(self)
        pad = T("space.5")
        self.body.setContentsMargins(pad, T("space.4"), pad, T("space.3"))
        self.body.setSpacing(T("space.1"))
        heading = QHBoxLayout()
        heading.setSpacing(T("space.2"))
        heading.addWidget(caption(self, title, "title.sm", "semibold"))
        heading.addStretch()
        self.detail = caption(self, detail, "sm", "medium", "secondary")
        self.detail.setProperty("accent", accent)
        heading.addWidget(self.detail)
        self.body.addLayout(heading)


class ProgressPreview(QWidget):
    """进度、状态和尺寸的双向预览，只读时仍可在属性面板调整参数。"""

    def __init__(self, parent, inspector):
        super().__init__(parent)
        self.inspector = inspector
        self.en = inspector.en
        self.setObjectName("progressPreview")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setProperty("role", "canvas")
        layout = QGridLayout(self)
        pad = T("layout.page.pad")
        layout.setContentsMargins(pad, pad, pad, pad)
        layout.setSpacing(T("layout.gutter"))
        layout.setColumnStretch(0, 456)
        layout.setColumnStretch(1, 544)
        layout.setRowStretch(0, 1)
        layout.setRowStretch(1, 1)

        self.circle_card = SampleCard(self, "CircleProgress",
                                      "Preview" if self.en else "预览", accent=True)
        self.ring_view = Magnifier(self.circle_card, 177 / 148)
        self.circle_card.body.addSpacing(T("space.4"))
        self.circle_card.body.addWidget(self.ring_view, 1)
        note = caption(self.circle_card,
                       "Update all three controls with one value." if self.en else "一个数值，三个控件同步更新。",
                       "sm", "regular", "secondary")
        note.setWordWrap(True)
        note.setAlignment(Qt.AlignCenter)
        self.circle_card.body.addWidget(note)
        self.circle_card.body.addSpacing(T("space.3"))
        layout.addWidget(self.circle_card, 0, 0, 2, 1)

        self.slider_card = SampleCard(self, "Slider")
        self.slider = Slider(value=inspector.value.value(), size="lg", parent=self.slider_card)
        self.slider.setAccessibleName("Progress" if self.en else "进度")
        self.slider.setMaximumWidth(318)
        self.slider.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.slider.set_tip_enabled(False)
        self.slider.installEventFilter(self)
        self.slider_card.body.addStretch()
        control = QHBoxLayout()
        control.setSpacing(0)
        control.addStretch(1)
        control.addWidget(self.slider, 12)
        control.addStretch(1)
        self.slider_card.body.addLayout(control)
        self.slider_card.body.addStretch()
        self.slider_card.body.addSpacing(T("space.1"))
        layout.addWidget(self.slider_card, 0, 1)

        self.bar_card = SampleCard(self, "ProgressBar", "0 – 100")
        self.bar_view = Magnifier(self.bar_card, 352 / 219)
        self.bar = ProgressBar(value=inspector.value.value(), size="lg")
        self.bar.setStyleSheet(self.bar.styleSheet() + "QProgressBar { background: transparent; }")
        self.bar.setFixedWidth(219)
        self.bar_view.display(self.bar)
        self.bar_card.body.addWidget(self.bar_view, 1)
        self.bar_card.body.addSpacing(T("space.1"))
        layout.addWidget(self.bar_card, 1, 1)
        self._shape = None
        self.slider.valueChanged.connect(inspector.value.setValue)
        inspector.changed.connect(self.refresh)
        ThemeManager.instance().theme_changed.connect(self._colors)
        self._colors()
        self.refresh()

    def _colors(self):
        self.setStyleSheet(
            f'QFrame[accent="true"] {{ border-color: {T("color.primary")}; }}'
            f'QLabel[accent="true"] {{ color: {T("color.primary")}; }}')
        # 与圆环一样放大预览。滑杆留在原生部件树，鼠标、触摸和键盘仍由它处理。
        groove = T("space.2") + T("space.05")
        edge = T("layout.control.h.md")
        radius = groove // 2
        self.slider.setStyleSheet(
            f"QSlider::groove:horizontal {{ height: {groove}px; border-radius: {radius}px; }}"
            f"QSlider::sub-page:horizontal, QSlider::add-page:horizontal {{ border-radius: {radius}px; }}"
            f"QSlider::handle:horizontal {{ width: {edge - 6}px; margin: -9px 0; "
            f"border-width: 3px; border-radius: {T('radius.md') + T('space.05')}px; }}")
        for view in (self.ring_view, self.bar_view):
            view.setBackgroundBrush(QColor(T("color.bg.base")))
            view.viewport().update()

    def refresh(self):
        panel = self.inspector
        value = panel.value.value()
        shape = (panel.diameter.value(), panel.stroke.value())
        if self._shape != shape:
            # 直径与线宽是构造参数。替换代理的内容，保留卡片、焦点和布局。
            self._shape = shape
            self.ring = CircleProgress(value=value, width=shape[0], stroke=shape[1])
            self.ring_view.display(self.ring)
        self.slider_card.detail.setText(str(value))
        self.slider.setValue(value)
        self.ring.set_value(value)
        self.bar.setValue(value)
        self.ring.set_status(panel.status)
        self.bar.set_status(panel.status)
        self.setEnabled(panel.enabled.isChecked())
        self.ring.setEnabled(self.isEnabled())
        self.bar.setEnabled(self.isEnabled())
        locked = panel.readonly.isChecked()
        self.slider.setFocusPolicy(Qt.NoFocus if locked else Qt.StrongFocus)
        if locked:
            self.slider.clearFocus()

    def eventFilter(self, watched, event):
        if (watched is getattr(self, "slider", None) and self.inspector.readonly.isChecked()
                and event.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick,
                                     QEvent.KeyPress, QEvent.Wheel, QEvent.TouchBegin)):
            return True
        return super().eventFilter(watched, event)

    def source(self):
        panel = self.inspector
        value = self.slider.value()
        status = f', status="{panel.status}"' if panel.status != "normal" else ""
        return "\n".join((
            "from InstructionX_UIKit.components import CircleProgress, Slider, ProgressBar",
            f"ring = CircleProgress(value={value}, width={self._shape[0]}, stroke={self._shape[1]}{status})",
            f"slider = Slider(value={value})",
            f"bar = ProgressBar(value={value}{status})",
            "slider.valueChanged.connect(ring.set_value)",
            "slider.valueChanged.connect(bar.setValue)",
        ))
