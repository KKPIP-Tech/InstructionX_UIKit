# -*- coding: utf-8 -*-
"""分段控制器组件（SPEC §5.1）。

``SegmentedControl`` 全自绘：圆角底槽 + 滑动指示块（位置 / 宽度经
QPropertyAnimation 平滑过渡，时长 / 缓动取设计令牌）。
"""

from PySide6.QtCore import (
    Property,
    QEvent,
    QParallelAnimationGroup,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QButtonGroup, QRadioButton, QWidget

from ..theme import T, ThemeManager, set_font
from ..tokens import DENSITY_PROFILES, DURATION, EASING, TokenState
from ._mixin import SizeMixin

__all__ = ["SegmentedControl"]

#: 底槽内边距（指示块与槽壁的间隙）取 2px 半档（space.05）
_PAD = float(T("space.05"))
#: 分段文字左右留白（icon ↔ 文字同源，取 layout.icon.gap 的两倍，
#: 保证「图标 + 文字」组合的观感一致）
_ITEM_HP = float(T("layout.icon.gap")) * 2
#: 槽 / 指示块圆角：导航项按 radius.md（契约 §4），三档同值——
#: 原实现按 h<=24 切成 11 / 6 两档，是拍脑袋的分档。
_RADIUS = float(T("radius.md"))
#: 指示块内圆角（小徽标档，radius.sm）
_THUMB_RADIUS = float(T("radius.sm"))
#: 尺寸档 → 字阶（契约 §6 的字阶表），与按钮 / 输入框同源
_FONT_SCALE = {"sm": "sm", "md": "md", "lg": "lg"}


class _SegmentChoice(QRadioButton):
    """提供原生互斥选项语义，绘制与按键导航统一由所在分组处理。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.ClickFocus)

    def paintEvent(self, event):
        pass

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space and event.modifiers() == Qt.NoModifier:
            super().keyPressEvent(event)
            return
        event.ignore()

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key_Space:
            super().keyReleaseEvent(event)
            return
        event.ignore()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.parentWidget().update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.parentWidget().update()


class SegmentedControl(SizeMixin, QWidget):
    """分段控制器。

    用途:
        在 2 个及以上互斥选项间切换（如日 / 周 / 月视图），
        选中指示块随点击或方向键切换平滑滑动。Home / End 选择首末可用项。

    参数:
        items: 分段文案列表。
        current: 初始选中下标。
        size: ``sm`` / ``md`` / ``lg``，高度 22 / 28 / 34。
        parent: 父控件。

    示例::

        seg = SegmentedControl(["日", "周", "月"], current=1)
        seg.currentChanged.connect(lambda i: print("切换到:", i))
        seg.set_current(2)
    """

    #: 合法尺寸档（SizeMixin 校验用）
    _SIZES = ("sm", "md", "lg")
    _size_label = "control.segmented"

    #: 选中下标变化信号
    currentChanged = Signal(int)

    def __init__(self, items=(), current: int = 0, size: str = "md",
                 parent=None):
        super().__init__(parent)
        self._items = []
        self._enabled = []
        self._current = -1
        self._choices = []
        self._group = QButtonGroup(self)
        self._group.idToggled.connect(self._on_choice_toggled)
        self._thumb_x = 0.0
        self._thumb_w = 0.0
        self._anim_group = QParallelAnimationGroup(self)
        for name in (b"thumbX", b"thumbW"):
            anim = QPropertyAnimation(self, name, self._anim_group)
            anim.setDuration(DURATION["normal"])
            anim.setEasingCurve(EASING["standard"])
            self._anim_group.addAnimation(anim)
        self._size_name = "md"
        self.set_size(size)
        # 构造路径静默初始化（emit=False）：currentChanged 仅在构造完成
        # 后的变更时发射，构造期间连接监听的应用收不到初始事件是预期行为
        if items:
            self.set_items(items, emit=False)
        if self._items:
            self.set_current(min(max(0, current), len(self._items) - 1),
                             animate=False, emit=False)
        ThemeManager.instance().theme_changed.connect(self.update)
        # set_token 会话覆盖时重绘（QSS 不感知令牌覆盖，自绘需监听）
        TokenState.instance().token_changed.connect(self.update)

    # ------------------------------------------------------------------
    # Qt 属性（供 QPropertyAnimation 驱动）
    # ------------------------------------------------------------------

    def _get_thumb_x(self) -> float:
        return self._thumb_x

    def _set_thumb_x(self, v: float) -> None:
        self._thumb_x = float(v)
        self.update()

    def _get_thumb_w(self) -> float:
        return self._thumb_w

    def _set_thumb_w(self, v: float) -> None:
        self._thumb_w = float(v)
        self.update()

    thumbX = Property(float, _get_thumb_x, _set_thumb_x)
    thumbW = Property(float, _get_thumb_w, _set_thumb_w)

    # ------------------------------------------------------------------
    # 数据接口
    # ------------------------------------------------------------------

    def set_items(self, items, emit: bool = True) -> None:
        """整体替换分段文案列表（重置语义：选中回到第一项）。

        参数:
            items: 新分段文案列表。
            emit: 是否发射 ``currentChanged``；构造路径传 ``False``
                静默初始化（见类 docstring）。
        """
        focused = self.hasFocus()
        self._items = [str(x) for x in items]
        self._enabled = [True] * len(self._items)
        self._current = -1
        self._anim_group.stop()
        self._sync_choices()
        if self._items:
            if focused and not self.hasFocus():
                self.setFocus(Qt.OtherFocusReason)
            self.set_current(0, animate=False, emit=emit)
        self.updateGeometry()
        self.update()

    def add_item(self, text: str) -> None:
        """追加一个分段。"""
        self._items.append(str(text))
        self._enabled.append(True)
        self._sync_choices()
        if self._current < 0:
            self.set_current(0, animate=False)
        self.updateGeometry()
        self.update()

    def set_item_enabled(self, index: int, enabled: bool) -> None:
        """启用 / 禁用某个分段。"""
        if 0 <= index < len(self._items):
            focused = self.hasFocus()
            self._enabled[index] = bool(enabled)
            self._choices[index].setEnabled(bool(enabled))
            self._update_focus_policy(focused)
            self.update()

    def count(self) -> int:
        """分段数量。"""
        return len(self._items)

    def current(self) -> int:
        """当前选中下标。"""
        return self._current

    def current_text(self) -> str:
        """当前选中文案。"""
        if 0 <= self._current < len(self._items):
            return self._items[self._current]
        return ""

    def set_current(self, index: int, animate: bool = True,
                    emit: bool = True) -> None:
        """选中指定分段（默认滑动动画过渡）。

        参数:
            index: 目标下标（越界或禁用项时忽略）。
            animate: 是否滑动动画过渡。
            emit: 是否发射 ``currentChanged``；构造 / 重置路径可传
                ``False`` 静默设置。
        """
        if not (0 <= index < len(self._items)):
            return
        if not self._enabled[index]:
            return
        changed = index != self._current
        # 二次点击或宿主回填同一项时保持动画进度，显式取消动画仍立即对齐。
        if not changed and animate:
            return
        self._current = index
        self._choices[index].setChecked(True)
        self._update_focus_policy()
        x, w = self._thumb_target(index)
        self._anim_group.stop()
        if animate and self.isVisible() and self.isEnabled():
            for slot, (start, target) in enumerate(((self._thumb_x, x), (self._thumb_w, w))):
                anim = self._anim_group.animationAt(slot)
                anim.setStartValue(start)
                anim.setEndValue(target)
            self._anim_group.start()
        else:
            self._thumb_x, self._thumb_w = x, w
            self.update()
        if changed and emit:
            self.currentChanged.emit(index)

    def _apply_size(self, size: str) -> None:
        """SizeMixin 钩子：同步内部尺寸档、固定高度并按档切换字号。

        字号必须跟着尺寸档走（契约 §6）：自绘 QWidget 不受全局 QSS 的
        ``[uiksize]`` 字号规则约束，不显式设的话三档文案都是 13px，
        尺寸递进只体现在高度上。``set_font`` 走实例级 QSS，能压过全局
        ``QWidget { font-size }`` 基座规则。
        """
        self._size_name = size
        self.setFixedHeight(self._control_height(size))
        set_font(self, _FONT_SCALE[size])
        self._realign_thumb()
        self.updateGeometry()

    def size_name(self) -> str:
        """当前尺寸档名。"""
        return self._size_name

    # ------------------------------------------------------------------
    # 几何
    # ------------------------------------------------------------------

    def _item_widths(self) -> list:
        fm = self.fontMetrics()
        minimum = DENSITY_PROFILES["touch"].hit_target if self.property("density") == "touch" else 0
        return [max(minimum, fm.horizontalAdvance(t) + _ITEM_HP * 2) for t in self._items]

    def _realign_thumb(self) -> None:
        """字体或密度变化后立即对齐，不让旧动画再写入过期坐标。"""
        self._place_choices()
        if 0 <= self._current < len(self._items):
            self._anim_group.stop()
            self._thumb_x, self._thumb_w = self._thumb_target(self._current)
            self.update()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.FontChange and hasattr(self, "_anim_group"):
            self._realign_thumb()
            self.updateGeometry()

    def hideEvent(self, event):
        self._realign_thumb()
        super().hideEvent(event)

    def _item_rects(self) -> list:
        rects = []
        x = _PAD
        for w in self._item_widths():
            rects.append(QRectF(x, _PAD, w, self.height() - _PAD * 2))
            x += w
        return rects

    def _thumb_target(self, index: int):
        rects = self._item_rects()
        rect = rects[index]
        return rect.x(), rect.width()

    def sizeHint(self) -> QSize:
        # 空组占位宽取 space.12（48px）令牌，不用孤立的 120px 字面量
        w = sum(self._item_widths()) + _PAD * 2 if self._items \
            else int(T("space.12"))
        return QSize(int(w), self._control_height(self._size_name))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    # ------------------------------------------------------------------
    # 交互
    # ------------------------------------------------------------------

    def _sync_choices(self):
        """复用仍在用的原生选项，移除的选项立即退出互斥组和焦点顺序。"""
        while len(self._choices) > len(self._items):
            choice = self._choices.pop()
            if self.focusProxy() is choice:
                self.setFocusProxy(None)
            self._group.removeButton(choice)
            choice.hide()
            choice.deleteLater()
        for index, text in enumerate(self._items):
            if index == len(self._choices):
                choice = _SegmentChoice(self)
                self._group.addButton(choice, index)
                # 运行中追加的控件默认进入整个窗口的焦点链末尾，需放回本组。
                if not self._choices:
                    self.setFocusPolicy(Qt.StrongFocus)
                QWidget.setTabOrder(self._choices[-1] if self._choices else self, choice)
                self._choices.append(choice)
                choice.show()
            choice = self._choices[index]
            choice.setAccessibleName(text)
            choice.setEnabled(self._enabled[index])
        self._place_choices()
        self._update_focus_policy()

    def _place_choices(self):
        for choice, rect in zip(self._choices, self._item_rects()):
            choice.setGeometry(int(rect.x()), 0, int(rect.width()), self.height())

    def _on_choice_toggled(self, index: int, checked: bool):
        if checked and index != self._current:
            self.set_current(index)

    def _update_focus_policy(self, focused=None):
        """只让当前项参与 Tab 导航，选中项被禁用时仍可用方向键移出。"""
        if focused is None:
            focused = self.hasFocus()
        current = self._current
        proxy = self._choices[current] if current >= 0 and self._enabled[current] else None
        if self.focusProxy() is not proxy:
            self.setFocusProxy(proxy)
        self.setFocusPolicy(Qt.StrongFocus if any(self._enabled) else Qt.NoFocus)
        for choice in self._choices:
            choice.setFocusPolicy(Qt.StrongFocus if choice is proxy else Qt.ClickFocus)
        if focused and not self.hasFocus() and any(self._enabled):
            self.setFocus(Qt.OtherFocusReason)

    def keyPressEvent(self, event):
        if self.isEnabled() and event.modifiers() == Qt.NoModifier:
            key = event.key()
            if key in (Qt.Key_Up, Qt.Key_Left, Qt.Key_Right, Qt.Key_Down,
                       Qt.Key_Home, Qt.Key_End):
                step = -1 if key in (Qt.Key_Up, Qt.Key_Left, Qt.Key_End) else 1
                start = next((i for i, choice in enumerate(self._choices)
                              if choice.hasFocus()), self._current)
                target = start + step
                if key == Qt.Key_Home:
                    target = 0
                elif key == Qt.Key_End:
                    target = len(self._items) - 1
                event.accept()
                while 0 <= target < len(self._items):
                    if self._enabled[target]:
                        if target != self._current:
                            self.set_current(target)
                        break
                    target += step
                return
        super().keyPressEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.update()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or not self.isEnabled():
            return
        pos = event.position()
        touch = self.property("density") == "touch"
        for i, rect in enumerate(self._item_rects()):
            if touch:
                rect.setTop(0)
                rect.setBottom(self.height())
            if rect.left() <= pos.x() < rect.right() and rect.top() <= pos.y() < rect.bottom():
                if self._enabled[i]:
                    self.set_current(i)
                break

    # ------------------------------------------------------------------
    # 绘制
    # ------------------------------------------------------------------

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        # 底槽
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T("color.bg.muted")))
        p.drawRoundedRect(0, 0, w, h, _RADIUS, _RADIUS)
        # 指示块：底色 + 1px 常规边框（契约 §4：常规元素用 border，
        # 不拿 border.strong 当装饰）。亮色下 elevated 与 muted 仅差
        # 1.1:1，靠这一圈描边拉开层次；暗色下同样依赖它界定边缘。
        if 0 <= self._current < len(self._items) and self._thumb_w > 0:
            thumb = QRectF(self._thumb_x, _PAD, self._thumb_w, h - _PAD * 2)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T("color.bg.elevated")))
            p.drawRoundedRect(thumb, _THUMB_RADIUS, _THUMB_RADIUS)
            focused = self.hasFocus() and self.isEnabled() and any(self._enabled)
            p.setPen(QColor(T("color.focus" if focused else "color.border")))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(thumb, _THUMB_RADIUS, _THUMB_RADIUS)
        # 文案
        for i, rect in enumerate(self._item_rects()):
            if i != self._current and self._choices[i].hasFocus() and self.isEnabled():
                p.setBrush(Qt.NoBrush)
                p.setPen(QColor(T("color.focus")))
                p.drawRoundedRect(rect, _THUMB_RADIUS, _THUMB_RADIUS)
            if not self.isEnabled() or not self._enabled[i]:
                color = QColor(T("color.text.disabled"))
            elif i == self._current:
                color = QColor(T("color.text.primary"))
            else:
                color = QColor(T("color.text.secondary"))
            p.setPen(color)
            p.drawText(rect, Qt.AlignCenter, self._items[i])
        p.end()
