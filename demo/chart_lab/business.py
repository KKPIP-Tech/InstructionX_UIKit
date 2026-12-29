# -*- coding: utf-8 -*-
"""期初余额、项目范围和达成率的计算与筛选只在演示宿主中执行。"""

from math import sin

from InstructionX_UIKit.components import Button
from .sessions import Session, chart_options


class Business(Session):
    cadence = 800

    def build(self):
        self.budget = self.panel("budget", "利润归因   /   万元", 0, 0)
        self.goal = self.panel("goal", "执行进度   /   %", 0, 1)
        self.tasks = self.panel("tasks", "交付窗口   /   天", 1, 0, 1, 2)
        self.feature("budget", "归因",
                     ("连接线", {0: dict(connector=True, label={"show": False})}),
                     ("柱上数值", {0: dict(connector=False, label={"show": True})}),
                     ("仅柱体", {0: dict(connector=False, label={"show": False})}))
        self.feature("goal", "柱形", ("直角", {0: {"itemStyle": {"radius": 0}}}),
                     ("圆角", {0: {"itemStyle": {"radius": 8}}}))
        self.feature("tasks", "条带间距", *((title, {i: {"groupGap": gap} for i in (0, 1)})
                                       for title, gap in (("标准", .2), ("紧凑", .04), ("宽松", .55))))
        self.tasks.item_clicked.connect(self.choose)
        self.filter = Button("查看第 8 至 21 天", parent=self)
        self.controls.insertWidget(1, self.filter)
        self.filter.clicked.connect(self.narrow)
        self.status.setText("选择计划或实际工期，查看项目编号和完整时长。")
        self.grid.setColumnStretch(0, 3)
        self.grid.setColumnStretch(1, 2)
        self.grid.setRowStretch(0, 3)
        self.grid.setRowStretch(1, 4)

    def sample(self):
        amount = 2*sin((self.phase-1)*.2)
        self.update_data("budget", chart_options(
            dict(type="waterfall", name="利润", data=[dict(kind="start", value=108),
            *[dict(kind="delta", value=v) for v in (-16, 12, -24, 8, -18+amount)], dict(kind="total")]),
            categories=["期初", "采购", "服务", "运营", "转入", "其他", "期末"]))
        labels = ["设计", "采购", "施工", "联调", "交付"]
        duration = [(1, 10), (3, 16), (7, 21), (15, 24), (23, 29)]
        pv, av, completed = [], [], []
        for i, (a, b) in enumerate(duration):
            pv.append(dict(id=f"P{i+1}", value=[i, a, b]))
            start, end = a+i%2, b+(i-2)*.5+amount*.5
            av.append(dict(id=f"A{i+1}", value=[i, start, end]))
            completed.append(min(100, max(0, 100*(18+amount-start)/(end-start))))
        self.update_data("goal", chart_options(
            dict(name="达成率", type="bar", data=completed, itemStyle={"radius": 0},
                 markLine={"data": [{"yAxis": 80, "name": "目标"}]}),
            categories=labels, yAxis={"max": 100, "min": 0}))
        self.update_data("tasks", chart_options(
            dict(type="rangeBar", name="计划", data=pv, itemStyle={"opacity": .52}),
            dict(type="rangeBar", name="实际", data=av),
            tooltip={"trigger": "item"}, xAxis={"type": "value", "min": 0, "max": 32},
            yAxis={"type": "category", "data": labels}))

    def choose(self, item):
        self.status.setText(f"{item['id']}   ·   {item['series']}   ·   "
                            f"第 {item['low']:g} 至 {item['high']:.2f} 天   ·   共 {item['duration']:.2f} 天")

    def narrow(self):
        self.tasks.set_view_range(8, 21)
        self.budget.set_view_range(2, 6)
        self.status.setText("仅过滤显示范围，保留期初余额和完整任务。")
        self.set_paused(True)

    def resume(self):
        self.tasks.set_view_range(0, 32)
        self.budget.set_view_range(0, 6)
        super().resume()
