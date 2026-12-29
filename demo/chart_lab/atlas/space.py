# -*- coding: utf-8 -*-
"""三维示例 001 至 012。宿主在规则网格和测点上生成可重复的测量帧。"""

import numpy as np

from InstructionX_UIKit.charts.three import templates as space


def axis_names(key):
    """图下输入框和初始坐标使用同一套名称。"""
    return {"surface3D": ("x", "y", "响应"), "line3D": ("x", "y", "高度"),
            "waterfall3D": ("Hz", "相对时间 / s", "幅值")}.get(key, ("X", "Y", "Z"))


def _space(option, scale=(1., 1., 1.), unit="", labels=("X", "Y", "Z"), zoom=1.08, bounds=None):
    grid = {"scale": scale, "unit": unit, "labels": list(labels)}
    if bounds is not None:
        grid["bounds"] = bounds
    labels = dict(orthographic="正交投影",perspective="透视投影",
                  switchorthographic="切换到正交投影",switchperspective="切换到透视投影")
    option.update(grid3D=grid, camera={"zoom": zoom},viewNavigator=dict(labels=labels))
    return option


def _hills(x, y, phase):
    a = np.exp(-3.6*((x-.48-.15*np.sin(phase))**2+(y+.08)**2))
    b = np.exp(-4.2*((x+.54)**2+(y-.32*np.cos(phase))**2))
    return a+.76*b-.32*np.exp(-5*(x*x+(y+.45)**2))


def _mesh(steps, frame):
    u = np.linspace(-1.4,1.4,steps)
    x,y = np.meshgrid(u,u)
    return dict(x=u,y=u,values=_hills(x,y,frame*.17))


def surface3D(frame, *, factor=1.):
    """双峰响应面。第 j 行第 i 列对应第 j 个 y 和第 i 个 x。"""
    return _space(space.single("surface3D",_mesh(49,frame),"响应",interval=4,
                  **({"exaggeration":factor} if factor != 1. else {}),
                  lineStyle={"opacity":.18},colorScale={"min":-.3,"max":1.1}),
                  (1.,1.,1.36),labels=axis_names("surface3D"),bounds=[[-1.4,-1.4,-.3*factor],[1.4,1.4,1.2*factor]])


def scatter3D(frame):
    """三组带稳定编号的空间测点。更换一帧时同时提交三个系列。"""
    rng = np.random.default_rng(35)
    series = []
    for j, center in enumerate(([-1.,-.5,.6],[.5,.82,.96],[.85,-.4,-.8])):
        points = rng.normal(size=(94,3)) @ [[.46,.06,0.],[0.,.21,.12],[.07,0.,.25]]
        points += center
        points[:,2] += .26*np.sin(frame*.21+points[:,0]*2+j*2.)
        series.append(dict(type="scatter3D",name=f"组 {j+1}",symbolSize=9.,
                           data={"ids":np.arange(94)+j*100,"vertices":points}))
    return _space(dict(series=series,brush3D=dict(enabled=True)),bounds=[[-2.4,-1.5,-1.8],[2.4,1.5,2.1]])


def line3D(frame, *, pause=False):
    """带时间戳的螺旋轨迹。最后一个采样点使用同一时刻的探针标记。"""
    time = np.linspace(0.,10.,280)+frame*.064
    angle = 2.25*time
    x,y = np.cos(angle),np.sin(angle)
    z = 1.8*(time-time[0])/10.
    if pause:
        time[120:] += .5
    path = np.column_stack((time,x,y,z))
    opt = space.single("line3D",path,"轨迹",width=3.,colorScale={"unit":"s"},
                       showSymbol=True,symbolInterval=20,symbolSize=6.,
                       timeCursor="last",cursorSize=14.,maxTimeGap=.1)
    return _space(opt,labels=axis_names("line3D"),bounds=[[-1.2,-1.2,0.],[1.2,1.2,1.8]])


def bar3D(frame):
    """基准面上下的双因素柱。柱顶和柱底都是原始坐标。"""
    y,x = np.mgrid[0:6,0:8]
    z = 4*np.sin(.65*x+frame*.2)*np.cos(.72*y)+2.
    data = np.column_stack((x.ravel(),y.ravel(),np.zeros(x.size),z.ravel()))
    return _space(space.single("bar3D",data,"样本",barWidth=.82,zeroPlane=True,
                  colorScale=dict(min=-2,max=6,unit="次")),(1.,1.,.74),
                  bounds=[[-.5,-.5,-2.],[7.5,5.5,6.]])


def bubble3D(frame):
    """气泡面积编码样本权重。量程固定，跨帧直径可以比较。"""
    rng = np.random.default_rng(7)
    p = rng.uniform(-1.,1.,(42,3))
    weights = 4.+92.*(.5+.5*np.sin(frame*.18+np.arange(len(p))*2.6))**2
    rows = [(i,*point,weights[i]) for i,point in enumerate(p)]
    option = space.bubble(rows,name="规模",area_range=(0,100),sizes=(4,38),unit="份",
                          colorScale=dict(min=0,max=100,unit="份"))
    option["brush3D"] = dict(enabled=True)
    return _space(option)


def mesh3D(frame, *, cells=False, named=False):
    """非规则探头网格。可以逐顶点插值，也可以按三角面平均值着色。"""
    rng = np.random.default_rng(9)
    n = 13
    x,y = np.meshgrid(np.linspace(-1.3,1.3,n),np.linspace(-1.3,1.3,n))
    for a in (x,y):
        a[1:-1,1:-1] += rng.uniform(-.065,.065,(n-2,n-2))
    z = _hills(x,y,frame*.19)
    p = np.column_stack((x.ravel(),y.ravel(),z.ravel()))
    i = np.arange(n*n).reshape(n,n)[:-1,:-1].ravel()
    faces = np.vstack([np.stack([i,i+1,i+n],1),np.stack([i+n,i+1,i+n+1],1)])
    data = dict(vertices=p, faces=faces, values=z.ravel())
    if cells:
        data.update(location="cell", values=z.ravel()[faces].mean(axis=1))
    if named:
        data["ids"] = [f"F{i+1:03d}" for i in range(len(faces))]
    return _space(space.single("mesh3D",data,"探头",
                  showEdges=True,lineStyle=dict(opacity=.54),colorScale=dict(min=-.3,max=1.05)),
                  bounds=[[-1.3,-1.3,-.3],[1.3,1.3,1.2]])


def wireframe3D(frame):
    """规则曲面的鞍点。隐藏线消隐后仍可拾取网格。"""
    u = np.linspace(-1.,1.,33)
    x,y = np.meshgrid(u,u)
    values = .64*(x*x-y*y)+.35*x*y*np.sin(frame*.24)
    return _space(space.wireframe(dict(x=u,y=u,values=values),name="曲率",hidden_line=True,
                                  lineStyle=dict(width=1.35,opacity=.92)),
                  bounds=[[-1.,-1.,-.75],[1.,1.,.75]])


def parametric3D(frame, *, closed_u=True, closed_v=True, interval=3, cap=False, reverse=False):
    """闭合环面的两条周期边均不重复提交首点。色带由截面角决定。"""
    u,v = np.meshgrid(np.arange(60)*np.pi/30.,np.arange(24)*np.pi/12.)
    twist = 3.*u+frame*.16
    radius = .39+.1*np.cos(v*3+twist)
    rho = 1.+radius*np.cos(v)
    p = np.stack([rho*np.cos(u),rho*np.sin(u),radius*np.sin(v)+.21*np.cos(twist)],axis=-1)
    return _space(space.parametric(p,name="环面",closed_u=closed_u,closed_v=closed_v,
                  cap_ends=cap,reverse=reverse,
                  values=np.sin(v+twist),showEdges=True,interval=interval,lineStyle={"opacity":.25},
                  colorScale=dict(min=-1,max=1)),(1.,1.,1.35),bounds=[[-1.5,-1.5,-.75],[1.5,1.5,.75]])


def contour3D(frame):
    """指定等值级别，显示等高线与基面投影。"""
    opt = space.contour(_mesh(41,frame),[-.15,.05,.25,.45,.65,.85],name="强度",
                        baseline=-.7,colorScale=dict(min=-.3,max=1.1),contourStyle={"width":2.})
    return _space(opt,(1.,1.,1.24),bounds=[[-1.4,-1.4,-.7],[1.4,1.4,1.1]])


def terrain3D(frame, *, factor=2.4, base=0.):
    """合成高程。垂向增强只改变显示高度，测量回查增强前的物理值。"""
    u = np.linspace(-300.,300.,57)
    x,y = np.meshgrid(u/220.,u/220.)
    z = 24.+88.*_hills(x,y,frame*.12)+6.*np.cos(x*12.-y*9.)*np.sin(y*14.)
    return _space(space.terrain(dict(x=u,y=u,values=z),name="高程",exaggeration=factor,baseline=base,
                       levels=[20,40,60,80,100],showLabels=False,
                       colorScale=dict(min=-10,max=125,unit="m")),unit="m",
                  bounds=[[-300.,-300.,min(0.,base,base-base*factor)],
                          [300.,300.,max(120.*factor,base+(120.-base)*factor)]])


def waterfall3D(frame, *, spacing=1., selected=None):
    """等间距时刻的频谱记录。峰值标记和曲线共享同一批振幅。"""
    f = np.linspace(0.,120.,151)
    time = (np.arange(18)-17)*.15
    x,y = np.meshgrid(f,time+frame*.06)
    a = np.exp(-((x-35.-11.*np.sin(2*y))/6.)**2)
    a += .7*np.exp(-((x-85.-12.*np.cos(2*y))/8.)**2)+.025*np.cos(x*.75+y*4.)
    return _space(space.waterfall(f,time,a,name="幅值",showPeaks=True,spacing=spacing,
                        **({"selectedTime":float(time[selected])} if selected is not None else {}),
                        colorScale=dict(min=-.03,max=1.05)),(1.,37.,62.),labels=axis_names("waterfall3D"),
                  bounds=[[0.,-2.55,-.05],[120.,2.55*(spacing-1.),1.15]])


def ribbon3D(frame, *, span=1.):
    """左右边界同步采样，形成一条带有宽度变化的空间轨迹。"""
    t = np.linspace(0.,4.*np.pi,168)
    radius = .65+.27*np.sin(t*.42)
    path = np.column_stack([radius*np.cos(t),radius*np.sin(t),t*.13])
    a = t*1.5+frame*.19
    offset = np.column_stack([np.cos(t)*np.cos(a),np.sin(t)*np.cos(a),np.sin(a)])
    offset *= span*(.16+.06*np.cos(t+frame*.2))[:,None]
    return _space(space.ribbon(path-offset,path+offset,name="带宽",colorScale=dict(min=.19,max=.45)),
                  bounds=[[-1.2,-1.2,-.25],[1.2,1.2,1.85]])
