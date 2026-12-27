# -*- coding: utf-8 -*-
"""英雄区布局预设（SPEC §6）。

落地页首屏：左侧为大标题 + 副文案 + 双按钮（主 / 次），
右侧为自绘插图占位（主题感知几何图形，纯装饰、非假数据）。

**API 驱动，无内置假数据**：所有文案与按钮文本均由调用方传入；
留空的部分自动隐藏（按钮文本为空则不创建该按钮）；全部文案留空时
显示优雅的空占位（「在此放置内容」）。

响应式（resizeEvent 中按 SPEC §2.6 断点处理）：

- ``md`` 及以上：左右并排，插图居右；
- ``xs`` / ``sm``：切换为上下堆叠，插图移到文案下方。

示例::

    from InstructionX_UIKit.layouts.hero_section import create_hero_section
    win = create_hero_section(
        kicker="My App",
        title="用令牌与断点\\n搭建响应式界面",
        subtitle="颜色、间距、圆角全部取自设计令牌。",
        primary_text="开始使用",
        secondary_text="查看文档",
    )
    win.show()
"""

from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtCore import QRectF, Qt
from PySide6.QtWidgets import (
    QBoxLayout,
    QHBoxLayout,
    QLabel,
    QFrame,
    QLayout,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..components import Button
from ..theme import T, ThemeManager
from ..tokens import Breakpoint
from .helpers import apply_token_font, empty_placeholder

__all__ = ["HeroSection", "create_hero_section"]


class HeroIllustration(QWidget):
    """适应主题和可用尺寸的叠层几何插图。

    纯装饰性空占位图形（不含任何数据），可直接作为英雄区右侧默认插图。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(T("space.16") * 3, T("space.16") * 3)
        ThemeManager.instance().theme_changed.connect(self.update)

    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        area = QRectF(self.rect())
        painter.translate(area.center())
        side = min(area.width(), area.height())
        painter.scale(side, side)
        for depth, tone in enumerate(("success", "primary", "primary")):
            painter.save()
            painter.translate(0, .16 - .16 * depth)
            painter.rotate(-4)
            painter.scale(1, .54)
            painter.rotate(45)
            layer = QPainterPath()
            layer.addRoundedRect(QRectF(-.32, -.32, .64, .64), .07, .07)
            fill = QLinearGradient(-.32, -.32, .32, .32)
            fill.setColorAt(0, QColor(T(f"color.{tone}.subtle")))
            fill.setColorAt(1, QColor(T(f"color.{tone}")))
            painter.setPen(QPen(QColor(T("color.bg.base")), .008))
            painter.setBrush(fill)
            painter.drawPath(layer)
            if depth == 2:
                painter.setBrush(QColor(T("color.bg.base")))
                for x in (-.12, .12):
                    for y in (-.12, .12):
                        painter.drawRoundedRect(QRectF(x - .095, y - .095, .19, .19), .035, .035)
            painter.restore()
        painter.end()


class HeroSection(QWidget):
    """英雄区以主标题、双操作按钮与可交互的展示区域组成首页入口。

    参数:
        kicker: 顶部小字（留空隐藏）。
        title: 大标题（留空隐藏）。
        subtitle: 副文案（留空隐藏）。
        primary_text: 主按钮文本（留空则不创建主按钮）。
        secondary_text: 次按钮文本（留空则不创建次按钮）。
        hint: 底部提示小字（留空隐藏）。
        illustration: 右侧插图控件；``None`` 时使用默认的
            :class:`HeroIllustration` 装饰占位图。
        parent: 父控件。

    全部文案（kicker / title / subtitle / 按钮 / hint）留空时显示
    优雅的空占位（与其余布局契约一致）。``resizeEvent`` 中按断点在
    「左右并排」与「上下堆叠」之间切换（通过
    ``QBoxLayout.setDirection`` 实现，无需重建控件）。
    主 / 次按钮分别保存为 ``primary_button`` / ``secondary_button``
    属性，供调用方连接信号。
    """

    def __init__(self, kicker="", title="", subtitle="",
                 primary_text="", secondary_text="", hint="",
                 illustration=None, parent=None):
        super().__init__(parent)
        self._bp = ""
        self.primary_button = None
        self.secondary_button = None
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(self)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        root.addWidget(scroll)
        self._content = QWidget(scroll)
        self._hero = QBoxLayout(QBoxLayout.LeftToRight, self._content)
        self._hero.setSizeConstraint(QLayout.SetMinimumSize)
        has_text = bool(kicker or title or subtitle
                        or primary_text or secondary_text or hint)
        if has_text:
            self._hero.addLayout(
                self._build_text(kicker, title, subtitle,
                                 primary_text, secondary_text, hint), 3)
            self._hero.addWidget(
                illustration if illustration is not None else HeroIllustration(self._content), 3)
        else:
            # 空输入契约：无任何文案时显示优雅空占位（不渲染默认插图）
            self._hero.addWidget(empty_placeholder(), 1)
        scroll.setWidget(self._content)
        # 初始按宽屏断点构建，首次 resize 时再按实际宽度修正
        self._sync("lg")

    # -- 文案列 ----------------------------------------------------------
    def _build_text(self, kicker, title, subtitle,
                    primary_text, secondary_text, hint):
        lay = QVBoxLayout()
        lay.setSpacing(T("layout.gutter"))
        lay.addStretch(1)

        if kicker:
            kicker_label = QLabel(kicker)
            kicker_label.setProperty("role", "secondary")
            kicker_label.setWordWrap(True)
            apply_token_font(kicker_label, "font.sm", "font.weight.medium")
            lay.addWidget(kicker_label)

        if title:
            title_label = QLabel(title, self._content)
            title_label.setWordWrap(True)
            apply_token_font(title_label, "font.hero", "font.weight.bold")
            lay.addWidget(title_label)

        if subtitle:
            subtitle_label = QLabel(subtitle)
            subtitle_label.setProperty("role", "secondary")
            subtitle_label.setWordWrap(True)
            apply_token_font(subtitle_label, "title.sm")
            lay.addWidget(subtitle_label)

        if primary_text or secondary_text:
            actions = QHBoxLayout()
            actions.setSpacing(T("space.3"))
            if primary_text:
                self.primary_button = Button(primary_text, variant="primary", size="lg",
                                             parent=self._content)
                actions.addWidget(self.primary_button)
            if secondary_text:
                self.secondary_button = Button(secondary_text, size="lg", parent=self._content)
                actions.addWidget(self.secondary_button)
            actions.addStretch(1)
            lay.addLayout(actions)

        if hint:
            hint_label = QLabel(hint)
            hint_label.setProperty("role", "tertiary")
            hint_label.setWordWrap(True)
            apply_token_font(hint_label, "font.sm")
            lay.addWidget(hint_label)
        lay.addStretch(1)
        return lay

    # -- 响应式 ----------------------------------------------------------
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync(Breakpoint.from_width(self.width()))

    def _sync(self, bp):
        """按断点切换英雄区方向：md 及以上左右，xs/sm 上下。"""
        if bp == self._bp:
            return
        self._bp = bp
        wide = bp not in ("xs", "sm")
        side = T("space.12" if bp in ("lg", "xl") else "space.6" if wide else "layout.page.pad")
        self._hero.setContentsMargins(side, T("layout.page.pad"), side, T("layout.page.pad"))
        self._hero.setSpacing(T("space.8") if wide else T("space.4"))
        self._hero.setDirection(QBoxLayout.LeftToRight if wide else QBoxLayout.TopToBottom)
        if self._hero.count() == 2:
            self._hero.setStretch(0, 3 if wide else 0)


def create_hero_section(kicker="", title="", subtitle="",
                        primary_text="", secondary_text="", hint="",
                        illustration=None, parent=None) -> QWidget:
    """创建英雄区布局部件（文案与按钮文本均由调用方传入；全部留空显示空占位）。"""
    return HeroSection(kicker=kicker, title=title, subtitle=subtitle,
                       primary_text=primary_text, secondary_text=secondary_text,
                       hint=hint, illustration=illustration, parent=parent)
