# -*- coding: utf-8 -*-
"""运动分析示例。原始记录、汇总计算、周期筛选和目标只在本页使用。"""

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.components import (
    CircleProgress, ProgressBar, SegmentedControl, Slider, Statistic,
)
from InstructionX_UIKit.layouts import DashboardGrid
from InstructionX_UIKit.theme import T, ThemeManager

from ...manual.primitives import ink, label
from .common import Panel, row


# 每天的步行、骑行、跑步分钟数。
_WEEKS = (
    ((18, 24, 12), (24, 28, 10), (12, 0, 26), (35, 34, 16),
     (25, 21, 18), (50, 30, 24), (26, 35, 20)),
    ((23, 0, 12), (19, 12, 29), (27, 18, 24), (19, 20, 7),
     (28, 22, 16), (45, 24, 18), (24, 32, 9)),
)
_DAYS = tuple("周" + name for name in "一二三四五六日")
_MODES = ("步行", "骑行", "跑步")


class _Sparkline(QWidget):
    def __init__(self, parent, tone):
        super().__init__(parent)
        self._tone = tone
        self.points = ()
        self.setFixedHeight(T("space.8"))
        ThemeManager.instance().theme_changed.connect(self.update)

    def paintEvent(self, event):
        if not self.points:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = ink(self._tone)
        pad = T("space.1")
        width = self.width() - 2 * pad
        height = self.height() - 2 * pad
        path = QPainterPath()
        high = max(self.points) or 1
        for i, value in enumerate(self.points):
            x = pad + i * width / max(1, len(self.points) - 1)
            point = QPointF(x, pad + (1. - value / high) * height)
            if i:
                path.lineTo(point)
            else:
                path.moveTo(point)
        p.setPen(QPen(color, T("layout.indicator.w"), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawEllipse(point, 3., 3.)
        p.end()


class _Metric(Panel):
    def __init__(self, title, tone):
        super().__init__(pad="layout.card.pad_x")
        self.value = Statistic(title=title, parent=self)
        self.value.set_suffix("分钟")
        self.body.addWidget(self.value)
        self.graph = _Sparkline(self, tone)
        self.body.addWidget(self.graph)

    def set_series(self, values):
        self.value.set_value(sum(values))
        self.graph.points = values
        self.graph.setAccessibleName("每日分钟数 " + "、".join(map(str, values)))
        self.graph.update()


class ActivityDashboard(DashboardGrid):
    def __init__(self):
        self.metrics = [_Metric(title, tone) for title, tone in zip(
            ("运动总时长", *_MODES), ("primary", "success", "warning", "danger"),
        )]
        activity = Panel()
        head = row()
        head.addWidget(label(activity, "每日运动时长", "title.md", "semibold"))
        head.addStretch(1)
        self.period = SegmentedControl(["本周", "上周"], parent=activity)
        self.period.setAccessibleName("统计周期")
        head.addWidget(self.period)
        activity.body.addLayout(head)
        self.chart = ChartWidget(activity)
        self.chart.setAccessibleName("每天运动的总分钟数")
        activity.body.addWidget(self.chart, 1)

        goal = Panel()
        goal.body.addWidget(label(goal, "每周目标", "title.md", "semibold"))
        self.ring = CircleProgress(width=T("space.16") + T("space.6"),
                                   stroke=T("space.2"), parent=goal)
        goal.body.addWidget(self.ring, 1, Qt.AlignCenter)
        self.goal = label(goal, "", "md", "medium", "secondary")
        goal.body.addWidget(self.goal, 0, Qt.AlignHCenter)
        self.target = Slider(minimum=300, maximum=900, value=600, parent=goal)
        self.target.setAccessibleName("每周运动目标分钟数")
        self.target.setSingleStep(10)
        self.target.set_tip_enabled(True)
        goal.body.addWidget(self.target)

        types = Panel()
        types.body.addWidget(label(types, "活动占比", "title.sm", "semibold"))
        self.shares = []
        for name, tone in zip(_MODES, ("success", "warning", "normal")):
            line = row()
            line.addWidget(label(types, name, "md", role="secondary"))
            bar = ProgressBar(status=tone, size="sm", parent=types)
            bar.setAccessibleName(name + "占比")
            line.addWidget(bar, 1)
            types.body.addLayout(line)
            self.shares.append(bar)

        overview = Panel()
        self.overview_title = label(overview, "本周亮点", "title.sm", "semibold")
        overview.body.addWidget(self.overview_title)
        self.facts = []
        for name in ("运动最多", "日均时长", "离目标还差"):
            line = row()
            line.addWidget(label(overview, name, "md", role="secondary"))
            line.addStretch(1)
            value = label(overview, "", "lg", "medium")
            self.facts.append(value)
            line.addWidget(value)
            overview.body.addLayout(line)

        note = Panel(pad="layout.card.pad_x")
        self.summary = label(note, "", "md", role="secondary", wrap=True)
        note.body.addWidget(self.summary)
        super().__init__(cards=[*self.metrics, activity, goal, types, overview, note])
        self.period.currentChanged.connect(self._refresh)
        self.target.valueChanged.connect(self._goal)
        self._refresh()

    def _refresh(self):
        week = _WEEKS[self.period.current()]
        self.daily = [sum(day) for day in week]
        total = sum(self.daily)
        self.metrics[0].set_series(self.daily)
        for i, series in enumerate(zip(*week)):
            self.metrics[i + 1].set_series(series)
            self.shares[i].setValue(round(sum(series) * 100 / total))
        self.chart.set_option({
            "tooltip": {"trigger": "axis"},
            "animation": False,
            "grid": {"left": T("space.10"), "right": T("space.4"),
                     "top": T("space.4"), "bottom": T("space.8")},
            "xAxis": {"type": "category", "data": list(_DAYS)},
            "yAxis": {"type": "value", "min": 0},
            "series": [{"type": "line", "name": "分钟", "showSymbol": True,
                        "data": self.daily, "areaStyle": {"opacity": .14}}],
        })
        self.overview_title.setText(self.period.current_text() + "亮点")
        peak = self.daily.index(max(self.daily))
        self.facts[0].setText(f"{_DAYS[peak]}   ·   {self.daily[peak]} 分钟")
        self.facts[1].setText(f"{total / len(week):.1f} 分钟")
        self._goal()

    def _goal(self):
        total = sum(self.daily)
        goal = self.target.value()
        remaining = max(0, goal - total)
        self.ring.set_value(min(99, round(total * 100 / goal)) if remaining else 100)
        self.ring.set_status("normal" if remaining else "success")
        self.goal.setText(f"{total} / {goal} 分钟")
        self.facts[2].setText(f"{remaining} 分钟" if remaining else "已达成")
        self.summary.setText(f"{self.period.current_text()}共记录 {len(self.daily)} 天。"
                             " 拖动圆环下方的滑块可调整每周目标，所有数据仅用于本地示例。")
