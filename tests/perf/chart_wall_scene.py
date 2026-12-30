# -*- coding: utf-8 -*-
"""保留原诊断入口，另测复杂客户区和两种 16 图墙的外部实显。"""

import numpy as np
from PySide6.QtWidgets import QWidget, QGridLayout

from InstructionX_UIKit.charts import ChartWidget
from tests.perf.chart_distribution_inputs import Distribution
from tests.perf.chart_flat_scene import Input, SEED
from tests.perf.chart_replay import ReplayScene


class Rolled(Input):
    def __init__(self, values, slot, complex_window):
        self.values = values
        self.slot = slot
        self.complex = complex_window
        self.domain = (0,len(values[0])-1)
        self.settings = dict(lines=len(values), rows=len(values[0]), slot=slot)

    def send(self,chart,number,stamp):
        # 沿用既有两个诊断的滚动量与逐条 set_stream_data 入口。
        tick = number-1
        shift = tick*17 if self.complex else tick+self.slot
        for lane,values in enumerate(self.values):
            if not chart.set_stream_data(np.roll(values,shift+lane),series=lane):
                return False
        return True


class Wall(ReplayScene):
    def __init__(self, key, profile):
        from tests.perf.run_realtime import SEED as LEGACY, build_complex_window
        self.targets,self.inputs = {},{}
        self.key = key
        self.ticks = 0
        self.settings = dict(key=key, seed=SEED if key=="C03" else LEGACY, charts={})
        def include(i, chart, source):
            name = f"{key}_{i:02}"
            self.targets[name] = chart
            self.inputs[name] = source
            self.settings["charts"][name] = source.settings
        if key in ("A01","A02"):
            (self.window,charts,data,self.blueprint,self.chat,
             self.slider,self.progress) = build_complex_window()
            self.settings["companion"] = "蓝图12节点和11流动边、Markdown、滑块和进度条"
            for i,chart in enumerate(charts):
                include(i,chart,Rolled(data[i],i,True))
        else:
            from tests.perf.run_multi_chart_wall import make_chart
            self.window = QWidget()
            grid = QGridLayout(self.window)
            grid.setContentsMargins(8,8,8,8)
            grid.setSpacing(8)
            for i in range(16):
                if key=="C02":
                    chart,values = make_chart(i,self.window)
                    source = Rolled(values,i,False)
                elif key=="C03":
                    chart = ChartWidget(self.window)
                    source = Distribution(("band","F01","F03","F02")[i%4],slot=i)
                    chart.set_option(source.option())
                    chart.anim.set_progress(1.)
                else:
                    raise ValueError("图墙编号错误")
                grid.addWidget(chart,i//4,i%4)
                include(i,chart,source)
        self.setup(profile)

    def write(self,number,stamp):
        for name, chart in self.targets.items():
            if not self.inputs[name].send(chart,number,stamp):
                raise AssertionError(f"{name} 拒绝 {number}")

    def after_data(self, number):
        if self.key.startswith("A"):
            for i in range(self.ticks,number):
                if i%240==239:
                    self.chat.finish_message(0)
                elif not i%240:
                    self.chat.update_message(0,"新一轮实时 Markdown 负载")
                else:
                    self.chat.append_to_message(0,f" 第 {i} 个 **Markdown 分片**")
                if not i%4:
                    self.slider.setValue(i%101)
                    self.progress.setValue(i%101)
            self.ticks = number

    def move(self,number):
        for name,chart in self.targets.items():
            self.inputs[name].move(chart,number)
