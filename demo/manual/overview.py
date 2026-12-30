# -*- coding: utf-8 -*-
"""手册首页与主题目录。页面跳转使用已有条目的稳定键。"""

from math import ceil, cos, pi, sin

from PySide6.QtCore import QLineF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QGridLayout, QHBoxLayout, QSizePolicy, QWidget,
)

from InstructionX_UIKit.components import Button, Slider
from InstructionX_UIKit.theme import T, ThemeManager
from InstructionX_UIKit.tokens import TokenState

from .catalog import Group, groups, sections
from .primitives import Document, Rule, column, icon, ink, label


class _Wave(QWidget):
    """用滑块值控制取样波形，展示标准信号如何驱动自绘控件。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.periods = 2.5
        self.setFixedHeight(T("space.16") + T("space.7"))
        self.setAccessibleName("可调频率波形")
        ThemeManager.instance().theme_changed.connect(self.update)

    def set_frequency(self, value: int):
        self.periods = value / 10
        self.setAccessibleDescription(f"显示 {self.periods:g} 个周期")
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        step = T("space.2")
        count = self.width() // step
        inset = (self.width() - (count - 1) * step) / 2
        mid = self.height() / 2
        # 背景网格和两道波形都按逻辑坐标绘制，随窗口 DPR 重新采样。
        p.setPen(Qt.NoPen)
        p.setBrush(ink("border.strong"))
        for index in range(count):
            x = inset + index * step
            for offset in range(-4, 5):
                p.drawEllipse(QRectF(x - 0.75, mid + offset * step - 0.75, 1.5, 1.5))
        for layer in (0, 1):
            color = ink("primary")
            if not layer:
                color.setAlphaF(0.24)
            p.setPen(QPen(color, T("space.1"), Qt.SolidLine, Qt.RoundCap))
            for index in range(count):
                x = inset + index * step
                t = index / max(1, count - 1)
                phase = (self.periods * 2 * t + layer * 0.32) * pi
                fade = sin(t * pi) ** 0.8
                amplitude = (0.32 + 0.68 * (0.5 + 0.5 * cos(phase))) * fade
                height = 1 + amplitude * (mid - step)
                p.drawLine(QLineF(x, mid - height, x, mid + height))
        p.end()


class _Sampler(QWidget):
    """不靠自动播放吸引注意，保留可操作的首屏预览。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setMinimumWidth(T("layout.sidebar.w"))
        self.setMaximumWidth(T("layout.sidebar.w") + T("space.16"))
        layout = column(self, "space.2")
        self.wave = _Wave(self)
        layout.addWidget(self.wave)
        slider = Slider(minimum=10, maximum=60, value=25, parent=self)
        slider.setAccessibleName("调节波形频率")
        slider.valueChanged.connect(self.wave.set_frequency)
        layout.addWidget(slider)
        self.slider = slider


class _TopicRow(QAbstractButton):
    """一个带摘要的可点击条目，整行都支持键盘焦点。"""

    requested = Signal(str)

    def __init__(self, parent, target, title, summary, symbol="", subtitle=""):
        super().__init__(parent)
        self.target = target
        self._symbol, self._subtitle = symbol, subtitle
        self._title, self._summary = title, summary
        self.setText(title)
        self.setAccessibleName(" ".join([title, subtitle]).strip())
        self.setAccessibleDescription(summary)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.clicked.connect(self._open)
        ThemeManager.instance().theme_changed.connect(self.update)

    def _open(self):
        self.requested.emit(self.target)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Enter, Qt.Key_Return):
            self.click()
            return
        super().keyPressEvent(event)

    def sizeHint(self):
        return QSize(T("layout.sidebar.w"), T("space.16") + (T("space.3") if self._symbol else 0))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect()
        inset = T("space.2")
        hot = self.underMouse() or self.hasFocus() or self.isDown()
        if hot:
            p.setPen(QPen(ink("focus")) if self.hasFocus() else Qt.NoPen)
            p.setBrush(ink("primary.subtle" if self.isDown() else "bg.subtle"))
            p.drawRoundedRect(QRectF(r).adjusted(1, 1, -1, -1), T("radius.md"), T("radius.md"))
        left = inset
        if self._symbol:
            side = T("space.6")
            icon(self._symbol, side, "primary").paint(p, left, (r.height() - side) // 2, side, side)
            left += side + T("space.4")
        edge = T("space.4")
        if hot or not self._symbol:
            icon("nav-arrow-right", edge, "primary" if hot else "text.tertiary").paint(
                p, r.right() - edge - inset, (r.height() - edge) // 2, edge, edge)
        width = r.width() - left - edge - inset * 2
        ts = TokenState.instance()
        title = ts.font("title.sm", "semibold")
        text = ts.font("md")
        line = QFontMetrics(title).height()
        detail = QFontMetrics(text).height()
        gap = T("space.1")
        top = (r.height() - line - detail - gap) // 2
        p.setFont(title)
        p.setPen(ink("primary"))
        p.drawText(QRect(left, top, width, line), Qt.AlignVCenter | Qt.AlignLeft,
                   p.fontMetrics().elidedText(self._title, Qt.ElideRight, width))
        if self._subtitle:
            offset = p.fontMetrics().horizontalAdvance(self._title) + T("space.3")
            p.setFont(text)
            p.setPen(ink("text.secondary"))
            if width - offset > edge:
                p.drawText(QRect(left + offset, top, width - offset, line), Qt.AlignVCenter | Qt.AlignLeft,
                           p.fontMetrics().elidedText(self._subtitle, Qt.ElideRight, width - offset))
        p.setFont(text)
        p.setPen(ink("text.secondary"))
        rect = QRect(left, top + line + gap, width, detail)
        p.drawText(rect, Qt.AlignVCenter | Qt.AlignLeft, p.fontMetrics().elidedText(
            self._summary, Qt.ElideRight, width))
        p.end()


class _Rows(QWidget):
    """按可用空间重排，使用原有条目以保留键盘焦点。"""

    requested = Signal(str)

    def __init__(self, parent, items, *, paired=False):
        super().__init__(parent)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setVerticalSpacing(T("space.05"))
        self.grid.setHorizontalSpacing(T("space.6"))
        self.rows = []
        self.paired = paired
        for item in items:
            row = _TopicRow(self, *item)
            row.requested.connect(self.requested)
            self.rows.append(row)
        self._cols = 0
        self._arrange()

    def _arrange(self):
        cols = 2 if self.paired and self.width() >= 780 else 1
        if cols == self._cols:
            return
        self._cols = cols
        for index, row in enumerate(self.rows):
            self.grid.removeWidget(row)
            self.grid.addWidget(row, index // cols, index % cols)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, int(cols == 2))
        lines = ceil(len(self.rows) / cols)
        height = self.rows[0].sizeHint().height()
        self.setFixedHeight(height * lines + self.grid.verticalSpacing() * (lines - 1))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()


class Overview(Document):
    """框架首页，按开发任务组织主题。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        intro = QWidget(self.paper)
        header = QHBoxLayout(intro)
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(T("space.8"))
        header.setSizeConstraint(QHBoxLayout.SetMinimumSize)
        lead = QWidget(intro)
        lead_layout = column(lead, "space.3")
        lead_layout.addWidget(label(lead, "框架", "md", "medium", "secondary"))
        title = label(lead, "InstructionX UIKit", "hero", "bold")
        lead_layout.addWidget(title)
        desc = label(lead, "用 PySide6 构建跨平台桌面界面。浏览组件、运行示例，"
                           "将完整的 Python 代码带到你的项目中。",
                     "title.sm", role="secondary", wrap=True)
        desc.setMaximumWidth(T("layout.sidebar.w") * 2 + T("space.6"))
        lead_layout.addWidget(desc)
        paths = QHBoxLayout()
        paths.setSpacing(T("space.3"))
        start = Button("快速开始", variant="primary", size="lg", parent=lead)
        start.clicked.connect(self._start)
        paths.addWidget(start)
        paths.addWidget(self.link("按钮与操作", "group/actions", after="arrow-right"))
        paths.addWidget(self.link("高级组件", "group/advanced", after="arrow-right"))
        paths.addStretch()
        lead_layout.addLayout(paths)
        header.addWidget(lead, 1)
        self.preview = _Sampler(intro)
        header.addWidget(self.preview)
        self.anchors.append(("概览", title))
        self.body.addWidget(intro)
        self.body.addSpacing(T("space.1"))
        self.body.addWidget(Rule(self.paper))

        self.section("从示例开始")
        self._rows([
            ("button", "响应按钮点击", "连接 clicked 信号，在保存期间显示加载状态。", "cursor-pointer"),
            ("dot_flow", "展示实时进度", "用滑块控制当前步骤，切换到横向时间线。", "list"),
            ("dashboard_grid", "搭建仪表盘", "组合指标和趋势，观察网格在窄屏上重排。", "view-grid"),
            ("blueprint", "连接蓝图节点", "创建节点和引脚，拖动后检查连线的位置。", "network"),
        ])
        self.body.addWidget(Rule(self.paper))
        for heading, names in (
            ("入门与主题", ("tokens", "basic_widgets")),
            ("常用组件", ("actions", "inputs", "navigation", "display", "feedback", "overlays")),
            ("数据与高级组件", ("data_views", "advanced", "advanced_media", "flight_instruments", "medical")),
            ("布局与动画", ("layouts", "anim_property", "anim_painted")),
            ("桌面与集成", ("workspaces", "desktop")),
        ):
            self.section(heading)
            self._rows([(g.route, g.title, g.summary, g.icon) for g in
                        (groups()[key] for key in names)])
        self.body.addStretch()

    def _start(self):
        self.navigate_requested.emit("start")

    def _rows(self, items):
        rows = _Rows(self.paper, items, paired=True)
        rows.requested.connect(self.navigate_requested)
        self.body.addWidget(rows)


class TopicIndex(Document):
    """按分类列出用途、中文标题和准确的导入名称。"""

    def __init__(self, group: Group, parent=None):
        from .showcase import examples
        super().__init__(parent)
        self.body.addWidget(label(self.paper, "主题", "md", "medium", "secondary"))
        self.body.addWidget(label(self.paper, group.title, "hero", "bold", wrap=True))
        self.body.addWidget(label(self.paper, group.summary, "title.sm", role="secondary", wrap=True))
        self.body.addWidget(Rule(self.paper))
        self.locations = {}
        self._reading = None
        if group.key == "flight_instruments":
            from ..instruments.showcase import Showcase
            self.showcase = Showcase(self.paper)
            self.showcase.requested.connect(self.navigate_requested)
            self.body.addWidget(self.showcase)
            self.body.addWidget(Rule(self.paper))
        elif group.key == "medical":
            from ..pages.medical import source_panel
            self.body.addWidget(source_panel(self.paper))
            self.body.addWidget(Rule(self.paper))
        for key, title, items in sections(group):
            caption = f"{title}（{len(items)}）"
            self.locations[key] = caption
            self.section(caption)
            rows = _Rows(self.paper, [
                (t.key, t.name or t.title, t.summary, "", t.title if t.name else "")
                for t in items
            ], paired=group.key in {"advanced", "advanced_media", "flight_instruments"})
            rows.requested.connect(self.navigate_requested)
            self.body.addWidget(rows)
        if group.key == "flight_instruments":
            from ..instruments.overlays import attached
            self.section("图层与变体")
            layers = _Rows(self.paper, [
                (topic.key + "#instrument/" + name, name, lesson.summary, "", title)
                for topic in group.topics for code, name, title, lesson in attached(topic.key)
            ], paired=True)
            layers.requested.connect(self.navigate_requested)
            self.body.addWidget(layers)
        for topic in group.topics:
            entries = examples(topic.key)
            if topic.key == "charts" and entries:
                self.body.addWidget(Rule(self.paper))
                from ..chart_lab.atlas.browse import TOPICS, ORDER
                caption = f"图表示例（{len(ORDER)}）"
                self.locations["examples/charts"] = caption
                self.section(caption)
                rows = _Rows(self.paper, [
                    ("charts#category/" + item.key, item.title, item.description, "", f"{len(item.numbers)} 项")
                    for item in TOPICS
                ], paired=True)
                rows.requested.connect(self.navigate_requested)
                self.body.addWidget(rows)
                self.section(f"基础图表参数演示（{len(entries)}）")
            for heading in dict.fromkeys(item.group for item in entries):
                self.section(heading)
                rows = _Rows(self.paper, [
                    (item.route, item.name, item.summary, "", item.title)
                    for item in entries if item.group == heading
                ], paired=True)
                rows.requested.connect(self.navigate_requested)
                self.body.addWidget(rows)
        self.body.addStretch()

    def locate(self, location, outline):
        """从旧分类或图表示例定向进入，返回总目录时恢复此前阅读位置。"""
        bar = self.verticalScrollBar()
        if location in self.locations:
            if self._reading is None:
                self._reading = bar.value()
            self.body.activate()
            outline.jump(self.locations[location])
        elif self._reading is not None:
            bar.setValue(self._reading)
            self._reading = None
