# -*- coding: utf-8 -*-
"""三维悬停只读取当前可见表面，独立于相机手势、选中项与导出。"""

from PySide6.QtCore import QPointF, QRectF, QTimer

from ..core import Tooltip
from ..readout import render
from .picking import pick


def _title(item, option, hit):
    title = item.name
    if "endpoints" in hit:
        return " → ".join(str(key) for key in hit["endpoints"])
    source = option.get("data")
    i = hit.get("dataIndex")
    key = hit.get("id")
    if item.kind == "scatter3D" and isinstance(source,dict):
        labels = source.get("labels")
        if isinstance(labels,(tuple,list)) and isinstance(i,int) and 0 <= i < len(labels):
            key = labels[i]
    if (isinstance(key,str) or item.meta.get("stableIds") or hit.get("role") == "node") and key is not None:
        return f"{title} · {key}" if title and str(key)!=title else str(key)
    return title


def _lines(owner, hit):
    grid = owner._option.get("grid3D", {})
    item = owner._objects[hit["seriesIndex"]]
    option = owner._option["series"][item.index]
    name = _title(item, option, hit)
    fmt = {"_source":True, "_significant":6, **owner.tooltip.opt.get("valueFormat",{})}
    fmt.update(option.get("valueFormat",{}))
    fmt.setdefault("unit",hit.get("valueUnit") or option.get("unit") or getattr(item.scale,"unit",""))
    if hit.get("value") is None:
        rows = [(hit["color"], "", name)]
    else:
        rows = [(hit["color"], name, render(hit["value"],fmt))]
    # 放大后的地形和形变图用未变换的物理坐标。矢量、椭球取宿主提供的中心。
    position = hit.get("original",hit.get("position",hit["world"]))
    labels = grid.get("labels", ("X","Y","Z"))
    units = hit.get("axisUnits") or grid.get("axisUnits", ())
    for i, value in enumerate(position):
        unit = units[i] if i<len(units) else grid.get("unit","")
        label = labels[i] if i<len(labels) else ""
        rows.append((None,label,render(value,{"_source":True,"_significant":6,"unit":str(unit or "")})))
    return rows


class Hover(Tooltip):
    """每个事件循环只取最新指针、相机和帧。没有鼠标时不调度拾取。"""

    def __init__(self, owner):
        super().__init__(owner)
        self.pointer = None
        self.timer = QTimer(owner)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._refresh)

    def clear(self):
        self.timer.stop()
        self.pointer = None
        if self.active:
            self.hide()
            self.chart._overlay.update()

    def move(self, pos):
        self.pointer = QPointF(pos)
        self.request()

    def request(self):
        if self.pointer is None:
            return
        w = self.chart
        if (not self.shown or not w._ui_active or w._gesture or w._marquee
                or not w.projection().plot.contains(self.pointer)
                or not w.navigator.isHidden() and QRectF(w.navigator.geometry()).contains(self.pointer)):
            self.clear()
        elif not self.timer.isActive():
            self.timer.start(0)

    def _refresh(self):
        pos, w = self.pointer, self.chart
        if pos is None:
            return
        q = w.projection()
        hit = pick(w._visible(),q,pos,w._frames.display_versions(),with_color=True)
        if hit is not None:
            self._show_hover(pos, _lines(w,hit), marker_pos=w.project(hit["world"]), active_row=0)
            w._overlay.update()
        elif self.active:
            self.hide()
            w._overlay.update()
