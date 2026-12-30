# -*- coding: utf-8 -*-
"""三维标尺布局。颜色与面积分别使用原始单位，避让导航器、标题和标注。"""

from math import sqrt

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFontMetricsF, QColor, QPen

from ...theme import T
from ..intensity import image_of


def vertical_bounds(owner):
    """给色带、标尺端点和单位预留可见高度。导航器在下方时改用其上侧。"""
    top,bottom = 10.,owner.height()-32.
    if not owner.navigator.isHidden():
        pos = owner._option.get("viewNavigator",{}).get("position","topRight")
        nav = owner.navigator.geometry()
        if pos=="topRight":
            top = nav.bottom()+8.
        if pos=="bottomRight":
            bottom = nav.top()-8.
    return top,bottom


def _text(p, rect, value, mode=Qt.AlignLeft):
    fm = QFontMetricsF(p.font())
    text = fm.elidedText(str(value),Qt.ElideRight,max(0.,rect.width()))
    p.drawText(rect,mode|Qt.AlignVCenter,text)


def color_key(p, owner):
    scale = next(o.scale for o in owner._visible() if o.scale is not None)
    top,bottom = vertical_bounds(owner)
    height = bottom-top
    h = QFontMetricsF(p.font()).height()+4
    left = owner.width()-80.
    if height<2*h:
        return
    if scale.unit and height>=h*3:
        _text(p,QRectF(left,top,76,h),scale.unit,Qt.AlignCenter)
        top += h
    r = QRectF(left,top+h*.5,12.,bottom-top-h)
    p.drawImage(r,image_of(scale.lut[::-1,None,:]))
    low,high = scale.domain
    for f in ((0.,.5,1.) if r.height()>h*2 else (0.,1.)):
        raw = low+f*(high-low) if scale.mode!="log" else low*(high/low)**f
        _text(p,QRectF(r.right()+6,r.bottom()-r.height()*f-h*.5,60,h),f"{raw:.4g}")


def area_key(owner, q, metrics, labels, notes):
    """在绘图区左侧空位绘制等比例的面积标尺，空间不足时保留带单位的页脚。"""
    items = [o.meta["areaLegend"] for o in owner._visible() if o.meta.get("areaLegend")]
    if not items or any(x!=items[0] for x in items[1:]):
        return []
    legend = items[0]
    lo,hi = legend["range"]
    small,large = legend["diameters"]
    if small==large or large<=0:
        return []
    unit = legend["unit"]
    entries = []
    h = metrics.height()+4.
    left = 12.
    top = q.plot.top()
    for frac in (1.,.5,0.):
        diameter = sqrt((1-frac)*small**2+frac*large**2)
        text = f"{(lo+frac*(hi-lo)):.4g} {unit}".strip()
        extent = max(diameter,h)
        rect = QRectF(left,top,large+8+metrics.horizontalAdvance(text)+4,extent)
        center = QPointF(left+large*.5,rect.center().y())
        entries.append((rect,center,diameter,legend["symbol"],text))
        top += extent+8
    bounds = QRectF(left,q.plot.top(),max(r.width() for r,*_ in entries),top-q.plot.top()-8)
    if bounds.bottom()>q.plot.bottom():
        return []
    # 用相机移位后的投影，而不是固定窗口中心判断空白是否仍可用。
    from itertools import product
    corners = q.project(list(product(*q.bounds.T)))
    if bounds.right()+large*.5+6>corners[:,0].min():
        return []
    if not owner.navigator.isHidden() and bounds.intersects(owner.navigator.geometry().toRectF()):
        return []
    if any(r.intersects(bounds) for *_,r in labels) or any(r.intersects(bounds) for r,_ in notes):
        return []
    return entries


def sizes(p, entries, draw_symbol):
    if not entries:
        return
    p.save()
    p.setPen(QPen(QColor(T("color.text.secondary")),1.))
    shade = QColor(T("color.primary"))
    shade.setAlphaF(.16)
    p.setBrush(shade)
    space = entries[0][2]+8.
    for rect,center,diameter,symbol,value in entries:
        if diameter>0:
            draw_symbol(p,center,diameter,symbol)
        _text(p,rect.adjusted(space,0,0,0),value)
    p.restore()


def caption(p, owner, lines, *, title=False):
    y,h = (4,28) if title else (owner.height()-30,22)
    rect = QRectF(12,y,owner.width()-(100 if title and owner._has_scale() else 24),h)
    if not owner.navigator.isHidden():
        nav = owner.navigator.geometry().toRectF()
        if rect.intersects(nav):
            if nav.left()<owner.width()*.5:
                rect.setLeft(nav.right()+8)
            else:
                rect.setRight(nav.left()-8)
    if rect.width()>0:
        _text(p,rect,"   ".join(t for t in lines if t))
