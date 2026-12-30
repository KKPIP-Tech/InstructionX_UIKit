# -*- coding: utf-8 -*-
"""二维剖线、三维响应面与两个读数使用同一份合成采样。"""

import numpy as np

from InstructionX_UIKit.charts.field_slice import FieldSliceWidget
from InstructionX_UIKit.charts.three import Chart3DWidget
from InstructionX_UIKit.components import Statistic
from .sessions import Session


def response(frame, count=45):
    x = np.linspace(-1., 1., count)
    a, b = np.meshgrid(x, x)
    phase = np.sin(frame*.16)
    z = (20 + 44*np.exp(-6*((a-.38)**2+(b-.28*phase)**2))
         + 36*np.exp(-8*((a+.4)**2+(b+.3)**2)) + 8*np.sin(4*b+phase)*np.cos(3*a))
    return dict(x=x, y=x, values=z, unit="°C", fieldId="bench")


class Science(Session):
    cadence = 420

    def build(self):
        self.scale = {"min": 10, "max": 80, "unit": "°C"}
        self.space = self.panel("surface", "空间响应   /   m", 0, 0, 2, factory=Chart3DWidget)
        self.section = self.panel("section", "拖动剖线查看沿程温度   /   °C", 0, 1, 2,
                                  factory=lambda parent: FieldSliceWidget(
                                      parent, name="温度", distance_unit="m", color_scale=self.scale))
        self.feature("surface", "网格",
                     ("标准", {0: dict(showEdges=True, interval=3)}),
                     ("加密", {0: dict(showEdges=True, interval=1)}),
                     ("稀疏", {0: dict(showEdges=True, interval=6)}),
                     ("隐藏", {0: dict(showEdges=False, interval=3)}))
        self.feature("section", "剖面",
                     ("实线", {0: dict(showSymbol=False, lineStyle={"type": "solid"})}),
                     ("虚线", {0: dict(showSymbol=False, lineStyle={"type": "dashed"})}),
                     ("测点", {0: dict(showSymbol=True, lineStyle={"type": "solid"})}),
                     target=self.section.profile_chart)
        self.grid.setRowStretch(0, 1)
        self.grid.setColumnStretch(0, 5)
        self.grid.setColumnStretch(1, 4)
        self.peak = Statistic("全场峰值", precision=2, parent=self)
        self.reading = Statistic("剖面峰值", precision=2, parent=self)
        for j, stat in enumerate((self.peak, self.reading)):
            stat.set_suffix("°C")
            self.grid.addWidget(stat, 2, j)
        self.section.section_changed.connect(self._slice)
        self.space.item_clicked.connect(self._locate)
        self.status.setText("点击曲面调整剖线，拖动曲面旋转视角。")

    def sample(self):
        self.values = response(self.phase)
        data = self.values
        if self.sequence == 1:
            labels = dict(orthographic="正交投影", perspective="透视投影",
                          switchorthographic="切换到正交投影", switchperspective="切换到透视投影")
            self.space.set_option({"viewNavigator": {"labels": labels}, "grid3D": {"scale": [1, 1, .022], "unit": "m",
                                  "bounds": [[-1., -1., 10], [1., 1., 80]], "labels": ["x", "y", "温度"],
                                  "axisUnits": ["m", "m", "°C"]},
                "series": [dict(type="surface3D", name="温度", colorScale=self.scale, interval=3),
                           dict(type="line3D", name="剖线", width=3.)]})
        self.peak.set_value(float(data["values"].max()))
        self.section.set_data(data, revision=self.sequence, step=.0125)

    def _slice(self, section):
        z = section["values"]
        self.reading.set_value(float(np.nanmax(z)))
        p = np.column_stack([section["points"], z])
        if self._submitting:
            if not self.space.submit_frame({"温度": self.values, "剖线": p},
                                           sequence=self.sequence, timestamp_ns=self.stamp):
                raise RuntimeError("空间场提交失败")
        else:
            self.space.set_series_data("剖线", p)
        self.status.setText(f"剖线长度 {section['distance'][-1]:.2f} m   ·   同源帧 {section['revision']}")

    def _locate(self, hit):
        y = float(hit["world"][1])
        self.section.set_path([[-1., y], [1., y]])

    def resume(self):
        self.section.set_path([[-1., 0.], [1., 0.]])
        super().resume()
