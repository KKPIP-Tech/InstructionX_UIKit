# -*- coding: utf-8 -*-
"""二维场图 025 至 037。每一步同时计算采样位置上的标量与矢量。"""

import numpy as np

from InstructionX_UIKit.charts import templates


def _series(kind,name,data,**style):
    return dict(animation=False,chartStyle=dict(preset="analysis"),tooltip={"show":True},
                xAxis={"type":"value"},yAxis={"type":"value"},
                series=[dict(type=kind,name=name,data=data,**style)])


def _grid(frame,n=65):
    a = np.linspace(-2.,2.,n)
    b = np.linspace(-1.3,1.3,n*2//3+1)
    x,y = np.meshgrid(a,b)
    phase = frame*.14
    u = -.95*y+.26*np.sin(2.*x+phase)
    v = .68*x+.32*np.cos(3.*y-phase)
    t = 16.+23.*np.exp(-1.45*((x-.8+.36*np.sin(phase))**2+(y-.18)**2))
    t += 16.*np.exp(-2.1*((x+.95)**2+(y+.36*np.cos(phase))**2))
    t -= 6.*np.exp(-4.*((x-.08)**2+(y+.61)**2))
    return (dict(x=a,y=b,values=t,unit="°C"),
            dict(x=a,y=b,values=np.stack([u,v],axis=2),unit="m/s"))


def _scale():
    return dict(min=10.,max=40.,unit="°C",show=True)


def _temperature(frame, excursions, missing=False):
    """在原场上叠加两个局部极值，便于观察色标范围外的颜色。"""
    t,_ = _grid(frame)
    x,y = np.meshgrid(t["x"],t["y"])
    if missing:
        t["mask"] = (x-1.27)**2+(y+.72)**2 < .044
    if excursions:
        t["values"] -= 24.*np.exp(-15.*((x+1.45)**2+(y-.8)**2))
        t["values"] += 34.*np.exp(-12.*((x-.82)**2+(y-.18)**2))
    return t


def _thermal_scale(maximum, cold, warm, hot):
    from InstructionX_UIKit.theme import T
    scale = dict(min=10., max=maximum, unit="°C", show=True)
    if cold or warm or hot:
        scale["colors"] = [cold or T("color.primary"), warm or T("color.warning"), hot or T("color.danger")]
    return scale


def scalarField(frame, *, excursions=False, cold=None, warm=None, hot=None):
    """温度场右下角为缺测区。相邻有效像素仍可读取原值。"""
    t = _temperature(frame, excursions, missing=True)
    return _series("scalarField","温度",t,colorScale=_thermal_scale(40.,cold,warm,hot),interpolation="bilinear")


def contour(frame, *, missing=False, excursions=False, cold=None, warm=None, hot=None):
    """等温线。默认每隔两级加粗，标签读取指定等值级别。"""
    t = _temperature(frame, excursions, missing)
    return _series("contour","等温线",t,levels=list(range(12,40,2)),majorEvery=2,
                   label=dict(show=True),majorLineStyle=dict(width=2.4),colorScale=_thermal_scale(40.,cold,warm,hot))


def filledContour(frame, *, missing=False, excursions=False, cold=None, warm=None, hot=None):
    """初始八个温区共用有序边界，连续读数保留小数位。"""
    t = _temperature(frame, excursions, missing)
    return templates.filled_contour(t,[10,14,18,22,26,30,34,38,42],name="温区",
                                color_scale=_thermal_scale(42.,cold,warm,hot),
                                label=dict(show=True))


def meshField(frame):
    """模拟三角单元应力，几何使用同一组顶点，颜色对应节点属性。"""
    rng = np.random.default_rng(7)
    y,x = np.mgrid[-1.:1.:12j,-2.:2.:20j]
    for a in (x,y):
        a[1:-1,1:-1] += rng.uniform(-.05,.05,(10,18))
    p = np.stack([x.ravel(),y.ravel()],axis=1)
    k = np.arange(x.size).reshape(x.shape)[:-1,:-1].ravel()
    faces = np.vstack([np.stack([k,k+1,k+20],1),np.stack([k+20,k+1,k+21],1)])
    value = 45.+130.*np.exp(-2*((p[:,0]-.5*np.sin(frame*.21))**2+p[:,1]**2))
    mask = (p[:,0]+1.)**2+(p[:,1]-.3)**2<.03
    return _series("meshField","应力",dict(P=p,F=faces,values=value,mask=mask),
                   unit="MPa",showEdges=True,lineStyle=dict(width=1.,opacity=.54),
                   colorScale=dict(min=40.,max=180.,unit="MPa",show=True))


def vectorField(frame, *, calm=False, stations=False, missing=False):
    """同一组速度分量可按规则网格插值或作为离散测站拾取。"""
    _,v = _grid(frame,23)
    x, y = np.meshgrid(v["x"], v["y"])
    if calm:
        v["values"][x*x+y*y < .12] = 0.
    if missing:
        v["mask"] = (x-.72)**2 + (y-.42)**2 < .11
    if stations:
        rows = np.dstack((x, y, v["values"]))
        v = rows[~v["mask"]] if missing else rows.reshape(-1, 4)
    return _series("vectorField","流速",v,density=24,length=26.,unit="m/s",
                   colorScale=dict(min=0,max=2.2,unit="m/s",show=True))


def streamline(frame, *, seeds=0):
    """比较外部给定的路径与按速度场积分的流线。种子点标记起始位置。"""
    if seeds:
        _, vectors = _grid(frame, 29)
        points = [[0., float(y)] for y in np.linspace(-1.08, 1.08, seeds)]
        return dict(animation=False, chartStyle=dict(preset="analysis"), tooltip=dict(show=True),
                    xAxis=dict(type="value"), yAxis=dict(type="value"), series=[
                        dict(type="streamline", name="瞬时路径", fieldRef="速度场", seeds=points,
                             step=.055, maxSteps=72, unit="m/s", arrowInterval=108., lineStyle=dict(width=2.),
                             colorScale=dict(min=0, max=2., show=True, unit="m/s")),
                        dict(type="vectorField", name="速度场", data=vectors, unit="m/s", density=48.,
                             length=16., width=1., colorBy="series", opacity=.38),
                    ])
    paths = []
    for i,r in enumerate(np.linspace(.12,1.15,12)):
        phase = frame*.17
        t = np.linspace(0.,2.*np.pi,96)+i*1.7
        x = 1.44*r*np.cos(t)+.16*np.cos(phase)
        y = r*np.sin(t)+.08*np.cos(phase+2.*t)
        p = np.column_stack([x,y,r*(1.3+.4*np.sin(t+phase))])
        paths.append(dict(id=i,seed=[x[0],y[0]],points=p))
    return _series("streamline","瞬时路径",paths,unit="m/s",arrowInterval=108.,
                   lineStyle=dict(width=2.),colorScale=dict(min=0,max=2.,show=True,unit="m/s"))


def lic(frame):
    """固定噪声种子，仅改变速度场。连续纹理表示走向，稀疏箭头区分正反方向。"""
    _,v = _grid(frame,161)
    return templates.lic(v,name="速度",seed=45,radius=7,contrast=2.85,length=22.,density=64.)


def tensorField(frame, *, unit="MPa", limit=None, mixed=False, grid=False):
    """给定三个独立分量，分别观察主轴旋转和局部应力幅值。"""
    y,x = np.mgrid[-1:1:9j,-1.7:1.7:16j]
    theta = x*1.08+y+frame*.14
    s,c = np.sin(theta),np.cos(theta)
    data = np.stack([x,y,2*c*c-.52*s*s,2.52*c*s,2*s*s-.52*c*c],axis=-1)
    factor = {"MPa":1., "kPa":1.e3, "Pa":1.e6}[unit]
    if mixed:
        # 靠近中心的测点两特征值更接近，便于在调容差时观察退化区。
        minor = 1.98 - np.minimum(2.5, 1.5*(x*x+y*y))
        data[...,2] = 2*c*c+minor*s*s
        data[...,3] = (2.-minor)*c*s
        data[...,4] = 2*s*s+minor*c*c
    data[...,2:] *= factor
    scale = {"scaleMax":limit*factor} if limit else {}
    inputs = dict(x=x[0], y=y[:,0], values=data[:,:,2:], unit=unit) if grid else data.reshape(-1,5)
    return _series("tensorField","主应力",inputs,size=33,unit=unit,**scale)


def windBarb(frame, *, unit="kt", factor=1., reports=False):
    """模拟测站。输入为流向分量，风羽指向来向，保留一个静风站。"""
    y,x = np.mgrid[-2:3,-4:5]
    t = .5*x+.45*y+frame*.125
    speed = np.hypot(x,y)*15.*factor*{"kt":1., "m/s":1852./3600., "km/h":1.852}[unit]
    data = np.stack([x,y,speed*np.cos(t),speed*np.sin(t)],axis=-1)
    stations = data.reshape(-1, 4)
    settings = {}
    if reports:
        # 每个站的观测距同一批次基准时刻 0 至 14 分钟。
        stations = [dict(id=k, time=60-k%15, value=row.tolist()) for k, row in enumerate(stations)]
        settings = dict(now=60, maxAge=8)
    opt = _series("windBarb","风速",stations,unit=unit,length=36,width=2.,**settings)
    opt.update(xAxis=dict(min=-4.6,max=4.6),yAxis=dict(min=-2.6,max=2.6))
    return opt


def particleTrace(frame, *, delayed=False, split=False):
    """标识不变的粒子沿涡旋运动，尾迹按采样时间先后排列。"""
    rows = []
    time = np.arange(21)*.046+frame*.08
    for i in range(52):
        radius = .15+.85*((i*17)%53)/53.
        angle = 2.4*i+time*(1.8-radius*.8)
        order = list(range(len(time)))
        if delayed:
            order[13:19] = [18,13,14,15,16,17]
        for j in order:
            row = [i, time[j], 1.55*radius*np.cos(angle[j]), radius*np.sin(angle[j])]
            rows.append(dict(value=row, breakBefore=True) if split and j == 9 else row)
    opt = _series("particleTrace","粒子",rows,lifetime=1.,tailLength=21,headSize=6.,maxGap=.1)
    opt.update(xAxis=dict(min=-1.65,max=1.65),yAxis=dict(min=-1.1,max=1.1))
    return opt


def fieldSlice(frame):
    """上下两幅图由同一份测量场驱动。拖动端点移动剖线。"""
    t,_ = _grid(frame)
    return dict(data=t,name="温度",path=[[-1.85,-.35],[1.85,.32]],step=.02,
                distance_unit="m",color_scale=_scale())


def slopeField(frame, *, line_width=None, dash=None, samples=False):
    """方向场和四个初值对应的解析解，方程为 y′ = a cos(x) − 0.5 y。"""
    y,x = np.mgrid[-2:2:15j,0:7:29j]
    a = 1.+.4*np.sin(frame*.14)
    data = np.stack([x,y,a*np.cos(x)-.5*y],axis=-1).reshape(-1,3)
    t = np.linspace(0.,7.,128)
    start = [-1.7,-.6,.6,1.7]
    y0 = a*(.5*np.cos(t)+np.sin(t))/1.25
    solutions = [np.column_stack([t,y0+(v-y0[0])*np.exp(-.5*t)]) for v in start]
    opt = templates.slope_field(data,solutions,initial=[[0.,v] for v in start],name="斜率",
                            names=[f"初值 {v:g}" for v in start])
    for series in opt["series"][1:-1]:
        if line_width is not None:
            series["lineStyle"]["width"] = line_width
        if dash:
            series["lineStyle"]["type"] = dash
        if samples:
            series["showSymbol"] = True
    opt["series"][-1]["name"] = "起点"
    opt.update(xAxis=dict(type="value",min=0,max=7),yAxis=dict(min=-2.2,max=2.2))
    return opt


def fieldOverlay(frame):
    """温度、等温线与流速采用同一坐标和时间。等温线直接引用温度数据。"""
    t,v = _grid(frame)
    return templates.field_overlay(t,v,[14.,20.,26.,32.,38.],names=["温度","等温线","流向"],
            scalar_style=dict(colorScale=_scale()),vector_style=dict(length=24.,density=43.))
