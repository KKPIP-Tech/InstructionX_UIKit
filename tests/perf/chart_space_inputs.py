# -*- coding: utf-8 -*-
"""J 与 K 的确定性三维单图输入，含环绕的大坐标点和移动标量峰。无外部样本。"""

from itertools import product

import numpy as np

from InstructionX_UIKit.charts.three import templates

SEED = 20261114
NAMES = {"J01":"scatter3D","J02":"surface3D","J03":"mesh3D","J04":"vectorField3D",
         "K01":"slice3D","K02":"isosurface3D","K03":"volume3D",
         "K04":"slice3D","K05":"isosurface3D","K06":"volume3D"}


class SpaceInput:
    """完整帧可只取最新时刻。每帧修订块在空间上覆盖相同的区域。"""

    def __init__(self, key, *, labels=False):
        self.key,self.kind = key,NAMES[key]
        self.sparse = key in ("K04","K05","K06")
        self.settings = dict(key=key,type=self.kind,seed=SEED,labels=labels)
        self.style = {}
        self.bounds = [[-1.2]*3,[1.2]*3]
        if key=="J01":
            self.points = np.random.default_rng(SEED).uniform(-1.,1.,(100000,3))
            self.points[0] = (0.,0.,1.12)
            self.points[1:101,0] = np.arange(100)*.001
            self.points[1:101,1:] = (0.,0.)
            self.ids = np.arange(len(self.points),dtype=np.int64)+170000
            self.style = dict(symbolSize=5., label=dict(show=labels,maxCount=60))
            self.offset = np.full(3,1.e6)
            self.bounds = (self.offset+np.array(self.bounds)).tolist()
            self.settings.update(points=len(self.points),offset=self.offset.tolist(),step=.001)
        elif key in ("J02","J03"):
            ny,nx = (256,256) if key=="J02" else (251,401)
            self.x,self.y = np.linspace(-1,1,nx),np.linspace(-1,1,ny)
            self.u,self.v = np.meshgrid(self.x,self.y)
            self.settings.update(ny=ny,nx=nx,triangles=2*(ny-1)*(nx-1))
            self.style = dict(colorScale=dict(min=-1.,max=1.))
            if key=="J03":
                ids = np.arange(nx*ny,dtype=np.int32).reshape(ny,nx)[:-1,:-1].ravel()
                self.faces = (ids[:,None]+[0,1,nx+1,0,nx+1,nx]).reshape(-1,3)
        elif key=="J04":
            self.points = np.stack(np.meshgrid(*([np.linspace(-1,1,32)]*3)),axis=-1).reshape(-1,3)
            self.style = dict(length=.081,reference=1.6,colorScale=dict(min=0.,max=1.6))
            self.settings.update(vectors=len(self.points))
        else:
            self.n = 256 if self.sparse else 128
            self.width = 64 if self.sparse else self.n
            self.base = (self.n-self.width)//2
            self.style = dict(colorScale=dict(min=0,max=65535))
            self.z,self.y,self.x = np.ogrid[:self.width,:self.width,:self.width]
            self.settings.update(shape=[self.n]*3,dtype="uint16",block_bytes=8*32**3*2 if self.sparse else 0)
            if self.kind=="isosurface3D":
                self.style["threshold"] = 39115.5
            if self.kind=="volume3D":
                self.style.update(step=1./(self.n-1),transfer=[[0.,0.],[15000.,0.],[46000.,7.],[65535.,11.]])
            self.settings["style"] = self.style

    def snapshot(self, sequence):
        phase = sequence*.061
        if self.key=="J01":
            points = self.points.copy()
            points[101:,2] += .16*np.sin(points[101:,0]*4.5+phase)
            data = dict(vertices=points+self.offset,ids=self.ids)
            if self.style["label"]["show"]:
                data["labels"] = list(map(str,self.ids))
            return data
        if self.key in ("J02","J03"):
            z = .6*np.sin(4*self.u+phase)*np.cos(4*self.v-phase)
            if self.key=="J02":
                return dict(x=self.x,y=self.y,Z=z)
            return dict(V=np.column_stack((self.u.ravel(),self.v.ravel(),z.ravel())),
                        F=self.faces,values=z.ravel())
        if self.key=="J04":
            x,y,z = self.points.T
            vectors = np.column_stack((-y,x,.31*np.sin(z*2+phase)))
            return dict(P=self.points,U=vectors)
        v = self.brick(sequence)
        if self.sparse:
            all_values = np.zeros((self.n,)*3,np.uint16)
            region = slice(self.base,self.base+self.width)
            all_values[region,region,region] = v
            v = all_values
        return dict(values=v,origin=[-1.]*3,spacing=[2./(self.n-1)]*3,unit="u")

    def brick(self, sequence):
        middle = (self.width-1)/2
        p = .061*sequence
        dx,dy = middle*.18*np.array([np.cos(p),np.sin(p)])
        # 按原有双精度运算顺序生成每个样本，复用小片内存以免合成数据占满测量周期。
        plane = (self.x-middle-dx)**2+(self.y-middle-dy)**2
        height = (self.z-middle)**2
        result = np.empty((self.width,)*3, np.uint16)
        scratch = np.empty((4, self.width, self.width), np.float64)
        for start in range(0, self.width, len(scratch)):
            target = result[start:start+len(scratch)]
            strip = scratch[:len(target)]
            np.add(plane, height[start:start+len(target)], out=strip)
            strip /= (middle*.79)**2
            np.subtract(1., strip, out=strip)
            np.maximum(0., strip, out=strip)
            strip *= 65535.
            np.rint(strip, out=strip)
            target[:] = strip
        return result

    def patches(self,sequence):
        data = self.brick(sequence)
        return dict(blocks=[dict(start=[self.base+i for i in shift],
                                 values=data[tuple(slice(i,i+32) for i in shift)])
                            for shift in product((0,32),repeat=3)])

    def option(self):
        opt = templates.single(self.kind,self.snapshot(0),self.key,**self.style)
        opt.update(grid3D=dict(bounds=self.bounds),camera=dict(zoom=1.08))
        return opt
