# -*- coding: utf-8 -*-
"""L01 同窗回放。两张场图共用同一矩阵，距离轴上的两万项由该矩阵插值得到。"""

import math
from time import perf_counter_ns as now

import numpy as np
from PySide6.QtCore import QObject, QEvent
from PySide6.QtWidgets import QWidget, QGridLayout

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.charts.field_data import Field
from InstructionX_UIKit.charts.three import Chart3DWidget
from InstructionX_UIKit.components import Statistic
from InstructionX_UIKit.theme import T
from tests.perf.chart_flat_scene import SEED, view_option
from tests.perf.chart_replay import ReplayScene


class Reading(QObject):
    """只在实际文字标签收到绘制事件后更新可见文本。相同文本可复用。"""

    def __init__(self, parent, title):
        self.widget = Statistic(title, precision=4, parent=parent)
        super().__init__(self.widget)
        self.widget.set_suffix("°C")
        self.label = self.widget._value_label
        self.painted = None
        self.time = None
        self.label.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Paint:
            self.painted = obj.text()
            self.time = now()
        return False

    def evidence(self):
        return dict(time=self.time, text=self.painted, value=self.widget.value(),
                    matches=self.painted == self.label.text() and self.label.isVisible())


class Laboratory(ReplayScene):
    """剖线、缩放和旋转共用同一交互版本。暂停与恢复另测，不混入持续帧率。"""

    def __init__(self, profile):
        self.window = w = QWidget()
        box = QGridLayout(w)
        pad = T("layout.card.gap")
        box.setContentsMargins(pad,pad,pad,pad)
        box.setSpacing(pad)
        self.surface = Chart3DWidget(w)
        self.plan = ChartWidget(w)
        self.profile = ChartWidget(w)
        self.targets = {"L01_surface":self.surface, "L01_plan":self.plan, "L01_profile":self.profile}
        self.readings = (Reading(w,"全场峰值"),Reading(w,"剖面峰值"))
        box.addWidget(self.surface,0,0,2,1)
        box.addWidget(self.plan,0,1)
        box.addWidget(self.profile,1,1)
        for j,r in enumerate(self.readings):
            box.addWidget(r.widget,2,j)
            box.setColumnStretch(j,1)
        box.setRowStretch(0,3)
        box.setRowStretch(1,2)
        self.axis = np.linspace(-1.,1.,256)
        self.xx,self.yy = np.meshgrid(self.axis,self.axis)
        self.distance = np.linspace(0,2,20000)
        self.data = self.view = self.counter = 0
        self.paused = False
        self.settings = dict(key="L01",seed=SEED,grid=[256,256],triangles=2*255**2,
                             points=len(self.distance),widgets=["Statistic","Statistic"],
                             step=2/19999,interpolation="bilinear",values="float32",unit="°C")
        self.build()
        self.setup(profile)

    def _field(self,n):
        phase = n*.043
        z = 44+19*np.sin(3*self.xx+phase)*np.cos(3*self.yy-phase)+4*np.sin(phase*.6)
        return dict(x=self.axis,y=self.axis,values=z.astype(np.float32),unit="°C")

    def _slice(self,view):
        y = .72*math.sin(view*.027)
        self.endpoints = np.array([[-1.,y],[1.,y]])
        grid = Field.read(self.matrix)
        z,valid,_ = grid.sample(self.distance-1.,np.full_like(self.distance,y),"bilinear")
        if not valid.all():
            raise RuntimeError("剖面出现异常缺口")
        self.readings[0].widget.set_value(float(self.matrix["values"].max()))
        self.readings[1].widget.set_value(float(z.max()))
        heights = grid.sample(self.axis,np.full_like(self.axis,y),"bilinear")[0]
        self.path = np.column_stack((self.axis,np.full_like(self.axis,y),heights))
        self.values = np.column_stack((self.distance,z))

    def build(self):
        self.matrix = self._field(0)
        self._slice(0)
        scale = dict(min=20.,max=68.,unit="°C",show=True)
        self.surface.set_option(dict(
            grid3D=dict(labels=["x","y","°C"],bounds=[[-1,-1,20],[1,1,68]],scale=[1,1,.03]),
            series=[dict(name="温度",type="surface3D",data=self.matrix,colorScale=scale),
                    dict(name="剖线",type="line3D",data=self.path,width=3.)]))
        self.pose = self.surface.camera.pose
        limits = dict(min=-1.,max=1.)
        self.plan.set_option(view_option([
            dict(name="温度",type="scalarField",data=self.matrix,colorScale=scale,interpolation="bilinear"),
            dict(name="剖线",type="line",data=self.endpoints,lineStyle=dict(width=2.))],
            x=limits,y=limits))
        self.profile.set_option(view_option([
            dict(name="剖面",type="line",data=self.values,showSymbol=False)],
            x=dict(min=0,max=2.),y=dict(min=20.,max=68.)))
        for chart in (self.plan,self.profile):
            chart.anim.set_progress(1.)

    def set_paused(self, paused):
        self.paused = bool(paused)
        for chart in self.targets.values():
            if self.paused:
                chart.on_ui_deactivated()
            else:
                chart.on_ui_activated()

    def update(self, number, stamp, view):
        if self.paused:
            return
        if number is not None:
            self.matrix = self._field(number)
            self.data = number
        if view is not None:
            self.view = view
        self._slice(self.view)
        self.counter += 1
        for chart,frame in ((self.surface,{"剖线":self.path}),(self.plan,{"剖线":self.endpoints}),
                            (self.profile,{"剖面":self.values})):
            if number is not None and chart is not self.profile:
                frame["温度"] = self.matrix
            if not chart.submit_frame(frame,sequence=self.counter,timestamp_ns=stamp):
                raise RuntimeError(str(chart.data_status()))
        if view is not None:
            self.surface.camera.set_camera(dict(yaw=self.pose.yaw+view*.012,
                tilt=self.pose.tilt+.37*math.sin(view*.009)))
            left = .31+.25*math.sin(.017*view)
            if not self.profile.set_view_range(left,left+1.42):
                raise RuntimeError("剖面视窗变更失败")

    def consume(self,sample):
        n = sample["data"]
        if "view" in self.fields:
            sample["input"] = now()
        self.update(n if "data" in self.fields else None,sample["sample"],
                    n if "view" in self.fields else None)
        sample["group"] = self.counter
        for probe in self.probes.values():
            if "data" in self.fields:
                probe.mark_data(n,sample["sample"],sample["received"])
            if "view" in self.fields:
                probe.mark_view(n,sample["input"])

    def flushed(self,app):
        row = app.current
        readings = [r.evidence() for r in self.readings]
        row["readings"] = readings
        row["group"] = self.counter
        if row["targets"] and not all(r["matches"] for r in readings):
            app.errors.append("同窗读数未绘制对应文字")
        for name,entry in row["targets"].items():
            actual = self.targets[name].data_status()["lastFrame"]
            entry["group"] = actual[0] if actual else 0
            if entry["group"]!=self.counter:
                entry["stale"] = True
