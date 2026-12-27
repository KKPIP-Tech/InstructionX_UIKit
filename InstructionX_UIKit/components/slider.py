# -*- coding: utf-8 -*-
"""滑块组件（SPEC §5.1）。

``Slider`` 基于 QSlider，滑轨 / 手柄样式由全局 QSS 提供；
本类补充三档尺寸、刻度线与拖动时的数值气泡提示（QToolTip）。

**尺寸口径**：滑块没有「内容盒」概念，但它必须能和输入框并排放在同一
行，因此横向滑块的高度同样锁到契约 §1 的密度刻度；纵向滑块的高度是
它的**长度**而非厚度，故改锁宽度。三档的手柄尺寸由实例级 QSS 给出
（全局 QSS 只有一套固定的 12px 手柄，sm 档会显得过大）。
"""

from PySide6.QtCore import QEvent, QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QCursor, QEventPoint, QPainter
from PySide6.QtWidgets import QSlider, QStyle, QStyleOptionSlider, QToolTip

from ..theme import T
from ..tokens import DENSITY_PROFILES
from ._mixin import SizeMixin

__all__ = ["Slider"]

#: 各尺寸档的手柄 / 滑轨尺寸（px）。手柄直径 10 → 12 → 14 与密度刻度
#: （22 → 28 → 34）同步等差递进；``margin`` 是手柄相对滑轨的溢出量
#: （= 半手柄 + 半轨道），取整保证手柄完整落在控件内、不被裁切。
_HANDLE = {
    "sm": {"size": 10, "margin": -4, "groove": 4},
    "md": {"size": 12, "margin": -5, "groove": 4},
    "lg": {"size": 14, "margin": -6, "groove": 6},
}
#: 数值气泡与手柄的偏移：图标 ↔ 文字同源（layout.icon.gap）
_TIP_GAP = int(T("layout.icon.gap"))


def _size_qss(size: str) -> str:
    """按尺寸档生成手柄 / 滑轨 QSS（实例级，优先级高于全局 QSS）。"""
    h = _HANDLE[size]
    px, mg, gv = h["size"], h["margin"], h["groove"]
    radius = gv // 2
    return (
        "QSlider::groove:horizontal "
        f"{{ height: {gv}px; border-radius: {radius}px; }}"
        "QSlider::groove:vertical "
        f"{{ width: {gv}px; border-radius: {radius}px; }}"
        "QSlider::sub-page:horizontal, QSlider::add-page:horizontal "
        f"{{ border-radius: {radius}px; }}"
        "QSlider::sub-page:vertical, QSlider::add-page:vertical "
        f"{{ border-radius: {radius}px; }}"
        f"QSlider::handle:horizontal {{ width: {px}px; height: {px}px; "
        f"margin: {mg}px 0; border-radius: {px // 2}px; }}"
        f"QSlider::handle:vertical {{ width: {px}px; height: {px}px; "
        f"margin: 0 {mg}px; border-radius: {px // 2}px; }}"
    )


class Slider(SizeMixin, QSlider):
    """滑块。

    用途:
        连续数值选择；支持刻度线与拖动时跟随手柄的数值提示。

    参数:
        orientation: ``Qt.Horizontal`` / ``Qt.Vertical``。
        minimum / maximum: 取值范围。
        value: 初始值。
        size: ``sm`` / ``md`` / ``lg``。横向滑块锁高度，纵向滑块锁宽度。
        parent: 父控件。

    示例::

        vol = Slider(minimum=0, maximum=100, value=45, size="md")
        vol.set_ticks(10)
        vol.valueChanged.connect(print)

    备注:
        全局 QSS 的 ``::groove`` / ``::handle`` 子控件样式接管了绘制，
        Qt 不再绘制刻度线与刻度文字（实测），因此锁死高度不会裁掉内容；
        ``set_ticks`` 仍保留，用于设置间隔与位置语义。
    """

    #: 合法尺寸档（SizeMixin 校验用）
    _SIZES = ("sm", "md", "lg")
    _size_label = "control.slider"

    def __init__(self, orientation: Qt.Orientation = Qt.Horizontal,
                 minimum: int = 0, maximum: int = 100, value: int = 0,
                 size: str = "md", parent=None):
        super().__init__(orientation, parent)
        self._finger = None
        self._touch_anchor = None
        self.setRange(minimum, maximum)
        self.setValue(value)
        self._tip_enabled = True
        self.sliderMoved.connect(self._maybe_show_tip)
        self.sliderReleased.connect(QToolTip.hideText)
        self.set_size(size)

    # ------------------------------------------------------------------
    # 尺寸
    # ------------------------------------------------------------------

    def _apply_size(self, size: str) -> None:
        """SizeMixin 钩子：锁横向高度 / 纵向宽度 + 按档切换手柄尺寸。

        横向锁高、纵向锁宽：纵向滑块的高度是它的**长度**而非厚度，
        真正对应「档位」的是宽度。两种方向都用固定值而非下限——滑块要
        能和输入框并排放进同一行，高度必须严格等于密度刻度。
        """
        touch = self.property("density") == "touch"
        if not touch:
            self._finish_touch(cancel=True)
        self.setAttribute(Qt.WA_AcceptTouchEvents, touch)
        edge = self._control_height(size)
        if self.orientation() == Qt.Vertical:
            self.setFixedWidth(edge)
        else:
            self.setFixedHeight(edge)
        qss = _size_qss(size)
        if self.styleSheet() != qss:
            self.setStyleSheet(qss)

    def sliderChange(self, change):
        super().sliderChange(change)
        if change == self.SliderChange.SliderOrientationChange and hasattr(self, "_finger"):
            # 原先锁定的厚度成为长度轴，连同调用方给出的长度约束一起转置。
            self._finish_touch(cancel=True)
            minimum, maximum = self.minimumSize(), self.maximumSize()
            previous = self.size()
            self.setMinimumSize(minimum.transposed())
            self.setMaximumSize(maximum.transposed())
            self.resize(previous.transposed())
            self._apply_size(self.size_name())
            self.updateGeometry()

    def _refresh_direction(self):
        # QSS 对属性选择器的结果有缓存。方向改变后需立即让轨道重新匹配。
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def setInvertedAppearance(self, invert):
        if self.invertedAppearance() != invert:
            super().setInvertedAppearance(invert)
            self._refresh_direction()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.LayoutDirectionChange:
            self._refresh_direction()

    def paintEvent(self, event):
        """焦点线叠在控件内部，滑槽、手柄和触摸命中区继续由原生样式计算。"""
        super().paintEvent(event)
        if not (self.hasFocus() and self.isEnabled()):
            return
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QColor(T("color.focus")))
            painter.setBrush(Qt.NoBrush)
            frame = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            radius = float(T("radius.sm"))
            painter.drawRoundedRect(frame, radius, radius)

    # ------------------------------------------------------------------
    # 触摸
    # ------------------------------------------------------------------

    def _finish_touch(self, *, cancel=False):
        if getattr(self, "_finger", None) is None:
            return
        self._finger = None
        self._touch_anchor = None
        if cancel and not self.hasTracking():
            self.setSliderPosition(self.value())
        self.setSliderDown(False)

    def _touch_position(self, point, *, begin=False):
        """按样式的滑槽和手柄长度换算坐标，沿用 Qt 的反向及布局方向规则。"""
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        style = self.style()
        knob = style.subControlRect(QStyle.CC_Slider, opt, QStyle.SC_SliderHandle, self)
        groove = style.subControlRect(QStyle.CC_Slider, opt, QStyle.SC_SliderGroove, self)
        if self.orientation() == Qt.Horizontal:
            pos, start, end = point.x(), groove.left(), groove.right()
            center, side = knob.center().x(), knob.width()
        else:
            pos, start, end = point.y(), groove.top(), groove.bottom()
            center, side = knob.center().y(), knob.height()
        span = end - start + 1 - side
        if span <= 0:
            return
        if begin:
            # 抓住扩展命中区时保持按下位置，点在远处的轨道则直接定位。
            hit = max(side, DENSITY_PROFILES["touch"].hit_target)
            left = max(start, min(center - hit // 2, end + 1 - hit))
            if left <= pos < left + hit:
                self._touch_anchor = pos, self.sliderPosition()
        start += (side - 1) // 2
        if self._touch_anchor is None:
            value = QStyle.sliderValueFromPosition(
                opt.minimum, opt.maximum, pos - start, span, opt.upsideDown)
        else:
            # 分别映射按下点两侧的剩余行程。原地松手保留高精度数值，
            # 从手柄边缘起拖也可连续到达端点，避免末尾一像素突然跳变。
            anchor, initial = self._touch_anchor
            forward = pos >= anchor
            endpoint = opt.maximum if forward != opt.upsideDown else opt.minimum
            length = start + span - anchor if forward else anchor - start
            value = QStyle.sliderValueFromPosition(
                min(initial, endpoint), max(initial, endpoint), abs(pos - anchor),
                max(1, length), endpoint < initial)
        self.setSliderPosition(value)

    def event(self, event):
        kind = event.type()
        if kind in (QEvent.TouchCancel, QEvent.Hide, QEvent.EnabledChange):
            self._finish_touch(cancel=True)
        if kind in (QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd):
            # 后到的触点可能排在列表首位，不可重置第一指及其按下偏移。
            begin = kind == QEvent.TouchBegin and self._finger is None
            if (begin and event.pointCount() and self.isEnabled()
                    and self.testAttribute(Qt.WA_AcceptTouchEvents)):
                self._finger = event.point(0).id()
                self.setSliderDown(True)
            if self._finger is not None:
                event.accept()
                point = next((p for p in event.points() if p.id() == self._finger), None)
                if point is not None:
                    self._touch_position(point.position().toPoint(), begin=begin)
                if kind == QEvent.TouchEnd or (point and point.state() == QEventPoint.Released):
                    self._finish_touch()
                return True
        return super().event(event)

    # ------------------------------------------------------------------
    # 刻度
    # ------------------------------------------------------------------

    def set_ticks(self, interval: int, position: QSlider.TickPosition = None) -> None:
        """设置刻度间隔与位置（默认在下方 / 左侧）。"""
        if position is None:
            position = (QSlider.TicksBelow
                        if self.orientation() == Qt.Horizontal
                        else QSlider.TicksLeft)
        self.setTickInterval(interval)
        self.setTickPosition(position)

    # ------------------------------------------------------------------
    # 数值提示
    # ------------------------------------------------------------------

    def set_tip_enabled(self, on: bool) -> None:
        """开关拖动时的数值气泡提示。"""
        self._tip_enabled = bool(on)
        if not on:
            QToolTip.hideText()

    def _maybe_show_tip(self, value: int) -> None:
        if not self._tip_enabled or not self.isSliderDown():
            return
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        rect = self.style().subControlRect(
            QStyle.CC_Slider, opt, QStyle.SC_SliderHandle, self)
        if self.orientation() == Qt.Horizontal:
            pos = self.mapToGlobal(
                QPoint(rect.center().x(), rect.top() - _TIP_GAP))
        else:
            pos = self.mapToGlobal(
                QPoint(rect.right() + _TIP_GAP, rect.center().y()))
        if pos.isNull():
            pos = QCursor.pos()
        QToolTip.showText(pos, str(value), self)
