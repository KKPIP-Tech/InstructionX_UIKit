# -*- coding: utf-8 -*-
"""可选键盘导航。焦点、临时读数、固定读数和数据选择互不覆盖。"""

from itertools import chain
from numbers import Integral, Real

from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor, QPen

from ..theme import T
from ..i18n import tr
from .anchors import point, slots
from .axes import GridCoord
from .core import _is_data_row
from .links import describe
from .extensions import direct
from .readout import render, settings, value_text
from .series_cartesian import _axis_label


def _raw_x(view, renderer, info):
    c = view.coord_for(renderer.opt)
    x = info.get("x",info.get("time"))
    if (isinstance(c, GridCoord) and c.x_axis is getattr(view.primary_coord(),"x_axis",None)
            and not c._horizontal_bars):
        if c.x_axis.type=="category" and isinstance(x,str):
            return c.x_axis.local_index(x)+c.x_axis.window_offset()
        if isinstance(x, Real):
            return x


def _caption(view,r,info):
    name = info.get("name") or info.get("taskName") or info.get("group") or info.get("label")
    x = info.get("x",info.get("time"))
    coord = view.coord_for(r.opt)
    result = [r.name]
    if name and str(name)!=r.name:
        result.append(str(name))
    elif x is not None and isinstance(coord,GridCoord):
        result.append(str(_axis_label(coord.x_axis,x)))
        y = info.get("y",info.get("frequency"))
        if y is not None:
            result.append(str(_axis_label(coord.y_axis,y)))
    return "   ".join(result)


class Keyboard:
    def __init__(self, view):
        self.name = view.accessibleName()
        self.description = view.accessibleDescription()
        self.viewport = None
        self.info = self.position = self.identity = None
        self.pinned = False
        self.i = self.j = -1
        self.generation = None
        self.cursor = None

    def attach(self, viewport):
        """外层图表是唯一的 Tab 入口，保留旧后端本来的焦点策略。"""
        if self.viewport is viewport:
            return
        self.viewport = viewport
        self.policy = viewport.focusPolicy()
        self.proxy = viewport.focusProxy()
        self.proxy_policy = self.proxy.focusPolicy() if self.proxy is not None else None
        viewport.setFocusPolicy(Qt.NoFocus)

    def configure(self,view):
        self.attach(view._viewport)
        title = view._option.get("accessibleName")
        if not isinstance(title,str):
            title = self.name or view.title.text or tr(view,"chart.table")
        if view.accessibleName()!=title:
            view.setAccessibleName(title)
        if self.info is None:
            self._reset_description(view)

    def _reset_description(self,view):
        caption = view._option.get("accessibleDescription", self.description)
        if isinstance(caption,str) and caption!=view.accessibleDescription():
            view.setAccessibleDescription(caption)

    def restore(self,view):
        self.clear(view,notify=False)
        self.viewport.setFocusPolicy(self.policy)
        if self.proxy is not None:
            self.proxy.setFocusPolicy(self.proxy_policy)
        view.setAccessibleName(self.name)
        view.setAccessibleDescription(self.description)

    def clear(self, view, notify=True):
        if self.info is not None:
            view.tooltip.hide()
            if self.cursor is not None and self.cursor==view._links.cursor:
                if notify:
                    view.set_cursor(None,origin="keyboard")
                else:
                    view._links.cursor = None
            self._reset_description(view)
        self.i = self.j = -1
        self.info = self.position = self.identity = self.cursor = None
        self.pinned = False

    @staticmethod
    def _identity(view,r,info):
        if direct(r) and r.opt.get("chartMode")=="branches" and "path" in info:
            return "path",(info.get("kind"),tuple(info["path"]))
        for key in ("taskId","nodeId","id","path"):
            if key in info:
                return key,info[key]
        if "bin" in info:
            return "bin",(info["time"],info["frequency"])
        if r.opt.get("type") in ("pie","funnel","treemap","tree","sunburst","map") and info.get("name"):
            return "name",info["name"]
        row = info.get("dataIndex")
        if isinstance(row, Integral):
            source = int(row)+view._frames.offsets.get(r._series_index,0)
            if "x" in info and not direct(r) and 0<=row<len(r.data_view()):
                data = r.data_view()[row]
                if _is_data_row(data.get("value") if isinstance(data,dict) else data):
                    return "source",source,info["x"]
            return "source",source
        return None

    def refresh(self,view):
        if self.info is None:
            return
        if self.generation==view._frames.generation and 0<=self.i<len(view._series):
            r = view._series[self.i]
            if r.visible and r.name==self.info["series"]:
                j = self.j
                if self.identity and self.identity[0]=="source":
                    j -= view._frames.offsets.get(r._series_index,0)-self.offset
                hit = point(r,j)
                if hit and self._identity(view,r,hit)==self.identity:
                    self._show(view,self.i,j,hit,notify=False)
                    return
                if self.identity and self.identity[0]!="source":
                    for k in range(slots(r)):
                        hit = point(r,k)
                        if hit and self._identity(view,r,hit)==self.identity:
                            self._show(view,self.i,k,hit,notify=False)
                            return
        self.clear(view,notify=False)

    def _show(self,view,i,j,hit,*,notify=True):
        r = view._series[i]
        self.i,self.j = i,j
        self.generation = view._frames.generation
        self.identity = self._identity(view,r,hit)
        self.offset = view._frames.offsets.get(r._series_index,0)
        self.position = QPointF(hit["pos"])
        self.info = describe(view,r,hit)
        title = _caption(view,r,hit)
        value = value_text(view,r,hit)
        if isinstance(hit.get("value"),(list,tuple)) and not direct(r):
            value = render(hit["value"],settings(view,r,hit),r.opt.get("type") in ("rangeBar","rangeArea"))
        caption = title+"    "+str(value)
        if caption!=view.accessibleDescription():
            view.setAccessibleDescription(caption)
        if view.tooltip.shown:
            color = hit.get("color") or r.color()
            view.tooltip.show_at(self.position,[(QColor(color),title,value)])
        x = _raw_x(view,r,hit)
        previous = self.cursor
        self.cursor = x
        if notify:
            if x is not None or previous is not None:
                view.set_cursor(x,origin="keyboard")
            view.update()
        elif view._links.cursor==previous:
            view._links.cursor = x

    def key(self, view, key):
        if key==Qt.Key_Escape:
            if self.info is None:
                return False
            self.clear(view)
            view.update()
            return True
        if key in (Qt.Key_Enter, Qt.Key_Return):
            if self.info is None and not self.key(view, Qt.Key_Home):
                return False
            self.pinned = not self.pinned
            view.update()
            return True
        if key not in (Qt.Key_Home, Qt.Key_End, Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            return False
        backwards = key in (Qt.Key_Left,Qt.Key_End)
        switch = key in (Qt.Key_Up,Qt.Key_Down)
        order = [i for i,r in enumerate(view._series) if r.visible and slots(r)]
        if not order:
            return False
        if self.i in order:
            a = order.index(self.i)
            if switch:
                step = -1 if key==Qt.Key_Up else 1
                order = [order[(a+step*n)%len(order)] for n in range(1,len(order)+1)]
            else:
                order = [self.i]
        for index in order:
            r = view._series[index]
            size = slots(r)
            if switch and self.j>=0:
                begin = min(self.j,size-1)
                positions = chain(range(begin,size),range(begin))
            elif backwards:
                begin = self.j-1 if key==Qt.Key_Left and index==self.i else size-1
                positions = range(begin,-1,-1)
            else:
                begin = self.j+1 if key==Qt.Key_Right and index==self.i else 0
                positions = range(begin,size)
            for pos in positions:
                hit = point(r,pos)
                if hit:
                    self._show(view,index,pos,hit)
                    return True
        return self.info is not None

    def ring(self):
        if self.position is not None:
            return (self.position, QColor(T("color.focus")), 8. if self.pinned else 6.)

    def paint(self,p):
        if mark := self.ring():
            pos, color, radius = mark
            p.save()
            p.setPen(QPen(color,2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(pos,radius,radius)
            p.restore()
