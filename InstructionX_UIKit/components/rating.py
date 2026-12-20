# -*- coding: utf-8 -*-
"""星级评分组件（SPEC §5.1）。

``Rating`` 全自绘五角星，支持半星模式、只读展示与鼠标悬停预览；
数值变化经 QVariantAnimation 平滑过渡（时长 / 缓动取设计令牌）。

本轮修复（轨道 2）：

- **补齐 sm / md / lg 尺寸档**：此前只有 ``star_size`` 一个裸像素参数，
  组件高度恒为 20px，与同行的 ``LineEdit``（22 / 28 / 34）中心对不齐。
  现接入 :class:`~InstructionX_UIKit.components._mixin.SizeMixin`，
  星径按档位取 ``space.4 / 5 / 6``（16 / 20 / 24）。触控档扩大每颗星的
  命中区，星形本身保持大号尺寸。
- **空星对比度达标**：空星原用 ``text.disabled``（亮 2.04:1 / 暗 2.52:1，
  低于契约 §5 对装饰性元素的 3:1 下限），改用 ``text.tertiary``
  （亮 3.41:1 / 暗 4.14:1）；禁用态仍用 ``text.disabled``（禁用态豁免）。
- 星间距由裸数字 4 改为 ``T("space.1")``。
"""

import math

from PySide6.QtCore import QEvent, QPointF, QRectF, QSignalBlocker, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import (
    QAccessible, QAccessibleValueChangeEvent, QColor, QPainter, QPainterPath, QPolygonF,
)
from PySide6.QtWidgets import QDoubleSpinBox, QWidget

from ..theme import T, ThemeManager, _INPUT_HEIGHTS
from ..tokens import DENSITY_PROFILES, DURATION, EASING, TokenState
from ._mixin import QWIDGETSIZE_MAX, SizeMixin

__all__ = ["Rating"]

#: 各尺寸档的星外接直径（令牌值），与档位高度成固定比例（高 − 2×space.1）
_STAR_TOKEN = {"sm": "space.4", "md": "space.5", "lg": "space.6"}


def _star_polygon(cx: float, cy: float, r: float) -> QPolygonF:
    """以 (cx, cy) 为中心、外接半径 r 的五角星多边形。"""
    pts = []
    inner = r * 0.42
    for i in range(10):
        radius = r if i % 2 == 0 else inner
        angle = -math.pi / 2 + i * math.pi / 5
        pts.append(QPointF(cx + radius * math.cos(angle),
                           cy + radius * math.sin(angle)))
    return QPolygonF(pts)


class _RatingInput(QDoubleSpinBox):
    """由 Qt 管理的数值与焦点接口，绘制、鼠标和按键仍由星级组件处理。"""

    def __init__(self, parent, count: int):
        super().__init__(parent)
        self.setDecimals(1)
        self.setRange(0, count)
        self.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.setFrame(False)
        self.setStyleSheet(
            "QDoubleSpinBox { background: transparent; border: none; padding: 0;"
            f" min-height: 0; max-height: {QWIDGETSIZE_MAX}px; }}"
        )
        self.lineEdit().hide()
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_InputMethodEnabled, False)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("评分")

    def paintEvent(self, event):
        pass

    def keyPressEvent(self, event):
        event.ignore()

    def wheelEvent(self, event):
        event.ignore()

    def contextMenuEvent(self, event):
        event.ignore()

    def inputMethodEvent(self, event):
        event.ignore()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        # 星级没有可编辑文本。Tab 聚焦时的默认全选会让读屏把清零误读为删除。
        self.lineEdit().deselect()
        self.parentWidget().update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.parentWidget().update()


class Rating(SizeMixin, QWidget):
    """星级评分。

    用途:
        打分输入或只读展示；可选半星精度，值变化带平滑过渡动画。

    参数:
        count: 星星总数。
        value: 初始分值。
        allow_half: 是否允许半星（0.5 步进）。
        read_only: 只读展示（禁止鼠标和键盘调整分值）。
        star_size: 自定义星外接直径（px）；缺省按尺寸档取令牌值。超出当前
            档位可容纳范围时会收敛到「档位高 − 2×``space.1``」。
        size: ``sm`` / ``md`` / ``lg``，控件高度 22 / 28 / 34（与输入框同刻度）。
        parent: 父控件。

    示例::

        r = Rating(count=5, value=3.5, allow_half=True)
        r.valueChanged.connect(lambda v: print("评分:", v))
        r.set_value(4.0)
        r.set_size("lg")
    """

    #: 合法尺寸档（SizeMixin 校验用）
    _SIZES = ("sm", "md", "lg")
    _size_label = "评分"

    #: 分值变化信号（提交后发射，参数为 float 分值）
    valueChanged = Signal(float)

    def __init__(self, count: int = 5, value: float = 0.0,
                 allow_half: bool = False, read_only: bool = False,
                 star_size: int = None, size: str = "md", parent=None):
        super().__init__(parent)
        self._count = max(1, int(count))
        self._allow_half = bool(allow_half)
        self._read_only = bool(read_only)
        self._star_request = None if star_size is None else int(star_size)
        self._gap = int(T("space.1"))
        self._value = self._normalize(self._finite(value))
        self._display = float(self._value)
        self._hover = None
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(DURATION["fast"])
        self._anim.setEasingCurve(EASING["standard"])
        self._anim.valueChanged.connect(self._on_anim)
        self._input = _RatingInput(self, self._count)
        self._input.setReadOnly(self._read_only)
        self._input.setSingleStep(0.5 if self._allow_half else 1.0)
        self._input.setValue(self._value)
        self._input.valueChanged.connect(self._on_accessible_value)
        self.set_size(size)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFocusProxy(self._input)
        if not self._read_only:
            self.setMouseTracking(True)
            self.setCursor(Qt.PointingHandCursor)
        ThemeManager.instance().theme_changed.connect(self.update)
        # set_token 会话覆盖时重绘（QSS 不感知令牌覆盖，自绘需监听）
        TokenState.instance().token_changed.connect(self.update)

    # ------------------------------------------------------------------
    # 尺寸
    # ------------------------------------------------------------------

    def _star_for(self, size: str) -> int:
        """当前档位的星外接直径（自定义值优先，且不得越出档位高度）。

        上限为「档位高 − 上下各半档（2px）」，保证星形外接圆不贴边；
        缺省值取 ``_STAR_TOKEN``（16 / 20 / 24），与 22 / 28 / 34 刻度
        大致成 3 : 4 : 5 的比例。
        """
        limit = _INPUT_HEIGHTS[size] - 2 * int(T("space.05"))
        if self._star_request is not None:
            return max(int(T("space.2")), min(self._star_request, limit))
        return min(int(T(_STAR_TOKEN[size])), limit)

    def _apply_size(self, size: str) -> None:
        """星径随档位缩放，控件高度对齐当前密度下的输入控件。"""
        self._star = self._star_for(size)
        self.setFixedHeight(self._control_height(size))
        self._hover = None
        self.updateGeometry()
        self.update()

    def set_star_size(self, star_size: int = None) -> None:
        """设置星外接直径；传 None 恢复按尺寸档取值。"""
        self._star_request = None if star_size is None else int(star_size)
        self._apply_size(self.size_name())

    def star_size(self) -> int:
        """当前星外接直径（px）。"""
        return self._star

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._input.setGeometry(self.rect())

    # ------------------------------------------------------------------
    # 属性
    # ------------------------------------------------------------------

    def value(self) -> float:
        """当前分值。"""
        return self._value

    def setAccessibleName(self, name: str) -> None:
        super().setAccessibleName(name)
        self._input.setAccessibleName(name or "评分")

    def setAccessibleDescription(self, description: str) -> None:
        super().setAccessibleDescription(description)
        self._input.setAccessibleDescription(description)

    def _on_accessible_value(self, value: float) -> None:
        """辅助技术也遵守只读、禁用与步长约束，拒绝写入时恢复原值。"""
        if value == self._value:
            return
        if self.isEnabled() and not self._read_only:
            self.set_value(value)
        if self._input.value() != self._value:
            self._input.setValue(self._value)

    def set_value(self, value: float, animate: bool = True) -> None:
        """设置分值（默认平滑过渡），发射 ``valueChanged``。

        分值必须为有限数值（NaN / ±inf 抛 ``ValueError``）。
        """
        value = self._normalize(self._finite(value))
        changed = value != self._value
        if not changed and self._hover is None and animate:
            return
        # 点击时星形可能已预览到目标，改值后移开不能重新露出旧帧。
        start = self._hover if self._hover is not None else self._display
        self._hover = None
        self._anim.stop()
        self._value = value
        self._input.setValue(value)
        if animate and start != value and self.isVisible() and self.isEnabled():
            with QSignalBlocker(self._anim):
                self._anim.setStartValue(start)
                self._anim.setEndValue(value)
            self._display = start
            self._anim.start()
        else:
            self._display = value
        self.update()
        if not changed:
            return
        # 键盘和鼠标由星级自身处理，绕过了微调框的常规数值通知路径。
        if self._input.hasFocus() and QAccessible.isActive():
            QAccessible.updateAccessibility(QAccessibleValueChangeEvent(self._input, value))
        self.valueChanged.emit(self._value)

    def set_allow_half(self, on: bool) -> None:
        """设置是否允许半星。"""
        if self._allow_half == bool(on):
            return
        self._allow_half = bool(on)
        self._input.setSingleStep(0.5 if self._allow_half else 1.0)
        self.set_value(self._normalize(self._value))

    def set_read_only(self, on: bool) -> None:
        """设置只读模式。"""
        self._read_only = bool(on)
        self._input.setReadOnly(self._read_only)
        self.setMouseTracking(not on)
        self.setCursor(Qt.PointingHandCursor if not on else Qt.ArrowCursor)
        self._hover = None
        self.update()

    @staticmethod
    def _finite(value) -> float:
        """把输入转换为 float 并校验为有限数值（NaN / inf 抛中文 ValueError）。"""
        value = float(value)
        if not math.isfinite(value):
            raise ValueError(f"非法分值: {value!r}，必须为有限数值")
        return value

    def _normalize(self, value: float) -> float:
        value = max(0.0, min(float(self._count), float(value)))
        if self._allow_half:
            value = round(value * 2) / 2.0
        else:
            value = float(round(value))
        return value

    def _on_anim(self, v) -> None:
        self._display = float(v)
        self.update()

    # ------------------------------------------------------------------
    # 交互
    # ------------------------------------------------------------------

    def _touch_cell(self) -> int:
        """触控时使用整格命中，间隙和两侧留白归入对应星。"""
        if self.property("density") == "touch":
            return max(self._star, DENSITY_PROFILES["touch"].hit_target)
        return 0

    def _value_at(self, x: float) -> float:
        """把 x 坐标换算为分值。"""
        if x < 0:
            return 0.0
        touch = self._touch_cell()
        index, within = divmod(x, touch or self._star + self._gap)
        # 与触控一致，左边界归本颗星，中心线归右半颗。
        step = 0.5 if self._allow_half and within < (touch or self._star) / 2 else 1.0
        return min(float(self._count), index + step)

    def _settle(self):
        self._anim.stop()
        self._hover = None
        self._display = self._value
        self.update()

    def hideEvent(self, event):
        self._settle()
        super().hideEvent(event)

    def changeEvent(self, event):
        if event.type() == QEvent.EnabledChange and not self.isEnabled():
            self._settle()
        super().changeEvent(event)

    def mouseMoveEvent(self, event):
        if self._read_only or not self.isEnabled() or self._touch_cell():
            return
        self._hover = self._value_at(event.position().x())
        self.update()

    def leaveEvent(self, event):
        self._hover = None
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if self._read_only or not self.isEnabled():
            return
        if event.button() == Qt.LeftButton:
            self.set_value(self._value_at(event.position().x()))

    def _step_value(self, steps: int):
        """按当前精度调整分值，键盘操作时结束悬停预览。"""
        if self._read_only or not self.isEnabled():
            return
        self.set_value(self._value + steps * (0.5 if self._allow_half else 1.0))

    def keyPressEvent(self, event):
        if not self._read_only and self.isEnabled() and event.modifiers() == Qt.NoModifier:
            steps = {
                Qt.Key_Left: -1, Qt.Key_Down: -1, Qt.Key_Right: 1, Qt.Key_Up: 1,
                Qt.Key_Home: -2 * self._count, Qt.Key_End: 2 * self._count,
            }.get(event.key())
            if steps is not None:
                event.accept()
                self._step_value(steps)
                return
        super().keyPressEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.update()

    # ------------------------------------------------------------------
    # 绘制
    # ------------------------------------------------------------------

    def sizeHint(self) -> QSize:
        touch = self._touch_cell()
        w = (self._count * touch if touch
             else self._count * self._star + (self._count - 1) * self._gap)
        return QSize(w, self._control_height(self.size_name()))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shown = self._hover if self._hover is not None else self._display
        filled = QColor(T("color.warning"))
        # 空星用 text.tertiary（对 bg.base 亮 3.41:1 / 暗 4.14:1，满足
        # 契约 §5 对装饰性元素的 3:1 下限）；text.disabled 仅用于禁用态
        empty = QColor(T("color.text.tertiary"))
        if not self.isEnabled():
            filled = QColor(T("color.text.disabled"))
            empty = QColor(T("color.border"))
        touch = self._touch_cell()
        for i in range(self._count):
            cx = (i + 0.5) * touch if touch else i * (self._star + self._gap) + self._star / 2.0
            cy = self.height() / 2.0
            star = _star_polygon(cx, cy, self._star / 2.0)
            frac = max(0.0, min(1.0, shown - i))
            # 先画空星
            p.setPen(Qt.NoPen)
            p.setBrush(empty)
            p.drawPolygon(star)
            # 再按比例裁剪画实星
            if frac > 0:
                p.save()
                path = QPainterPath()
                left = cx - self._star / 2.0
                path.addRect(left, 0, self._star * frac, self.height())
                p.setClipPath(path)
                p.setBrush(filled)
                p.drawPolygon(star)
                p.restore()
        if self.hasFocus() and self.isEnabled():
            p.setPen(QColor(T("color.focus")))
            p.setBrush(Qt.NoBrush)
            radius = float(T("radius.sm"))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5),
                              radius, radius)
        p.end()
