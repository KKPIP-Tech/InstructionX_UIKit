# -*- coding: utf-8 -*-
"""体表区域的稳定身份、视角与患者侧别。轮廓及标记由宿主提供。"""

from dataclasses import dataclass
from math import isfinite

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPolygonF

from ._body_scene import BodyScene
from ._render.controls import ActionView
from .models import DocumentRef
from .source import MedicalError


def _point(pt, *, clipped=True):
    try:
        x,y = pt
        if isfinite(x) and isfinite(y) and (not clipped or (0 <= x <= 1 and 0 <= y <= 1)):
            return float(x),float(y)
    except (TypeError,ValueError,OverflowError):
        pass
    raise MedicalError("body.point")


def _key(value):
    return isinstance(value,str) and bool(value.strip())


@dataclass(frozen=True, slots=True)
class BodyRegion:
    """单位矩形内的多边形。左右按患者自身，区域键在两视角间保持唯一。"""

    key: str
    label: str
    view: str
    side: str
    contour: tuple
    anchor: tuple | None = None

    def __post_init__(self):
        if (not _key(self.key) or not _key(self.label) or self.view not in ("front","back")
                or self.side not in ("left","right","center","both","unknown")):
            raise MedicalError("body.region")
        polygon = tuple(map(_point,self.contour))
        if not 3 <= len(polygon) <= 4096:
            raise MedicalError("body.polygon")
        double_area = sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(polygon,polygon[1:]+polygon[:1]))
        if abs(double_area)<1.e-12:
            raise MedicalError("body.polygon")
        object.__setattr__(self,"contour",polygon)
        if self.anchor is not None:
            object.__setattr__(self,"anchor",_point(self.anchor))


@dataclass(frozen=True, slots=True)
class BodyMarker:
    """已有关联标记。位置在所在视角的单位矩形内。"""

    key: str
    region: str
    position: tuple
    label: str = ""

    def __post_init__(self):
        if not _key(self.key) or not _key(self.region) or not isinstance(self.label,str):
            raise MedicalError("body.marker")
        object.__setattr__(self,"position",_point(self.position))


class BodySiteMap(BodyScene, ActionView):
    """独立的双面体表图，区分已有标记与本次选区。"""

    sites_selected = Signal(object)
    choices_requested = Signal(object)
    view_changed = Signal(object)
    marker_activated = Signal(object)

    def __init__(self,parent=None,*,backend="auto"):
        super().__init__(parent,backend=backend)
        self.clear()

    def clear(self):
        """清除原始数据、视图、标记和待确认列表。"""
        self._ref = None
        self._regions, self._polys, self._bounds, self._marks = {},{},{},{}
        self._art = ()
        self._selected = self._options = ()
        self._offset, self._mark_offset = 0,0
        self._hover_region = self._drag = self._focus = self._hover = self._press = None
        self._buttons.clear()
        self._down = None
        self._zoom, self._pan = 1., (0.,0.)
        self._mirror = self._drawer = self._multiple = False
        self._show_marks = True
        self._view = "both"
        self._refresh()

    @property
    def reference(self):
        """当前来源和修订。"""
        return self._ref

    def set_document(self, ref, regions, *, aspect, markers=(), lines=(), selected=(), multiple=False):
        """传入轮廓、宽高比、标记与按视角提供的装饰折线，坐标均归一到各自视图。"""
        self.clear()
        zones, marks = {},{}
        if not isinstance(ref,DocumentRef) or not isfinite(aspect) or not .01 <= aspect <= 100:
            raise MedicalError("body.document")
        for zone in regions:
            if not isinstance(zone,BodyRegion) or zone.key in zones:
                raise MedicalError("body.region")
            zones[zone.key] = zone
        if len(zones)>8192 or sum(len(r.contour) for r in zones.values())>1000000:
            raise MedicalError("body.limit")
        for mark in markers:
            if (not isinstance(mark,BodyMarker) or mark.region not in zones
                    or mark.key in marks or len(marks)>=65536):
                raise MedicalError("body.marker")
            marks[mark.key] = mark
        decor = []
        for view,points in lines:
            pts = tuple(map(_point,points))
            if view not in ("front","back") or not 2 <= len(pts) <= 4096 or len(decor)>=4096:
                raise MedicalError("body.line")
            decor.append((view,pts))
        selection = tuple(dict.fromkeys(selected))
        if any(k not in zones for k in selection) or not multiple and len(selection)>1:
            raise MedicalError("body.selection")
        self._regions, self._marks, self._ref, self._art = zones,marks,ref,tuple(decor)
        self._polys = {k:QPolygonF([QPointF(*q) for q in v.contour]) for k,v in zones.items()}
        self._bounds = {k:p.boundingRect() for k,p in self._polys.items()}
        self._aspect, self._selected, self._multiple = float(aspect),selection,bool(multiple)
        if zones and len({z.view for z in zones.values()})==1:
            self._view = next(iter(zones.values())).view
        self._refresh()

    def view_state(self):
        """当前显示与交互选择，不交换患者侧别。"""
        return dict(ref=self._ref,view=self._view,mirrored=self._mirror,zoom=self._zoom,
                    pan=self._pan,multiple=self._multiple,markers=self._show_marks)

    def set_view(self, view=None, *, mirrored=None, zoom=None, pan=None, markers=None):
        """正面、背面或双面，平移为各显示区的宽高比例。"""
        if view is not None and view not in ("front","back","both"):
            raise MedicalError("body.view")
        if zoom is not None and (not isfinite(zoom) or not 1. <= zoom <= 16.):
            raise MedicalError("body.zoom")
        dx,dy = self._pan if pan is None else _point(pan, clipped=False)
        if view is not None:
            self._view = view
        if mirrored is not None:
            self._mirror = bool(mirrored)
        if markers is not None:
            self._show_marks = bool(markers)
        if zoom is not None:
            self._zoom = float(zoom)
        limit = self._zoom*.5
        self._pan = max(-limit,min(limit,dx)),max(-limit,min(limit,dy))
        self._options = ()
        self._hover_region = None
        self._refresh()
        self.view_changed.emit(self.view_state())

    def set_multiple(self, value):
        """切换单选或多选。多选转为单选保留最后一项。"""
        self._multiple = bool(value)
        if not value and len(self._selected)>1:
            self.set_selection(self._selected[-1:])
        self._refresh()
        self.view_changed.emit(self.view_state())

    def selection(self):
        """按点选顺序返回稳定键、标签、视角与患者侧别。"""
        return tuple(dict(key=k,label=self._regions[k].label,side=self._regions[k].side,
                          view=self._regions[k].view) for k in self._selected)

    def set_selection(self, keys, *, ref=None):
        """宿主更新选择，可显式核对来源版本。"""
        items = tuple(dict.fromkeys(keys))
        if (not self._ref or ref is not None and ref!=self._ref or any(k not in self._regions for k in items)
                or not self._multiple and len(items)>1):
            return False
        self._options = ()
        self._offset = 0
        if items == self._selected:
            self._refresh()
            return True
        self._selected = items
        self.setAccessibleDescription(" · ".join(self._regions[k].label for k in items))
        self._refresh()
        self.sites_selected.emit(dict(ref=self._ref,keys=items,sites=self.selection()))
        return True

    def _toggle(self,key):
        if self._readonly or key not in self._regions:
            return False
        if key in self._selected:
            return self.set_selection(k for k in self._selected if k!=key)
        return self.set_selection((*self._selected,key) if self._multiple else (key,))

    def choices(self):
        """返回同一点覆盖的候选区，不自动选择最上层。"""
        return self._options

    def choose(self, key, *, ref):
        """按当前冲突列表及来源确认选择。"""
        if key not in self._options or ref != self._ref:
            return False
        if self._readonly:
            return False
        self._drawer = False
        return self._toggle(key)

    def _projection(self, view):
        pane = self._panes().get(view)
        if not pane:
            return None
        height = min(pane.width()/self._aspect, pane.height())*self._zoom
        width = height*self._aspect
        center = pane.center()+QPointF(self._pan[0]*pane.width(),self._pan[1]*pane.height())
        return QRectF(center.x()-width/2,center.y()-height/2,width,height)

    def view_point(self, view, position):
        """归一化视角点到界面坐标。未显示的视角返回 None。"""
        r = self._projection(view)
        return self._project(r,_point(position)) if r else None

    def regions_at(self, point):
        """将界面坐标反投影，返回所有匹配区域。"""
        for view,pane in self._panes().items():
            if pane.contains(point):
                r = self._projection(view)
                x = (point.x()-r.left())/r.width()
                q = QPointF(1.-x if self._mirror else x,(point.y()-r.top())/r.height())
                return tuple(k for k,shape in self._polys.items() if self._regions[k].view==view
                             and self._bounds[k].contains(q) and shape.containsPoint(q,Qt.OddEvenFill))
        return ()

    def _pick(self,point):
        keys = self.regions_at(point)
        if self._readonly:
            return
        if len(keys)>1:
            self._options = keys
            self._offset = 0
            self._drawer = self.width()<660
            self._hover_region = None
            self._refresh()
            self.choices_requested.emit(dict(ref=self._ref,keys=keys))
        elif keys:
            self._toggle(keys[0])
        else:
            self._options = ()
            self._refresh()

    def _action(self, key):
        if isinstance(key,tuple):
            kind, ident = key
            if kind == "pick":
                self.choose(ident,ref=self._ref)
            elif kind == "remove":
                if ident in self._selected:
                    self._toggle(ident)
            elif kind == "marker" and ident in self._marks:
                mark = self._marks[ident]
                self.marker_activated.emit(dict(ref=self._ref,marker=mark,site=self._regions[mark.region]))
            elif kind in ("site","markerPage"):
                if kind=="site":
                    self._offset = ident
                else:
                    self._mark_offset = ident
                self._refresh()
        elif key in ("front","back","both"):
            self.set_view(key,pan=(0,0))
        elif key in ("single","multi") and not self._readonly:
            self.set_multiple(key=="multi")
        elif key=="mirror":
            self.set_view(mirrored=not self._mirror)
        elif key=="reset":
            self.set_view(zoom=1.,pan=(0.,0.))
        elif key=="show":
            self.set_view(markers=not self._show_marks)
        elif key in ("in","out"):
            self._scale(1.25 if key=="in" else .8)
        elif key=="clear" and not self._readonly:
            self.set_selection(())
        elif key=="cancel":
            self._options = ()
            self._refresh()
        elif key=="drawer":
            self._drawer = not self._drawer
            self._refresh()

    def _scale(self, factor, at=None):
        z = min(16.,max(1.,self._zoom*factor))
        pan = list(self._pan)
        if at is not None:
            for pane in self._panes().values():
                if pane.contains(at):
                    for i,q in enumerate(((at.x()-pane.center().x())/pane.width(),
                                          (at.y()-pane.center().y())/pane.height())):
                        pan[i] = q-(q-pan[i])*z/self._zoom
                    break
        self.set_view(zoom=z,pan=pan if z>1 else (0.,0.))

    def mousePressEvent(self,event):
        point = event.position()
        if self._hit(point) is None and event.button() in (Qt.LeftButton,Qt.MiddleButton):
            for pane in self._panes().values():
                if pane.contains(point):
                    self._down = point, self._pan, pane
                    self._drag = event.button()==Qt.MiddleButton
                    event.accept()
                    return
        super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        point = event.position()
        if self._down:
            pos,pan,pane = self._down
            d = point-pos
            if self._drag or d.manhattanLength()>5:
                self._drag = True
                self.set_view(pan=(pan[0]+d.x()/pane.width(),pan[1]+d.y()/pane.height()))
            event.accept()
            return
        matches = self.regions_at(point)
        key = matches[0] if len(matches)==1 else None
        if key != self._hover_region:
            self._hover_region = key
            self._refresh()
        super().mouseMoveEvent(event)

    def leaveEvent(self,event):
        self._hover_region = None
        self._refresh()
        super().leaveEvent(event)

    def mouseReleaseEvent(self,event):
        if self._down:
            click = not self._drag and event.button()==Qt.LeftButton
            self._down = self._drag = None
            if click:
                self._pick(event.position())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self,event):
        dy = event.angleDelta().y()
        if self._ref and dy and any(p.contains(event.position()) for p in self._panes().values()):
            self._scale(1.25 if dy>0 else .8,event.position())
            event.accept()
            return
        super().wheelEvent(event)

    def keyPressEvent(self,event):
        k = event.key()
        if not self._ref:
            return super().keyPressEvent(event)
        if k in (Qt.Key_Minus,Qt.Key_Plus,Qt.Key_Equal,Qt.Key_0,Qt.Key_M):
            self._action({Qt.Key_Minus:"out",Qt.Key_0:"reset",Qt.Key_M:"mirror"}.get(k,"in"))
        elif k in (Qt.Key_Left,Qt.Key_Right,Qt.Key_Up,Qt.Key_Down):
            panes = self._panes()
            keys = self._options or tuple(k for k,r in self._regions.items() if r.view in panes)
            if keys:
                step = -1 if k in (Qt.Key_Left,Qt.Key_Up) else 1
                i = keys.index(self._hover_region) if self._hover_region in keys else (-1 if step>0 else 0)
                self._hover_region = keys[(i+step)%len(keys)]
                self._focus = None
                self.setAccessibleDescription(self._regions[self._hover_region].label)
                self._refresh()
        elif k in (Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space) and self._focus is None and self._hover_region:
            if self._options:
                self.choose(self._hover_region,ref=self._ref)
            else:
                self._toggle(self._hover_region)
        elif k == Qt.Key_Escape:
            self._options = ()
            self._drawer = False
            self._refresh()
        elif k == Qt.Key_Delete and not self._readonly:
            self.set_selection(())
        else:
            return super().keyPressEvent(event)
        event.accept()
