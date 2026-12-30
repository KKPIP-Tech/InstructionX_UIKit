# -*- coding: utf-8 -*-
"""等距场回放。局部更新只在中央四格内改变，独立解析式可重建任意一帧。"""

import numpy as np

from InstructionX_UIKit.charts import templates
from InstructionX_UIKit.charts.field_data import Field
from tests.perf.chart_flat_scene import Input, view_option


class PlanarField(Input):
    def __init__(self,key):
        self.vector = key in ("H04","I03","I04")
        self.both = key in ("I05","I06")
        self.partial = key in ("I02","I04","I06")
        self.domain = (-1.,1.)
        h,w = (128,256) if self.vector else (512,512)
        self.x,self.y = np.linspace(-1.,1.,w),np.linspace(-1.,1.,h)
        self.j,self.i = h//2,w//2
        self.corners = [(j,i) for j in (self.j-64,self.j) for i in (self.i-64,self.i)]
        x,y = np.meshgrid(self.x,self.y)
        self.mask = (x-.49)**2+(y+.22)**2<.005
        self.levels = [27.,35.,42.,50.,57.,65.,72.]
        self.path = [(-1.,0.),(0.,0.),(.5,-.22),(1.,-.22)]
        self.settings = dict(shape=[h,w],values="float32",axes="float64",centering="node",
                             partial=self.partial,blocks=self.corners if self.partial else [],
                             block_size=64 if self.partial else None,mask="圆形缺测区",
                             contour_levels=self.levels if self.both else [],section=self.path if self.both else [],
                             max_radius_error=.0004,source_unit=["°C","m/s"] if self.both else
                             ["m/s" if self.vector else "°C"])
        self.last = 0

    def values(self,n,corner=None):
        x,y = self.x,self.y
        if corner is not None:
            j,i = corner
            x,y = x[i:i+64],y[j:j+64]
        height,width = len(y),len(x)
        x,y = x[None,:], y[:,None]
        # 平滑扰动窗在四块之外精确为零。小幅左右平移穿越共同块边界。
        center = .08*np.sin(.19*n)
        if self.partial:
            taper = np.maximum(0.,1.-(x/.24)**2)**2*np.maximum(0.,1.-(y/.24)**2)**2
            shift = center*taper
        else:
            shift = center
        result = {}
        if not self.vector:
            heat = (x-shift)**2+y*y
            heat *= -4.
            np.exp(heat,out=heat)
            heat *= 60.
            heat += 20.
            result["温度"] = heat.astype(np.float32)
        if self.vector or self.both:
            velocity = np.empty((height,width,2), np.float32)
            velocity[...,0] = -y+shift
            velocity[...,1] = x-shift
            row,col = (0,0) if corner is None else corner
            if row<=self.j<row+height and col<=self.i<col+width:
                velocity[self.j-row,self.i-col] = 0.
            result["速度"] = velocity
        return result

    def frame(self,number):
        return {name:dict(x=self.x,y=self.y,mask=self.mask,values=a,location="node",
                          unit="°C" if name=="温度" else "m/s") for name,a in self.values(number).items()}

    def cut(self,t):
        grid = Field.read(t)
        self.section = grid.section(self.path,.005)
        return np.array(self.path,dtype=float)

    def option(self):
        data = self.frame(0)
        scalar = dict(colorScale=dict(show=True,min=20.,max=80.,unit="°C"),interpolation="bilinear")
        velocity = dict(density=30.,length=23.,unit="m/s",
                        colorScale=dict(show=not self.both,min=0.,max=1.6,unit="m/s"))
        if self.both:
            opt = templates.field_overlay(data["温度"],data["速度"],self.levels,
                    names=["温度","轮廓","速度"],scalar_style=scalar,vector_style=velocity)
            opt["series"].append(dict(name="剖线",type="line",data=self.cut(data["温度"]),
                                      frameGroup="overlay",lineStyle=dict(type="solid",width=2.),
                                      showSymbol=True,symbolSize=7))
            opt["animation"] = False
            opt.update(xAxis=dict(type="value",min=-1,max=1),yAxis=dict(type="value",min=-1,max=1))
            return opt
        layer = (dict(name="速度",type="vectorField",data=data["速度"],**velocity) if self.vector else
                 dict(name="温度",type="scalarField",data=data["温度"],**scalar))
        return view_option([layer],x=dict(min=-1,max=1),y=dict(min=-1,max=1),
                           chartStyle=dict(preset="monitor"))

    def patches(self,number):
        delta = {}
        for j,i in self.corners:
            for name,block in self.values(number,(j,i)).items():
                start = [j,i] if block.ndim==2 else [j,i,0]
                delta.setdefault(name,dict(blocks=[]))["blocks"].append(dict(start=start,values=block))
        if self.both:
            delta["剖线"] = dict(start=0,end=len(self.path),rows=self.path)
        return delta

    def send(self,chart,number,stamp):
        if self.partial:
            data = self.patches(number)
            accepted = chart.patch_frame(data,base_revision=self.last,revision=number,
                                         sequence=number,timestamp_ns=stamp)
            if accepted and self.both:
                self.cut(chart.series_renderers[0].opt["data"])
        else:
            data = self.frame(number)
            if self.both:
                data["剖线"] = self.cut(data["温度"])
            accepted = chart.submit_frame(data,sequence=number,timestamp_ns=stamp)
        if accepted:
            self.last = number
        return accepted
