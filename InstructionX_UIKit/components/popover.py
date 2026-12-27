# -*- coding: utf-8 -*-
"""带箭头的气泡卡片，支持四向定位、自动翻转和点击外部关闭。

圆角卡体与箭头合并为同一条路径。投影只使用这条路径的透明度，
不采集窗口背景。绘制时保留 1px 描边，可用 ``set_shadow(None)`` 关闭投影。
"""

import weakref

from shiboken6 import isValid
from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRectF,
    Qt,
)
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from InstructionX_UIKit._shadow import PathShadow, shadow_inset
from InstructionX_UIKit._screen import window_screen
from InstructionX_UIKit.i18n import bind_anchor, watch
from InstructionX_UIKit.theme import T, ThemeManager, set_property
from InstructionX_UIKit.tokens import TokenState
from ._popup_anchor import PopupAnchor

__all__ = ["Popover"]

_ARROW_H = 8      # 箭头高度（8px 等腰三角形）
_ARROW_BASE = 14  # 箭头底边宽
_BORDER_W = 1.0   # 卡体描边宽度（1px 实线承担层次，符合扁平化规范）
_BORDER_M = 2     # 四边边距：容纳 1px 描边（描边跨在路径上，半宽 0.5px）

# 三个纯布局容器（窗口本身 + 卡体宿主 + 内容宿主）必须真透明。
# 用 ID 选择器压过全局基座 QSS 的「QWidget { background-color: bg.base }」，
# 见 Popover._reload_style 的说明。
_ROOT_ID = "uikPopoverRoot"
_CARD_HOST_ID = "uikPopoverCardHost"
_CONTENT_HOST_ID = "uikPopoverContentHost"


_ENTER_MS = 120   # 入场动画时长（淡入 + 沿弹出方向移动）
_ENTER_DISTANCE = 4

#: 卡体内容内边距（令牌：浮层内部按控件内边距走 inset 档）
_PAD_X = T("layout.inset.pad_x")
_PAD_Y = T("layout.inset.pad_y")
#: 内容宽度上限：防止一行长文本把浮层拉成整屏宽的横幅
_CONTENT_MAX_W = T("layout.card.pad_x") * T("space.10") // 2


class Popover(QWidget):
    """气泡卡片浮层。

    参数:
        title: 标题（为空则不显示标题行）。
        content: 内容：控件或文本（自动包成换行标签）。
        parent: 父控件。

    示例::

        pop = Popover("筛选", "这里是气泡内容")
        pop.show_for(anchor_button, placement="bottom")
    """

    def __init__(self, title: str = "", content=None, parent=None):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setObjectName(_ROOT_ID)
        self.setAttribute(Qt.WA_TranslucentBackground)
        # Windows 上只给 WA_TranslucentBackground 不够：Qt 仍会用窗口的
        # 系统背景刷子把整个窗口矩形（含箭头周围）填成不透明色，
        # 于是真机上看到一圈矩形色块。WA_NoSystemBackground 明确告诉 Qt
        # 「背景我自己管，别碰」，本组件只由 paintEvent 绘制。
        # 离屏平台（offscreen）不体现这个差异，必须靠它保证真机正确。
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setAutoFillBackground(False)
        self._placement = self._requested = "top"
        self._anchor_ref = None
        self._follow = PopupAnchor(self, self._reposition)
        self._shadow_level = "md"
        self._shadow = PathShadow(self._shadow_level)
        self._margin = max(_BORDER_M, shadow_inset(self._shadow_level))
        self._anchor_center = None  # 锚点中心（全局坐标），用于箭头的对齐
        # 同一张卡片可反复弹出。只创建一组动画，关闭时停止，复用时重定向。
        self._anim_opacity = QPropertyAnimation(self, b"windowOpacity", self)
        self._anim_opacity.setStartValue(0.0)
        self._anim_opacity.setEndValue(1.0)
        self._anim_pos = QPropertyAnimation(self, b"pos", self)
        for animation in (self._anim_opacity, self._anim_pos):
            animation.setDuration(_ENTER_MS)
            animation.setEasingCurve(QEasingCurve.OutCubic)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self._apply_margins()

        # 卡体内容宿主：透明层，只承担「投影 / 箭头预留」与
        # 「内容内边距」的解耦——外层管几何，内层管 inset，
        # 这样两段间距各自都是纯令牌值（改外层几何不会挤到文字）。
        self._card_host = QWidget(self)
        self._card_host.setObjectName(_CARD_HOST_ID)
        self._card_layout = QVBoxLayout(self._card_host)
        self._card_layout.setContentsMargins(_PAD_X, _PAD_Y, _PAD_X, _PAD_Y)
        self._card_layout.setSpacing(T("layout.card.title_gap"))
        self._layout.addWidget(self._card_host)

        self._title_label = QLabel(title, self._card_host)
        set_property(self._title_label, "uikPh", "popTitle")
        self._title_label.setVisible(bool(title))
        self._card_layout.addWidget(self._title_label)

        self._content_host = QWidget(self._card_host)
        self._content_host.setObjectName(_CONTENT_HOST_ID)
        self._content_layout = QVBoxLayout(self._content_host)
        self._content_layout.setContentsMargins(0, 0, 0, 0)
        self._card_layout.addWidget(self._content_host)
        if content is not None:
            self.set_content(content)
        self._reload_style()
        ThemeManager.instance().theme_changed.connect(self._reload_style)
        TokenState.instance().token_changed.connect(self._token_changed)

    def set_shadow(self, level: str | None) -> None:
        """设置投影等级 sm、md（默认）、lg。传入 None 仅保留描边。"""
        if level not in (None, "sm", "md", "lg"):
            raise ValueError(f"未知投影等级 {level!r}")
        if level != self._shadow_level:
            self._shadow_level = level
            self._shadow = PathShadow(level) if level else None
            self._sync_margin()

    def _token_changed(self, key: str) -> None:
        if key == f"shadow.{self._shadow_level}" or key.startswith("space."):
            self._sync_margin()
        elif key == "radius.lg" or key.startswith(("color.", "font.")):
            self._reload_style()
            if key.startswith("font."):
                self._reposition()

    def _sync_margin(self) -> None:
        level = self._shadow_level
        margin = max(_BORDER_M, shadow_inset(level)) if level else _BORDER_M
        if margin != self._margin:
            self._margin = margin
            self._apply_margins()
            self._reposition()
        self.update()

    def _reposition(self) -> None:
        anchor = self._anchor_ref() if self._anchor_ref is not None else None
        if self.isVisible() and anchor is not None and isValid(anchor):
            self._stop_enter_animation()
            self.move(self._position_for(anchor, self._requested))

    # ------------------------------------------------------------------ 内容
    def set_title(self, title: str) -> None:
        """设置标题；空串隐藏标题行。"""
        self._title_label.setText(title)
        self._title_label.setVisible(bool(title))
        self._reposition()

    def set_content(self, content) -> None:
        """设置内容：控件或文本（替换旧内容，旧控件销毁）。"""
        while self._content_layout.count():
            item = self._content_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()
                item.widget().deleteLater()
        if isinstance(content, str):
            label = QLabel(content, self._content_host)
            set_property(label, "uikPh", "popBody")
            label.setWordWrap(True)
            label.setMaximumWidth(_CONTENT_MAX_W)
            content = label
        self._content_layout.addWidget(content)
        if self.isVisible():
            # 动态添加的子控件默认要等下一轮事件才显示。先纳入布局，
            # 防止按旧正文尺寸定位后，箭头与新内容一起偏离锚点。
            content.show()
        self._reposition()

    # ------------------------------------------------------------------ 弹出
    def show_for(self, anchor: QWidget, placement: str = "top") -> None:
        """相对锚点控件弹出。

        参数:
            anchor: 锚点控件。
            placement: ``"top"`` / ``"bottom"`` / ``"left"`` / ``"right"``，
                       指气泡出现在锚点的哪一侧；空间不足时自动翻转。
        """
        if placement not in ("top", "bottom", "left", "right"):
            raise ValueError(f"未知方位: {placement!r}")
        self._stop_enter_animation()
        self._requested = placement
        self._anchor_ref = weakref.ref(anchor)
        bind_anchor(self, anchor)
        watch(self, "_reposition")
        pos = self._position_for(anchor, placement)
        self.move(pos)
        # 先置透明再显示：慢机上避免 show 后闪一帧全不透明
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self._follow.follow(anchor)
        self._start_enter_animation(pos)

    def _position_for(self, anchor: QWidget, placement: str) -> QPoint:
        self._placement = placement
        self._anchor_center = anchor.mapToGlobal(anchor.rect().center())
        self._apply_margins()
        self._content_layout.activate()
        self._card_layout.activate()
        self._layout.activate()
        self.adjustSize()
        return self._compute_pos(anchor, placement)

    def placement(self) -> str:
        return self._placement

    def hideEvent(self, event) -> None:
        self._stop_enter_animation()
        self._anchor_ref = None
        super().hideEvent(event)

    def mousePressEvent(self, event) -> None:
        # 阴影虽然在透明窗口里，交互上属于气泡外部。
        if not self._bubble_path(self._card_rect()).contains(event.position()):
            self.close()
            event.accept()
            return
        super().mousePressEvent(event)

    def _reload_style(self) -> None:
        """窗口级样式表：透明底 + 标题 / 正文字阶。

        **为什么不在每个标签上用 ``set_font``**：``QToolTip`` 之外的
        透明无边框弹出窗（``Qt.Popup | FramelessWindowHint`` +
        ``WA_TranslucentBackground``）里，控件级 ``font-size`` 样式表会
        让标签的字体度量缓存失效——离屏渲染实测文字被竖向拉伸约 3 倍
        （同一份内容改用窗口级样式表则完全正常）。所以这里统一把字阶
        挂在窗口样式表上，用 ``uikPh`` 属性选择器区分标题与正文，
        令牌仍然只从 ``T()`` 取，且随 ``theme_changed`` 重建。

        **透明底必须用 ID 选择器，不能写成无选择器的
        ``background: transparent``**：全局基座 QSS 里有
        ``QWidget {{ background-color: bg.base }}``，特异度 ``(0,0,1)``；
        而实例样式表里裸写的 ``background: transparent`` 等价于通配选择器
        ``*``，特异度 ``(0,0,0)``，**比不过全局规则**——窗口和两个宿主
        控件会被刷上不透明底色。真机上表现为卡体外一圈矩形色块（暗色
        就是最初反馈的"黑色方框"）。改用 ``QWidget#id`` 后特异度
        ``(0,1,1)``，稳压全局规则，且只命中本组件自己的三个容器。
        标题 / 正文标签同理：全局 ``QWidget`` 规则也会给 QLabel 刷
        bg.base（暗色下会在卡体上留下比卡体更暗的矩形），这里用后代
        选择器一并清掉。
        """
        self.setStyleSheet(f"""
        QWidget#{_ROOT_ID},
        QWidget#{_CARD_HOST_ID},
        QWidget#{_CONTENT_HOST_ID},
        QWidget#{_ROOT_ID} QLabel {{
            background: transparent;
        }}
        QLabel[uikPh="popTitle"] {{
            font-size: {T("font.md")}px;
            font-weight: {T("font.weight.semibold")};
            color: {T("color.text.primary")};
        }}
        QLabel[uikPh="popBody"] {{
            font-size: {T("font.sm")}px;
            color: {T("color.text.secondary")};
        }}
        """)
        self._sync_margin()

    # ------------------------------------------------------------------ 内部
    def _margins(self) -> tuple:
        """外侧留足投影和箭头，卡体内边距独立由内容布局管理。"""
        side = {"top": "bottom", "bottom": "top",
                "left": "right", "right": "left"}[self._placement]
        return tuple(self._margin + (_ARROW_H if edge == side else 0)
                     for edge in ("left", "top", "right", "bottom"))

    def _apply_margins(self) -> None:
        self._layout.setContentsMargins(*self._margins())

    def _card_rect(self) -> QRectF:
        """卡片主体矩形（不含箭头）。"""
        left, top, right, bottom = self._margins()
        return QRectF(self.rect()).adjusted(left, top, -right, -bottom)

    def _start_enter_animation(self, pos: QPoint) -> None:
        """从靠近锚点的一侧淡入，保持箭头在卡体上的位置和投影轮廓。"""
        shift = {
            "top": QPoint(0, _ENTER_DISTANCE),
            "bottom": QPoint(0, -_ENTER_DISTANCE),
            "left": QPoint(_ENTER_DISTANCE, 0),
            "right": QPoint(-_ENTER_DISTANCE, 0),
        }[self._placement]
        self._anim_pos.setStartValue(pos + shift)
        self._anim_pos.setEndValue(pos)
        self._anim_pos.start()
        self._anim_opacity.start()

    def _stop_enter_animation(self) -> None:
        self._anim_pos.stop()
        self._anim_opacity.stop()
        self.setWindowOpacity(1.0)

    def _compute_pos(self, anchor: QWidget, placement: str) -> QPoint:
        rect = anchor.rect()
        center = anchor.mapToGlobal(rect.center())
        top_left = anchor.mapToGlobal(rect.topLeft())
        w, h = self.width(), self.height()
        aw, ah = rect.width(), rect.height()

        # 只补偿投影留白，让箭尖与锚点的可见距离不随投影等级变化。
        pad = self._margin - _BORDER_M
        screen = QGuiApplication.screenAt(center) or window_screen(anchor)
        area = screen.availableGeometry()
        vertical = self._placement in ("top", "bottom")
        # 余量只沿弹出方向计算，另一轴可以平移。换轴时把箭头预留也换过去。
        need_w = w + (_ARROW_H if vertical else 0) - pad
        need_h = h + (0 if vertical else _ARROW_H) - pad
        remaining = {
            "top": top_left.y() - area.top() - need_h,
            "bottom": area.bottom() + 1 - top_left.y() - ah - need_h,
            "left": top_left.x() - area.left() - need_w,
            "right": area.right() + 1 - top_left.x() - aw - need_w,
        }
        opposite = {"top": "bottom", "bottom": "top",
                    "left": "right", "right": "left"}[placement]
        perpendicular = (("right", "left") if placement in ("top", "bottom")
                         else ("bottom", "top"))
        order = (placement, opposite, *perpendicular)
        side = next((key for key in order if remaining[key] >= 0),
                    max(order, key=remaining.get))
        if side != self._placement:
            self._placement = side
            self._apply_margins()
            self.adjustSize()
            w, h = self.width(), self.height()
        pos = {
            "top": QPoint(center.x() - w // 2, top_left.y() - h + pad),
            "bottom": QPoint(center.x() - w // 2, top_left.y() + ah - pad),
            "left": QPoint(top_left.x() - w + pad, center.y() - h // 2),
            "right": QPoint(top_left.x() + aw - pad, center.y() - h // 2),
        }[side]
        pos.setX(max(area.left(), min(pos.x(), area.right() - w + 1)))
        pos.setY(max(area.top(), min(pos.y(), area.bottom() - h + 1)))
        return pos

    # ------------------------------------------------------------------ 绘制
    def _bubble_path(self, card: QRectF) -> QPainterPath:
        """卡片圆角矩形 + 箭头合并为一条路径（填充 / 描边一次成型）。

        箭头为 8px 高等腰三角形，底边沉入卡片 1px，united 后相接处无缝；
        箭头中心对准锚点中心（窗口被钳制时在卡体内平移跟随）。
        """
        radius = T("radius.lg")
        path = QPainterPath()
        path.addRoundedRect(card, radius, radius)

        half = _ARROW_BASE / 2.0
        pad = radius + half + 1  # 箭头中心距卡体边缘的最小距离（避开圆角）
        cx, cy = card.center().x(), card.center().y()
        if self._anchor_center is not None:
            local = self.mapFromGlobal(self._anchor_center)
            cx, cy = local.x(), local.y()
        pad_x = min(pad, card.width() / 2)
        pad_y = min(pad, card.height() / 2)
        cx = min(max(cx, card.left() + pad_x), card.right() - pad_x)
        cy = min(max(cy, card.top() + pad_y), card.bottom() - pad_y)

        arrow = QPainterPath()
        if self._placement == "top":  # 气泡在锚点上方，箭头朝下
            arrow.moveTo(cx - half, card.bottom() - 1)
            arrow.lineTo(cx + half, card.bottom() - 1)
            arrow.lineTo(cx, card.bottom() - 1 + _ARROW_H)
        elif self._placement == "bottom":
            arrow.moveTo(cx - half, card.top() + 1)
            arrow.lineTo(cx + half, card.top() + 1)
            arrow.lineTo(cx, card.top() + 1 - _ARROW_H)
        elif self._placement == "left":
            arrow.moveTo(card.right() - 1, cy - half)
            arrow.lineTo(card.right() - 1, cy + half)
            arrow.lineTo(card.right() - 1 + _ARROW_H, cy)
        else:
            arrow.moveTo(card.left() + 1, cy - half)
            arrow.lineTo(card.left() + 1, cy + half)
            arrow.lineTo(card.left() + 1 - _ARROW_H, cy)
        arrow.closeSubpath()
        return path.united(arrow)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        card = self._card_rect()
        bg = QColor(T("color.bg.elevated"))
        # 暗色主题下以 border.strong 增强边缘层次
        border_token = ("color.border.strong"
                        if ThemeManager.instance().effective_mode == "dark"
                        else "color.border")
        border = QColor(T(border_token))

        bubble = self._bubble_path(card)

        if self._shadow is not None:
            self._shadow.draw(painter, bubble)
        painter.setPen(Qt.NoPen)
        painter.setBrush(bg)
        painter.drawPath(bubble)
        painter.setBrush(Qt.NoBrush)
        pen = QPen(border)
        pen.setWidthF(_BORDER_W)
        painter.setPen(pen)
        painter.drawPath(bubble)
        painter.end()
