# -*- coding: utf-8 -*-
"""图表组合配置。输入均由宿主传入，返回可直接修改的普通 option 或上下联动的多份配置。"""

from math import isfinite

import numpy as np

from .core import parse_data_point


def _option(series, categories=None, preset="analysis", **extra):
    config = {"chartStyle": {"preset": preset}, "animation": False,
              "tooltip": {"trigger": "axis"}, "series": series, **extra}
    if categories is not None:
        config["xAxis"] = {"type": "category", "data": list(categories)}
    return config


def sparkline(data, *, name="", limits=None, endpoint=True, color=None):
    """迷你折线。多个调用给相同 limits 即可使用共享量程。"""
    line = {"type": "line", "name": name, "data": data, "showSymbol": False}
    if color is not None:
        line["color"] = color
    series = [line]
    if endpoint:
        for i in range(len(data)-1, -1, -1):
            x, y = parse_data_point(data[i], i)
            if y is not None:
                series.append({"type": "scatter", "name": name, "data": [[x, y]],
                               "symbolSize": 7, "sourceIndices": [i], **({"color": color} if color else {})})
                break
    axis = {}
    if limits is not None:
        axis.update(min=limits[0], max=limits[1])
    elif len(data):
        valid = [y for i, v in enumerate(data) if (y := parse_data_point(v, i)[1]) is not None]
        if valid:
            pad = (max(valid)-min(valid))*.08 or 1.
            axis.update(min=min(valid)-pad, max=max(valid)+pad)
    return _option(series, preset="monitor", legend={"show": False}, yAxis=axis,
                   grid={"left": 8, "right": 10, "top": 6, "bottom": 6, "show": False})


def percent_bar(categories, channels, *, order=None, label_min=0):
    """正负分母分别求和，零分母留空，数据项携带归一前原值。"""
    names = list(channels if order is None else order)
    if len(names) != len(channels) or set(names) != set(channels):
        raise ValueError("渠道顺序需要完整且无重复")
    if not names:
        return _option([], categories)
    a = np.array([channels[key] for key in names], float)
    if a.shape != (len(names), len(categories)) or not np.isfinite(a).all():
        raise ValueError("渠道与类目数量不符或含非有限数值")
    positive, negative = np.maximum(a, 0).sum(axis=0), -np.minimum(a, 0).sum(axis=0)
    series = []
    for name, row in zip(names, a):
        data = []
        for i, value in enumerate(row):
            total = negative[i] if value < 0 else positive[i]
            ratio = float(100*value/total) if total else None
            data.append(dict(value=ratio, rawValue=float(value), percent=ratio, denominator=float(total)))
        series.append(dict(type="bar", name=str(name), stack="percent", data=data,
                           label={"show": label_min > 0, "minPercent": label_min}))
    return _option(series, categories, preset="report", yAxis={"min": -100 if negative.any() else 0,
                   "max": 100 if positive.any() or not negative.any() else 0, "name": "%"})


def population(data, *, names, gap=0, width="76%"):
    """双向柱图。原始计数保持非负，左右两侧共用对称量程。"""
    categories, columns = [], [[], []]
    extent = 0.
    for label, first, second in data:
        if min(first, second) < 0 or not all(map(isfinite, (first, second))):
            raise ValueError("人口数据需要非负数值")
        extent = max(extent, first, second)
        categories.append(label)
        for i, n in enumerate((first, second)):
            columns[i].append(dict(value=(n + gap*.5) * (-1 if i == 0 else 1),
                                   rawValue=n, difference=second-first, category=label))
    extent = extent + gap*.5 or 1
    return _option([dict(type="bar", name=name, data=col, stack="population",
                         barWidth=width, centerGap=gap) for name, col in zip(names, columns, strict=True)],
                   preset="report", xAxis=dict(type="value", min=-extent, max=extent),
                   yAxis=dict(type="category", data=categories))


def pareto(data, *, names, target=.8, line_style=None, dual_axis=False):
    """默认返回两张独立配置。dual_axis=True 在同一面板绘制频数和累计百分比。"""
    if not 0 <= target <= 1:
        raise ValueError("target 需要在 0 至 1 之间")
    ordered = sorted(enumerate(data), key=lambda pair: -pair[1][1])
    if any(not isfinite(n) or n < 0 for _, (_, n) in ordered):
        raise ValueError("频数需要非负有限数值")
    labels = [key for _, (key, _) in ordered]
    freq = [n for _, (_, n) in ordered]
    total = sum(freq)
    cumulative = (np.cumsum(freq) * (100./total)).tolist() if total else [None]*len(freq)
    source = [i for i, _ in ordered]
    first = next((i for i, n in enumerate(cumulative) if n is not None and n >= target*100), None)
    bar = dict(type="bar", name=names[0], data=freq, sourceIndices=source)
    line = dict(type="line", name=names[1], data=cumulative, sourceIndices=source,
                lineStyle=dict(line_style or {}), firstCrossing=first)
    if dual_axis:
        if total:
            cumulative[-1] = 100.
        line.update(yAxisIndex=1, showSymbol=True, unit="%",
                    markPoint=dict(data=[dict(type="firstAtLeast", value=target*100)]),
                    markLine=dict(data=[dict(yAxis=target*100)], lineStyle=dict(type="dashed")))
        # 稳定排序后的两列须同帧刷新，避免曲线对应上一批频数。
        line["frameGroup"] = bar["frameGroup"] = "pareto"
        return _option([bar, line], labels, preset="report",
                       yAxis=[dict(min=0), dict(min=0, max=100, name="%", position="right")])
    series = [line]
    if first is not None:
        series.append(dict(type="scatter", symbolSize=10, data=[[first, cumulative[first]]],
                           name=labels[first], sourceIndices=[source[first]]))
    return (_option([bar], labels, preset="report"),
            _option(series, labels, yAxis={"min": 0, "max": 100, "name": "%"},
                    markLine={"data": [{"yAxis": 100*target}], "lineStyle": {"type": "dashed"}}))


def progress_ring(items, *, start_angle=0, width=12., gap=3.):
    """展开为同心环。实际值不截断，零目标保留为未定义。宽度和间距是半径百分比。"""
    if width <= 0 or gap < 0 or len(items)*(width+gap)-gap > 100:
        raise ValueError("圆环总宽超出可用半径")
    rings = []
    for i, row in enumerate(items):
        value, target = row["value"], row["target"]
        if not all(map(isfinite, (value, target))) or min(value, target) < 0:
            raise ValueError("进度和目标需要非负有限数值")
        ratio = value/target if target else None
        ratio_drawn = min(1., ratio or 0.)
        radius = 100-i*(width+gap)
        progress = dict(value=value,target=target,ratio=ratio,index=i)
        rings.append(dict(type="pie", name=row["name"], startAngle=start_angle,
                          radius=[f"{radius-width}%", f"{radius}%"], label={"show": False},
                          data=[dict(value=ratio_drawn,progress=progress),
                                dict(value=1.-ratio_drawn,progress=progress)],
                          progress=progress,progressFrame=True))
    return _option(rings, preset="report", tooltip={"trigger": "item"})


def check_progress(series):
    """进度和两个可见扇区必须来自同一版原值，零目标不生成虚假的百分数。"""
    data = series["data"]
    if not isinstance(data,(tuple,list)) or len(data)!=2 or not all(isinstance(d,dict) for d in data):
        raise ValueError("圆环需要两个扇区")
    info = data[0].get("progress")
    if not isinstance(info,dict) or info!=data[1].get("progress"):
        raise ValueError("两个扇区的实绩和目标不一致")
    actual, target = info.get("value"), info.get("target")
    if not all(map(isfinite,(actual,target))) or min(actual,target)<0:
        raise ValueError("实绩或目标无效")
    ratio = actual / target if target else None
    fill = min(1.,ratio or 0.)
    if (info.get("ratio")!=ratio or [d.get("value") for d in data]!=[fill,1.-fill]
            or "ratio" not in info):
        raise ValueError("实绩、目标和进度不一致")


def control_chart(data, *, center, low, high, names, line_style=None, symbol_size=9):
    """只比较宿主提供的上下界，不估计统计参数。单值和随时间变化的限值均可。"""
    n = len(data)
    c, a, b = [np.broadcast_to(np.asarray(v, dtype=float), (n,)) for v in (center, low, high)]
    if (a > c).any() or (c > b).any() or not np.isfinite([a, b, c]).all():
        raise ValueError("控制上下界与中心线不一致")
    actual, limits, outliers, source = [], [[], [], []], [], []
    for i, row in enumerate(data):
        x, y = parse_data_point(row, i)
        actual.append([x, y])
        for target, column in zip(limits, (c, a, b)):
            target.append([x, float(column[i])])
        if y is not None and not a[i] <= y <= b[i]:
            outliers.append([x, y])
            source.append(i)
    series = [{"type": "line", "data": actual, "name": names[0], "lineStyle": dict(line_style or {})}]
    for i, values in enumerate(limits):
        series.append(dict(type="line", data=values, name=names[i+1], showSymbol=False,
                           lineStyle={"type": "dashed" if i else "solid", "width": 1.}))
    series.append(dict(type="scatter", data=outliers, name=names[4], symbolSize=symbol_size,
                       sourceIndices=source))
    return _option(series, preset="monitor")


def filled_contour(data, levels, *, name="", colors=None, color_scale=None, **style):
    """使用单一系列生成填色和边界，颜色与阈值可独立更新。"""
    scale = dict(color_scale or {}, type="piecewise")
    if colors is not None:
        scale["colors"] = list(colors)
    return _option([dict(type="contour", data=data, name=name, levels=levels,
                         filled=True, colorScale=scale, **style)])


def field_overlay(scalar, vector, levels, *, names, scalar_style=None, contour_style=None,
                  vector_style=None, group="overlay"):
    """叠加同域标量、等值线和固定箭长的方向。只需给两个源提交同一帧。"""
    z, lines, uv = names
    if not all(isinstance(n, str) and n for n in names) or len(set(names)) != 3:
        raise ValueError("图层需要不同的非空名称")
    common = dict(frameGroup=group, alignedField=True)
    return _option([
        {**(scalar_style or {}), "type": "scalarField", "name": z, "data": scalar, **common},
        {"opacity": .8, **(contour_style or {}), "type": "contour", "name": lines,
         "fieldRef": z, "levels": levels, "frameGroup": group},
        {"equalLength": True, "colorBy": "series", **(vector_style or {}),
         "type": "vectorField", "name": uv, "data": vector, **common},
    ], preset="monitor")


def slope_field(samples, solutions=(), *, initial=(), length=16., density=24., name="", names=None):
    """方向场与宿主的解曲线。NaN 使方向缺失，无穷斜率表示垂直切线。"""
    a = np.asarray(samples, dtype=float)
    if not a.size:
        a = np.empty((0, 3))
    if a.ndim != 2 or a.shape[1] != 3:
        raise ValueError("斜率需要 [x,y,dy/dx]")
    slope = a[:, 2]
    vectors = np.column_stack((a[:, :2], np.where(np.isinf(slope), 0., 1.),
                               np.where(np.isinf(slope), np.sign(slope), slope)))
    group = "slope"
    series = [dict(type="vectorField", name=name, data=vectors, length=length, density=density,
                   equalLength=True, showHead=False, colorBy="series", frameGroup=group)]
    for i, path in enumerate(solutions):
        series.append(dict(type="line", data=path, name=names[i] if names else str(i+1),
                           lineStyle={"type": "solid"}, showSymbol=False, frameGroup=group))
    if len(initial):
        series.append(dict(type="scatter", data=initial, symbolSize=8, frameGroup=group))
    return _option(series, preset="analysis")


def field_slice(data, *, path=None, step=None, parent=None, **kwargs):
    """创建可交互的双图剖面。返回的 QWidget 支持 set_data、set_path 和 patch_data。"""
    from .field_slice import FieldSliceWidget
    widget = FieldSliceWidget(parent, **kwargs)
    widget.set_data(data, path=path, step=step)
    return widget


def lic(data, *, name="", seed=0, radius=8, kernel="hann", step=.8, contrast=2.2,
        arrows=True, density=54., **style):
    """双向卷积只表达走向。用箭头表示流动正方向，速度映射到色标。"""
    options = dict(seed=seed, radius=radius, step=step, kernel=kernel, contrast=contrast, arrows=arrows)
    return _option([{"equalLength": True, "colorBy": "series", "length": 20., **style,
                     "name": name, "type": "vectorField", "data": data, "density": density,
                     "lic": options}], preset="monitor")


def qq_plot(pairs, *, name="", reference=(1.,0.), reference_name="", tail_symbol="diamond",
            tails=(.05,.95), probabilities=None, line_style=None, symbol_size=7.):
    """两列为宿主按同一概率配对的分位数。默认概率为 (i+.5)/n。"""
    slope,intercept = reference
    if not all(map(isfinite,reference)) or not 0 <= tails[0] <= tails[1] <= 1:
        raise ValueError("参考线或尾部概率配置无效")
    if probabilities is None:
        probabilities = [(i+.5)/len(pairs) for i in range(len(pairs))]
    if len(probabilities) != len(pairs):
        raise ValueError("概率和分位数数量不一致")
    dots, indices, previous = [], [], None
    for i,((x,y),p) in enumerate(zip(pairs,probabilities)):
        if x is None or y is None or not isfinite(x) or not isfinite(y):
            continue
        if not 0 <= p <= 1 or previous is not None and (p<=previous[0] or x<previous[1] or y<previous[2]):
            raise ValueError(f"分位数或概率乱序，索引 {i}")
        previous = p,x,y
        dots.append(dict(value=[x,y], rawValue=[x,y], symbol=tail_symbol if p<=tails[0] or p>=tails[1]
                         else "circle", details=dict(probability=p, difference=y-(slope*x+intercept))))
        indices.append(i)
    line = [[x,slope*x+intercept] for x in (dots[0]["value"][0],dots[-1]["value"][0])] if dots else []
    return _option([dict(type="line", data=line, name=reference_name, showSymbol=False,
                         lineStyle={"type":"dashed", **(line_style or {})}, frameGroup="qq"),
                    dict(type="scatter", chartMode="samples", data=dots, name=name,
                         symbolSize=symbol_size, sourceIndices=indices, frameGroup="qq")],
                   tooltip={"trigger":"item"})


def bland_altman(pairs, *, center, limits, name="", labels=("", "", ""),
                 outlier_symbol="diamond", symbol_size=8., accent_color=None):
    """第一列减第二列。中心和界限由宿主给出，不假设抽样或误差分布。"""
    low,high = limits
    if not all(map(isfinite,(center,low,high))) or not low <= center <= high or len(labels)!=3:
        raise ValueError("中心与上下界需要有序，标签需要三个")
    dots,indices,missing = [],[],[]
    for i,(a,b) in enumerate(pairs):
        if a is None or b is None or not isfinite(a) or not isfinite(b):
            missing.append(i)
            continue
        mean,delta = (a+b)/2,a-b
        outlier = not low <= delta <= high
        dots.append(dict(value=[mean,delta],rawValue=[a,b],accent=outlier,
                         symbol=outlier_symbol if outlier else "circle",
                         details=dict(pair=[a,b],difference=delta,outlier=outlier)))
        indices.append(i)
    levels = (low,center,high)
    marks = [dict(name=str(label),yAxis=y) for label,y in zip(labels,levels)]
    ys = [*levels,*(d["value"][1] for d in dots)]
    pad = (max(ys)-min(ys))*.1 or 1.
    return _option([dict(type="scatter",chartMode="samples",name=name,data=dots,sourceIndices=indices,
                         symbolSize=symbol_size,accentColor=accent_color,markLine={"data":marks})],
                   missingPairs=missing,tooltip={"trigger":"item"},yAxis={"min":min(ys)-pad,"max":max(ys)+pad})


def correlation(variables, cells, *, name="", precision=2, colors=None, **style):
    """接收按同一变量顺序计算的系数。未配对、常量或样本不足的值可用 None 表示。"""
    variables = list(variables)
    if len(set(variables)) != len(variables):
        raise ValueError("变量名需要唯一")
    scale = {"type":"diverging","min":-1,"max":1,"center":0}
    if colors is not None:
        scale["colors"] = list(colors)
    series = dict(type="heatmap", chartMode="correlation",data=cells,variables=variables, name=name,
                  colorScale=scale,precision=precision,**style)
    axis = {"type":"category","data":variables}
    return _option([series],variables,yAxis=axis,tooltip={"trigger":"item"},legend={"show":False})


def raincloud(groups, *, names, max_width=120., box_width=14., jitter=.18,
              seed=0, box_offset=0., symbol_size=5., density_style=None):
    """每组传入 name、samples、density 以及由相同窗口计算的五数概括 box。"""
    if not 0 <= jitter <= .3 or not -.3 <= box_offset <= .3 or box_width<=0 or len(names)!=3:
        raise ValueError("箱体位置、点列宽度、系列名数量或箱宽无效")
    rng = np.random.default_rng(seed)
    cats, violins, boxes, dots = [],[],[],[]
    for i, group in enumerate(groups):
        label,box = group["name"],group["box"]
        if len(box)!=5 or not np.isfinite(box).all() or (np.diff(box)<0).any():
            raise ValueError(f"groups[{i}] 五数概括需要递增")
        cats.append(str(label))
        violins.append(dict(name=label,density=group["density"]))
        boxes.append(list(box))
        for j,y in enumerate(group["samples"]):
            if y is None or not isfinite(y):
                continue
            offset = .14+rng.random()*jitter
            dots.append(dict(value=[i,y],offset=offset,rawValue=y,
                             details=dict(group=label,sampleIndex=j)))
    common = dict(frameGroup="rain")
    return _option([dict(type="violin", name=names[0],data=violins,side="left",maxWidth=max_width,
                         areaStyle=density_style or {}, **common),
                    dict(type="boxplot", name=names[1],data=boxes,barWidth=box_width,
                         bandOffset=box_offset,**common),
                    dict(type="scatter", chartMode="samples",name=names[2],data=dots,
                         symbolSize=symbol_size,**common)], cats, tooltip={"trigger":"item"})


def filled_area(data, *, categories=None, name="", baseline=0., area_style=None, line_style=None):
    """每个连续段分别闭合到同一数值基线。"""
    layer = dict(type="line",chartMode="profile",data=data,name=name,baseline=baseline,
                 areaStyle=area_style or {},lineStyle=line_style or {},showSymbol=False)
    return _option([layer],categories)


def ecdf(samples, *, name="", guides=(), line_style=None, error=None):
    """精确右连续经验分布，重复值只跳一次。可附宿主提供的分位参考线。"""
    good = sorted((value,i) for i,value in enumerate(samples) if value is not None and isfinite(value))
    dots,indices = [],[]
    i = 0
    while i < len(good):
        j = i+1
        x = good[i][0]
        while j < len(good) and good[j][0] == x:
            j += 1
        src = [ix for _,ix in good[i:j]]
        meta = {"count":j-i,"cumulativeCount":j,"sourceIndices":src,"total":len(good),
                "sourceIndex":src[0]}
        if error is not None:
            meta["error"] = error
        if i==0:
            dots.append(dict(value=[x,0.],rawValue=x,details={"total":len(good),"sourceIndex":src[0]}))
            indices.append(src[0])
        dots.append(dict(value=[x,j/len(good)],rawValue=x,details=meta))
        indices.append(src[0])
        i = j
    marks = []
    for threshold in guides:
        marks.append(dict(xAxis=threshold))
    layer = dict(type="line",chartMode="profile",name=name,step="end",cumulative=True,
                 data=dots,sourceIndices=indices,lineStyle=line_style or {},markLine={"data":marks})
    return _option([layer],yAxis={"min":0.,"max":1.},tooltip={"trigger":"item"})


def depth_book(bids, asks, *, names, colors=(None,None), opacity=.25, spread=True):
    """从最优报价向外累计，再转为横轴正序。零删除，重复价采用最后一条。"""
    from .quotes import levels
    series, best = [],[]
    if len(names)!=2 or len(colors)!=2:
        raise ValueError("买卖两侧各需要一个名称和颜色")
    for i, source in enumerate((bids,asks)):
        ordered = sorted(levels(source).items(),reverse=not i)
        best.append(ordered[0][0] if ordered else None)
        total, data, ids = 0.,[],[]
        for price,(index,quantity) in ordered:
            total += quantity
            ids.append(index)
            data.append(dict(value=[price,total],rawValue=[price,quantity],
                             details=dict(quantity=quantity,side=i,total=total)))
        if not i:
            data.reverse()
            ids.reverse()
        series.append(dict(type="line",chartMode="profile",data=data,name=names[i],sourceIndices=ids,
                           lineStyle={"type":"solid"},step="end" if i else "start",
                           areaStyle={"opacity":opacity},baseline=0.,frameGroup="book",color=colors[i]))
    delta = best[1]-best[0] if None not in best else None
    if delta is not None and spread:
        series[0]["markLine"]={"data":[{"xAxis":(best[1]+best[0])/2,"name":f"Δ {delta:g}"}]}
    return _option(series,preset="monitor",spread=delta,tooltip={"trigger":"item"})


def ohlc_bar(categories, candles, *, name="", tick_length=9., wick_width=1.5, color_up=None,
             color_down=None, **style):
    """每行按开、收、低、高排序。空档不改变之后的数据下标。"""
    if len(categories)!=len(candles):
        raise ValueError("四价和日期行数不相等")
    layer = dict(type="candlestick",chartMode="ohlc",data=candles,name=name,tickLength=tick_length,
                 wickWidth=wick_width,colorUp=color_up,colorDown=color_down,**style)
    return _option([layer],categories,preset="monitor")


def price_volume(categories, candles, volume, *, names, color_up=None, color_down=None,
                 hollow=False, body_width=20., min_band_width=3.):
    """生成上下两份配置。使用 LinkedCharts 可同步可视窗口和游标。"""
    from .quotes import ohlc
    if len(candles)!=len(volume) or len(names)!=2:
        raise ValueError("需要两份等长量价记录与两个名称")
    top = ohlc_bar(categories,candles,name=names[0],color_up=color_up,color_down=color_down,
                   ticks=False,hollow=hollow,bodyWidth=body_width,minBandWidth=min_band_width)
    price = {i:b>=a for i,a,b,low,high in ohlc(candles)}
    bars = []
    for i,v in enumerate(volume):
        if (v is None) != (i not in price) or v is not None and (not isfinite(v) or v<0):
            raise ValueError(f"第 {i} 行成交量与价格未对齐")
        if v is None:
            bars.append(None)
        else:
            row = candles[i]
            a,b = (row["value"] if isinstance(row,dict) else row)[:2]
            bars.append(dict(value=v,up=price[i],open=a,close=b))
    bottom = _option([dict(type="bar",chartMode="volume",data=bars,name=names[1],
                           colorUp=color_up,colorDown=color_down,
                           minBandWidth=min_band_width)],categories,preset="monitor")
    for cfg in (top,bottom):
        cfg.update(grid={"left":76,"right":24}, legend={"show":False})
    return top,bottom


def linked_charts(top, bottom, *, ratio=(3,1), parent=None):
    """由两份普通配置创建共享范围与游标的双图。"""
    from .linked import LinkedCharts
    widget = LinkedCharts(parent, ratio=ratio)
    widget.set_options(top,bottom)
    return widget


def bode(samples, *, names, cutoff=None, unwrap=True, frequency_unit="Hz", magnitude_unit="dB",
         phase_unit="°", limits=None):
    """输入为频率、幅度、角度。幅度值由宿主按所声明单位给定。每个连续段单独展开。"""
    from math import pi
    if phase_unit not in ("°","rad") or len(names)!=2:
        raise ValueError("需要两项图名及 ° 或 rad 相位单位")
    period = 2*pi if phase_unit=="rad" else 360.
    top,bottom,indices,skipped = [],[],[],[]
    previous = previous_x = None
    for i,(x,a,b) in enumerate(samples):
        if x is None or not isfinite(x) or x<=0:
            skipped.append(i)
            previous = None
            continue
        if previous_x is not None and x<previous_x:
            raise ValueError("扫频序列需要按频率递增")
        if a is None or b is None or not (isfinite(a) and isfinite(b)):
            top.append([x,None])
            bottom.append([x,None])
            previous = None
        else:
            angle = b if not unwrap or previous is None else b+round((previous-b)/period)*period
            top.append(dict(value=[x,a],rawValue=[x,a,b],details=dict(frequency=x,phase=angle)))
            bottom.append(dict(value=[x,angle],rawValue=[x,a,b],details=dict(frequency=x,magnitude=a)))
            previous = angle
        previous_x = x
        indices.append(i)
    if limits is not None:
        lo,hi = limits
    else:
        lo,hi = (samples[indices[0]][0],samples[indices[-1]][0]) if indices else (1.,10.)
        if hi==lo:
            lo,hi = lo/2,hi*2
    if not 0 < lo < hi or not isfinite(hi):
        raise ValueError("正频率范围无效")
    marks = []
    if cutoff is not None:
        if not isfinite(cutoff) or cutoff<=0:
            raise ValueError("截止频率需要正数")
        marks.append({"xAxis":cutoff})
    result = []
    for data,name,unit in zip((top,bottom),names,(magnitude_unit,phase_unit)):
        s = dict(type="line",chartMode="profile",name=name,data=data,sourceIndices=indices,
                 unit=unit,markLine={"data":marks},orderedPath=True)
        result.append(_option([s], xAxis={"type":"value","scale":"log","min":lo,"max":hi,"name":frequency_unit,"unit":frequency_unit},
                              yAxis={"name":unit},grid={"left":76,"right":24}, skipped=skipped,
                              phaseUnwrapped=bool(unwrap), legend={"show":False}))
    return tuple(result)


def wind_rose(directions, frequencies, *, calm=0., gap=.12, maximum=None, colors=None):
    """频率按风速档映射到方向数组。静风原值单列，不折入任一方向。"""
    directions = list(directions)
    if not isfinite(calm) or calm<0:
        raise ValueError("静风频率需要非负有限数值")
    if len(directions)<3 or len(set(directions))!=len(directions):
        raise ValueError("至少需要三个不同的方向")
    totals = np.zeros(len(directions))
    series = []
    for name,values in frequencies.items():
        f = np.asarray(values,float)
        if f.shape!=totals.shape or not np.isfinite(f).all() or (f<0).any():
            raise ValueError("各档都应提供与风向等长的非负频率")
        totals += f
        series.append(dict(name=name,type="bar",chartMode="rose",coordinateSystem="polar",
                           frameGroup="wind",data=f.tolist(),gap=gap,calm=calm,
                           color=(colors or {}).get(name)))
    if maximum is None:
        from .axes import nice_ticks
        maximum = nice_ticks(0.,max(totals) or 1.)[1]
    if maximum<=0 or maximum<max(totals) or not isfinite(maximum):
        raise ValueError("径向量程不足")
    return _option(series,polar={"shape":"circle"},angleAxis={"type":"category","data":directions},
                   radiusAxis={"type":"value","min":0.,"max":maximum},
                   calm=calm,total=float(totals.sum()+calm),tooltip={"trigger":"item"})


def nyquist(samples, *, name="", critical=(-1.,0.), critical_name="", arrow_interval=88.,
            conjugate=False, line_style=None, aspect=1.):
    """频率、实部、虚部按扫频顺序传入。只有显式指定共轭分支时才镜像。"""
    if not isfinite(aspect) or aspect<=0:
        raise ValueError("aspect 需要为正")
    data = []
    for i,(f,x,y) in enumerate(samples):
        if f is None or x is None or y is None or not all(map(isfinite,(f,x,y))):
            data.append(None)
            continue
        data.append(dict(value=[x,y], rawValue=[f,x,y],details=dict(frequency=f)))
    layers = [dict(type="line", chartMode="profile",name=name,data=data,orderedPath=True,
                   direction=True,arrowInterval=arrow_interval,lineStyle=line_style or {})]
    if conjugate:
        mirrored = [None if item is None else dict(value=[item["value"][0],-item["value"][1]],
                    rawValue=item["rawValue"],details=dict(frequency=-item["details"]["frequency"],
                    conjugate=True)) for item in reversed(data)]
        layers.append(dict(type="line",chartMode="profile",name=name,data=mirrored,orderedPath=True,
                           lineStyle={"type":"dashed",**(line_style or {})},direction=True,
                           arrowInterval=arrow_interval,sourceIndices=list(reversed(range(len(data))))))
    if critical is not None:
        layers.append(dict(type="scatter",chartMode="samples",name=critical_name,symbol="cross",
                           data=[dict(value=list(critical),accent=True)],symbolSize=13.))
    return _option(layers,grid={"aspect":aspect},tooltip={"trigger":"item"})


def phase_portrait(samples, *, name="", tail=None, until=None, arrow_interval=88., origin=True,
                   line_style=None, gap=None):
    """输入按时间排序的 [t,x,y]。按物理时刻截取回放段，保留原行索引。"""
    if tail is not None and (not isinstance(tail,int) or tail<1):
        raise ValueError("tail 需要正整数")
    if gap is not None and (not isfinite(gap) or gap<=0):
        raise ValueError("gap 需要正数")
    data,ids = [],[]
    prev = None
    for i,(time,x,y) in enumerate(samples):
        if not isfinite(time) or prev is not None and time<prev:
            raise ValueError("时间需要单调不减")
        if until is not None and time>until:
            break
        if x is None or y is None or not all(map(isfinite,(x,y))):
            data.append(None)
        else:
            pause = gap is not None and prev is not None and time-prev>gap
            data.append(dict(value=[x,y],rawValue=[time,x,y],breakBefore=pause,details=dict(time=time)))
        ids.append(i)
        prev = time
    if tail is not None:
        data,ids = data[-tail:],ids[-tail:]
    layer = dict(type="line",chartMode="profile",name=name,data=data,orderedPath=True,
                 direction=True,arrowInterval=arrow_interval,lineStyle=line_style or {},
                 endpoints=True, sourceIndices=ids)
    if origin:
        layer["markLine"]={"data":[dict(xAxis=0),dict(yAxis=0)]}
    return _option([layer],tooltip={"trigger":"item"})


def stem(samples, *, name="", baseline=0., interval=1., symbol="circle", size=7.,
         width=1.5, color=None, show_gaps=True, keyboard=True):
    """保留连续采样序号的缺口。键盘逐条读取有效样本，数据可按帧同步替换。"""
    if not isfinite(interval) or interval<=0:
        raise ValueError("interval 需要正数")
    data,ids = [],[]
    for i,row in enumerate(samples):
        x,y = parse_data_point(row,i)
        if y is not None:
            data.append([x,y])
            ids.append(i)
    common = dict(name=name, data=data, sourceIndices=ids, frameGroup="samples", color=color)
    return _option([dict(type="lines",chartMode="stems",baseline=baseline,interval=interval,
                         showGaps=show_gaps,lineStyle={"width":width},**common),
                    dict(type="scatter",chartMode="samples",symbol=symbol,symbolSize=size,**common)],
                   keyboardNavigation=bool(keyboard), legend={"show":False},tooltip={"trigger":"item"})


def ternary(samples, *, vertices, name="", total=100., tolerance=1.e-6, divisions=5,
            highlight=None, **style):
    """三元相图。无效分量按原始下标单列，不归一化修正错误记录。"""
    from .projections import composition
    rejected = [i for i,row in enumerate(samples)
                if composition(row["value"] if isinstance(row,dict) else row,total,tolerance) is None]
    layer = dict(type="scatter",chartMode="ternary",coordinateSystem="ternary",name=name,data=samples,
                 vertices=list(vertices),total=total,tolerance=tolerance,divisions=divisions,
                 highlight=highlight,**style)
    return _option([layer],legend={"show":False},tooltip={"trigger":"item"},rejected=rejected)


def smith(samples, *, reference, name="", highlight=None, frequency_unit="Hz", **style):
    """每行为 [频率,电阻,电抗] 或 [频率,复阻抗]。缺测和圆盘外负载中断曲线。"""
    layer = dict(type="line",chartMode="smith",coordinateSystem="smith",data=samples,
                 reference=reference,name=name,highlight=highlight,frequencyUnit=frequency_unit,**style)
    return _option([layer],legend={"show":False},tooltip={"trigger":"item"})
