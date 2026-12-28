# -*- coding: utf-8 -*-
"""图表标注组件与 map 系列（CHART_SPEC §5 C4）。

本模块提供：

- ``MarkPointComponent``（option_key="markPoint"，系列级）：
  最大 / 最小值或指定坐标的圆点 + 值文本标注。
- ``MarkLineComponent``（option_key="markLine"，系列级）：
  平均值 / 最大 / 最小或指定 yAxis / xAxis 的虚线标线 + 端部标签。
- ``MarkAreaComponent``（option_key="markArea"，系列级）：
  xAxis / yAxis 区间对的半透明标域（T("color.primary") 低透明度填充）。
- ``GraphicComponent``（option_key="graphic"，顶层）：
  绝对定位图形元素（circle / rect / text / line）。
- ``MapSeriesRenderer``（经 ``register_series("map", ...)`` 注册）：
  简化地图系列，区域多边形着色 + 名称标签 + 命中检测。

地图区域由调用方经 ``option["geo"]["regions"]`` 传入，Kit 不内置任何
示意地图或业务数据。未提供有效区域时，地图系列显示空态并保持可安全布局。
所有配色经 T() 实时读取，主题切换后重绘即生效。
"""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF

from ..i18n import tr
from ..theme import T
from ._utils import ON_FILL_WHITE, to_float as _to_float, with_alpha
from .axes import GridCoord, chart_font, format_value
from .core import (
    SeriesRenderer,
    parse_data_point,
    register_component,
    register_series,
)

__all__ = [
    "MarkPointComponent",
    "MarkLineComponent",
    "MarkAreaComponent",
    "GraphicComponent",
    "MapSeriesRenderer",
    "lerp_color",
]


def lerp_color(c1, c2, t: float) -> QColor:
    """两种颜色按 t ∈ [0,1] 线性插值（RGB 空间）。"""
    t = min(max(float(t), 0.0), 1.0)
    a, b = QColor(c1), QColor(c2)
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
    )


# 数值工具 _to_float 统一见 charts._utils（语义以过滤 NaN/Inf 版为准）


# ---------------------------------------------------------------------------
# 系列级标注组件基类
# ---------------------------------------------------------------------------

class _SeriesMarkBase:
    """markPoint / markLine / markArea 的公共基类。

    core 重建时对每个含同名键的 series 字典实例化一次，并注入
    ``comp.series_opt``（指向所属系列 option 字典）。本基类负责反查
    对应的系列渲染器与坐标系。构造时 ``series_opt`` 尚未注入，相关解析
    一律推迟到 layout / paint。
    """

    option_key = ""

    def __init__(self, chart, opt):
        self.chart = chart
        self.opt = dict(opt or {})
        #: 所属系列 option（core 注入；顶层实例化为 None）
        self.series_opt = None

    # -- 反查 ------------------------------------------------------------
    def _renderer(self):
        """所属系列的渲染器（找不到返回 None）。"""
        chart = self.chart
        s = getattr(self, "series_opt", None)
        if s is None:
            return None
        series_opts = getattr(chart, "_option", {}).get("series") or []
        idx = None
        for i, d in enumerate(series_opts):
            if d is s:
                idx = i
                break
        if idx is not None and chart._option.get("chartStyle"):
            return next((r for r in chart.series_renderers if r._series_index==idx),None)
        name = str(s.get("name") or (f"series{idx}" if idx is not None else ""))
        for r in chart.series_renderers:
            if r.name == name:
                return r
        for r in chart.series_renderers:  # 兜底：字典相等匹配
            if r.opt == s:
                return r
        return None

    def _coord(self):
        """所属系列的坐标系（默认主坐标系）。"""
        s = getattr(self, "series_opt", None) or {}
        return self.chart.coord_for(s)

    def _points(self):
        """系列数据解析为 ``[(x, y)]``（跳过 None 值）。"""
        r = self._renderer()
        if r is None:
            return []
        out = []
        for i, item in enumerate(r.data()):
            x, y = parse_data_point(item, i)
            if y is not None:
                out.append((x, y))
        return out

    def _color(self) -> QColor:
        """标注主色：跟随系列色（无系列时取 primary）。"""
        r = self._renderer()
        if r is not None:
            return r.color()
        return QColor(T("color.primary"))

    def _visible(self) -> bool:
        r = self._renderer()
        return r is not None and r.visible

    @staticmethod
    def _label(text, limits):
        """两种绘制后端共用标签文字和底框尺寸，命中提示保留原文。"""
        fm = QFontMetricsF(chart_font(T("font.xs")))
        label = fm.elidedText(text, Qt.ElideRight, max(0, limits.width() - 8))
        return label, fm.horizontalAdvance(label) + 8, fm.height() + 4

    @staticmethod
    def _paint_label(p, item):
        if not item["label"]:
            return
        p.setPen(Qt.NoPen)
        p.setBrush(with_alpha(QColor(T("color.bg.elevated")), 222))
        p.drawRoundedRect(item["box"], 3, 3)
        p.setPen(QColor(T("color.text.primary")))
        p.drawText(item["box"], Qt.AlignCenter, item["label"])


# ---------------------------------------------------------------------------
# markPoint
# ---------------------------------------------------------------------------

class MarkPointComponent(_SeriesMarkBase):
    """数据点标注：最大 / 最小值或指定坐标，圆点（小旗式插针）+ 值文本。

    option（系列级）::

        "markPoint": {"data": [{"type": "max"|"min"},
                               {"coord": [x, y], "value": v, "name": "..."}]}

    标注样式：系列色实心圆点、短引线和值文本（font.xs）。
    """

    option_key = "markPoint"

    def __init__(self, chart, opt):
        super().__init__(chart, opt)
        self._marks = []  # [{"pos": QPointF, "text": str, "x": x, "y": y}]

    def layout(self, rect: QRectF) -> None:
        self._marks = []
        if not self._visible():
            return
        coord = self._coord()
        if coord is None:
            return
        data = self.opt.get("data")
        if not isinstance(data, list):
            return
        extended = bool(self.chart._option.get("chartStyle"))
        source = self._renderer().data_view() if extended else self._renderer().data()
        points = None
        for item in data:
            if not isinstance(item, dict):
                continue
            x = y = index = None
            typ = item.get("type")
            if typ in ("max","min") or extended and typ=="firstAtLeast":
                if points is None:
                    points = [(i,x,y) for i,row in enumerate(source)
                              for x,y in [parse_data_point(row,i)] if y is not None]
                if not points:
                    continue
                if typ=="firstAtLeast":
                    level = _to_float(item.get("value"),None)
                    point = next((p for p in points if level is not None and p[2]>=level),None)
                    if point is None:
                        continue
                    index,x,y = point
                else:
                    index,x,y = (max if typ=="max" else min)(points,key=lambda p:p[2])
            elif extended and type(item.get("dataIndex")) is int:
                index = item["dataIndex"]
                if 0 <= index < len(source):
                    x,y = parse_data_point(source[index],index)
            elif isinstance(item.get("coord"), (list, tuple)) \
                    and len(item["coord"]) >= 2:
                x = item["coord"][0]
                y = _to_float(item["coord"][1], None)
                if y is None:
                    y = _to_float(item.get("value"), None)
            if y is None:
                continue
            try:
                pos = coord.map_point(x, y)
            except Exception:
                continue
            if isinstance(coord, GridCoord) and not coord.plot.contains(pos):
                continue
            label = item.get("name")
            if label is None:
                label = format_value(y if typ=="firstAtLeast" else _to_float(item.get("value"), y))
            bounds = coord.plot if isinstance(coord, GridCoord) else rect
            shown, width, height = self._label(str(label), bounds)
            left = max(bounds.left(), min(pos.x() - width / 2, bounds.right() - width))
            above = pos.y() - 14 - height
            below = pos.y() + 14
            down = (typ == "min" or above < bounds.top()) and below + height <= bounds.bottom()
            box = QRectF(left, below if down else above, width, height)
            if box.top() < bounds.top():
                box.moveTop(bounds.top())
            if any(mark["pos"] == pos and mark["text"] == str(label)
                   for mark in self._marks):
                continue
            flag = (QPointF(pos.x(), pos.y() + (4.5 if down else -4.5)),
                    QPointF(pos.x(), pos.y() + (14 if down else -14)))
            self._marks.append({"pos": pos, "text": str(label), "x": x, "y": y, "dataIndex": index,
                                "label": shown, "box": box, "flag": flag})

    def paint(self, p: QPainter, anim_t: float = 1.0) -> None:
        if not self._marks or not self._visible():
            return
        p.save()
        color = self._color()
        font = chart_font(T("font.xs"))
        p.setFont(font)
        for m in self._marks:
            pos = m["pos"]
            p.setPen(QPen(QColor(T("color.bg.elevated")), 1.4))
            p.setBrush(color)
            p.drawEllipse(pos, 4.2, 4.2)
            p.setPen(QPen(color, 1.4))
            p.drawLine(*m["flag"])
            self._paint_label(p, m)
        p.restore()

    def hit_test(self, pos: QPointF):
        for m in self._marks:
            mp = m["pos"]
            if m["box"].contains(pos) or (mp.x() - pos.x()) ** 2 + (mp.y() - pos.y()) ** 2 <= 64:
                r = self._renderer()
                hit = {"name": m["text"], "value": m["y"], "pos": QPointF(mp), "color": self._color(),
                       "series": r.name if r is not None else "markPoint"}
                if self.chart._option.get("chartStyle"):
                    hit.update(dataIndex=m["dataIndex"],x=m["x"],component="markPoint")
                return hit
        return None


# ---------------------------------------------------------------------------
# markLine
# ---------------------------------------------------------------------------

_TYPE_LABELS = {"average": "chart.average", "max": "chart.max", "min": "chart.min"}


class MarkLineComponent(_SeriesMarkBase):
    """参考标线：平均值 / 最大 / 最小或指定 yAxis / xAxis，虚线 + 端部标签。

    option（系列级）::

        "markLine": {"data": [{"type": "average"|"max"|"min", "name": "..."},
                              {"yAxis": v}, {"xAxis": v}]}

    仅作用于 GridCoord 直角坐标（其他坐标系静默跳过）。
    """

    option_key = "markLine"

    def __init__(self, chart, opt):
        super().__init__(chart, opt)
        # [{"orient": "h"|"v", "value": ..., "text": str}]
        self._lines = []

    def layout(self, rect: QRectF) -> None:
        self._lines = []
        if not self._visible():
            return
        coord = self._coord()
        if not isinstance(coord, GridCoord):
            return
        pts = None
        data = self.opt.get("data")
        if not isinstance(data, list):
            return
        for item in data:
            if not isinstance(item, dict):
                continue
            orient = value = None
            default_label = ""
            typ = item.get("type")
            if typ in _TYPE_LABELS and pts is None:
                pts = self._points()
            if typ in _TYPE_LABELS and pts:
                vals = [y for _, y in pts]
                if typ == "average":
                    value = sum(vals) / len(vals)
                elif typ == "max":
                    value = max(vals)
                else:
                    value = min(vals)
                orient = "h"
                default_label = tr(self.chart, _TYPE_LABELS[typ])
            elif "yAxis" in item:
                value = _to_float(item.get("yAxis"), None)
                orient = "h"
            elif "xAxis" in item:
                value = item.get("xAxis")
                orient = "v"
            if orient is None or value is None:
                continue
            name = default_label if item.get("name") is None else str(item["name"])
            vtxt = format_value(value) if isinstance(value, (int, float)) \
                else str(value)
            text = tr(self.chart, "chart.mark_label", name=name, value=vtxt) if name else vtxt
            plot = coord.plot
            if orient == "h":
                py = coord.y_axis.map(value, plot.bottom(), plot.top())
                if not plot.top() <= py <= plot.bottom():
                    continue
                start, end = QPointF(plot.left(), py), QPointF(plot.right(), py)
            else:
                px = coord.x_axis.map(value, plot.left(), plot.right())
                if not plot.left() <= px <= plot.right():
                    continue
                start, end = QPointF(px, plot.top()), QPointF(px, plot.bottom())
            label, width, height = self._label(text, plot)
            box = self._label_box(plot, start, orient, width, height)
            self._lines.append({"orient": orient, "value": value, "text": text, "name": name,
                                "start": start, "end": end, "label": label, "box": box})

    def _label_box(self, plot, start, orient, width, height):
        """优先贴近标线端点；与标注点、引线或其他文字相交时换侧。"""
        occupied = [line["box"] for line in self._lines]
        for component in self.chart.components:
            if not isinstance(component, MarkPointComponent):
                continue
            for mark in component._marks:
                point = mark["pos"]
                pin = QRectF(point.x() - 6, point.y() - 6, 12, 12)
                occupied.append(mark["box"].united(pin))
        if orient == "h":
            xs = (plot.right() - width - 2, plot.left() + 2)
            ys = (start.y() - height - 3, start.y() + 3)
            positions = [(x, y) for y in ys for x in xs]
        else:
            xs = (start.x() + 4, start.x() - width - 4)
            ys = (plot.top() + 3, plot.bottom() - height - 3)
            positions = [(x, y) for x in xs for y in ys]
        candidates = []
        for x, y in positions:
            box = QRectF(x, y, width, height)
            if plot.contains(box) and not any(box.intersects(area) for area in occupied):
                candidates.append(box)
        if candidates:
            # 靠近线条密集的一侧时，优先保留可见圆点。长序列不额外遍历。
            points = getattr(self._renderer(), "_points", ())
            if isinstance(points, (list, tuple)) and 0 < len(points) <= 256:
                def covered(box):
                    zone = box.adjusted(-4, -4, 4, 4)
                    return sum(isinstance(p, QPointF) and zone.contains(p) for p in points)

                return min(candidates, key=covered)
            return candidates[0]
        x, y = positions[0]
        return QRectF(max(plot.left(), min(x, plot.right() - width)),
                      max(plot.top(), min(y, plot.bottom() - height)), width, height)

    def paint(self, p: QPainter, anim_t: float = 1.0) -> None:
        if not self._lines or not self._visible():
            return
        p.save()
        pen = QPen(self._color(), 1.4, Qt.DashLine)
        p.setPen(pen)
        p.setFont(chart_font(T("font.xs")))
        for line in self._lines:
            p.drawLine(line["start"], line["end"])
        for line in self._lines:
            self._paint_label(p, line)
        p.restore()

    def hit_test(self, pos: QPointF):
        for line in self._lines:
            band = QRectF(line["start"], line["end"]).adjusted(-4, -4, 4, 4)
            if band.contains(pos) or line["box"].contains(pos):
                renderer = self._renderer()
                return {"name": line["text"], "value": line["value"], "label": line["name"],
                        "orient": line["orient"], "color": self._color(),
                        "series": renderer.name if renderer is not None else "markLine"}
        return None


# ---------------------------------------------------------------------------
# markArea
# ---------------------------------------------------------------------------

class MarkAreaComponent(_SeriesMarkBase):
    """区间标域：xAxis / yAxis 值对的半透明填充区域。

    option（系列级）::

        "markArea": {"data": [[{"xAxis": a}, {"xAxis": b}],
                              [{"yAxis": a}, {"yAxis": b}]]}

    填充取 T("color.primary") 低透明度；category 轴向两侧各扩半个 band。
    """

    option_key = "markArea"

    def __init__(self, chart, opt):
        super().__init__(chart, opt)
        self._areas = []  # [QRectF]
        self._spans = []

    def layout(self, rect: QRectF) -> None:
        self._areas = []
        self._spans = []
        if not self._visible():
            return
        coord = self._coord()
        if not isinstance(coord, GridCoord):
            return
        plot = coord.plot
        data = self.opt.get("data")
        if not isinstance(data, list):
            return
        for pair in data:
            if not isinstance(pair, (list, tuple)) or len(pair) < 2:
                continue
            a, b = pair[0], pair[1]
            if not isinstance(a, dict) or not isinstance(b, dict):
                continue
            area = None
            if "xAxis" in a and "xAxis" in b:
                x0 = coord.x_axis.map(a["xAxis"], plot.left(), plot.right())
                x1 = coord.x_axis.map(b["xAxis"], plot.left(), plot.right())
                x0, x1 = sorted((x0, x1))
                if coord.x_axis.type == "category":
                    half = coord.x_axis.band_width(plot.left(), plot.right()) / 2
                    x0, x1 = x0 - half, x1 + half
                area = QRectF(min(x0, x1), plot.top(),
                              abs(x1 - x0), plot.height())
            elif "yAxis" in a and "yAxis" in b:
                y0 = coord.y_axis.map(_to_float(a["yAxis"], 0.0),
                                      plot.bottom(), plot.top())
                y1 = coord.y_axis.map(_to_float(b["yAxis"], 0.0),
                                      plot.bottom(), plot.top())
                area = QRectF(plot.left(), min(y0, y1),
                              plot.width(), abs(y1 - y0))
            if area is not None and area.intersects(plot):
                self._areas.append(area.intersected(plot))
                key = "xAxis" if "xAxis" in a and "xAxis" in b else "yAxis"
                self._spans.append((str(a.get("name") or b.get("name") or ""), (a[key], b[key])))

    def paint(self, p: QPainter, anim_t: float = 1.0) -> None:
        if not self._areas or not self._visible():
            return
        p.save()
        fill = QColor(T("color.primary"))
        fill.setAlpha(28)
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        for area in self._areas:
            p.drawRect(area)
        p.restore()

    def hit_test(self, pos: QPointF):
        for area, (label, bounds) in zip(reversed(self._areas), reversed(self._spans)):
            if area.contains(pos):
                r = self._renderer()
                return {"name": "markArea", "value": None, "label": label, "bounds": bounds,
                        "series": r.name if r is not None else "markArea"}
        return None


# ---------------------------------------------------------------------------
# graphic（绝对定位图形元素）
# ---------------------------------------------------------------------------

class GraphicComponent:
    """绝对定位图形元素：circle / rect / text / line。

    option（顶层）::

        "graphic": [
            {"type": "circle", "left": 40, "top": 40,
             "shape": {"cx": 0, "cy": 0, "r": 20},
             "style": {"fill": "#3F5E8C", "stroke": "#..."}},
            {"type": "rect", "left": "center", "top": 20,
             "shape": {"x": -40, "y": 0, "width": 80, "height": 24, "r": 4},
             "style": {"fill": "#..."}},
            {"type": "text", "left": 12, "top": 12,
             "style": {"text": "水印", "fill": "#98A0AC", "fontSize": 14}},
            {"type": "line", "left": 0, "top": 0,
             "shape": {"x1": 0, "y1": 0, "x2": 100, "y2": 40},
             "style": {"stroke": "#...", "lineWidth": 2}},
        ]

    ``left`` / ``top`` 为相对图表内容区的像素偏移，或 ``"center"``
    （水平 / 垂直居中锚点）；shape 内坐标相对该锚点。

    ``image`` 类型（SPEC 标可选）按需后置，当前暂不支持；未知类型
    静默跳过（不影响其他元素）。
    """

    option_key = "graphic"

    def __init__(self, chart, opt):
        self.chart = chart
        if isinstance(opt, dict):
            opt = [opt]
        self.elements = [e for e in (opt or []) if isinstance(e, dict)]
        self.rect = QRectF()

    def layout(self, rect: QRectF) -> None:
        self.rect = QRectF(rect)

    def _anchor(self, el: dict) -> QPointF:
        left = el.get("left", 0)
        top = el.get("top", 0)
        if str(left) == "center":
            x = self.rect.center().x()
        else:
            x = self.rect.left() + (_to_float(left, 0.0) or 0.0)
        if str(top) == "center":
            y = self.rect.center().y()
        else:
            y = self.rect.top() + (_to_float(top, 0.0) or 0.0)
        return QPointF(x, y)

    def paint(self, p: QPainter, anim_t: float = 1.0) -> None:
        if not self.elements:
            return
        p.save()
        for el in self.elements:
            typ = str(el.get("type") or "")
            shape = el.get("shape") or {}
            style = el.get("style") or {}
            base = self._anchor(el)
            try:
                self._paint_element(p, typ, shape, style, base)
            except Exception:
                continue  # 单元素异常不影响其他元素
        p.restore()

    def _paint_element(self, p: QPainter, typ: str, shape: dict,
                       style: dict, base: QPointF) -> None:
        if typ == "circle":
            cx = base.x() + (_to_float(shape.get("cx"), 0.0) or 0.0)
            cy = base.y() + (_to_float(shape.get("cy"), 0.0) or 0.0)
            r = _to_float(shape.get("r"), 20.0) or 20.0
            self._apply_brush(p, style, default_fill=T("color.primary"))
            p.drawEllipse(QPointF(cx, cy), r, r)
        elif typ == "rect":
            x = base.x() + (_to_float(shape.get("x"), 0.0) or 0.0)
            y = base.y() + (_to_float(shape.get("y"), 0.0) or 0.0)
            w = _to_float(shape.get("width"), 40.0) or 40.0
            h = _to_float(shape.get("height"), 24.0) or 24.0
            radius = _to_float(shape.get("r"), 0.0) or 0.0
            self._apply_brush(p, style, default_fill=T("color.primary.subtle"))
            if radius > 0:
                p.drawRoundedRect(QRectF(x, y, w, h), radius, radius)
            else:
                p.drawRect(QRectF(x, y, w, h))
        elif typ == "text":
            text = str(style.get("text") or "")
            if not text:
                return
            size = int(_to_float(style.get("fontSize"), T("font.xs")) or T("font.xs"))
            p.setFont(chart_font(size))
            p.setPen(QColor(style.get("fill") or T("color.text.primary")))
            p.setBrush(Qt.NoBrush)
            fm = QFontMetricsF(p.font())
            x = base.x() + (_to_float(shape.get("x"), 0.0) or 0.0)
            y = base.y() + (_to_float(shape.get("y"), 0.0) or 0.0)
            p.drawText(QRectF(x, y, fm.horizontalAdvance(text) + 4, fm.height() + 2),
                       Qt.AlignLeft | Qt.AlignTop, text)
        elif typ == "line":
            x1 = base.x() + (_to_float(shape.get("x1"), 0.0) or 0.0)
            y1 = base.y() + (_to_float(shape.get("y1"), 0.0) or 0.0)
            x2 = base.x() + (_to_float(shape.get("x2"), 40.0) or 40.0)
            y2 = base.y() + (_to_float(shape.get("y2"), 0.0) or 0.0)
            stroke = QColor(style.get("stroke") or T("color.border.strong"))
            width = _to_float(style.get("lineWidth"), 2.0) or 2.0
            p.setPen(QPen(stroke, width))
            p.setBrush(Qt.NoBrush)
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    @staticmethod
    def _apply_brush(p: QPainter, style: dict, default_fill) -> None:
        fill = style.get("fill")
        stroke = style.get("stroke")
        if fill == "none" or fill is False:
            p.setBrush(Qt.NoBrush)
        else:
            p.setBrush(QColor(fill or default_fill))
        if stroke:
            p.setPen(QPen(QColor(stroke), _to_float(style.get("lineWidth"), 1.0) or 1.0))
        else:
            p.setPen(Qt.NoPen)

    def hit_test(self, pos: QPointF):
        return None


# ---------------------------------------------------------------------------
# map 系列（geo 简化）
# ---------------------------------------------------------------------------

class MapSeriesRenderer(SeriesRenderer):
    """简化地图系列（type="map"）。

    option::

        {"type": "map", "map": "自定义名", "nameProperty": "name",
         "data": [{"name": "区域 A", "value": 120}, ...]}

    - 地图区域必须经 ``option["geo"]["regions"] =
      {"名称": [[x, y], ...]}`` 传入多边形顶点列表（任意平面坐标，
      自动等比缩放到绘图区）；
    - ``map`` 仅作为调用方的地图标识，不触发 Kit 内置数据；
    - 区域着色：优先经 chart.components 中 visualMap 组件的
      ``map_color(v)``，否则按 primary.subtle → primary 色带插值；
    - ``nameProperty``：区域标签取自 data 项的该键（缺省 "name"），
      无对应 data 项时使用区域名；
    - ``hit_test(pos)``：命中区域返回 {"name","value","series"}。
    """

    def __init__(self, chart, opt):
        super().__init__(chart, opt)
        self._polys = []   # [(region_name, QPolygonF)]
        self._rect = QRectF()

    # -- 数据 ------------------------------------------------------------
    def _regions(self) -> dict:
        """当前生效的 {名称: [[x, y], ...]} 多边形字典。"""
        geo = (getattr(self.chart, "_option", {}) or {}).get("geo") or {}
        custom = geo.get("regions") if isinstance(geo, dict) else None
        if not isinstance(custom, dict) or not custom:
            return {}
        out = {}
        for k, poly in custom.items():
            pts = []
            for pt in poly or []:
                if isinstance(pt, (list, tuple)) and len(pt) >= 2:
                    px = _to_float(pt[0], None)
                    py = _to_float(pt[1], None)
                    if px is not None and py is not None:
                        pts.append((px, py))
            if len(pts) >= 3:
                out[str(k)] = pts
        return out

    def _value_map(self) -> dict:
        """data [{name, value}] → {区域名: 数值}（nameProperty 可改键）。"""
        key = str(self.opt.get("nameProperty") or "name")
        out = {}
        for item in self.data():
            if not isinstance(item, dict):
                continue
            nm = item.get(key, item.get("name"))
            v = _to_float(item.get("value"), None)
            if nm is not None:
                out[str(nm)] = v
        return out

    # -- 协议 ------------------------------------------------------------
    def layout(self, rect: QRectF) -> None:
        from .cartesian_style import enabled
        if enabled(self):
            from .cells import regions
            if not hasattr(self,"_boundaries") or rect!=self._rect:
                self._layout_regions(rect)
                self._boundaries = self._polys
            regions(self)
        else:
            self._layout_regions(rect)

    def _layout_regions(self,rect):
        self._rect = QRectF(rect)
        self._polys = []
        regions = self._regions()
        if not regions:
            return
        xs = [pt[0] for pts in regions.values() for pt in pts]
        ys = [pt[1] for pts in regions.values() for pt in pts]
        if not xs or not ys:
            return
        x0, x1 = min(xs), max(xs)
        y0, y1 = min(ys), max(ys)
        span_x = max(1e-6, x1 - x0)
        span_y = max(1e-6, y1 - y0)
        margin = 18.0
        avail_w = max(10.0, rect.width() - margin * 2)
        avail_h = max(10.0, rect.height() - margin * 2)
        scale = min(avail_w / span_x, avail_h / span_y)
        ox = rect.left() + (rect.width() - span_x * scale) / 2
        oy = rect.top() + (rect.height() - span_y * scale) / 2
        for name, pts in regions.items():
            poly = QPolygonF([QPointF(ox + (px - x0) * scale,
                                      oy + (py - y0) * scale)
                              for px, py in pts])
            self._polys.append((name, poly))

    def _fill_color(self, name: str, values: dict, vmin: float,
                    vmax: float, vm) -> QColor:
        v = values.get(name)
        if v is None:
            return QColor(T("color.bg.muted"))
        if vm is not None:
            try:
                return QColor(vm.map_color(v))
            except Exception:
                pass
        span = vmax - vmin
        frac = 0.5 if span == 0 else (v - vmin) / span
        return lerp_color(T("color.primary.subtle"), T("color.primary"), frac)

    def paint(self, p: QPainter, anim_t: float = 1.0) -> None:
        if self._paint_styled(p,anim_t) or not self._polys:
            return
        values = self._value_map()
        vals = [v for v in values.values() if v is not None]
        vmin = min(vals) if vals else 0.0
        vmax = max(vals) if vals else 1.0
        vm = None
        for c in self.chart.components:
            if hasattr(c, "map_color") and callable(getattr(c, "map_color")):
                vm = c
                break
        p.save()
        font = chart_font(T("font.xs"))
        p.setFont(font)
        border = QPen(QColor(T("color.border.strong")), 1)
        for name, poly in self._polys:
            fill = self._fill_color(name, values, vmin, vmax, vm)
            p.setPen(border)
            p.setBrush(fill)
            p.drawPolygon(poly)
            # 区域名称标签（多边形包围盒中心，按底色亮度选文字色；
            # 深色底用 ON_FILL_WHITE 白字豁免，见 charts._utils）
            c = poly.boundingRect().center()
            if fill.lightness() < 130:
                p.setPen(QColor(ON_FILL_WHITE))
            else:
                p.setPen(QColor(T("color.text.primary")))
            label = name
            p.drawText(QRectF(c.x() - 40, c.y() - 8, 80, 16),
                       Qt.AlignCenter, label)
        p.restore()

    def hit_test(self, pos: QPointF):
        if hasattr(self,"_region_hits"):
            for name,poly in reversed(self._polys):
                if poly.containsPoint(pos, Qt.OddEvenFill):
                    return dict(self._region_hits[name])
            return None
        values = self._value_map()
        for name, poly in reversed(self._polys):
            if poly.containsPoint(pos, Qt.OddEvenFill):
                vals = [v for v in values.values() if v is not None]
                vm = next((c for c in self.chart.components if callable(getattr(c,"map_color",None))), None)
                return {"name": name, "value": values.get(name), "series": self.name,
                        "color": self._fill_color(name,values,min(vals,default=0.),max(vals,default=1.),vm)}
        return None

    def value_at_index(self, index: int):
        return None


# ---------------------------------------------------------------------------
# 注册
# ---------------------------------------------------------------------------

register_component("markArea", MarkAreaComponent)
register_component("markPoint", MarkPointComponent)
register_component("markLine", MarkLineComponent)
register_component("graphic", GraphicComponent)
register_series("map", MapSeriesRenderer)
