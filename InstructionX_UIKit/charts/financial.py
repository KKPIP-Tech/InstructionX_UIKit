# -*- coding: utf-8 -*-
"""量价图的同轴分箱。区间采用源下标左闭右开，空档两侧分别汇总。"""

from math import ceil, floor, fsum

from PySide6.QtCore import QPointF, QRectF

from ..theme import T
from .primitives import ink, rectangle
from .quote_columns import QuoteRows


def _window(c,n):
    axis = c.x_axis
    if axis.type=="category":
        start = axis.window_offset()
        count = axis._band_count() or n
        stop = start+count
    else:
        lo,hi = sorted((axis.vmin,axis.vmax))
        start,stop = ceil(lo),floor(hi)+1
        count = stop-start
    return max(0,start),min(n,stop),max(1,count)


def _valid(row,quantity):
    if row is None:
        return False
    if quantity:
        return True
    values = row.get("value") if isinstance(row,dict) else row
    return values is not None and len(values)>=4 and values[0] is not None


def _prices(row):
    return row["value"] if isinstance(row,dict) else row


def groups(r,c,*,quantity=False):
    """将可见交易时段分为有限列，跳过明确停盘行。价格和成交量都使用相同分界。"""
    data = r.data_view()
    begin,end,count = _window(c,len(data))
    plot = c.plot
    cell = plot.width()/count
    columns = max(1,int(plot.width()/r.opt.get("minBandWidth",3.)))
    n = end-begin
    if n<=0:
        return
    columns = min(n,columns)
    if isinstance(data,QuoteRows) and data.ready and data.native and data.quantity==quantity:
        yield from _revised_groups(data,begin,end,columns,c,cell,r)
        return
    r._quote_view = None
    for k in range(columns):
        a = begin+(k*n+columns-1)//columns
        b = begin+((k+1)*n+columns-1)//columns
        while a<b:
            if not _valid(data[a],quantity):
                a += 1
                continue
            start = a
            while a<b and _valid(data[a],quantity):
                a += 1
            left = c.x_axis.map(start,plot.left(),plot.right())
            right = c.x_axis.map(a-1,plot.left(),plot.right())
            part = dict(index=start,end=a,cx=(left+right)*.5,band=abs(right-left)+cell)
            if quantity:
                first,last = data[start],data[a-1]
                if "open" in first and "close" in last:
                    up = last["close"]>=first["open"]
                else:
                    up = last["up"]
                part.update(up=up,value=fsum(data[j]["value"] for j in range(start,a)))
            else:
                first,last = _prices(data[start]),_prices(data[a-1])
                lo = min(_prices(data[j])[2] for j in range(start,a))
                hi = max(_prices(data[j])[3] for j in range(start,a))
                part.update(value=[first[0],last[1],lo,hi],up=last[1]>=first[0])
            yield part


def _revised_groups(data,begin,end,columns,c,cell,r):
    """相同投影与分箱只重算修订涉及的列。跳过中间帧或停盘边界改变时重建。"""
    import numpy as np
    edges,active = data.intervals(begin,end,columns)
    starts,ends = edges[:-1][active],edges[1:][active]
    x,plot = c.x_axis,c.plot
    left,right = plot.left(),plot.right()
    if x.type=="category" and x._band_count():
        origin = x.window_offset()
        step = (right-left)/x._band_count()
    else:
        step = None
    key = (begin,end,columns,cell,step,left,right,x.window_offset(),data.quantity)
    # 仅保存一版的标记、列边界和值，避免旧行或历史版本串联。
    old = getattr(r,"_quote_view",None)
    first_col,last_col = 0,len(starts)
    rows = []
    if (step is not None and old is not None and old[0]==key
            and np.array_equal(starts,old[2]) and np.array_equal(ends,old[3])):
        if old[1] is data.token:
            yield from old[4]
            return
        if old[1] is data.predecessor:
            first_col = int(ends.searchsorted(data.start,side="right"))
            last_col = int(starts.searchsorted(data.end,side="left"))
            rows.extend(old[4][:first_col])
    if not data.quantity and first_col<last_col:
        if last_col-first_col <= 8:
            lows = [float(data.low[a:b].min()) for a,b in zip(starts[first_col:last_col],ends[first_col:last_col])]
            highs = [float(data.high[a:b].max()) for a,b in zip(starts[first_col:last_col],ends[first_col:last_col])]
        else:
            offsets = edges[:-1]-begin
            lows = np.minimum.reduceat(data.low[begin:end],offsets)[active][first_col:last_col].tolist()
            highs = np.maximum.reduceat(data.high[begin:end],offsets)[active][first_col:last_col].tolist()
    for k,(a,b) in enumerate(zip(starts[first_col:last_col].tolist(),ends[first_col:last_col].tolist())):
        if step is None:
            x1,x2 = x.map(a,left,right),x.map(b-1,left,right)
        else:
            x1,x2 = left+step*(a-origin+.5),left+step*(b-origin-.5)
        first,last = data[a],data[b-1]
        if data.quantity:
            up = (last["close"]>=first["open"] if "open" in first and "close" in last
                  else last["up"])
            value = fsum(data.low[a:b].tolist())
        else:
            opening,closing = _prices(first)[0],_prices(last)[1]
            up,value = closing>=opening,[opening,closing,lows[k],highs[k]]
        rows.append(dict(index=a,end=b,cx=(x1+x2)*.5,band=abs(x2-x1)+cell,up=up,value=value))
    if last_col < len(starts):
        rows.extend(old[4][last_col:])
    r._quote_view = (key,data.token,starts,ends,rows)
    yield from rows


def make_info(r, c, part, i=None):
    """鼠标指向聚合实体时返回整段，轴游标指定原始时刻时仍返回该行原值。"""
    a,b = part["index"],part["end"]
    x,values = part["cx"],part["value"]
    if isinstance(values,list):
        values = list(values)
    quantity = r.opt.get("chartMode")=="volume"
    up = part["up"]
    if i is not None:
        if not a<=i<b:
            return None
        a,b = i,i+1
        item = r.data_view()[i]
        if quantity:
            values,up = item["value"],item["up"]
        else:
            values = list(_prices(item))
            up = values[1]>=values[0]
        x = c.x_axis.map(i,c.plot.left(),c.plot.right())
    y = c.y_axis.map(values if quantity else values[1],c.plot.bottom(),c.plot.top())
    labels = c.x_axis._all_categories
    label = labels[a] if a<len(labels) else a
    last = labels[b-1] if b<=len(labels) else b-1
    return dict(series=r.name,name=str(label) if b==a+1 else f"{label} – {last}",
                x=a,time=label,up=up,dataIndex=a,index=a,sourceRange=(a,b),count=b-a,
                value=values,rawValue=values,aggregated=b>a+1,pos=QPointF(x,y))


def lookup(r,index):
    from bisect import bisect_right
    i = r._full_index(index)
    groups = getattr(r,"_quote_groups",())
    if not groups or not isinstance(i,int):
        return None
    j = bisect_right(groups,i,key=lambda group:group["index"])-1
    if j>=0:
        return make_info(r,r.chart.coord_for(r.opt),groups[j],i)


def candle(g,c,part,opt,t,*,ticks=False):
    x,band = part["cx"],part["band"]
    a,b,low,high = part["value"]
    if t<1:
        old = part.get("prev") or [a]*4
        a,b,low,high = (base+(v-base)*t for base,v in zip(old,(a,b,low,high)))
    up = b>=a
    style = opt.get("itemStyle") or {}
    color = ink(opt.get("colorUp" if up else "colorDown"),
                T("color.danger" if up else "color.success"),style.get("opacity",1.))
    border = ink(style.get("borderColor"),color)
    wick = opt.get("wickWidth",1.2)
    yo,yc,yl,yh = [c.y_axis.map(v,g.plot.bottom(),g.plot.top()) for v in (a,b,low,high)]
    if ticks:
        width = min(opt.get("tickLength",9.),band*.42)
        g.line([QPointF(x,yh),QPointF(x,yl)],color,wick)
        g.line([QPointF(x-width,yo),QPointF(x,yo)],color,wick)
        g.line([QPointF(x,yc),QPointF(x+width,yc)],color,wick)
    else:
        width = part["w"]*.5
        y0,y1 = min(yo,yc),max(yo,yc)
        # 上下影线样式与数据的高低价绑定，倒置纵轴时仍保持各自宽度。
        upper,lower = (y0,y1) if yh<=yl else (y1,y0)
        if upper!=yh:
            g.line([QPointF(x,yh),QPointF(x,upper)],border,opt.get("upperWickWidth",wick))
        if yl!=lower:
            g.line([QPointF(x,lower),QPointF(x,yl)],border,opt.get("lowerWickWidth",wick))
        hollow = opt.get("hollow",False)
        empty = hollow=="both" or up and hollow in (True,"up") or not up and hollow=="down"
        stroke = style.get("borderWidth",1.)
        if y1-y0<1:
            g.line([QPointF(x-width,y0),QPointF(x+width,y0)],border,max(1.,stroke))
        else:
            g.box(QRectF(x-width,y0,2.*width,y1-y0),None if empty else color,border,stroke)
    return QRectF(x-max(.5,width),min(yh,yl)-2,max(1.,2.*width),abs(yl-yh)+4.)


def layout_candles(r,c):
    from .series_cartesian import _datum_list
    r._quote_groups = list(groups(r,c))
    for part in r._quote_groups:
        a = part["index"]
        band = part["band"]
        width = min(band*.9, r.opt["barWidth"]) if r.opt.get("barWidth") else min(24.,band*.6)
        previous = None
        if isinstance(r.prev_data,list) and part["end"]==a+1 and a<len(r.prev_data):
            previous = _datum_list(r.prev_data[a])
            if previous is not None and len(previous)!=4:
                previous = None
        o,close,low,high = part["value"]
        part.update(w=width,prev=previous,open=o,close=close,low=low,high=high,x=a)
        r._items.append(part)


def hit_candle(r,c,pos):
    """实体按实际宽度取值，影线只沿竖线拾取，避免把两侧空白当作 K 线。"""
    if not c.plot.contains(pos):
        return None
    from .series_cartesian import _axis_label
    styled = hasattr(r, "_quote_groups")
    wick = r.opt.get("wickWidth", 1.2) if styled else 1.2
    upper = r.opt.get("upperWickWidth", wick) if styled else wick
    lower = r.opt.get("lowerWickWidth", wick) if styled else wick
    best = score = None
    for part in reversed(r._items):
        dx = abs(pos.x() - part["cx"])
        half = part["w"] * .5
        if dx > max(half, upper*.5, lower*.5) + 3.:
            continue
        yo, yc, lo, hi = (c.y_axis.map(part[key], c.plot.bottom(), c.plot.top())
                          for key in ("open","close","low","high"))
        y = pos.y()
        if not min(hi,lo)-3. <= y <= max(hi,lo)+3.:
            continue
        edge = max(min(yo,yc)-y, y-max(yo,yc), 0.)
        body = max(dx-half,0.)**2 + edge**2
        width = upper if (y < min(yo, yc)) == (hi < lo) else lower
        shadow = max(dx-width*.5,0.)**2 if width > 0 else float("inf")
        gap = min(body,shadow)
        key = gap, dx
        if gap <= 9. and (score is None or key < score):
            best, score = part, key
    if best is None:
        return None
    if styled:
        return make_info(r,c,best)
    return {"name": _axis_label(c.x_axis, best["x"]),
            "value": [best["open"], best["close"], best["low"], best["high"]],
            "up": best["close"] >= best["open"], "series": r.name, "dataIndex": best["index"]}


def prepare_volume(chart, content):
    """先按共享横轴分列，再给每根成交量轴定范围。相同坐标中的折线也使用最终量程。"""
    sources = {}
    for r in chart._volume_series:
        r._prepared_amount = None
        coord = chart.coord_for(r.opt)
        if r.visible and coord is not None and not coord.y_axis._fixed_range():
            sources.setdefault(coord,[]).append(r)
    if not sources:
        return
    for c, volumes in sources.items():
        # 同轴叠加其他量时保留它们的范围，缩放回单行时不继承上一帧的汇总峰值。
        if getattr(c,"_amount_version",None) != c.data_extent_version:
            c._amount_version = c.data_extent_version
            c._amount_extent = c.y_axis.vmin,c.y_axis.vmax
        shared = any(r.visible and r not in volumes and chart.coord_for(r.opt) is c
                     for r in chart.series_renderers)
        c._amount_base = c._amount_extent if shared else (0.,0.)
    for pass_index in range(2):
        before = {}
        for c, volumes in sources.items():
            before[c] = QRectF(c.plot)
            low,high = c._amount_base
            for r in volumes:
                r._prepared_amount = list(groups(r,c,quantity=True))
                high = max(high,max((p["value"] for p in r._prepared_amount),default=0.))
            c.y_axis.set_extent(min(low,0.),high or 1.)
        if chart._panels is None or pass_index:
            break
        # 数量级变化可能需要多一位刻度。统一上下窗边界后仅在宽度改变时重新分列。
        chart._panels.layout(content)
        if all(c.plot==before[c] for c in sources):
            break


def quote_layer(r,g,*,quantity):
    c = r._coord
    ready = getattr(r,"_prepared_amount",None) if quantity else None
    r._quote_groups = ready if ready is not None else list(groups(r,c,quantity=quantity))
    if quantity:
        r._prepared_amount = None
    if len(r._quote_groups) >= 64:
        from .quote_batches import assemble
        assemble(r,g,quantity)
        return
    r._quote_batches = None
    build_rows(r,g,r._quote_groups,r._hits,quantity)


def build_rows(r,g,groups,hits,quantity,starts=None):
    c = r._coord
    for part in groups:
        if starts is not None:
            starts.append(len(g.items))
        x,band = part["cx"],part["band"]
        if quantity:
            y = c.y_axis.map(part["value"],g.plot.bottom(),g.plot.top())
            y0 = c.y_axis.map(0,g.plot.bottom(),g.plot.top())
            width = band*.65
            rect = QRectF(x-width*.5,min(y,y0),width,max(abs(y0-y),1.))
            color = ink(r.opt.get("colorUp" if part["up"] else "colorDown"),
                        T("color.danger" if part["up"] else "color.success"),.72)
            if part["value"]>0.:
                g.box(rect,color)
        else:
            part["w"] = min(r.opt.get("bodyWidth",20.),band*.65)
            rect = candle(g,c,part,r.opt,1.,ticks=r.opt.get("ticks",True))
        hits.append(rect if starts is not None else (rectangle(rect),make_info(r,c,part)))
