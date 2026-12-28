# -*- coding: utf-8 -*-
"""满幅频谱和热图，原始时间顺序和缺口由测试输入固定。"""

import numpy as np

from tests.perf.chart_flat_scene import Input, view_option


class SpectrumInput(Input):
    """列随合批连续追加，不能跳过未绘制的频谱。"""

    def __init__(self):
        self.size,self.width,self.frequency = 2048,4,np.arange(512,dtype=np.float32)
        self.applied = 0
        self.domain = (0,2047)
        self.settings = dict(time=self.size, bins=len(self.frequency), append=self.width,
                             pulse_period=223,pulse_bin=250,missing_period=491)

    def block(self, first, stop):
        time = np.arange(first,stop,dtype=np.float32)
        x = time[:,None]
        amplitude = -86.+61.*np.exp(-.0011*(self.frequency-250.-120.*np.sin(x*.017))**2)
        amplitude[time%223==0,250] = -2.
        amplitude[time%491==70,20:80] = np.nan
        return np.column_stack((time,amplitude))

    def option(self):
        return view_option([dict(name="频谱",type="spectrogram",capacity=self.size,
                                 timeStep=1.,frequencyStep=1.,frequency=self.frequency,
                                 colorScale=dict(min=-86.,max=0.),unit="dB",
                                 data=self.block(0,self.size))])

    def send(self,chart,number,stamp):
        first,n = self.size+self.applied*self.width,self.size+number*self.width
        # 一次消费仍保留每个逻辑批次的四列和绝对时刻，队列合并不能覆写中间值。
        sequence = chart.data_status()["sequences"].get(0,0)+1
        ok = chart.append_series_data("频谱",self.block(first,n),sequence=sequence)
        if ok:
            self.applied = number
            self.domain = n-self.size,n-1
        return ok


class HeatView(Input):
    settings = dict(types=["heatmap"],rows=64,columns=128)
    domain = (0,127)

    def option(self):
        x,y = np.meshgrid(np.arange(128),np.arange(64))
        z = np.sin(x/11.3)*np.cos(y/7.2)
        a = np.column_stack((x.ravel(),y.ravel(),z.ravel())).tolist()
        return view_option([dict(name="热图",type="heatmap",data=a)],
                           x=list(map(str,range(128))),y=list(map(str,range(64))))

    def move(self,chart,number):
        from PySide6.QtCore import QPointF
        x,y = number%128, (number//2)%64
        c = chart.primary_coord()
        p = QPointF(c.x_axis.map(x,c.plot.left(),c.plot.right()),
                    c.y_axis.map(y,c.plot.bottom(),c.plot.top()))
        if not chart.set_cursor(x):
            raise AssertionError("游标没有进入热图")
        hit = chart.item_at(p)
        if not hit or hit["dataIndex"]!=y*128+x:
            raise AssertionError(f"热图下标错误 {x},{y} {hit}")
