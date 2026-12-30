# -*- coding: utf-8 -*-
"""图鉴 038 至 054。计量、时序、层级和关系数据示例。"""

import numpy as np


def _option(*series, x=None,y=None,**style):
    result = dict(animation=False,chartStyle=dict(preset="analysis"),
                  legend=dict(show=len(series)>1),tooltip=dict(trigger="item"),
                  series=list(series))
    if x is not None or y is not None:
        result["grid"] = dict(left=78,top=24,right=32,bottom=54)
    for key, spec in (("xAxis",x),("yAxis",y)):
        if spec is not None:
            result[key] = spec if isinstance(spec,dict) else dict(type="category",data=list(spec))
    result.update(style)
    return result


def _ramp(mode):
    """渐变示例引用应用当前主题。调用方未选择渐变时沿用原始填充。"""
    if not mode:
        return {}
    from InstructionX_UIKit.theme import T
    colors = {
        "fade": ("primary", "primary.subtle"),
        "blend": ("success", "primary"),
        "diverging": ("danger", "bg.elevated", "primary"),
    }[mode]
    stops = [(i/(len(colors)-1), T("color."+key)) for i,key in enumerate(colors)]
    return dict(gradient=stops)


def _one(kind,name,data,*,x=None,y=None,**style):
    return _option(dict(type=kind,name=name,data=data,**style),x=x,y=y)


def rangeArea(frame, *, gradient=None, missing=False):
    """同一采样时刻的预期区间和实测值。三组数据在一次提交中更新。"""
    t = np.linspace(0.,60.,241)
    mid = 81.+13.*np.sin(t*.23+frame*.17)+6.*np.cos(t*.48)
    w = 8.+3.*np.cos(t*.21+frame*.07)
    band = np.column_stack((t,mid-w,mid+w))
    signal = mid+3.*np.sin(t*2.56)+22.*np.exp(-((t-38.-6*np.sin(frame*.14))/.7)**2)
    if missing:
        band[88:105,1:] = np.nan
        signal[88:105] = np.nan
    return _option(dict(type="rangeArea",name="预期区间",data=band,frameGroup="timing",
                        **({"areaStyle":_ramp(gradient)} if gradient else {})),
                   dict(type="line",name="实测",data=np.column_stack((t,signal)),showSymbol=False,
                        lineStyle=dict(width=2.4),frameGroup="timing"),
                   x=dict(type="value",min=0,max=60,name="s",unit="s"),y=dict(min=40,max=135,name="ms",unit="ms"),
                   tooltip=dict(trigger="axis"))


def rangeBar(frame, *, vertical=False, gradient=None):
    """项目计划和实际起止天数，横向成对比较。"""
    stages = ["需求分析","方案设计","原型","开发","联调","验收"]
    a = [[i,l,h] for i,(l,h) in enumerate(((1,6),(3,11),(6,14),(9,23),(16,28),(23,30)))]
    b = [[i,l+i%2,round(h+.8+2.*np.sin(i+frame*.21),3)] for i,l,h in a]
    duration = dict(type="value",min=0,max=34,name="天")
    x,y = (stages,duration) if vertical else (duration,stages)
    return _option(dict(type="rangeBar",name="计划",unit="天",data=a,itemStyle={"opacity":.58}),
                   dict(type="rangeBar",name="实际",unit="天",data=b,
                        **({"itemStyle":_ramp(gradient)} if gradient else {})),x=x,y=y)


def histogram(frame, *, mode="explicit", step=10, density=False, gradient=None):
    """每箱起止时延相邻，频数由原始请求的耗时分箱得到。"""
    sample = np.random.default_rng(22).lognormal(3.75+.19*np.sin(frame*.2),.48,1700)
    edges = np.arange(0.,201.,step)
    counts,bins = np.histogram(sample,bins=edges)
    data = np.column_stack((bins[:-1],bins[1:],counts))
    options = {}
    if mode == "samples":
        data = sample
        options.update(binMode=mode,edges=edges.tolist())
    if density:
        options.update(density=True)
    if gradient:
        options["itemStyle"] = _ramp(gradient)
    maximum = .04 if density else max(240,38*step)
    return _one("histogram","请求数",data,x=dict(type="value",name="ms",min=0,max=200),
                y=dict(min=0,max=maximum),**options)


def waterfall(frame, *, gradient=None, balance=108, carry=False, subtotal=False):
    """从期初余额逐项归因。比较期初柱和承接上期余额，小计只做汇总。"""
    terms = [-16,12,-24,8,-18+round(7*np.sin(.23*frame),3)]
    data = [dict(kind="delta", value=x) for x in terms]
    labels = ["材料", "服务", "运营", "其他收入", "折旧"]
    if subtotal:
        data.insert(3, dict(kind="subtotal"))
        labels.insert(3, "小计")
    settings = {"itemStyle":_ramp(gradient)} if gradient else {}
    if carry:
        settings["opening"] = balance
    else:
        data.insert(0, dict(kind="start", value=balance))
        labels.insert(0, "期初")
    return _one("waterfall", "利润", [*data, dict(kind="total")], **settings,
                x=[*labels, "期末"], y=dict(name="万元", unit="万元"))


def errorBar(frame):
    """不同组样本的中心值与上下限。区间含义由宿主说明。"""
    records = []
    for i,m in enumerate((42,47,45,51,49,55)):
        center = round(m+1.9*np.sin(frame*.3+i),2)
        records.append([i,center,center-1.3-i*.4,center+2.+i*.28])
    return _one("errorBar","强度",records,x=list("ABCDEF"),y=dict(min=35,max=65,name="MPa"),
                definition="95% 置信区间",sampleCount=36,capWidth=24,symbolSize=12)


def _density(low,high,m,sigma):
    u = np.linspace(low,high,91)
    g = np.exp(-.5*((u-m)/sigma)**2)/sigma/np.sqrt(2.*np.pi)
    return np.column_stack((u,g))


def violin(frame, *, median=True, quartiles=True):
    """每批传入宿主计算的分布轮廓、中位数和四分位数。"""
    labels = ["批次 A","批次 B","批次 C","批次 D"]
    data = []
    for i,name in enumerate(labels):
        m = 15.+.69*i+.46*np.sin(i+frame*.17)
        s = .51+.24*i
        data.append(dict(name=name,density=_density(11,21,m,s),median=m,quantiles=[m-.674*s,m+.674*s]))
    for row in data:
        if not median:
            row.pop("median")
        if not quartiles:
            row.pop("quantiles")
    return _one("violin","膜厚",data,x=labels,y=dict(min=11,max=21,name="μm"),maxWidth=124)


def spectrogram(frame, *, upper=120, points=96, kilo=False, millis=False):
    """能量矩阵行对应时间、列对应频率。传入的是已计算的分贝值。"""
    t = np.linspace(0.,8.,193)
    f = np.linspace(0.,float(upper),points)
    y,x = np.meshgrid(f,t)
    shift = frame*.17
    db = -78.+8.*np.random.default_rng(71).normal(size=x.shape)
    for freq in (27.+6.*np.sin(x+shift),45.+6.*x+4.*np.cos(2*x+shift),103.-3.*x):
        db += 56.*np.exp(-.5*((y-freq)/2.7)**2)
    scale,unit = (.001,"kHz") if kilo else (1,"Hz")
    time_scale, time_unit = (1000, "ms") if millis else (1, "s")
    return _one("spectrogram","振动",dict(t=t*time_scale,f=f*scale,values=db),unit="dB",
                **({"frequencyUnit":unit} if kilo else {}), **({"timeUnit":time_unit} if millis else {}),
                x=dict(type="value",name=time_unit,min=0,max=8*time_scale),y=dict(name=unit,min=0,max=upper*scale),
                colorScale=dict(show=True,unit="dB",min=-85,max=-12))


def statusTimeline(frame, *, split=False, as_of=None):
    """服务运行区间为左闭右开，缺测时段使用独立纹理。"""
    labels = ["网关","队列","检索","缓存","存储","导出"]
    data = []
    for i,key in enumerate(labels):
        a = 3.+i*.95+np.sin(frame*.15+i)
        b = 15.+2.*np.cos(frame*.13+i)
        data.extend([[key,0.,a,"运行"],[key,a,a+1.4,"维护" if i%2 else "告警"],
                     [key,a+1.4,b,"运行"],[key,b,b+2.3,"缺测" if i%3==0 else "维护"],
                     [key,b+2.3,24.,"运行"]])
    if split:
        fragments = []
        for name, start, stop, state in data:
            mid = .5*(start+stop)
            fragments.extend([[name, start, mid, state], [name, mid, stop, state]])
        data = fragments
    if as_of is not None:
        data = [[name, start, None if stop > as_of else stop, state]
                for name, start, stop, state in data if start < as_of]
    return _one("statusTimeline","状态",data,x=dict(type="value",min=0,max=24,name="h"),
                y=labels,hatchedStates=["缺测"],rowHeight=33.,
                **({"now": as_of} if as_of is not None else {}))


def volumeProfile(frame, *, step=.5):
    """买入和卖出的成交量共用相邻价格档。按整档成交量突出峰值。"""
    data = []
    for k in range(round(10.5/step)):
        i = k*step/.5
        price = 30.+k*step
        g = np.exp(-.5*((i-10.-2.*np.sin(frame*.15))/4.5)**2)
        data.append([price,price+step,round(12+g*76,3),round(7+g*(45+20*np.sin(i*.75)),3)])
    return _one("volumeProfile","成交量",data,x=dict(type="value",name="万股"),
                y=dict(min=30,max=40.5,name="元"))


def bullet(frame, *, target=80, ranges=None, bands=None):
    """分档背景、实绩和目标刻度使用同一百分比量程。"""
    labels = ["切割","成型","抛光","组装","校验"]
    data = [dict(id=i,value=round(71+15*np.sin(frame*.23+i),1),target=target+i*2,ranges=ranges or [45,75,100])
            for i in range(5)]
    settings = {}
    if bands:
        from InstructionX_UIKit.theme import T
        from PySide6.QtGui import QColor
        colors = []
        for index in np.linspace(0, len(bands)-1, len(data[0]["ranges"])).round().astype(int):
            color = QColor(T("color."+bands[index]))
            color.setAlphaF(.26)
            colors.append(color.name(QColor.HexArgb))
        settings["rangeColors"] = colors
    return _one("bullet","产能利用率",data,y=labels,x=dict(type="value",min=0,max=100,name="%"),**settings)


def hexbin(frame, *, weighted=False):
    """按屏幕六边形汇总负载率与延迟的样本。"""
    rng = np.random.default_rng(33)
    x = np.clip(rng.normal(52.+11.*np.sin(frame*.18),17.,3600),1.,99.)
    y = np.maximum(1.,16.+.018*x*x+rng.normal(0.,15.,len(x)))
    values = (x,y,1.+np.sin(x*.21)**2) if weighted else (x,y)
    return _one("hexbin","请求",np.column_stack(values),radius=13,
                colorScale=dict(show=True,unit="权重" if weighted else "次",min=0),
                x=dict(min=0,max=100,name="%"),y=dict(min=0,max=235,name="ms"))


def eventRaster(frame, *, channels=8):
    """脉冲具有独立身份。同一通道相同时刻也允许多个不同事件。"""
    rng = np.random.default_rng(9)
    labels = [f"通道 {i+1}" for i in range(channels)]
    data = []
    for j in range(channels):
        times = (rng.uniform(0.,12.,32+j*4)+.12*frame)%12.
        data.extend([[j,t,j*1000+i] for i,t in enumerate(times)])
    return _one("eventRaster","事件",data,x=dict(type="value",min=0,max=12,name="s"),
                y=labels,rowHeight=29.,lineWidth=2.)


def ridgeline(frame, *, median=True):
    """分时段比较等待时间分布。横轴和归一化范围保持一致。"""
    data = []
    for i,m in enumerate((5.,9.,14.,11.,7.,8.)):
        m += np.sin(frame*.15+i)
        data.append(dict(name=f"{8+i*2:02d} 时",density=_density(0.,25.,m,1.7+.2*i),median=m))
    if not median:
        for row in data:
            row.pop("median")
    return _one("ridgeline","排队时间",data,x=dict(type="value",name="分钟",min=0,max=25),
                y=[d["name"] for d in data],overlap=1.24)


def footprint(frame):
    """每个时间价位都给出独立的买卖量。两列之间保留价位边界。"""
    data = []
    for i in range(9):
        for j in range(-3,4):
            price = 110+round(1.5*np.sin(i*.77))+j
            bid = 23.+18.*np.sin(j+.38*i+frame*.2)
            ask = 29.+23.*np.cos(2*j+i*.41+frame*.19)
            data.append([i,price,round(bid),round(ask)])
    return _one("footprint","逐价成交",data,x=dict(type="value",name="分钟",min=-.5,max=8.5),
                y=dict(name="元",min=104.5,max=115.5))


def chord(frame):
    """同一对节点双向流量分别计量，颜色区分发出区域。"""
    labels = ["北区","西区","东区","中区","南区"]
    links = []
    for i,k in enumerate(labels):
        for j in (1,2,4):
            links.append(dict(id=3*i+(1,2,4).index(j),source=k,target=labels[(i+j)%5],
                              value=round(27.+21.*np.sin(frame*.19+1.5*i+j),2)))
    return _one("chord","跨区货运",dict(nodes=labels,links=links),gap=5.,ringWidth=20.)


def icicle(frame):
    """共享空间的目录层次。叶项提供容量，父项由子项汇总。"""
    children = []
    for i,(group,labels) in enumerate((("工程",["构建","发布","源码"]),("文档",["设计","研究"]),
                                      ("存档",["备份","归档","历史版本"]))):
        leaves = [dict(name=k,value=round(27.+15.*np.sin(frame*.22+i*2+j),2)) for j,k in enumerate(labels)]
        children.append(dict(name=group,children=leaves))
    return _one("icicle","容量",[dict(name="共享空间",children=children)])


def horizon(frame):
    """将相对基线的正负偏差分带折叠，探针返回折叠前的原值。"""
    x = np.linspace(0.,24.,321)
    z = 22.+2.35*np.sin(.74*x+frame*.16)+.82*np.sin(2.42*x)+.45*np.cos(4.31*x)
    return _one("horizon","室温",np.column_stack((x,z)),baseline=22.,bandWidth=1.2,bands=3,
                x=dict(type="value",name="h"))
