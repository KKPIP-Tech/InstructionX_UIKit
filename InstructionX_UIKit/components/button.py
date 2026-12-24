# -*- coding: utf-8 -*-
"""按钮组件（SPEC §5.1）。

``Button`` 基于 QPushButton 子类化，通过动态属性命中全局 QSS 的
变体 / 尺寸 / 形状选择器（见 ``InstructionX_UIKit.theme.build_qss``），
并额外提供 loading（自绘旋转弧）与 block（撑满父布局）能力。
"""

from contextlib import ExitStack

from PySide6.QtCore import (
    QAbstractAnimation, QEvent, QPointF, QRectF, QSignalBlocker, Qt, QVariantAnimation,
)
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QPushButton, QSizePolicy, QStyle, QStyleOptionButton, QStylePainter
from shiboken6 import isValid

from .._draw import draw_arc
from .._viewport_activity import ViewportActivity
from ..theme import T, ThemeManager, set_property
from ..tokens import DURATION, EASING
from ._mixin import SizeMixin, _draw_button_focus

__all__ = ["Button"]

#: 合法变体
_VARIANTS = ("default", "primary", "dashed", "text", "link", "danger")
_SHAPES = ("circle", "round")
#: 弧与文字之间的间距：图标 ↔ 文字同源（layout.icon.gap）
_ARC_GAP = int(T("layout.icon.gap"))


class Button(SizeMixin, QPushButton):
    """按钮。

    用途:
        触发操作的按钮，支持 6 种变体、3 档尺寸、圆形 / 胶囊形状、
        加载中状态（禁用交互并自绘旋转弧）与 block 撑满模式。

    参数:
        text: 按钮文案。
        variant: ``default`` / ``primary`` / ``dashed`` / ``text`` / ``link`` / ``danger``。
        size: ``sm`` / ``md`` / ``lg``，高度 22 / 28 / 34。
        shape: ``None`` / ``"circle"`` / ``"round"``。
        block: 为 True 时水平方向撑满父布局。
        loading: 初始是否为加载中状态。
        parent: 父控件。

    示例::

        ok = Button("确定", variant="primary", size="md")
        ok.set_loading(True)                # 显示旋转弧并屏蔽点击
        more = Button("查看更多", variant="link")
    """

    #: 合法尺寸档（SizeMixin 校验用）
    _SIZES = ("sm", "md", "lg")
    _size_label = "control.button"

    def __init__(self, text: str = "", variant: str = "default", size: str = "md",
                 shape: str = None, block: bool = False, loading: bool = False,
                 parent=None):
        super().__init__(text, parent)
        self._loading = False
        self._enabled_after_loading = True
        self._cancelled_press = False
        self._cancelling_click = False
        self._angle = 0.0
        self._spin_activity = None
        self._spin = QVariantAnimation(self)
        self._spin.setStartValue(0.0)
        self._spin.setEndValue(360.0)
        self._spin.setDuration(DURATION["slower"] * 2)
        self._spin.setLoopCount(-1)  # 无限循环
        self._spin.setEasingCurve(EASING["linear"])
        self._spin.valueChanged.connect(self._on_spin)
        self.setCursor(Qt.PointingHandCursor)
        self.set_variant(variant)
        self.set_size(size)
        if shape is not None:
            self.set_shape(shape)
        self.set_block(block)
        if loading:
            self.set_loading(True)
        ThemeManager.instance().theme_changed.connect(self.update)

    # ------------------------------------------------------------------
    # 属性
    # ------------------------------------------------------------------

    def set_variant(self, variant: str) -> None:
        """设置按钮变体（见构造参数说明）。"""
        if variant not in _VARIANTS:
            raise ValueError(f"未知按钮变体: {variant!r}")
        set_property(self, "variant", variant)

    def variant(self) -> str:
        """当前变体名。"""
        return self.property("variant") or "default"

    def set_shape(self, shape) -> None:
        """设置形状：``None`` / ``"circle"`` / ``"round"``。"""
        if shape is not None and shape not in _SHAPES:
            raise ValueError(f"未知按钮形状: {shape!r}")
        set_property(self, "shape", shape if shape else "none")

    def set_block(self, block: bool) -> None:
        """设置是否水平撑满父布局。"""
        policy = QSizePolicy.Expanding if block else QSizePolicy.Preferred
        self.setSizePolicy(policy, QSizePolicy.Fixed)

    def is_loading(self) -> bool:
        """是否处于加载中状态。"""
        return self._loading

    def set_loading(self, loading: bool) -> None:
        """加载期间禁止触发，结束时恢复调用方最后要求的启用状态。"""
        loading = bool(loading)
        if loading == self._loading:
            return
        self._loading = loading
        if loading:
            # 区分控件显式禁用和父级临时禁用。后者不能永久锁住子按钮。
            self._enabled_after_loading = not self.testAttribute(Qt.WA_ForceDisabled)
            if self.isDown():
                self._cancelled_press = True
            self.setDown(False)
            self._resume_spin()
        else:
            self._spin.stop()
            if self._spin_activity is not None:
                self._spin_activity.detach()
        self.updateGeometry()
        self.update()
        # 使用 Qt 自身的禁用语义，覆盖快捷键、默认按钮、无障碍操作与 click()。
        # 焦点变化可能触发宿主回调，放到最后执行。
        super().setEnabled(not loading and self._enabled_after_loading)

    # ------------------------------------------------------------------
    # 加载中屏蔽交互
    # ------------------------------------------------------------------

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802
        if self._loading:
            self._enabled_after_loading = bool(enabled)
            self.update()
        else:
            super().setEnabled(enabled)

    def setDisabled(self, disabled: bool) -> None:  # noqa: N802
        self.setEnabled(not disabled)

    def changeEvent(self, event):  # noqa: N802
        # Qt 属性系统直接调用原生 setEnabled，可能绕过 Python 覆写。
        if (event.type() == QEvent.EnabledChange and self.isEnabled()
                and getattr(self, "_loading", False)):
            self._enabled_after_loading = True
            super().setEnabled(False)
            return
        super().changeEvent(event)

    def timerEvent(self, event):  # noqa: N802
        # Qt 已排队的 animateClick 在按钮禁用后仍会执行。让 Qt 正常收尾，
        # 只在处理已取消按压的这个调用栈内阻止按钮和按钮组发出点击信号。
        if self._loading or (self._cancelled_press and not self.isDown()):
            self._cancelled_press = False
            with ExitStack() as stack:
                stack.enter_context(QSignalBlocker(self))
                group = self.group()
                if group is not None:
                    stack.enter_context(QSignalBlocker(group))
                self._cancelling_click = True
                try:
                    super().timerEvent(event)
                finally:
                    self._cancelling_click = False
        else:
            self._cancelled_press = False
            super().timerEvent(event)

    def nextCheckState(self):  # noqa: N802
        if not self._loading and not self._cancelling_click:
            super().nextCheckState()

    def mousePressEvent(self, event):
        if self._loading:
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self._loading:
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if self._loading:
            event.accept()
            return
        super().keyPressEvent(event)

    # ------------------------------------------------------------------
    # 绘制
    # ------------------------------------------------------------------

    def _resume_spin(self) -> None:
        if not self._loading or not self.isVisible():
            return
        # 仅加载中的按钮需要观察顶层窗口，常规按钮不增加事件过滤器。
        if self._spin_activity is None:
            self._spin_activity = ViewportActivity(self)
        if self._spin_activity.attach():
            self._restore()

    def _restore(self) -> None:
        if not self._loading or not self.isVisible() or self.window().isMinimized():
            return
        if self._spin.state() == QAbstractAnimation.Paused:
            self._spin.resume()
        elif self._spin.state() == QAbstractAnimation.Stopped:
            self._spin.start()

    def _suspend(self) -> None:
        if self._spin.state() == QAbstractAnimation.Running:
            self._spin.pause()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self._resume_spin()

    def hideEvent(self, event):  # noqa: N802
        # 最小化期间仍要观察顶层窗口，实际还原时子控件未必再收到显示事件。
        activity = getattr(self, "_spin_activity", None)
        if activity is not None and isValid(activity):
            if not self.isVisible():
                activity.detach()
            self._suspend()
        super().hideEvent(event)

    def _on_spin(self, value) -> None:
        self._angle = float(value)
        self.update()

    def _arc_diameter(self) -> int:
        """让旋转弧在触控密度下也保持相同的高度占比。"""
        return int(self._control_height(self.size_name()) * 0.55)

    def sizeHint(self):
        hint = super().sizeHint()
        if self._loading:
            # 为旋转弧预留宽度（弧直径 + 弧与文字的间距，同绘制口径）
            gap = _ARC_GAP if self.text() else 0
            hint.setWidth(hint.width() + self._arc_diameter() + gap)
        return hint

    def _loading_enabled(self) -> bool:
        parent = self.parentWidget()
        return self._enabled_after_loading and (parent is None or parent.isEnabled())

    def _content_color(self) -> QColor:
        """按变体推导 loading 文本 / 弧线颜色。"""
        if not self._loading_enabled():
            return QColor(T("color.text.disabled"))
        v = self.variant()
        if v in ("primary", "danger"):
            return QColor(T("color.on.primary"))
        if v == "link":
            return QColor(T("color.primary"))
        return QColor(T("color.text.primary"))

    def _ink_centered_text(self) -> bool:
        """圆形 + 纯文本短文本（≤2 字符，如 "+"）时按墨迹盒自绘居中。

        样式按字体行高盒（含 ascent/descent 空白）居中文本，"+" 等符号
        的可见墨迹在行高盒内偏上，垂直方向会偏 1~2px；圆形按钮尺寸小、
        无留白缓冲，偏移肉眼可见。参照 ``icon_button.py`` 的方案：背景 /
        边框 / 状态仍交给样式绘制，文本改用 ``tightBoundingRect`` 墨迹盒
        自绘，保证水平 + 垂直精确居中。``round`` 胶囊与普通按钮不受影响。
        """
        text = self.text()
        return (self.property("shape") == "circle" and 0 < len(text) <= 2
                and self.icon().isNull())

    def paintEvent(self, event):
        if not self._loading and self._ink_centered_text():
            # 1) 交给样式表绘制按钮底板（背景 / 边框 / 圆角 / 焦点态）
            painter = QStylePainter(self)
            opt = QStyleOptionButton()
            self.initStyleOption(opt)
            opt.text = ""
            painter.drawControl(QStyle.CE_PushButton, opt)
            painter.end()
            # 2) 按墨迹盒自绘短文本：drawText 锚点为 (left, baseline)，
            #    ink 相对该点定位，反向平移使墨迹中心与几何中心重合。
            #    注意需关闭字体 hinting：默认 hinting 会把字形按整像素
            #    网格吸附，渲染结果相对 tightBoundingRect 的设计度量上移
            #    ~0.5px；PreferNoHinting 下渲染墨迹与度量一致，居中精度
            #    达亚像素级（实测偏差 < 0.1px）。
            font = QFont(self.font())
            font.setHintingPreference(QFont.PreferNoHinting)
            p = QPainter(self)
            p.setRenderHint(QPainter.TextAntialiasing)
            p.setFont(font)
            metrics = QFontMetricsF(font)
            ink = metrics.tightBoundingRect(self.text())
            cx = self.width() / 2.0
            cy = self.height() / 2.0
            p.setPen(self.palette().color(self.foregroundRole()))
            p.drawText(QPointF(cx - ink.center().x(), cy - ink.center().y()),
                       self.text())
            p.end()
            _draw_button_focus(self)
            return
        if not self._loading:
            super().paintEvent(event)
            _draw_button_focus(self)
            return
        # 1) 交给样式表绘制按钮底板（背景 / 边框 / 圆角）
        painter = QStylePainter(self)
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        # 单纯加载保持原变体的强调色，调用方主动禁用才显示禁用色。
        if self._loading_enabled():
            opt.state |= QStyle.State_Enabled
            opt.state &= ~(QStyle.State_MouseOver | QStyle.State_Sunken)
        opt.text = ""
        painter.drawControl(QStyle.CE_PushButtonBevel, opt)
        painter.end()
        # 2) 自绘旋转弧 + 文本
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = self._content_color()
        # 将描边和圆头留在边框内。外部设定的窄宽度优先，不扩大宿主布局。
        margin = int(T("space.1"))
        available = max(0, self.width() - 2 * margin)
        d = min(self._arc_diameter(), available)
        # 圆形按钮只有一个符号的空间，等待期间以居中的旋转弧替代符号。
        # 不改动 text 属性，快捷键、无障碍名称和加载结束后的内容仍由宿主提供。
        label = "" if self.property("shape") == "circle" else self.text()
        metrics = QFontMetricsF(p.font())
        if label:
            limit = available - d - _ARC_GAP
            label = metrics.elidedText(label, Qt.ElideRight, limit) if limit > 0 else ""
            if label != self.text() and label in ("…", "..."):
                label = ""
        gap = _ARC_GAP if label else 0
        text_w = metrics.horizontalAdvance(label)
        total = d + gap + text_w
        x0 = (self.width() - total) / 2.0
        cy = self.height() / 2.0
        # 旋转弧（270 度开口弧，随角度旋转）
        pen = QPen(color)
        pen.setWidth(2)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        if d > 0:
            arc_rect = QRectF(x0, cy - d / 2.0, d, d)
            # Qt 的正角为逆时针，加载弧和 Spinner 保持顺时针。
            draw_arc(p, arc_rect, -self._angle, 270.0)
        # 文本：左缘对齐到「弧的右缘 + 间距」，垂直方向按墨迹盒对齐到
        # 与弧同一条中心线（契约 §3 图标与文字共线）。
        # drawText 的锚点是 (left, baseline)：水平方向要减去墨迹盒的**左
        # 缘** ink.x()（若误用 ink.center().x() 会左移半个字宽，弧会压
        # 到文字上）；垂直方向要减去墨迹盒中心 ink.center().y()，这样
        # 「弧 + 文字」不会因字体行高空白而整体下沉半个像素。
        if label:
            p.setPen(color)
            ink = metrics.tightBoundingRect(label)
            p.drawText(QPointF(x0 + d + gap - ink.x(), cy - ink.center().y()), label)
        p.end()
