# -*- coding: utf-8 -*-
"""固定用于独立回放的专业图规模、离群点、阈值及缺测位置。"""

import math
import numpy as np

from tests.perf.chart_flat_scene import Input, SEED, view_option


class Professional(Input):
    def __init__(self,key):
        self.key = key
        kind,n,domain,spec = {
            "H01":("hexbin",1_000_000,(0.,100.),dict(weight_period=8,radius=15)),
            "H02":("statusTimeline",10_000,(0.,200.),dict(lanes=50,segments=200)),
            "H03":("violin",64,(0,63),dict(density_samples=128,common_normalization=True)),
            "H06":("errorBar",256,(0,255),dict(lower=1.25,upper=3.75,sample_count=48)),
            "H07":("volumeProfile",256,(0.,2000.),dict(price=12.,step=.125,components=2)),
            "H08":("bullet",32,(-60.,150.),dict(ranges=[-35.,0.,40.,70.,100.],target=[-20.,90.])),
        }[key]
        self.name,self.count,self.domain = kind,n,domain
        self.settings = dict(kind=kind,count=n,**spec)
        if key=="H01":
            rng = np.random.default_rng(SEED)
            self.cloud = rng.uniform([6.,7.,0.],[94.,93.,1.],size=(n,3))
            self.cloud[:,2] = (np.arange(n)%8+1)*.125
            self.cloud[0,:] = 0.,0.,1.
            self.cloud[1,:] = 100.,100.,2.

    def option(self):
        key,n = self.key,self.count
        labels = [str(i) for i in range(n)] if key in ("H03","H06","H08") else None
        x,y = dict(min=self.domain[0],max=self.domain[1]),None
        if key=="H01":
            style = dict(radius=self.settings["radius"],colorScale=dict(show=True,min=0))
            y = dict(min=0,max=100)
        elif key=="H02":
            style = dict(hatchedStates=["未知"],merge=True)
            y = [str(i) for i in range(50)]
        elif key=="H03":
            x,y = labels,dict(min=-5.,max=5.)
            style = dict(equalWidth=False,densityMax=1.)
        elif key=="H06":
            x,y = labels,dict(min=15.,max=60.)
            style = dict(definition="测量范围",sampleCount=48,capWidth=6,symbolSize=4)
        elif key=="H07":
            style,y = dict(gap=.12),dict(min=12.,max=44.)
        else:
            style,y = dict(barRatio=.4),labels
        return view_option([dict(type=self.name,name=self.name,data=self.values(0),**style)],
                           x=x,y=y,chartStyle=dict(preset="analysis"))

    def frame(self, number):
        return {self.name:self.values(number)}

    def values(self, number):
        key,n = self.key,self.count
        phase = number*.09
        if key=="H01":
            data = self.cloud.copy()
            data[2:,0] += 4.*math.sin(phase)
            data[2:,1] += 4.*math.cos(phase)
            return data
        if key=="H02":
            states = ("在线","在线","在线","离线","离线","未知","维护","维护")
            return [[i//200,i%200,i%200+1,states[(i+number+i//200)%8]] for i in range(n)]
        if key=="H03":
            rows = []
            a = np.linspace(-5.,5.,128)
            for i in range(n):
                m = 1.4*math.sin(.21*i+phase)
                width = .44+.065*(i%11)
                density = np.exp(-.5*((a-m)/width)**2)/(width*math.sqrt(2.*math.pi))
                rows.append(dict(name=str(i),median=m,quantiles=[m-.674*width,m+.674*width],
                                 density=np.column_stack((a,density))))
            return rows
        if key=="H06":
            x = np.arange(n)
            y = 36.+13.*np.sin(.073*x+phase)
            return np.column_stack((x,y,y-1.25-.1*(x%7),y+3.75+.1*(x%5)))
        if key=="H07":
            x = np.arange(n)
            price = 12.+x*.125
            buy = np.rint(100.+950.*np.exp(-((x-130.-18.*math.sin(phase))/27.)**2))
            sell = np.rint(70.+680.*np.exp(-((x-123.+14.*math.cos(phase))/36.)**2))
            return np.column_stack((price,price+.125,buy,sell))
        return [dict(id=i,name=str(i),ranges=list(self.settings["ranges"]),
                     value=(-37. if i==0 else 128. if i==1 else 55.+48.*math.sin(i+phase)),
                     target=(-20. if i%7==0 else 90.)) for i in range(n)]
