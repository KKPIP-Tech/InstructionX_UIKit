# -*- coding: utf-8 -*-
"""三维示例 013 至 024。物理量、积分路径、拓扑与示例业务在此处生成。"""

import numpy as np

from InstructionX_UIKit.charts.three import templates as space

from .space import _space


def vectorField3D(frame, *, equal=True, zero=False):
    """三层旋转矢量。方向场由宿主计算，箭头长度保持相同。"""
    z,y,x = np.mgrid[-.7:.7:3j,-1.:1.:7j,-1.:1.:7j]
    p = np.column_stack([x.ravel(),y.ravel(),z.ravel()])
    angle = frame*.19+z
    u = np.stack([-y+.25*np.cos(angle),x+.3*np.sin(angle),
                  .45*np.sin(2.*x+angle)*np.cos(y*2.)],axis=-1)
    if zero:
        u[:,::3,::3] = 0.
    return _space(space.single("vectorField3D",dict(P=p,U=u.reshape(-1,3)),"速度",
                  length=.285,equalLength=equal,anchor="center",colorScale=dict(min=0,max=1.8),
                  legend=("等长箭头" if equal else "按模长缩放")+"  ·  颜色表示模长"),bounds=[[-1.2,-1.2,-.9],[1.2,1.2,.9]])


def _paths(frame, count):
    t = np.linspace(0.,2.25*np.pi,94)
    paths, speeds = [],[]
    for j in range(count):
        angle = t+2*np.pi*j/count
        r = .73+.1*np.cos(2*angle+frame*.13)+.15*np.sin(t*.83+frame*.18)
        paths.append(np.column_stack([r*np.cos(angle),r*np.sin(angle),t*.235]))
        speeds.append(r+.16*np.cos(2.*t+frame*.12))
    return np.concatenate(paths),np.concatenate(speeds),list(range(0,count*len(t),len(t)))


def streamline3D(frame, *, count=11):
    """旋转流场的瞬时积分结果。每个时间步整组替换，沿程颜色表示速度。"""
    points,speed,offsets = _paths(frame,count)
    data = dict(vertices=points,offsets=offsets,values=speed,fieldRevision=round(frame*1000))
    return _space(space.single("streamline3D",data,"流线",showSeed=True,arrowInterval=18,
                  arrowLength=.145,width=2.4,colorScale=dict(min=.36,max=1.16,unit="m/s")),
                  bounds=[[-1.2,-1.2,-.1],[1.2,1.2,1.7]])


def streamtube3D(frame, *, count=4, radius=1.):
    """沿轨迹移动局部截面，分别传入半径和色标值。"""
    points,speed,offsets = _paths(frame,count)
    return _space(space.streamtube(points,radius*(.05*speed+.025),offsets=offsets,values=speed,
                  field_revision=round(frame*1000),name="流管",colorScale=dict(min=.36,max=1.16,unit="m/s")),
                  bounds=[[-1.2,-1.2,-.1],[1.2,1.2,1.8]])


def _concentration(frame,n):
    z,y,x = np.mgrid[-1:1:complex(n),-1:1:complex(n),-1:1:complex(n)]
    a = np.exp(-6*((x-.32)**2+(y-.08)**2+(z-.19-.15*np.sin(frame*.15))**2))
    b = .82*np.exp(-9*((x+.4)**2+(y+.25-.19*np.sin(frame*.18))**2+(z+.26)**2))
    return dict(values=(a+b).astype(np.float32),origin=[-1.]*3,spacing=[2./(n-1)]*3,
                unit="浓度",axisUnits=["m"]*3)


def slice3D(frame):
    """三个正交截面共享同一份体数据，在交点读到相同浓度。"""
    return _space(space.single("slice3D",_concentration(frame,49),"切片",cursor=[27,22,23],
                  crosshair=True,crosshairStyle=dict(opacity=.46),
                  colorScale=dict(min=0,max=1)),unit="m")


def isosurface3D(frame):
    """隐式函数的闭合等值面。第二个标量为物理坐标中的方向余弦。"""
    z,y,x = np.mgrid[-1:1:29j,-1:1:29j,-1:1:29j]
    r = np.sqrt(x*x+y*y+z*z)
    angle = np.arctan2(y,x)
    values = r-.17*np.cos(3*angle+frame*.14)*(x*x+y*y)/np.maximum(r*r,.001)+.08*np.sin(z*7.)
    data = dict(values=values,attribute=z/np.maximum(r,.001),attributeUnit="z/r",
                origin=[-1.]*3,spacing=[1/14]*3)
    return _space(space.single("isosurface3D",data,"阈值边界",inside="below",threshold=.68,
                  colorScale=dict(min=-1,max=1)))


def volume3D(frame, *, mip=False, step=.026):
    """双核浓度场。传递函数定义各浓度对应的单位长度吸收率。"""
    method = "最大值投影" if mip else "吸收累积"
    return _space(space.single("volume3D",_concentration(frame,48),"浓度场",step=step,
                        **({"mode":"mip"} if mip else {}),
                        transfer=[[0.,0.],[.026,0.],[.64,2.65],[1.,8.4]],
                        colorScale=dict(min=0,max=1.),legend=f"{method}  ·  步长 {step:g} m"),
                  unit="m")


def voxel3D(frame, *, classes=False, outer=None, middle=None, inner=None):
    """稀疏体的剖切口。零填充值与空单元具有不同语义。"""
    z,y,x = np.mgrid[-5:6,-6:7,-6:7]
    r = np.sqrt((x/6.2)**2+(y/6.2)**2+(z/5.7)**2)
    keep = r<1.
    value = np.exp(-1.55*r*r)*(.94+.06*np.cos(frame*.3+z))
    if classes:
        from InstructionX_UIKit.theme import T
        value = np.digitize(value, [.38, .6])
        style = dict(categories={0: outer or T("color.primary"), 1: middle or T("color.success"),
                                 2: inner or T("color.warning")})
    else:
        style = dict(colorScale=dict(min=0.,max=1.))
    a = np.stack([x,y,z,value],axis=-1)
    name = "密度等级" if classes else "密度"
    data = dict(voxels=a[keep],spacing=[.25,.25,.25],unit="" if classes else "密度")
    return _space(space.single("voxel3D",data,name,showEdges=True,
                  excludeBoxes=[[[0,-6,0],[6,0,5]]],lineStyle={"opacity":.35,"width":.85},**style))


def deformation3D(frame, *, cells=False, coarse=False):
    """悬臂板的示意位移。保留未放大网格和同步的求解步号。"""
    x,y = np.meshgrid(np.linspace(0.,210.,5 if coarse else 25),np.linspace(-42.,42.,3 if coarse else 9))
    n = x.shape[1]
    points = np.column_stack((x.ravel(),y.ravel(),np.zeros(x.size)))
    start = np.arange(x.size).reshape(x.shape)[:-1,:-1].ravel()
    faces = np.column_stack((start,start+1,start+n+1,start+n))
    delta = np.zeros_like(points)
    u = points[:,0]/210.
    delta[:,2] = -u*u*(3.-u)*(1.+.28*np.sin(frame*.19))*(1.+points[:,1]/175.)
    step = round(frame*1000)
    data = dict(nodes=points,elements=faces,U=delta,step=step,stressStep=step,
                values=np.linalg.norm(delta,axis=1))
    if cells:
        data.update(location="cell", values=data["values"][faces].mean(axis=1))
    return _space(space.single("deformation3D",data,"位移",factor=28.,showOriginal=True,
                  showEdges=True,lineStyle=dict(opacity=.4),colorScale=dict(min=0,max=3.25,unit="mm")),
                  unit="mm",bounds=[[0.,-42.,-90.],[210.,42.,0.]])


def tensor3D(frame, *, signed=False, normalize=False, factor=1., nulls=False):
    """六个独立分量在世界坐标中定义，正负主轴颜色分开。"""
    y,x = np.mgrid[-1.:1.:4j,-1.5:1.5:6j]
    p = np.stack([x,y,.24*np.cos(x*2.+y)],axis=-1).reshape(-1,3)
    a = y+x*.62+frame*.16
    c,s = np.cos(a),np.sin(a)
    zero = np.zeros_like(x)
    elements = np.stack([.26*c*c+.083*s*s,.177*c*s,.026*np.sin(y+frame*.13),
                        .26*s*s+.083*c*c,zero,.092+.052*np.cos(x)],axis=-1)
    if signed:
        elements[::2,::2,5] *= -1.
    if nulls:
        elements[1::2, 1::2] = 0.
    data = dict(P=p,tensors=elements.reshape(-1,6),order=["xx","xy","xz","yy","yz","zz"],
                basis="world")
    return _space(space.single("tensor3D",data,"主方向",detail=14,axisWidth=1.6,
                  **({"factor":.27,"normalize":True} if normalize else ({"factor":factor} if factor!=1. else {}))),
                  bounds=[[-1.8,-1.5,-.45],[1.8,1.5,.45]])


def uncertainty3D(frame, *, samples=True, normalize=False, factor=2., identical=False):
    """同一批观测的均值、无偏协方差和样本数。椭球显示两倍标准差。"""
    rng = np.random.default_rng(71)
    means,cov,counts,observations = [],[],[],[]
    for j,center in enumerate(([-1.,.2,.67],[.25,-.95,.05],[1.,.55,-.56])):
        mat = [[.31,.03,.12*np.cos(frame*.17)],[.16,.16,.12],[.03,0.,.16+j*.032]]
        p = rng.normal(size=(50+j*16,3))@mat+center
        if identical and j == 0:
            # 常量点的样本协方差严格为零，避免小数累加造成极薄的伪椭球。
            p[:] = [-1., .25, .75]
        means.append(p.mean(axis=0))
        cov.append(np.cov(p.T))
        observations.append(p)
        counts.append(len(p))
    return _space(space.uncertainty(means,cov,counts=counts,observations=np.concatenate(observations) if samples else None,
                       factor=.78 if normalize else factor,**({"normalize":True} if normalize else {}),
                       name="观测",detail=24,pointSize=5.,opacity=.56),
                  bounds=[[-2.,-1.5,-1.5],[2.,1.5,1.5]])


def network3D(frame, *, hub=18., leaf=10., group0=None, group1=None, group2=None, motion="static", loops=False):
    """切换宿主提供的坐标帧，固定节点保留初始位置。点击节点检查相邻关系。"""
    rng = np.random.default_rng(45)
    nodes,edges = [],[]
    for j,center in enumerate(([-1.,.1,.68],[.15,-1.,-.35],[.78,.65,.32])):
        for i,point in enumerate(rng.normal(size=(12,3))*.3+center):
            key = j*12+i
            node = dict(id=key, position=point, group=j, size=hub if i==0 else leaf)
            if motion != "static":
                node["fixed"] = motion == "hubs" and i == 0
                if not node["fixed"]:
                    node["position"] = point+.12*np.sin(frame*.16+key+np.arange(3)*2.)
            nodes.append(node)
            target = j*12 if i else (j+1)%3*12
            edges.append(dict(id=key,source=key,target=target,weight=2.1+1.85*np.sin(frame*.26+key)))
    if loops:
        for j in range(3):
            edges.append(dict(id=36+j, source=12*j, target=12*j, weight=1.))
    colors = {i:c for i,c in enumerate((group0,group1,group2)) if c is not None}
    return _space(space.single("network3D",dict(nodes=nodes,edges=edges),"网络",bundle=.36,
                        edgeWidth=1.65,edgeOpacity=.82,**({"loopRadius": .22} if loops else {}),
                        **({"groupColors":colors} if colors else {})))


def radiation3D(frame, *, linear=False, floor=-32., ceiling=0., cut=True, angle=90.):
    """多瓣方向图，单位为相对分贝。两极与重复方位共享同一读数。"""
    az = np.linspace(0.,360.,73)
    el = np.linspace(-90.,90.,35)
    theta,height = np.meshgrid(np.radians(az),np.radians(el))
    response = .05+.92*np.cos(height)**2*(.19+.81*np.cos(2.*theta+.17*frame)**4)
    gain = response if linear else 20.*np.log10(response)
    return _space(space.radiation(az,el,gain,unit="" if linear else "dB",name="增益",
                  mapping="linear" if linear else "dB",floor=0. if linear else floor,
                  ceiling=1. if linear else ceiling,referenceSphere=True,
                  **({"azimuthCut":angle} if cut else {})))
