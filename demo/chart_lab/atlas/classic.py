# -*- coding: utf-8 -*-
"""图鉴 062 至 082。沿用原有二维系列和公开配置语法。"""

import numpy as np

from .analysis import _one, _option, _ramp


def line(frame, *, missing=False, gradient=None, levels=False, low=25, high=45,
         low_color=None, high_color=None, plan_step=1):
    """同时比较园区负荷计划与实测，时间单位为小时。"""
    x = np.linspace(0,24,97)
    plan = 32.+15.*np.sin((x-7.)*.26)+8.*np.cos((x-9.)*.52)
    actual = plan+3.6*np.sin(x*1.4+frame*.22)+1.7*np.sin(x*3.3+frame*.35)
    if missing:
        actual[(x>=6.) & (x<7.) | (x>=15.) & (x<16.)] = np.nan
    style = dict(width=2.6, type="solid")
    if levels:
        from InstructionX_UIKit.theme import T
        style["thresholds"] = [(low, low_color or T("color.warning")), (high, high_color or T("color.danger"))]
    return _option(dict(type="line",name="计划",data=np.column_stack((x[::plan_step],plan[::plan_step])),
                        showSymbol=False,
                        lineStyle=dict(type="dashed",width=2.)),
                   dict(type="line",name="实测",data=np.column_stack((x,actual)),showSymbol=False,
                        lineStyle=style,**({"areaStyle":_ramp(gradient)} if gradient else {})),
                   x=dict(type="value",name="h",unit="h",min=0.,max=24.),y=dict(name="MW",unit="MW"),
                   tooltip=dict(trigger="axis"))


def bar(frame, *, layout="grouped", signed=False, gradient=None, target=78, show_target=False):
    """两季度签约额使用共同的地区顺序。"""
    a = [73,51,97,115,82,56]
    b = [round(v*(1.13+.25*np.sin(i+frame*.25)),2) for i,v in enumerate(a)]
    stacked = layout.startswith("stacked")
    group = dict(stack="季度") if stacked else {}
    regions = ["北区","东区","中区","南区","西区","新区"]
    value = dict(min=0,max=320 if stacked else 170,name="万元",unit="万元")
    if signed:
        # 以同一签约目标为零线，保留每个地区跨季度的差额。
        a = [v-target for v in a]
        b = [round(v-target, 2) for v in b]
        lower = min(-50, 40-target)
        upper = max(90, 160-target)
        value.update(min=2*lower if stacked else lower, max=max(130, 280-2*target) if stacked else upper,
                     name="较目标 / 万元")
    horizontal = layout.endswith("horizontal")
    x,y = (value,regions) if horizontal else (regions,value)
    marker = {}
    if show_target:
        line = {"xAxis" if horizontal else "yAxis": 0 if signed else target*(2 if stacked else 1),
                "name": "差额" if signed else "半年目标" if stacked else "季度目标"}
        marker["markLine"] = dict(data=[line])
    fill = {"itemStyle": _ramp(gradient)} if gradient else {}
    return _option(dict(type="bar",name="一季度",data=a,**group,**marker),
                   dict(type="bar",name="二季度",data=b,**group,**fill),
                   x=x,y=y,tooltip=dict(trigger="axis"))


def pictorialBar(frame):
    """每格默认代表 10 个容量单位。末格按剩余用量填充，点选空位也能查看余量。"""
    n = [round(67+26*np.sin(i+frame*.22),2) for i in range(7)]
    return _one("pictorialBar","货位",n,x=[f"{s} 区" for s in "ABCDEFG"],y=dict(min=0,max=100),
                chartMode="capacity",symbol="rect",symbolUnit=10,capacity=100,
                barWidth=40,symbolMargin=4,usedLabel="已用 ",availableLabel="可用 ")


def scatter(frame):
    """两个模具各一批测量。第三列为样本点径。"""
    rng = np.random.default_rng(240)
    parts = []
    for i,shape in enumerate(("circle","diamond")):
        x = rng.normal(69.+12*i,6.,68)
        y = 42.-.26*x+3.6*i+rng.normal(size=len(x))+1.5*np.sin(frame*.19+i)
        parts.append(dict(type="scatter",name=["模具 A","模具 B"][i],symbol=shape,
                          data=np.column_stack([x,y,rng.uniform(6.,17.,len(x))]).tolist()))
    return _option(*parts,x=dict(type="value",min=45,max=105,name="°C",unit="°C"),
                   y=dict(min=12,max=38,name="s",unit="s"),brush={"show":True})


def effectScatter(frame):
    """告警泵站位置固定。宿主按播放时间提供各站的涟漪进度，暂停时一并定格。"""
    coords = [[18.,22.],[72.,48.],[35.,61.],[84.,15.],[56.,33.],[12.,52.],[48.,11.],[91.,62.]]
    current = [dict(id=i,value=point,phase=(frame/7.+i*.38)%1.) for i,point in enumerate(coords)]
    return _one("effectScatter","泵站",current,x=dict(type="value",min=0,max=100,name="m",unit="m"),
                y=dict(min=0,max=75,name="m",unit="m"),symbolSize=15,
                rippleEffect=dict(clock="data",scale=4.,indices=[0,1,3,4,7]))


def _prices(frame,n=20):
    days = [f"{i+1:02d}" for i in range(n)]
    x = np.arange(n+1)
    price = 26.+.32*x+1.74*np.sin(x*.82+.2*frame)+.63*np.cos(x*1.78)
    out = []
    for i,(a,b) in enumerate(zip(price,price[1:])):
        lo = min(a,b)-.48-.33*np.cos(2.*i)
        hi = max(a,b)+.7+.4*np.sin(3.*i)
        out.append([round(v,2) for v in (a,b,lo,hi)])
    return days,out


def candlestick(frame):
    """每根蜡烛依次传入开、收、低、高。"""
    days,data = _prices(frame)
    return _option(dict(type="candlestick",name="交易日",data=data,hollow="up",
                        upperWickWidth=1.6,lowerWickWidth=1.6,itemStyle=dict(borderWidth=2.),
                        valueFormat=dict(precision=2,unit="元")),
                   x=days,y=dict(min=21,max=37,name="元"),tooltip=dict(trigger="axis"))


def boxplot(frame):
    """按组计算四分位数，须线止于组内正常样本的两端，另给出异常点与样本量。"""
    rng = np.random.default_rng(76)
    data = []
    for i in range(6):
        raw = rng.lognormal(4.+.28*np.sin(frame*.18+i),.35,80)
        q1,med,q3 = np.percentile(raw,[25,50,75])
        span = (q3-q1)*1.5
        valid = (raw>=q1-span)&(raw<=q3+span)
        summary = [min(raw[valid]),q1,med,q3,max(raw[valid])]
        data.append(dict(value=np.round(summary,2).tolist(),outliers=raw[~valid].round(2).tolist(),
                         count=len(raw)))
    return _one("boxplot","延迟",data,x=["认证","列表","详情","检索","提交","同步"],
                y=dict(name="ms",min=0,max=200),barWidth=48,medianLineStyle=dict(width=3.),
                outlierStyle=dict(symbol="diamond",symbolSize=9),valueFormat=dict(precision=1,unit="ms"))


def heatmap(frame):
    """按周和小时汇总进店人数，星期与时段由两个类目轴标定。"""
    times = [f"{i:02d}" for i in range(8,22)]
    days = list("一二三四五六日")
    data = []
    for j in range(7):
        for i in range(len(times)):
            morning = 4.2+j*.12+1.2*np.sin(.29*frame+j*.43)
            evening = 10.+1.35*np.cos(.22*frame+j*.19)
            u = np.exp(-.35*(i-morning)**2)+.82*np.exp(-.24*(i-evening)**2)
            data.append([i,j,round((1.+.45*(j>=5))*(15.+75.*u))])
    data[3][2] = None
    data[4][2] = 0
    return _one("heatmap","客流量",data,unit="人",x=times,y=[f"周{v}" for v in days],
                gap=4.,label=dict(show=True),itemStyle=dict(radius=4.),
                colorScale=dict(min=0,max=140,show=True,unit="人"),
                valueFormat=dict(missingText="未上报"))


def parallel(frame):
    """拖动轴名调整顺序。在轴上拖出范围，多轴筛选取交集。单击轴线清除该维度的筛选。"""
    rng = np.random.default_rng(5)
    scores = rng.uniform(50.,94.,(11,5))+5*np.sin(.17*frame+np.arange(5))
    opt = _one("parallel","设备方案",scores.round(2).tolist(),chartMode="axes",
               reorder=True,filterable=True,lineStyle=dict(width=2.,opacity=.54))
    opt["parallelAxis"] = [dict(name=v,min=40,max=100) for v in ("吞吐","能效","容量","稳定性","价格")]
    return opt


def themeRiver(frame):
    """同一周的工单按主题拆分。每个主题在每个时段均提供明确数值。"""
    labels = ["安装","升级","咨询","维修"]
    data = [[f"W{i+1:02d}",round(35.+19.*np.sin(.64*i+j*2.+frame*.13)+8.*np.cos(.71*i)),label]
            for i in range(16) for j,label in enumerate(labels)]
    return _one("themeRiver","工单",data,chartMode="bands",seriesOrder=labels,
                smooth=.7,gap=3.,lineStyle=dict(width=1.2),totalLabel="合计")


def _parts(names,frame):
    return [dict(name=name,value=round(270.+155.*np.sin(i+frame*.21))) for i,name in enumerate(names)]


def pie(frame, *, empty=False, color_0=None, color_1=None, color_2=None, color_3=None, color_4=None):
    """车间用电按同一时刻汇总。点选扇区或右侧分类，查看用电量和占比。"""
    data = _parts(["一车间","二车间","三车间","仓储","办公"],frame)
    for row, color in zip(data, (color_0,color_1,color_2,color_3,color_4)):
        if empty:
            row["value"] = 0
        if color is not None:
            row["color"] = color
    return _one("pie","用电量",data,
                chartMode="sectors",radius=["54%","90%"],padAngle=1.35,unit="kWh",
                totalLabel=dict(show=True,text="总用电量"),label=dict(show=True,position="side"))


def radar(frame, *, previous="circle", current="diamond", reference=(60, 80)):
    """六项评分均为百分制。指向一条轴可对照两个季度，灰色带是参考区间。"""
    band = dict(reference=list(reference)) if reference else {}
    indicators = [dict(name=v,max=100,unit="分",**band) for v in ("质量","交期","服务","产能","价格","响应")]
    scores = [round(79+16*np.sin(i+frame*.22),2) for i in range(6)]
    rows = [dict(name="上季度",value=[63,86,70,91,75,68],symbol=previous),
            dict(name="本季度",value=scores,symbol=current)]
    return _one("radar","评估",rows,indicator=indicators,shape="polygon",splitNumber=5,
                chartMode="compare",areaStyle=dict(opacity=.12),lineStyle=dict(width=2.))


def gauge(frame, *, peak=True, stale=False, lower=0, upper=100, bands=3, first=60, second=85,
          normal=None, caution=None, high=None):
    """刻线标记目标负载。指向表盘，比较当前读数和最近一段时间内的峰值。"""
    times = (0. if stale else frame)-np.linspace(0.,18.,91)
    values = 53.+31.*np.sin(times*.14)+8.*np.cos(times*.43)
    reading = dict(name="当前负载",value=round(float(values[0]),2))
    if peak:
        reading["peak"] = round(float(values.max()),2)
    if stale:
        reading.update(stale=True, timestamp="11:42:06")
    normal, caution, high = normal or "color.success", caution or "color.warning", high or "color.danger"
    segments = {
        3: [("正常", first, normal), ("关注", second, caution), ("高负载", upper, high)],
        2: [("常规", first, normal), ("高负载", upper, high)],
        1: [("负载", upper, normal)],
    }[bands]
    colors, labels = [], []
    start = lower
    for name, end, tint in segments:
        colors.append(((end-lower)/(upper-lower), tint))
        labels.append(f"{name}  {start}–{end}%")
        start = end
    return _one("gauge","处理器",[reading],min=lower,max=upper,
                pointer=dict(show=True,length="64%"),anchor=dict(show=True),
                chartMode="thresholds",unit="%",target=75,peakLabel="峰值",targetLabel="目标",
                axisLine=dict(lineStyle=dict(width=16,color=colors)),bandLabels=labels,
                progress=dict(show=False),**({"staleLabel": "上次更新"} if stale else {}))


def funnel(frame, *, color_0=None, color_1=None, color_2=None, color_3=None, color_4=None):
    """按业务顺序查看各步人数和相邻转化率。点选一步可同时查看从首次访问算起的全程转化率。"""
    data = []
    n = 12000
    steps = ("访问", "浏览", "加入购物车", "下单", "完成")
    for i, (label, color) in enumerate(zip(steps, (color_0, color_1, color_2, color_3, color_4))):
        row = dict(name=label, value=n)
        if color is not None:
            row["color"] = color
        data.append(row)
        n = round(n*(.69+.11*np.sin(i+frame*.18)))
    return _one("funnel","下单转化",data,chartMode="conversion",denominator="previous",
                sort="none",gap=5,label=dict(show=True,position="outside"))


def sunburst(frame):
    """点选内环查看部门内各团队，点击圆心返回。人数从团队逐级相加。"""
    data = []
    for i,(dept,teams) in enumerate((("研发",["平台","终端","算法"]),("设计",["体验","视觉"]),
                                    ("运营",["内容","产品","服务"]))):
        data.append(dict(name=dept,children=_parts(teams,frame+9*i)))
    return _one("sunburst","人员",data,chartMode="branches",innerRadius="32%",
                gap=2,minAngle=10,centerText="总人数",label=dict(show=True))


def treemap(frame):
    """面积表示目录容量。点选目录标题下钻，通过上方的路径返回。"""
    data = []
    for i,(dept,teams) in enumerate((("构建",["安装包","调试","符号"]),("文档",["手册","设计图"]),
                                    ("源文件",["资源","组件","测试"]))):
        data.append(dict(name=dept,children=_parts(teams,frame+7*i)))
    return _one("treemap","文件",data,chartMode="branches",gap=4,minLabelArea=920,
                breadcrumb=dict(show=True,rootLabel="全部目录"),label=dict(show=True))


def tree(frame):
    """点选分支可收起或展开。标签显示实例数，圆点大小随负载变化。"""
    data = []
    for i,(label,names) in enumerate((("接入",["认证","网关"]),("计算",["队列","任务","检索"]),
                                     ("存储",["缓存","归档"]))):
        leaves = []
        for j,key in enumerate(names):
            load = 52.+35.*np.sin(.36*frame+2*i+1.5*j)
            leaves.append(dict(id=key,name=f"{key} × {1+(int(frame/8)+i+j)%8}",
                               value=round(load,2),symbolSize=9.+.24*load))
        data.append(dict(name=label,id=label,children=leaves))
    root = dict(name="服务",id="root",children=data)
    return _one("tree","架构",[root],chartMode="branches",orient="LR",edge="curve",
                symbolSize=24,collapsible=True,label=dict(show=True))


def sankey(frame):
    """指向流带查看电源与负载的流量占比。点选节点追踪上下游，再点一次取消。"""
    labels = ["电网","光伏","储能","车间","办公","充电","损耗"]
    nodes = [dict(name=k,id=i) for i,k in enumerate(labels)]
    links = []
    for i in range(3):
        for j in range(3,7):
            amount = round((52.-i*11)*(1.+.54*np.sin(j+frame*.23+i*2))/(j-2),2)
            links.append(dict(id=f"{i}-{j}",source=i,target=j,value=amount))
    return _one("sankey","能量",dict(nodes=nodes,links=links),relationFrame=True,
                chartMode="network",nodeWidth=18,nodeGap=24,curveness=.45,
                lineStyle=dict(opacity=.42),label=dict(show=True))


def graph(frame, *, layout="circular", scale=1.):
    """点选服务查看直接依赖，拖动节点固定位置，拖动时按 Esc 可取消。"""
    labels = ["接入","认证","校验","聚合","队列","存储","索引","查询","缓存","调度","统计","报表"]
    nodes = [dict(id=i,name=k,symbolSize=round(scale*(23+11*np.sin(frame*.27+i)),2)) for i,k in enumerate(labels)]
    if layout == "fixed":
        for i, node in enumerate(nodes):
            node["position"] = [(i % 4) / 3, (i // 4) / 2]
    edges = [(i,i+1) for i in range(11)]+[(0,4),(2,5),(6,9),(3,10),(5,8)]
    links = [dict(id=k,source=i,target=j) for k,(i,j) in enumerate(edges)]
    return _one("graph","依赖",dict(nodes=nodes,links=links),relationFrame=True,
                chartMode="network",layout=layout,draggable=True,symbolSize=26,
                force=dict(iterations=72,iterationsPerFrame=3,seed=2026),
                lineStyle=dict(width=1.6,opacity=.58),label=dict(show=True))


def lines(frame):
    """配送中心到仓站的路线。坐标为合成平面距离，不引用地理底图。"""
    routes = [[4,5],[6,22],[16,30],[21,13],[27,4],[32,25],[41,11],[45,30],[48,18]]
    data = [dict(id=i,name=f"仓站 {i+1}",coords=[[24.,18.],point],
                 phase=(frame/(7.+i%4)+i/len(routes))%1.) for i,point in enumerate(routes)]
    return _one("lines","配送",data,x=dict(type="value",min=0,max=52,name="km"),
                y=dict(min=0,max=34,name="km"),lineStyle=dict(width=2.6,curveness=.27),
                symbol=["circle","arrow"],symbolSize=[8,13],endLabel=dict(show=True),
                trailEffect=dict(clock="data",show=True,symbolSize=8))


def map(frame):
    """虚构园区的七块相邻分区，仅演示宿主传入多边形与按名称匹配数值。"""
    regions = {"北区":[[0,3],[2,3.2],[3,5],[1,5.6],[-.4,4]],
               "西区":[[0,3],[-.4,4],[-1.3,2.4],[-.4,.6],[1,1],[1,2]],
               "中心":[[0,3],[1,2],[2.5,1.7],[3.2,3.1],[2,3.2]],
               "东区":[[2,3.2],[3.2,3.1],[5,3.8],[4.6,5],[3,5]],
               "新区":[[3.2,3.1],[2.5,1.7],[3.9,.6],[5,1.4],[5,3.8]],
               "南区":[[1,2],[1,1],[1.9,-.2],[3.9,.6],[2.5,1.7]],
               "港区":[[-.4,.6],[.56,-.6],[1.9,-.2],[1,1]]}
    values = [dict(id=key,name=key,value=round(270.+155.*np.sin(i+frame*.31)))
              for i,key in enumerate(regions)]
    values[-1]["value"] = None
    opt = _one("map","充电站",values,map="campus",itemStyle=dict(borderWidth=2.),
               colorScale=dict(type="linear",min=100,max=450,
                               unit="台",show=True),valueFormat=dict(missingText="未上报"))
    opt.update(geo=dict(regions=regions))
    return opt
