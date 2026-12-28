# -*- coding: utf-8 -*-
"""矢量场按当前物理比例布局。箭头的站点编号和分量始终来自同一个样点。"""

import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor

from .field_data import Field


def grid(data):
    if ((isinstance(data,dict) and "stations" not in data)
            or isinstance(data,np.ndarray) and data.ndim == 3):
        return Field.read(data,2)
    return None


def components(field,basis):
    u,v = (field.values[...,i].astype(float,copy=False) for i in (0,1))
    if basis=="grid":
        m = field.direction
        return u*m[0,0]+v*m[0,1],u*m[1,0]+v*m[1,1]
    return u,v


def strongest(cells,speed,indices,original=None):
    """用有界的屏幕列归并。极稀的格子或非常小的格宽避免按屏幕面积分配。"""
    if not len(indices):
        return indices
    values = speed[indices]
    maximum = float(cells.max())
    if maximum>min(1000000,4*len(indices)) or not np.all(np.isfinite(values)):
        labels = original[indices] if original is not None else indices
        order = np.lexsort((labels,-values,cells))
        return indices[order[np.r_[True,np.diff(cells[order])!=0]]]
    buckets = cells.astype(np.intp,copy=False)
    size = int(maximum)+1
    peak = np.full(size,-np.inf)
    np.maximum.at(peak,buckets,values)
    matches = values == peak[buckets]
    winners = indices[matches]
    keys = buckets[matches]
    # 倒序网格和相同强度需要回到数据原始顺序打破平局。
    if original is not None:
        order = np.lexsort((original[winners],keys))
        return winners[order[np.r_[True,np.diff(keys[order])!=0]]]
    first = np.full(size,len(speed),dtype=np.intp)
    np.minimum.at(first,keys,winners)
    return first[first!=len(speed)]


def _grouped_peaks(field, speed, cols, rows, on_x, on_y):
    """按各轴的连续段归并，平局按原始行、列顺序选择。只分配与可见网格成比例的数组。"""
    x = np.flatnonzero(on_x)
    y = np.flatnonzero(on_y)
    if not x.size or not y.size:
        return np.empty(0, dtype=np.intp)
    if x[-1] - x[0] + 1 != len(x) or y[-1] - y[0] + 1 != len(y):
        return None
    # 投影沿各轴单调。先切到可见矩形，按源数据的原始行列恢复同强度时的顺序。
    region = np.s_[y[0]:y[-1]+1, x[0]:x[-1]+1]
    if field.reversed_x:
        x = x[::-1]
    if field.reversed_y:
        y = y[::-1]
    dx = -1 if field.reversed_x else 1
    dy = -1 if field.reversed_y else 1
    cx, cy = cols[x], rows[y]
    ix = np.r_[0, np.flatnonzero(cx[1:] != cx[:-1]) + 1]
    iy = np.r_[0, np.flatnonzero(cy[1:] != cy[:-1]) + 1]
    # 分桶过稀时沿用普通路径。沿轴归并后的矩阵最多为原矩阵的四分之一。
    if 4 * len(ix) > len(x) or 4 * len(iy) > len(y):
        return None
    valid = field.valid[region][::dy, ::dx]
    data = speed[region][::dy, ::dx]
    if not valid.all():
        data = np.where(valid, data, -np.inf)
    horizontal = np.maximum.reduceat(data, ix, axis=1)
    peak = np.maximum.reduceat(horizontal, iy, axis=0)
    if np.isnan(peak).any():
        return None
    heights = np.diff(np.r_[iy, len(y)])
    widths = np.diff(np.r_[ix, len(x)])
    winners = horizontal == np.repeat(peak, heights, axis=0)
    j = np.minimum.reduceat(np.where(winners, np.arange(len(y))[:, None], len(y)), iy, axis=0)
    columns = np.arange(len(x))
    winners = data[np.repeat(j, widths, axis=1), columns] == np.repeat(peak, widths, axis=1)
    i = np.minimum.reduceat(np.where(winners, columns, len(x)), ix, axis=1)
    # 缺测格不输出。最终顺序与按屏幕行优先的桶编号排序一致。
    keys = y[j] * len(cols) + x[i]
    keys[peak == -np.inf] = -1
    if cy[-1] < cy[0]:
        keys = keys[::-1]
    if cx[-1] < cx[0]:
        keys = keys[:, ::-1]
    return keys[keys >= 0]


class Vectors:
    """屏幕坐标、笛卡尔分量和强度按行对齐。规则网格不复制每个点的横纵坐标。"""

    def __init__(self,layer,source,density):
        from .series_field import vector_entries
        field = grid(source)
        self.field = field
        c = layer._coord
        xp,yp,p = c.x_axis,c.y_axis,c.plot
        self.sx = p.width()/(xp.vmax-xp.vmin or 1.)
        self.sy = -p.height()/(yp.vmax-yp.vmin or 1.)
        w = int(p.width()/density)+1
        if field is None:
            _,ids,values = vector_entries(source)
            x,y,u,v = values.T
            valid = np.ones(len(x),bool)
        else:
            if field.direction[0,1]==0. and field.direction[1,0]==0.:
                self._separable(field,layer._basis,c,density,w)
                return
            ids = None
            x,y = field.world(field.x,field.y[:,None])
            u,v = components(field,layer._basis)
            valid = field.valid
        px = p.left()+(x-xp.vmin)*self.sx
        py = p.bottom()+(y-yp.vmin)*self.sy
        if field is None and len(ids):
            layer._entries = ids,values,px,py
        on = valid & (px>=p.left()) & (px<=p.right()) & (py>=p.top()) & (py<=p.bottom())
        self.speed = speed = np.hypot(u,v)
        self.valid = valid
        chosen = np.flatnonzero(on)
        if len(chosen) and (field is not None or len(ids)>p.width()*p.height()/density**2):
            columns = np.floor((px.ravel()[chosen]-p.left())/density)
            cells = columns+w*np.floor((py.ravel()[chosen]-p.top())/density)
            if field is not None and (field.reversed_x or field.reversed_y):
                j,i = np.divmod(np.arange(valid.size),len(field.x))
                a,b = field.source(i,j)
                ids = b*len(field.x)+a
            chosen = strongest(cells,speed.ravel(),chosen,ids)
        self.ids = ids[chosen] if ids is not None else chosen
        self.center = np.column_stack((px.ravel()[chosen],py.ravel()[chosen]))
        self.velocity = np.column_stack((u.ravel()[chosen]*self.sx,v.ravel()[chosen]*self.sy))
        self.amplitude = speed.ravel()[chosen]

    def _separable(self, field, basis, coord, density, stride):
        """非旋转规则格沿两个一维轴投影，仅为可见的优胜点分配坐标对。"""
        p = coord.plot
        ox,oy = field.origin
        x = field.direction[0,0]*(field.x-ox)+ox
        y = field.direction[1,1]*(field.y-oy)+oy
        px = p.left()+(x-coord.x_axis.vmin)*self.sx
        py = p.bottom()+(y-coord.y_axis.vmin)*self.sy
        on_x = (px>=p.left()) & (px<=p.right())
        on_y = (py>=p.top()) & (py<=p.bottom())
        self.valid = field.valid
        if basis == "grid":
            u, v = components(field, basis)
        else:
            u, v = field.values[..., 0], field.values[..., 1]
        self.speed = speed = np.hypot(u, v, dtype=np.float64)
        cols = np.floor((px-p.left())/density)
        rows = np.floor((py-p.top())/density)
        chosen = None
        # 只有密集采样且浮点桶编号能精确区分时才拆成两个一维归并。
        if field.valid.size >= 8192 and stride <= 2**26 and p.height()/density <= 2**26:
            chosen = _grouped_peaks(field, speed, cols, rows, on_x, on_y)
        if chosen is None:
            mask = field.valid & on_x[None,:] & on_y[:,None]
            cells = cols+stride*rows[:,None]
            original = None
            if field.reversed_x or field.reversed_y:
                a,b = field.source(np.arange(len(x)),np.arange(len(y)))
                original = (b[:,None]*len(x)+a).ravel()
            indices = np.flatnonzero(mask)
            chosen = strongest(cells.ravel()[indices],speed.ravel(),indices,original)
        j,i = np.divmod(chosen,len(x))
        a,b = field.source(i,j)
        self.ids = b*len(x)+a
        self.center = np.column_stack((px[i],py[j]))
        self.velocity = np.column_stack((u[j,i].astype(float, copy=False) * self.sx,
                                         v[j,i].astype(float, copy=False) * self.sy))
        self.amplitude = speed[j,i]


class Arrows:
    """将选中的向量整列转为画面长度和颜色。按需读取 QPointF。"""

    def __init__(self,selection,opt,scale,length,color):
        magnitude = selection.amplitude
        if opt.get("colorBy","magnitude")=="magnitude":
            self.rgba = scale.rgba(magnitude,np.ones(magnitude.size,bool))
        else:
            self.rgba = np.broadcast_to(np.asarray(color.getRgb(),np.uint8),(len(magnitude),4))
        step = np.hypot(*selection.velocity.T)
        eps = np.finfo(float).eps
        self.indices = np.flatnonzero(step>eps)
        self.ids,self.centers = selection.ids,selection.center
        fraction = 1. if opt.get("equalLength",False) else np.minimum(1.,magnitude/max(eps,scale.domain[1]))
        size = np.divide(fraction*length,step,out=np.zeros_like(step),where=step>eps)
        self.delta = selection.velocity*size[:,None]
        self.zero = step<=eps
        self.width = float(opt.get("width",1.5))
        self.head = bool(opt.get("showHead",True))
        self.show_zero = bool(opt.get("showZero",True))

    def __len__(self):
        return len(self.indices)

    def __getitem__(self,idx):
        if isinstance(idx,slice):
            return [self[i] for i in range(*idx.indices(len(self)))]
        k = self.indices[idx]
        return int(self.ids[k]),QPointF(*self.centers[k]),QPointF(*self.delta[k])

    def draw(self,geom):
        from .series_field import arrow
        for i,(xy,d,rgba) in enumerate(zip(self.centers.tolist(),self.delta.tolist(),self.rgba.tolist())):
            point = QPointF(*xy)
            color = QColor(*rgba)
            if self.zero[i]:
                if self.show_zero:
                    geom.dot(point,2.,color)
                continue
            delta = QPointF(*d)*.5
            if self.head:
                arrow(geom,point-delta,point+delta,color,self.width)
            else:
                geom.line([point-delta,point+delta],color,self.width)
