# -*- coding: utf-8 -*-
"""开关组件（SPEC §5.1）。

``Switch`` 基于 QAbstractButton 全自绘：轨道 + 滑块，
切换时使用 QVariantAnimation 平滑过渡滑块位置与轨道颜色，
动画时长与缓动取自设计令牌 ``tokens.DURATION`` / ``tokens.EASING``。

轨道高度由 SizeMixin 结合尺寸档和当前密度计算，与表单行控件对齐。
手柄直径等于高度减去两侧内缩，手柄行程等于自身直径。
轨道宽度因此等于两个手柄直径加上两侧内缩。
"""

from PySide6.QtCore import QRectF, QSignalBlocker, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QAbstractButton

from ..theme import T, ThemeManager
from ..tokens import DURATION, EASING, TokenState
from ._mixin import SizeMixin

__all__ = ["Switch"]

#: 手柄与轨道边缘的内缩（px），取 2px 基网格半档（space.05）
_INSET = int(T("space.05"))


def _blend(c1: QColor, c2: QColor, ratio: float) -> QColor:
    """按 0..1 比例线性插值两种颜色。"""
    r = c1.red() + (c2.red() - c1.red()) * ratio
    g = c1.green() + (c2.green() - c1.green()) * ratio
    b = c1.blue() + (c2.blue() - c1.blue()) * ratio
    return QColor(int(r), int(g), int(b))


class Switch(SizeMixin, QAbstractButton):
    """滑块开关。

    用途:
        二元状态切换（开 / 关），全自绘并带平滑过渡动画。

    参数:
        checked: 初始开关状态。
        size: ``sm``（40x22）/ ``md``（52x28）/ ``lg``（64x34）。
        parent: 父控件。

    示例::

        sw = Switch(checked=True, size="md")
        sw.toggled.connect(lambda on: print("开关:", on))
        sw.setChecked(False)

    备注:
        手柄颜色恒为 ``color.on.primary``：开态是「主色之上」的手柄，
        关态则落在灰轨道上。默认亮暗两套主题下，启用时手柄与轨道
        的对比度均 ≥ 3:1。禁用时轨道使用中性灰，由手柄位置表达状态。
    """

    _size_label = "control.switch"

    def __init__(self, checked: bool = False, size: str = "md", parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setAttribute(Qt.WA_Hover)
        self.setCursor(Qt.PointingHandCursor)
        # 键盘可达：开关是纯二元控件，需要可见的焦点态
        self.setFocusPolicy(Qt.StrongFocus)
        self._pos = 1.0 if checked else 0.0
        self.setChecked(checked)
        # 位置过渡动画
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(DURATION["normal"])
        self._anim.setEasingCurve(EASING["standard"])
        self._anim.valueChanged.connect(self._on_anim)
        self.toggled.connect(self._start_transition)
        self.set_size(size)
        ThemeManager.instance().theme_changed.connect(self.update)
        # set_token 会话覆盖时重绘（QSS 不感知令牌覆盖，自绘需监听）
        TokenState.instance().token_changed.connect(self.update)

    # ------------------------------------------------------------------
    # 尺寸
    # ------------------------------------------------------------------

    def _apply_size(self, size: str) -> None:
        """按密度和尺寸共同确定轨道高度，保留完整的手柄行程。"""
        h = self._control_height(size)
        self.setFixedSize(2 * (h - _INSET), h)

    # ------------------------------------------------------------------
    # 动画
    # ------------------------------------------------------------------

    def _settle(self) -> None:
        self._anim.stop()
        self._pos = float(self.isChecked())
        self.update()

    def checkStateSet(self) -> None:
        super().checkStateSet()
        # 表单静默回填时 Qt 不发 toggled，但手柄仍需反映新状态。
        if self.signalsBlocked() and hasattr(self, "_anim"):
            self._settle()

    def nextCheckState(self) -> None:
        # 鼠标、空格键释放时 Qt 会跳过 checkStateSet。
        blocked = self.signalsBlocked()
        super().nextCheckState()
        if blocked:
            self._settle()

    def setCheckable(self, checkable: bool) -> None:
        super().setCheckable(checkable)
        if not checkable and hasattr(self, "_anim"):
            self._settle()

    def hideEvent(self, event):
        self._settle()
        super().hideEvent(event)

    def _start_transition(self, checked: bool) -> None:
        """从当前位置动画过渡到目标位置。"""
        if not self.isVisible() or not self.isEnabled() or self._pos == float(checked):
            self._settle()
            return
        self._anim.stop()
        with QSignalBlocker(self._anim):
            self._anim.setStartValue(self._pos)
            self._anim.setEndValue(float(checked))
        self._anim.start()

    def _on_anim(self, value) -> None:
        self._pos = float(value)
        self.update()

    # ------------------------------------------------------------------
    # 绘制
    # ------------------------------------------------------------------

    def _track_color(self) -> QColor:
        """取当前状态的轨道色，保持切换动画在两个端点之间连续。"""
        if not self.isEnabled():
            return QColor(T("color.text.disabled"))
        if self.isDown():
            shade, primary = 1.0, "color.primary.pressed"
        elif self.underMouse():
            shade, primary = 0.55, "color.primary.hover"
        else:
            shade, primary = 0.25, "color.primary"
        # 单用占位灰在亮色下与手柄对比不足，向次要文字色加深。
        off = _blend(QColor(T("color.text.tertiary")), QColor(T("color.text.secondary")), shade)
        return _blend(off, QColor(T(primary)), self._pos)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        radius = h / 2.0
        p.setPen(Qt.NoPen)
        p.setBrush(self._track_color())
        p.drawRoundedRect(0, 0, w, h, radius, radius)

        # 手柄：直径 = 高 − 2×内缩，行程 = 自身直径
        knob = h - 2 * _INSET
        x = _INSET + (w - knob - 2 * _INSET) * self._pos
        p.setBrush(QColor(T("color.on.primary")))
        p.drawEllipse(int(x), _INSET, int(knob), int(knob))

        # 焦点态使用独立令牌。画在轨道内而非外侧，避免超出控件
        # 边界被裁切（自绘控件不参与全局 QSS 的 focus 规则）。
        if self.isEnabled() and self.hasFocus():
            p.setBrush(Qt.NoBrush)
            # 开态轨道可能与焦点色相同，内侧留一条手柄色分隔线。
            p.setPen(QColor(T("color.on.primary")))
            p.drawRoundedRect(QRectF(1.5, 1.5, w - 3, h - 3), radius - 1, radius - 1)
            p.setPen(QColor(T("color.focus")))
            p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), radius, radius)
        p.end()

    def sizeHint(self):
        return self.size()
