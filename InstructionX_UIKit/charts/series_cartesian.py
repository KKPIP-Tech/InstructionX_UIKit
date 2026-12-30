# -*- coding: utf-8 -*-
"""直角坐标系列（CHART_SPEC §5 C2，共 10 个）。

本模块导入时经 ``register_series`` 注册：bar / pictorialBar / line（完整版，
覆盖 core 自检版）/ scatter / effectScatter / candlestick / boxplot /
heatmap / parallel / themeRiver。

通用约定：
- 坐标映射经 ``self.chart.coord_for(self.opt)``；柱 / K线 / 箱线 / 热力为
  支持「yAxis 为 category」（水平条 / 双类别轴），直接用 AxisModel 双向映射，
  不走 ``GridCoord.map_point``（其 y 只按数值处理）。
- 数值轴范围由 GridCoord 在缩放与系列布局前统一统计，包含正负堆叠与金融记录极值。
- 涨跌配色（candlestick）遵循 A 股习惯：红涨绿跌 —— 涨用
  ``color.danger``、跌用 ``color.success``，可用 option 的
  ``colorUp`` / ``colorDown`` 覆盖。
- 全部配色经 ``T()`` 实时取；空数据 / None 不崩溃。
"""

import math
import numbers

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)

from ..theme import T
from ._utils import dist_point_segment, to_float as _to_float, with_alpha
from .axes import CalendarCoord, GridCoord, chart_font, format_value
from .core import _AnimatedSeries, SeriesRenderer, parse_data_point, register_series
from .data import NumericBuffer, _is_data_row
from .sampling import (
    _line_sample_indices,
    _sample_columns,
    bucket_count,
    bucket_sample,
    column_aggregate,
    sample_indices,
    sampling_options,
    visible_threshold,
)

try:  # pragma: no cover - 环境相关分支（无 numpy 时走纯 Python 路径）
    import numpy as _np
except Exception:  # noqa: BLE001
    _np = None

__all__ = [
    "BarSeriesRenderer",
    "PictorialBarSeriesRenderer",
    "LineSeriesRenderer",
    "ScatterSeriesRenderer",
    "EffectScatterSeriesRenderer",
    "CandlestickSeriesRenderer",
    "BoxplotSeriesRenderer",
    "HeatmapSeriesRenderer",
    "ParallelSeriesRenderer",
    "ThemeRiverSeriesRenderer",
]


# ---------------------------------------------------------------------------
# 小工具（数值 / 几何工具统一见 charts._utils：_to_float / with_alpha /
# dist_point_segment，语义以过滤 NaN/Inf 版为准）
# ---------------------------------------------------------------------------

#: 历史别名（统一实现见 charts._utils.with_alpha）
_with_alpha = with_alpha


def _lerp(a, b, t):
    return a + (b - a) * t


def _ramp_color(colors, t):
    """多色带插值：colors 为颜色列表，t∈[0,1] → QColor。"""
    cols = [QColor(c) for c in (colors or []) if c]
    if not cols:
        return QColor(T("color.primary"))
    if len(cols) == 1:
        return cols[0]
    t = max(0.0, min(1.0, float(t)))
    pos = t * (len(cols) - 1)
    i = min(int(pos), len(cols) - 2)
    f = pos - i
    a, b = cols[i], cols[i + 1]
    return QColor(
        int(_lerp(a.red(), b.red(), f)),
        int(_lerp(a.green(), b.green(), f)),
        int(_lerp(a.blue(), b.blue(), f)),
        int(_lerp(a.alpha(), b.alpha(), f)),
    )


def _curve_controls(points, i, k, start, stop):
    """绘制和命中统一使用同一段 Catmull-Rom 控制点。"""
    p0 = points[max(i - 1, start)]
    p1, p2 = points[i], points[i + 1]
    p3 = points[min(i + 2, stop - 1)]
    return (p1 + (p2 - p0) * (k / 6.), p2 - (p3 - p1) * (k / 6.))


def _smooth_path(points, smooth=0.5):
    """Catmull-Rom → 三次贝塞尔平滑路径。points: [QPointF]（≥2）。"""
    path = QPainterPath()
    n = len(points)
    if n == 0:
        return path
    path.moveTo(points[0])
    if n == 1:
        return path
    k = max(0.0, min(1.0, float(smooth)))
    for i in range(n - 1):
        path.cubicTo(*_curve_controls(points, i, k, 0, n), points[i+1])
    return path


def _dist_to_segment(pos, a, b):
    """点 pos 到线段 a-b 的距离（统一语义见 charts._utils）。"""
    return dist_point_segment(pos, a, b)


def _datum_list(item):
    """取数据项的数值列表：[...] 或 {"value": [...]} → list[float]|None。"""
    v = item.get("value") if isinstance(item, dict) else item
    if not _is_data_row(v):
        return None
    out = []
    for x in v:
        f = _to_float(x, None)
        if f is None:
            return None
        out.append(f)
    return out


def _axis_label(axis, x):
    """类别轴标签（x 为类别名或下标；dataZoom 窗口外经全量类别解析）；
    数值轴退回 format_value。"""
    if axis is not None and axis.type == "category" and axis.categories:
        idx = axis.local_index(x)
        if 0 <= idx < len(axis.categories):
            return axis.categories[idx]
        idx += axis.window_offset()
        all_cats = getattr(axis, "_all_categories", None) or []
        if 0 <= idx < len(all_cats):
            return all_cats[idx]
    return axis.label(x) if hasattr(axis, "label") else format_value(x)


def _category_point(data, axis, index):
    """按窗口内类别找原始数据。标量流直接取下标，显式横坐标允许稀疏或乱序。"""
    if not isinstance(index, int) or not 0 <= index < axis._band_count():
        return None
    full = index + axis.window_offset()
    if isinstance(data, NumericBuffer) or getattr(data, "ndim", 0) == 1:
        if 0 <= full < len(data):
            x, y = parse_data_point(data[full], full)
            if y is not None:
                return x, y, full
        return None
    if _np is not None and isinstance(data, _np.ndarray) and data.ndim == 2 \
            and data.shape[1] >= 2 and data.dtype.kind in "iuf":
        matches = _np.flatnonzero(_np.trunc(data[:, 0]) == full)
        if matches.size:
            i = int(matches[0])
            return (*parse_data_point(data[i], i), i)
        return None
    # 比较名称时直接取目标类别，避免每行都在完整类别表里查找一次。
    name = axis.categories[index] if axis.categories else None
    for i, item in enumerate(data):
        x, y = parse_data_point(item, i)
        if y is None:
            continue
        if isinstance(x, numbers.Real) and not isinstance(x, bool):
            if math.isfinite(x) and int(x) == full:
                return x, y, i
        elif str(x) == name and axis.local_index(x) == index:
            return x, y, i
    return None


# ---------------------------------------------------------------------------
# bar 柱状图
# ---------------------------------------------------------------------------

class BarSeriesRenderer(SeriesRenderer):
    """柱状图（CHART_SPEC §5 C2）。

    option 键：
    - ``stack``: str，同名堆叠（正值向上累加、负值向下累加）；
    - ``barWidth``: 像素（>1）或占槽位比例（0~1]）；
    - ``barBorderRadius``: 圆角 px（数值或数值列表，取最大）；
    - yAxis 为 ``category`` 时自动切换为水平条形；
    - ``anim_t`` 高度生长动画；``update_option`` 时 prev_data 逐柱插值。
    """

    def __init__(self, chart, opt):
        super().__init__(chart, opt)
        self._bars = []        # [dict]，最终几何（anim_t=1）
        self._horizontal = False
        self._plot = QRectF()

    # -- 布局 -------------------------------------------------------------
    def layout(self, rect: QRectF) -> None:
        self._bars = []
        coord = self.chart.coord_for(self.opt)
        if not isinstance(coord, GridCoord):
            return
        self._horizontal = coord.y_axis.type == "category"
        cat_axis = coord.y_axis if self._horizontal else coord.x_axis
        val_axis = coord.x_axis if self._horizontal else coord.y_axis
        self._plot = coord.plot

        # 普通柱按 stack 分槽，象形柱始终各占一槽，不参与普通柱的堆叠。
        def slot_key(opt, index):
            if opt.get("type") == "bar" and opt.get("stack"):
                return "stack", str(opt["stack"])
            return "own", index

        # 自身定位优先用 core 注入的 ``_series_index``（对象语义，未命名 /
        # 内容相同系列不碰撞）；兜底回退字典相等扫描（手工构造路径）。
        slot_keys = []
        series_opts = self.chart._option_ref().get("series") or []
        for idx, s in enumerate(series_opts):
            if not isinstance(s, dict) or s.get("type") not in ("bar", "pictorialBar"):
                continue
            if s.get("coordinateSystem") not in (None, "cartesian2d", "grid"):
                continue
            if hasattr(coord, "_panel") and self.chart.coord_for(s) is not coord:
                continue
            key = slot_key(s, idx)
            if key not in slot_keys:
                slot_keys.append(key)
        my_index = getattr(self, "_series_index", None)
        if not isinstance(my_index, int) or not (0 <= my_index < len(series_opts)):
            my_index = 0
            for idx, s in enumerate(series_opts):
                if isinstance(s, dict) and s == self.opt:
                    my_index = idx
                    break
        my_key = slot_key(self.opt, my_index)
        slot_idx = slot_keys.index(my_key) if my_key in slot_keys else 0
        n_slots = max(1, len(slot_keys))

        if self._horizontal:
            c0, c1 = coord.plot.top(), coord.plot.bottom()
        else:
            c0, c1 = coord.plot.left(), coord.plot.right()
        band = cat_axis.band_width(c0, c1)
        if band <= 0:
            band = abs(c1 - c0) / max(1, len(self.data()))
        group_w = band * 0.8
        slot_w = group_w / n_slots
        bar_w = self._resolve_bar_width(slot_w)

        # 堆叠基线：同 stack 且排在我之前的可见 bar 系列按正负分桶累加
        pos_bases, neg_bases = self._stack_bases()
        prev = self.prev_data if isinstance(self.prev_data, list) else None
        radius = self.opt.get("barBorderRadius", 0)
        if isinstance(radius, (list, tuple)):
            radius = max((_to_float(r, 0.0) for r in radius), default=0.0)
        radius = _to_float(radius, 0.0)

        for i, item in enumerate(self.data()):
            x, y = parse_data_point(item, i)
            if y is None:
                continue
            v0 = (pos_bases if y >= 0 else neg_bases).get(i, 0.0)
            if self.opt.get("centerGap") and self.chart._option.get("chartStyle"):
                gap = self.opt["centerGap"] * .5
                v0, y = (gap, y-gap) if y >= 0 else (-gap, y+gap)
            v1 = v0 + y
            center = cat_axis.map(x, c0, c1)
            slot_center = center - group_w / 2 + slot_w * (slot_idx + 0.5)
            if self._horizontal:
                pa = val_axis.map(v0, coord.plot.left(), coord.plot.right())
                pb = val_axis.map(v1, coord.plot.left(), coord.plot.right())
                r = QRectF(min(pa, pb), slot_center - bar_w / 2,
                           abs(pb - pa), bar_w)
            else:
                pa = val_axis.map(v0, coord.plot.bottom(), coord.plot.top())
                pb = val_axis.map(v1, coord.plot.bottom(), coord.plot.top())
                r = QRectF(slot_center - bar_w / 2, min(pa, pb),
                           bar_w, abs(pb - pa))
            prev_y = None
            if prev is not None and i < len(prev):
                _, prev_y = parse_data_point(prev[i], i)
            label = self._cat_label(cat_axis, x, i)
            self._bars.append({
                "index": i, "rect": r, "v0": v0, "y": y, "prev_y": prev_y,
                "row": cat_axis.local_index(x) if cat_axis.type == "category" else i,
                "center": slot_center, "w": bar_w, "label": label, "endpoint": pb,
                "radius": radius,
            })

    def _resolve_bar_width(self, slot_w):
        value = self.opt.get("barWidth")
        if isinstance(value,str) and value.endswith("%"):
            from .styles import preset
            if not preset(self.chart._option):
                return max(2.,slot_w*.75)
            pct = _to_float(value[:-1],None)
            if pct is not None and 0<pct<=100:
                return max(2.,slot_w*pct/100)
        bw = _to_float(value, None)
        if bw is None:
            return max(2.0, slot_w * 0.75)
        if 0 < bw <= 1:
            return max(2.0, slot_w * bw)
        return max(2.0, min(bw, slot_w))

    def _stack_bases(self):
        """同 stack 前序可见 bar 系列的逐点基线 ``(pos, neg)`` 双桶。

        与坐标系的范围统计一致，正值和负值分开累加，互不抵消。
        负值柱自 0 向下、正值柱自 0 向上，正负同桶不再叠加。
        """
        pos, neg = {}, {}
        stack = self.opt.get("stack")
        if not stack:
            return pos, neg
        for r in self.chart.series_renderers:
            if r is self:
                break
            if not isinstance(r, BarSeriesRenderer) or not r.visible or r.opt.get("type") != "bar":
                continue
            if str(r.opt.get("stack") or "") != str(stack):
                continue
            if getattr(self.chart, "_panels", None) and self.chart.coord_for(r.opt) is not self.chart.coord_for(self.opt):
                continue
            for i, item in enumerate(r.data()):
                _, y = parse_data_point(item, i)
                if y is None:
                    continue
                bucket = pos if y >= 0 else neg
                bucket[i] = bucket.get(i, 0.0) + y
        return pos, neg

    @staticmethod
    def _cat_label(cat_axis, x, i):
        return _axis_label(cat_axis, x)

    # -- 绘制 -------------------------------------------------------------
    def _animated_value(self, bar, anim_t):
        y, prev_y = bar["y"], bar["prev_y"]
        if prev_y is not None and anim_t < 1.0:
            return _lerp(prev_y, y, anim_t)
        if anim_t < 1.0 and prev_y is None:
            return y * anim_t
        return y

    def paint(self, p: QPainter, anim_t: float) -> None:
        if not self._bars:
            return
        if self._paint_styled(p,anim_t):
            return
        coord = self.chart.coord_for(self.opt)
        if not isinstance(coord, GridCoord):
            return
        val_axis = coord.x_axis if self._horizontal else coord.y_axis
        p.save()
        p.setClipRect(coord.plot)
        p.setPen(Qt.NoPen)
        p.setBrush(self.color())
        for bar in self._bars:
            y_t = self._animated_value(bar, anim_t)
            v1 = bar["v0"] + y_t
            w = bar["w"]
            if self._horizontal:
                pa = val_axis.map(bar["v0"], coord.plot.left(), coord.plot.right())
                pb = val_axis.map(v1, coord.plot.left(), coord.plot.right())
                r = QRectF(min(pa, pb), bar["center"] - w / 2, abs(pb - pa), w)
            else:
                pa = val_axis.map(bar["v0"], coord.plot.bottom(), coord.plot.top())
                pb = val_axis.map(v1, coord.plot.bottom(), coord.plot.top())
                r = QRectF(bar["center"] - w / 2, min(pa, pb), w, abs(pb - pa))
            if r.width() <= 0 or r.height() <= 0:
                continue
            radius = min(bar["radius"], r.width() / 2, r.height() / 2)
            if radius > 0.5:
                p.drawRoundedRect(r, radius, radius)
            else:
                p.drawRect(r)
        p.restore()

    # -- 交互 -------------------------------------------------------------
    def hit_test(self, pos: QPointF):
        match = self._bar_hit(pos)
        return match[1] if match else None

    def _bar_hit(self, pos):
        """精确覆盖优先，容差只用于邻近留白。相叠的柱子按最后绘制的优先。"""
        if not self._plot.contains(pos):
            return None
        nearest = None
        distance = math.inf
        for bar in reversed(self._bars):
            rect = bar["rect"]
            if rect.isEmpty() or not rect.adjusted(-2, -2, 2, 2).contains(pos):
                continue
            dx = max(0., rect.left()-pos.x(), pos.x()-rect.right())
            dy = max(0., rect.top()-pos.y(), pos.y()-rect.bottom())
            gap = dx*dx + dy*dy
            if gap < distance:
                distance, nearest = gap, bar
                if not gap:
                    break
        if nearest is not None:
            return distance, {"name": nearest["label"], "value": nearest["y"],
                              "series": self.name, "dataIndex": nearest["index"]}

    def value_at_index(self, index: int):
        for bar in self._bars:
            if bar["row"] == index:
                r = bar["rect"]
                if self._horizontal:
                    pos = QPointF(bar["endpoint"], r.center().y())
                else:
                    pos = QPointF(r.center().x(), bar["endpoint"])
                return {"name": bar["label"], "value": bar["y"], "rect": QRectF(r),
                        "series": self.name, "pos": pos, "dataIndex": bar["index"]}
        return None


# ---------------------------------------------------------------------------
# pictorialBar 象形柱图
# ---------------------------------------------------------------------------

class PictorialBarSeriesRenderer(BarSeriesRenderer):
    """象形柱图：以小图形（symbol）填充柱体。

    option 键：
    - ``symbol``: "rect" | "circle" | "pin"（默认 "rect"）；
    - ``symbolRepeat``: True 时按 symbolSize 沿柱方向重复堆叠小图形直至
      柱顶；整数时为固定重复次数（在柱长内均布）；
    - ``symbolSize``: 数值（边长）或 [宽, 高]。
    不支持 stack（同名槽位逻辑退化为各占一槽）。
    """

    def _stack_bases(self):  # 象形柱不堆叠
        return {}, {}

    def _symbol_size(self):
        ss = self.opt.get("symbolSize", 10)
        if isinstance(ss, (list, tuple)) and ss:
            w = _to_float(ss[0], 10.0)
            h = _to_float(ss[1], w) if len(ss) > 1 else w
            return max(2.0, w), max(2.0, h)
        v = _to_float(ss, 10.0)
        return max(2.0, v), max(2.0, v)

    def _symbol_center(self, bar, pos=None):
        """取最接近指针的实际符号中心。没有指针时取中间一格供键盘使用。"""
        from .cartesian_style import enabled
        sw, sh = self._symbol_size()
        unit = sw if self._horizontal else sh
        rect = bar["rect"]
        total = rect.width() if self._horizontal else rect.height()
        start = rect.left()+rect.right() if self._horizontal else rect.top()+rect.bottom()
        start -= bar["endpoint"]
        direction = 1 if bar["endpoint"] >= start else -1
        repeat = self.opt.get("symbolRepeat")
        styled = enabled(self)
        if repeat:
            n = max(1, int(total // unit) if repeat is True else int(_to_float(repeat, 1)))
            if styled:
                n = min(n, int(total)+1)
            step = unit if repeat is True and not styled and total >= unit else total / n
            at = (pos.x() if self._horizontal else pos.y()) if pos is not None else start+direction*total*.5
            k = min(n-1, max(0, int((at-start)*direction / step))) if step else 0
            offset = (k+.5)*step
        else:
            offset = total-min(unit,total)*.5 if styled else max(unit*.5,total-unit*.5)
        along = start + direction * offset
        return QPointF(along,bar["center"]) if self._horizontal else QPointF(bar["center"],along)

    def _bar_hit(self, pos):
        if not self._plot.contains(pos):
            return None
        sw, sh = self._symbol_size()
        nearest = None
        score = math.inf
        for bar in reversed(self._bars):
            rect = bar["rect"]
            if rect.isEmpty():
                continue
            across = abs((pos.y() if self._horizontal else pos.x()) - bar["center"])
            if across > (sh if self._horizontal else sw)*.5 + 2:
                continue
            center = self._symbol_center(bar, pos)
            dx = max(0., abs(pos.x()-center.x())-sw*.5)
            dy = max(0., abs(pos.y()-center.y())-sh*.5)
            gap = dx*dx + dy*dy
            # 保留既有的柱中线读数，但让符号间的留白优先交给下层真实图元。
            if gap > 4 and not rect.contains(pos):
                continue
            if gap < score:
                score = gap
                nearest = {"name":bar["label"], "value":bar["y"], "series":self.name,
                           "dataIndex":bar["index"], "pos":center}
                if not gap:
                    break
        if nearest is not None:
            return score, nearest

    def _draw_symbol(self, p, cx, cy, w, h):
        """以 (cx, cy) 为中心绘制一个小图形（w×h 外接框）。"""
        kind = str(self.opt.get("symbol") or "rect")
        r = min(w, h) / 2
        if kind == "circle":
            p.drawEllipse(QPointF(cx, cy), w / 2, h / 2)
        elif kind == "pin":
            path = QPainterPath()
            path.addEllipse(QPointF(cx, cy - h * 0.12), r, r)
            path.moveTo(cx - r * 0.55, cy + h * 0.12)
            path.lineTo(cx, cy + h * 0.52)
            path.lineTo(cx + r * 0.55, cy + h * 0.12)
            path.closeSubpath()
            p.drawPath(path)
        else:  # rect
            p.drawRoundedRect(QRectF(cx - w / 2, cy - h / 2, w, h), 2, 2)

    def paint(self, p: QPainter, anim_t: float) -> None:
        if not self._bars:
            return
        coord = self.chart.coord_for(self.opt)
        if not isinstance(coord, GridCoord):
            return
        val_axis = coord.x_axis if self._horizontal else coord.y_axis
        if self._paint_styled(p,anim_t):
            return
        sw, sh = self._symbol_size()
        repeat = self.opt.get("symbolRepeat", False)
        p.save()
        p.setClipRect(coord.plot)
        p.setPen(Qt.NoPen)
        p.setBrush(self.color())
        for bar in self._bars:
            y_t = self._animated_value(bar, anim_t)
            v1 = bar["v0"] + y_t
            if self._horizontal:
                pa = val_axis.map(bar["v0"], coord.plot.left(), coord.plot.right())
                pb = val_axis.map(v1, coord.plot.left(), coord.plot.right())
                along, cross = sw, sh
            else:
                pa = val_axis.map(bar["v0"], coord.plot.bottom(), coord.plot.top())
                pb = val_axis.map(v1, coord.plot.bottom(), coord.plot.top())
                along, cross = sh, sw
            direction = 1.0 if pb >= pa else -1.0
            total = abs(pb - pa)
            if total <= 0:
                continue
            if repeat is True:
                n = max(1, int(total // max(1.0, along)))
                offsets = [(k + 0.5) * along for k in range(n)]
                offsets = [o for o in offsets if o <= total] or [total / 2]
            elif repeat:
                n = max(1, int(_to_float(repeat, 1)))
                offsets = [(k + 0.5) * total / n for k in range(n)]
            else:
                offsets = [max(along / 2, total - along / 2)]
            for off in offsets:
                d = pa + direction * off
                if self._horizontal:
                    self._draw_symbol(p, d, bar["center"], along, cross)
                else:
                    self._draw_symbol(p, bar["center"], d, cross, along)
        p.restore()


# ---------------------------------------------------------------------------
# line 折线（完整版，覆盖 core 自检版）
# ---------------------------------------------------------------------------

def _pin_endpoints(entries, data, xs=None):
    """按数据顺序补齐有效端点。折线在替换显式横坐标前先按下标去重。"""
    n = len(data)
    if n < 2:
        return entries
    first_x = 0 if xs is None else xs[0]
    last_x = n - 1 if xs is None else xs[-1]
    first_y = _to_float(data[0], None)
    last_y = _to_float(data[-1], None)
    merged = list(entries)
    if first_y is not None and (not merged or merged[0][0] != first_x):
        merged.insert(0, (first_x, first_y))
    if last_y is not None and (not merged or merged[-1][0] != last_x):
        merged.append((last_x, last_y))
    return merged


def _index_window(coord, n, xs):
    """可见区间 [lo, hi)，显式横坐标仅在单调时才可按连续下标截取。"""
    if not isinstance(coord, GridCoord):
        return 0, n
    axis = coord.x_axis
    if axis.type == "category":
        low = axis.window_offset()
        high = low + axis._band_count() - 1
    elif axis.type == "value":
        low, high = sorted((axis.vmin, axis.vmax))
    else:
        return 0, n
    if not (math.isfinite(low) and math.isfinite(high) and low <= high):
        return 0, n
    if xs is None:
        return max(0, min(n, math.ceil(low))), max(0, min(n, math.floor(high) + 1))
    if _np is None:
        return 0, n
    # 与 AxisModel.local_index 一致。横坐标可重复、递减或折返，不重排原数据。
    x = _np.trunc(xs) if axis.type == "category" else xs
    reverse = x[0] > x[-1]
    ordered = x[::-1] if reverse else x
    if not _np.all(ordered[1:] >= ordered[:-1]):
        return 0, n
    lo = int(ordered.searchsorted(low, side="left"))
    hi = int(ordered.searchsorted(high, side="right"))
    return (n - hi, n - lo) if reverse else (lo, hi)


class _XYSeriesRenderer(SeriesRenderer):
    """折线和散点共用的数值轴反查，始终从当前原始数据读取提示值。"""

    def _nearest_value(self, coord, anchor):
        data = self.data_view()
        n = len(data)
        if not n:
            return None
        axis = coord.x_axis
        low, high = sorted((axis.vmin, axis.vmax))
        if isinstance(data, NumericBuffer) or getattr(data, "ndim", 0) == 1:
            first, end = _index_window(coord, n, None)
            if first >= end:
                return None
            i = max(first, min(end - 1, math.ceil(anchor - .5)))
        else:
            i = self._nearest_row(data, low, high, anchor)
            if i is None:
                return None
        x, y = parse_data_point(data[i], i)
        if y is None or not math.isfinite(y):
            return None
        return {"series": self.name, "value": y, "pos": coord.map_point(x, y),
                "x": float(x), "dataIndex": i}

    def _nearest_row(self, data, low, high, anchor):
        """有序数值表二分查找。乱序点按距离选择，不能重排折线或假定等间隔。"""
        if _np is not None and isinstance(data, _np.ndarray) and data.ndim == 2 \
                and data.shape[1] >= 2 and data.dtype.kind in "iuf":
            xs = data[:, 0]
            if getattr(self, "_x_order_revision", None) != self._stream_revision:
                self._x_order = (1 if _np.all(xs[:-1] <= xs[1:]) else
                                 -1 if _np.all(xs[:-1] >= xs[1:]) else 0)
                self._x_order_revision = self._stream_revision
            if self._x_order:
                ordered = xs[::self._x_order]
                j = int(ordered.searchsorted(anchor))
                offsets = (j - 1, j)
                if self._x_order < 0:
                    offsets = (len(xs) - j, len(xs) - j - 1)
                valid = (i for i in offsets if 0 <= i < len(xs) and low <= xs[i] <= high)
                i = min(valid, key=lambda i: abs(float(xs[i]) - anchor), default=None)
                if i is not None and i > 0 and xs[i - 1] == xs[i]:
                    # 重复横坐标取原始输入中的首项，与普通列表逐个比较一致。
                    if self._x_order > 0:
                        return int(ordered.searchsorted(xs[i]))
                    return len(xs) - int(ordered.searchsorted(xs[i], side="right"))
                return i
            distance = _np.abs(xs.astype(_np.float64, copy=False) - anchor)
            distance[~((xs >= low) & (xs <= high))] = _np.inf
            i = int(distance.argmin())
            return i if math.isfinite(distance[i]) else None
        best, distance, best_x = None, math.inf, math.inf
        for i, item in enumerate(data):
            x, y = parse_data_point(item, i)
            x = _to_float(x, None)
            if x is None or y is None or not low <= x <= high:
                continue
            delta = abs(x - anchor)
            if delta < distance or (delta == distance and x < best_x):
                best, distance, best_x = i, delta, x
        return best


class LineSeriesRenderer(_XYSeriesRenderer):
    """折线图（完整版，注册时覆盖 core 的 SimpleLineSeriesRenderer）。

    option 键：
    - ``smooth``: bool 或 0~1 平滑系数（Catmull-Rom → 贝塞尔）；
    - ``areaStyle``: dict 或真值，面积填充（透明渐变），
      ``areaStyle.opacity`` 可调（默认 0.22）；
    - ``step``: "start" | "middle" | "end" 阶梯线；
    - ``showSymbol``: 是否绘制数据点（默认 True）；显式 ``"auto"`` 时超过
      512 个可见点跳过符号，缺省与显式 True 的强制显示语义不变；
    - ``symbolSize``: 数据点直径 px（默认 6）；
    - ``lineStyle``: {"type": "solid|dashed|dotted", "width": px, "color": ...}；
    - 支持 grid / polar（闭合）/ singleAxis 坐标系；
    - ``update_option`` 旧→新数据逐点插值。
    """

    def __init__(self, chart, opt):
        super().__init__(chart, opt)
        self._points = []        # [QPointF|None]
        self._prev_points = []   # 上一次布局的点（同长度时用于兜底插值）
        self._entries = []       # [(x, y)]
        self._data_indices = None  # 采样位置到原数据下标，未采样时一一对应
        self._gpu_geometry = None
        self._gpu_entries = None
        self._segmented_geometry = None
        # 保留 gpuDirect 选项的读取语义；渲染由平台 RHI 统一承载。
        self._gpu_direct = bool(opt.get("gpuDirect", False))
        #: 矢量映射首用自检状态（见 _map_sampled_fast 的护栏说明）
        self._fast_map_checked = False
        self._fast_map_disabled = False
        self._last_symbol_count = 0

    @property
    def gpu_direct(self) -> bool:
        return self._gpu_direct

    def _line_viewport_px(self, coord, rect):
        """采样阈值所用的视口像素宽（优先绘图区宽度）。

        注意：``QRectF.width`` 是**方法**，必须取调用结果而非方法对象——
        直接 ``getattr(...)`` 拿到的是绑定方法，真值判断恒为真，随后在
        ``float()`` 处抛异常并被上游的容错分支吞掉，表现为「采样静默失效、
        全量点照旧渲染」。
        """
        if rect is None:
            return None
        plot_rect = getattr(coord, "plot", None)
        w = None
        if plot_rect is not None:
            getter = getattr(plot_rect, "width", None)
            if callable(getter):
                w = getter()
            elif isinstance(getter, (int, float)):
                w = getter
        if not isinstance(w, (int, float)) or w <= 0:
            w = rect.width() if callable(getattr(rect, "width", None)) \
                else rect.width
        return w if isinstance(w, (int, float)) and w > 0 else None

    def _line_indices(self, coord, values, xs, threshold, buckets, *, split_gaps=False):
        """只在可见区间内分桶，另取跨边界线段和光滑曲线所需的相邻点。"""
        n = len(values)
        lo, hi = _index_window(coord, n, xs)
        margin = 2 if self.opt.get("smooth") else 1
        start, stop = max(0, lo - margin), min(n, hi + margin)
        if lo == hi and lo in (0, n):
            # 全部点在窗口同一侧，没有穿过绘图区的线段。
            start = stop = lo
        if hi - lo <= max(threshold, buckets):
            if _np is None:
                return range(start, stop)
            return _np.arange(start, stop, dtype=_np.int64)
        visible = values[lo:hi]
        if _np is None:
            entries, _ = bucket_sample(visible, buckets)
            if not entries:
                return None
            middle = [i + lo for i, _ in _pin_endpoints(entries, visible)]
            return [*range(start, lo), *middle, *range(hi, stop)]
        if split_gaps:
            middle = _line_sample_indices(visible, buckets, None if xs is None else xs[lo:hi])
        else:
            middle = sample_indices(visible, buckets)
        if lo == 0 and hi == n:
            return middle
        return _np.concatenate((_np.arange(start, lo, dtype=_np.int64), middle + lo,
                                _np.arange(hi, stop, dtype=_np.int64)))

    def _sample_line(self, coord, rect):
        """先保留极值在原数据中的下标，再还原横坐标，允许重复或折返的 x。"""
        opts = sampling_options(self.opt)
        viewport_px = self._line_viewport_px(coord, rect)
        if not opts.enabled or not viewport_px:
            return None
        data = self.data_view()
        threshold = visible_threshold(viewport_px, opts.safety)
        if threshold < 2 or len(data) <= threshold:
            return None
        xs, ys = _sample_columns(data)
        if ys is None:
            return None
        values = ys.raw if isinstance(ys, NumericBuffer) else ys
        try:
            indices = self._line_indices(coord, values, xs, threshold, bucket_count(viewport_px),
                                         split_gaps=True)
        except (TypeError, ValueError):
            return None
        if indices is None:
            return None
        self._data_indices = indices
        if _np is not None and isinstance(values, _np.ndarray):
            x = indices if xs is None else xs[indices]
            return list(zip(x.tolist(), values[indices].tolist()))
        return [(i if xs is None else float(xs[i]), values[i]) for i in indices]

    def _numeric_arrays(self, coord, rect, *, direct=False):
        """映射标量缓冲区。直接画实线时，阈值内也能一次映射所有原始点。"""
        if _np is None or not isinstance(coord, GridCoord):
            return None
        if coord.y_axis.type != "value":
            return None
        if coord.x_axis.type != "value" and not (direct and coord.x_axis.type == "category"):
            return None
        data = self.data_view()
        if not isinstance(data, NumericBuffer) or not isinstance(data.raw, _np.ndarray):
            return None
        options = sampling_options(self.opt)
        viewport_px = self._line_viewport_px(coord, rect)
        if not options.enabled or not viewport_px:
            return None
        threshold = visible_threshold(viewport_px, options.safety)
        if threshold < 2 or (len(data) <= threshold and not direct):
            return None
        raw = data.raw
        if raw.ndim != 1:
            return None
        if len(data) <= threshold:
            # 与逐点布局一致，保留包括裁剪区外在内的所有点，不按像素桶取极值。
            indices = _np.arange(len(data), dtype=_np.int64)
        else:
            indices = self._line_indices(coord, raw, None, threshold, bucket_count(viewport_px),
                                         split_gaps=direct)
        values = _np.asarray(raw[indices], dtype=_np.float64)
        if direct and not _np.isfinite(values).all():
            valid = _np.isfinite(values)
            # 断点保留在原始下标域。只向坐标轴提交有限值，绘制时再按段取连续切片。
            if not valid.any():
                return indices, values, (_np.full(len(values),_np.nan),_np.full(len(values),_np.nan))
            finite = self._map_sampled_fast(coord, indices[valid], values[valid], as_points=False)
            if finite is None:
                return None
            px,py = _np.full(len(values),_np.nan),_np.full(len(values),_np.nan)
            px[valid],py[valid] = finite
            return indices,values,(px,py)
        mapped = self._map_sampled_fast(coord, indices, values, as_points=False)
        if mapped is None:
            return None
        return indices, values, mapped

    def _numeric_layout(self, coord, rect):
        arrays = self._numeric_arrays(coord, rect)
        if arrays is None:
            return None
        indices, values, (px, py) = arrays
        self._data_indices = indices
        self._points = [QPointF(float(x), float(y)) for x, y in zip(px, py)]
        self._entries = list(zip(indices.astype(_np.float64).tolist(), values.tolist()))
        return self._points

    def _canvas_geometry(self):
        return self._gpu_geometry if self._gpu_geometry is not None else self._segmented_geometry

    def _ensure_legacy_geometry(self):
        geometry = self._canvas_geometry()
        if geometry is None:
            return
        indices, values = self._gpu_entries
        self._data_indices = indices
        self._points = [QPointF(float(x), float(y)) if math.isfinite(y) else None for x, y in zip(*geometry)]
        self._entries = [(i, y if math.isfinite(y) else None)
                         for i,y in zip(indices.astype(_np.float64).tolist(),values.tolist())]
        self._segmented_geometry = None
        self._gpu_geometry = None
        self._gpu_entries = None

    # -- 布局 -------------------------------------------------------------
    def layout(self, rect: QRectF) -> None:
        self._pick_stroke = None
        gpu_layout = getattr(getattr(self.chart, "_viewport", None), "layout_line", None)
        if gpu_layout is not None and self.chart._option.get("chartStyle"):
            from .cartesian_style import enabled
            if enabled(self):
                gpu_layout = None
        if gpu_layout is not None and gpu_layout(self, rect):
            return
        coord = self.chart.coord_for(self.opt)
        self._ensure_legacy_geometry()
        self._prev_points = list(self._points)
        self._points = []
        self._entries = []
        self._data_indices = None
        self._gpu_geometry = None
        self._gpu_entries = None
        if coord is None:
            return
        single = getattr(coord, "kind", "") == "singleAxis"
        if single and self.visible and self.opt.get("showSymbol", True):
            coord._reserve_symbol_radius(max(1.0, _to_float(self.opt.get("symbolSize"), 6.0) / 2))
        if not single and self._numeric_layout(coord, rect) is not None:
            return
        # 运行时降采样（§8.2 保真承诺）：可见点数超过视口像素量级时才启用。
        # 阈值用**绘图区像素宽**（GridCoord.plot.width）而非坐标区宽：两者
        # 相差左右边距（实测 480 的坐标区里绘图区只有 408），用坐标区宽会
        # 多产出约 18% 的点，既浪费也削弱「逐像素列一桶」的对齐关系。
        sampled = self._sample_line(coord, rect)
        if sampled is not None:
            xs = [e[0] for e in sampled]
            ys = [e[1] for e in sampled]
            fast = self._map_sampled_fast(coord, xs, ys)
            if fast is not None:
                self._entries = sampled
                self._points = fast
                return
            for entry in sampled:
                x, y = parse_data_point(entry)
                self._entries.append((x, y))
                if y is None:
                    self._points.append(None)
                    continue
                try:
                    self._points.append(coord.map_point(y) if single
                                        else coord.map_point(x, y))
                except Exception:
                    self._points.append(None)
            return
        for i, item in enumerate(self.data_view()):
            x, y = parse_data_point(item, i)
            self._entries.append((x, y))
            if y is None:
                self._points.append(None)
                continue
            try:
                if single:
                    self._points.append(coord.map_point(y))
                else:
                    self._points.append(coord.map_point(x, y))
            except Exception:
                self._points.append(None)

    def _map_sampled_fast(self, coord, xs, ys, as_points=True):
        """采样点 → 屏幕坐标的**向量化**映射；不适用时返回 ``None``。

        逐点调 ``coord.map_point`` 每个点约 2.3 µs（实测 818 点 1.9 ms），
        在「多图同帧更新」场景下是主要开销之一。数值轴使用仿射映射，
        category 轴使用与其 ``AxisModel.map`` 完全相同的 band 中心语义，
        两者均可用 numpy 一次算完。日历坐标等语义不同的路径不走此分支。

        必须保持与 ``AxisModel.map`` 完全一致的数值语义：

        - 数字坐标非有限时回到可表示断点的点列，不能补成坐标轴上的点；
        - 映射结果保持浮点，不做 ``trunc``，与 ``QPointF`` 的坐标一致；
        - category 数字下标先按 ``int()`` 向零截断，再减 dataZoom 窗口偏移；
          空类目使用隐式下标范围计算 band，不能取 ``max(1, 0)``。
        """
        if _np is None or coord is None:
            return None
        if not isinstance(coord, GridCoord):
            return None
        x_axis = getattr(coord, "x_axis", None)
        y_axis = getattr(coord, "y_axis", None)
        if x_axis is None or y_axis is None:
            return None
        x_type = str(getattr(x_axis, "type", ""))
        if x_type not in ("value", "category") \
                or str(getattr(y_axis, "type", "")) != "value":
            return None
        plot = getattr(coord, "plot", None)
        if plot is None or len(xs) == 0:
            return None
        try:
            ax = _np.asarray(xs, dtype=_np.float64)
            ay = _np.asarray(ys, dtype=_np.float64)
            vmin = float(x_axis.vmin)
            vmax = float(x_axis.vmax)
            ymin = float(y_axis.vmin)
            ymax = float(y_axis.vmax)
        except (TypeError, ValueError):
            return None
        if ymax == ymin or not (math.isfinite(ymax) and math.isfinite(ymin)):
            return None
        left, right = plot.left(), plot.right()
        bottom, top = plot.bottom(), plot.top()
        if not _np.isfinite(ax).all() or not _np.isfinite(ay).all():
            return None
        if x_type == "category":
            indices = _np.trunc(ax) - float(x_axis.window_offset())
            bands = x_axis._band_count()
            if bands <= 1e-9:
                return None
            px = (right - left) / bands * (indices + 0.5) + left
        else:
            if vmax == vmin or not (math.isfinite(vmax) and math.isfinite(vmin)):
                return None
            if getattr(x_axis, "logarithmic", False):
                if _np.any(ax <= 0):
                    return None
                pos = (_np.log(ax) - math.log(vmin)) / (math.log(vmax) - math.log(vmin))
                px = pos * (right - left) + left
            else:
                px = (ax - vmin) / (vmax - vmin) * (right - left) + left
        if getattr(y_axis, "logarithmic", False):
            if _np.any(ay <= 0):
                return None
            pos = (_np.log(ay) - math.log(ymin)) / (math.log(ymax) - math.log(ymin))
            py = pos * (top - bottom) + bottom
        else:
            py = (ay - ymin) / (ymax - ymin) * (top - bottom) + bottom
        # 自检：首次使用时抽样比对矢量映射与逐点映射，一旦分歧即永久禁用。
        # 这条护栏的存在理由很实在——本快路径曾因「顺手对齐 int()」加了 trunc
        # 而与 map_point 的浮点语义不符，导致曲线整体偏移，但计数、非空等断言
        # 全部照旧通过，只有逐像素列极值比对才暴露。护栏让同类偏离**立刻可见**。
        if not self._fast_map_checked:
            self._fast_map_checked = True
            if not self._fast_map_matches(coord, ax, ay, px, py):
                self._fast_map_disabled = True
                return None
        if self._fast_map_disabled:
            return None
        if not as_points:
            return px, py
        return [QPointF(float(a), float(b)) for a, b in zip(px, py)]

    def _fast_map_matches(self, coord, ax, ay, px, py) -> bool:
        """抽样比对矢量映射与逐点映射是否一致（首用自检）。"""
        n = ax.size
        if n == 0:
            return True
        step = max(1, n // 8)
        for i in range(0, n, step):
            try:
                ref = coord.map_point(float(ax[i]), float(ay[i]))
            except Exception:  # noqa: BLE001
                return False
            if abs(ref.x() - float(px[i])) > 1e-9 \
                    or abs(ref.y() - float(py[i])) > 1e-9:
                return False
        return True

    def _animated_points(self, anim_t):
        """旧→新插值：长度一致时逐点 lerp；否则返回当前点列。"""
        self._ensure_legacy_geometry()
        cur = self._points
        if anim_t >= 1.0 or not self.chart.anim.is_running():
            return cur
        if self.prev_data is not None and len(self.prev_data) != len(self._entries):
            return cur
        prev_src = self._prev_points
        if self.prev_data is not None and len(self.prev_data) == len(self._entries):
            coord = self.chart.coord_for(self.opt)
            single = getattr(coord, "kind", "") == "singleAxis" if coord else False
            prev = []
            for i, item in enumerate(self.prev_data):
                x, y = parse_data_point(item, i)
                if y is None or coord is None:
                    prev.append(None)
                    continue
                try:
                    prev.append(coord.map_point(y) if single
                                else coord.map_point(x, y))
                except Exception:
                    prev.append(None)
            prev_src = prev
        if len(prev_src) != len(cur):
            return cur
        out = []
        for a, b in zip(prev_src, cur):
            if a is None or b is None:
                out.append(b)
            else:
                out.append(QPointF(_lerp(a.x(), b.x(), anim_t),
                                   _lerp(a.y(), b.y(), anim_t)))
        return out

    # -- 路径构建 ---------------------------------------------------------
    def _line_path(self, seg):
        """按 smooth / step 构建一段折线路径。seg: [QPointF]（≥1）。"""
        step = str(self.opt.get("step") or "")
        smooth = self.opt.get("smooth", False)
        if step in ("start", "middle", "end") and len(seg) >= 2:
            pts = [seg[0]]
            for a, b in zip(seg, seg[1:]):
                if step == "start":
                    pts.append(QPointF(a.x(), b.y()))
                elif step == "end":
                    pts.append(QPointF(b.x(), a.y()))
                else:  # middle
                    pts.append(QPointF((a.x() + b.x()) / 2, a.y()))
                    pts.append(QPointF((a.x() + b.x()) / 2, b.y()))
                pts.append(b)
            path = QPainterPath(pts[0])
            for pt in pts[1:]:
                path.lineTo(pt)
            return path, pts
        if smooth and len(seg) >= 2:
            k = smooth if isinstance(smooth, (int, float)) \
                and not isinstance(smooth, bool) else 0.5
            return _smooth_path(seg, k), seg
        path = QPainterPath(seg[0])
        for pt in seg[1:]:
            path.lineTo(pt)
        return path, seg

    def _baseline_y(self, coord):
        """面积填充基线（grid：0 值线收敛到 plot 内）。"""
        if isinstance(coord, GridCoord):
            ax = coord.y_axis
            lo, hi = sorted((ax.vmin, ax.vmax))
            v = min(max(0.0, lo), hi) if ax.type == "value" else 0.0
            return ax.map(v, coord.plot.bottom(), coord.plot.top())
        return None

    def _line_needs_path(self, polar):
        return bool(
            polar
            or self.opt.get("smooth")
            or str(self.opt.get("step") or "") in ("start", "middle", "end")
            or self.opt.get("areaStyle")
        )

    def _draw_symbols(self, painter, valid, color, anim_t):
        setting = self.opt.get("showSymbol", True)
        enabled = len(valid) <= 512 if setting == "auto" else bool(setting)
        if not enabled:
            return 0
        radius = max(1.0, _to_float(self.opt.get("symbolSize"), 6.0) / 2)
        radius *= max(0.2, anim_t)
        painter.setPen(QPen(color, 1.5))
        painter.setBrush(QColor(T("color.bg.elevated")))
        for point in valid:
            painter.drawEllipse(point, radius, radius)
        return len(valid)

    # -- 绘制 -------------------------------------------------------------
    def paint(self, p: QPainter, anim_t: float) -> None:
        if self._paint_styled(p,anim_t):
            return
        pts = self._animated_points(anim_t)
        valid = [pt for pt in pts if pt is not None]
        self._last_symbol_count = 0
        if not valid:
            return
        coord = self.chart.coord_for(self.opt)
        color = self.color()
        ls = self.opt.get("lineStyle") or {}
        width = _to_float(ls.get("width"), 2.0)
        if isinstance(ls.get("color"), str) and ls["color"]:
            color = QColor(ls["color"])

        # 分段（None 断点切开）
        segs = []
        seg = []
        for pt in pts:
            if pt is None:
                if seg:
                    segs.append(seg)
                    seg = []
            else:
                seg.append(pt)
        if seg:
            segs.append(seg)

        p.save()
        if isinstance(coord, GridCoord):
            p.setClipRect(coord.plot)
        polar = getattr(coord, "kind", "") == "polar"

        # 面积填充（先填充后描线）
        area = self.opt.get("areaStyle")
        if area:
            opacity = 0.22
            if isinstance(area, dict):
                opacity = _to_float(area.get("opacity"), 0.22)
            base_y = self._baseline_y(coord)
            for seg_pts in segs:
                if len(seg_pts) < 2:
                    continue
                path, spine = self._line_path(seg_pts)
                if polar:
                    path.lineTo(coord.center)
                    path.closeSubpath()
                    p.setPen(Qt.NoPen)
                    p.setBrush(_with_alpha(color, 255 * opacity))
                    p.drawPath(path)
                elif base_y is not None:
                    fill = QPainterPath(path)
                    fill.lineTo(QPointF(spine[-1].x(), base_y))
                    fill.lineTo(QPointF(spine[0].x(), base_y))
                    fill.closeSubpath()
                    top = min(pt.y() for pt in spine)
                    grad = QLinearGradient(QPointF(0, top), QPointF(0, base_y))
                    grad.setColorAt(0.0, _with_alpha(color, 255 * opacity))
                    grad.setColorAt(1.0, _with_alpha(color, 0))
                    p.setPen(Qt.NoPen)
                    p.setBrush(grad)
                    p.drawPath(fill)

        # 折线本体
        pen = QPen(color, width)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        lt = str(ls.get("type") or "solid")
        if lt in ("dashed", "dash"):
            pen.setStyle(Qt.DashLine)
        elif lt in ("dotted", "dot"):
            pen.setStyle(Qt.DotLine)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        for seg_pts in segs:
            if len(seg_pts) < 2:
                continue
            if not self._line_needs_path(polar):
                p.drawPolyline(QPolygonF(seg_pts))
                continue
            path, _ = self._line_path(seg_pts)
            if polar:
                path.closeSubpath()
            p.drawPath(path)

        self._last_symbol_count = self._draw_symbols(p, valid, color, anim_t)
        p.restore()

    # -- 交互 -------------------------------------------------------------
    def hit_test(self, pos: QPointF):
        coord = self.chart.coord_for(self.opt)
        found = self._stroke_hit(pos, coord)
        return found[1] if found else None

    def _stroke_hit(self, pos, coord, *, axis=False):
        from .stroke import Stroke
        plot = coord.plot if isinstance(coord, GridCoord) else None
        if plot is not None and not plot.contains(pos):
            return None
        geometry = self._canvas_geometry()
        source = geometry if geometry is not None else self._points
        stroke = getattr(self, "_pick_stroke", None)
        if stroke is None or stroke.source is not source:
            step = self.opt.get("step")
            stroke = self._pick_stroke = Stroke(
                source, arrays=geometry is not None, smooth=self.opt.get("smooth", False),
                step=step if step in ("start","middle","end") else None,
                closed=getattr(coord, "kind", "") == "polar")
        width = _to_float((self.opt.get("lineStyle") or {}).get("width"), 2.)
        size = _to_float(self.opt.get("symbolSize"), 6.) if self.opt.get("showSymbol", True) else 0.
        if width <= 0 and size <= 0:
            return None
        radius = max(10., width*.5, size*.5)
        nearest = stroke.nearest(pos, plot, float("inf") if axis else radius,
                                 line=width>0, with_anchor=True)
        if nearest is None:
            return None
        distance, best, position = nearest
        if geometry is not None:
            indices, values = self._gpu_entries
            index = int(indices[best])
            x, y = index, float(values[best])
        else:
            x, y = self._entries[best]
            index = best if self._data_indices is None else int(self._data_indices[best])
        if position is None:
            position = QPointF(float(stroke.x[best]), float(stroke.y[best]))
        return distance, {"name": self.name, "value": y, "series": self.name,
                          "dataIndex": index, "x": x, "pos": position}

    def value_at_index(self, index: int):
        data = self.data_view()
        # 采样只减少绘制项；tooltip 始终读取原始数据，不能用采样数组下标取数。
        coord = self.chart.coord_for(self.opt)
        if isinstance(coord, GridCoord) and coord.x_axis.type == "category":
            point = _category_point(data, coord.x_axis, index)
            if point is None:
                return None
            x, y, idx = point
        else:
            idx = self._full_index(index)
            if not isinstance(idx, int) or not (0 <= idx < len(data)):
                return None
            x, y = parse_data_point(data[idx], idx)
        if y is None:
            return None
        pos = None
        if coord is not None:
            try:
                pos = coord.map_point(y) if getattr(coord, "kind", "") == "singleAxis" \
                    else coord.map_point(x, y)
            except Exception:
                pos = None
        return {"name": self.name, "value": y, "series": self.name, "pos": pos,
                "x": x, "dataIndex": idx}


# ---------------------------------------------------------------------------
# scatter 散点
# ---------------------------------------------------------------------------

class ScatterSeriesRenderer(_XYSeriesRenderer):
    """散点图。

    option 键：
    - ``symbolSize``: 数值 → 固定直径 px；缺省且数据带第三维时按第三维
      在本系列内线性映射到 6~24px；否则默认 8px。
    数据项：数值 / [x, y] / [x, y, size] / {"value": [...]}。
    支持 grid / polar / singleAxis 坐标系。
    """

    def __init__(self, chart, opt):
        super().__init__(chart, opt)
        self._dots = []      # [dict(pt=QPointF, r=float, value, index, x)]
        #: 是否走了 large 像素桶聚合（聚合后每桶一个图元，语义见 sampling.py）
        self._aggregated = False

    def _large_enabled(self) -> bool:
        """是否启用 large 像素桶聚合。

        ``large: true`` 显式开启；``large: "auto"``（或未给出但 sampling
        开启）时按点数与视口宽度自动判定。判定统一走「保真承诺」的阈值：
        可见点数未超视口像素量级 → 不聚合。
        """
        raw = self.opt.get("large", "auto")
        if raw is False:
            return False
        opts = sampling_options(self.opt)
        return bool(raw) or opts.enabled

    def _large_dots(self, coord, rect, fixed):
        """只聚合可见标量数据，窗口足够窄时恢复原始点径与下标。"""
        if rect is None:
            return None
        plot = getattr(coord, "plot", None)
        px = plot.width() if plot is not None else rect.width()
        if px <= 0:
            return None
        data = self.data_view()
        n = len(data)
        threshold = visible_threshold(px, sampling_options(self.opt).safety)
        if threshold < 2 or n <= threshold:
            return None
        # 结构数据的横坐标和第三维有独立含义，保留原有逐点绘制语义。
        if not isinstance(data, NumericBuffer):
            if _np is not None and isinstance(data, _np.ndarray):
                if data.ndim != 1 or data.dtype.kind not in "iuf":
                    return None
            elif any(not isinstance(v, numbers.Real) or isinstance(v, bool) for v in data):
                return None
        raw = data.raw if isinstance(data, NumericBuffer) else data
        lo, hi = _index_window(coord, n, None)
        if hi <= lo:
            return []
        buckets = bucket_count(px)
        if hi - lo <= max(threshold, buckets):
            radius = self._symbol_radius(fixed, None, 0., 1.)
            dots = []
            for i in range(lo, hi):
                y = _to_float(raw[i], None)
                if y is not None:
                    dots.append({"pt": coord.map_point(i, y), "r": radius, "value": y,
                                 "index": i, "x": i})
            return dots
        aggregated, done = column_aggregate(raw[lo:hi], buckets)
        if not done:
            return None
        dots = []
        for b in aggregated:
            i = lo + b["index"]
            dots.append({"pt": coord.map_point(i, b["value"]), "r": 3.0,
                         "value": b["value"], "index": i, "x": i,
                         "count": b["count"], "min": b["min"], "max": b["max"]})
        self._aggregated = True
        return dots

    @staticmethod
    def _symbol_radius(size, third, zmin, zmax):
        if isinstance(size, (list, tuple)) and len(size) >= 2:
            # 点径区间按数据第三维线性映射。
            lo = max(1.0, (_to_float(size[0], 6.0) or 6.0) / 2)
            hi = max(lo, (_to_float(size[1], 24.0) or 24.0) / 2)
        elif isinstance(size, numbers.Real):
            return max(1.0, size / 2)
        elif third is not None:
            lo, hi = 3.0, 12.0
        else:
            return 4.0
        f = .5 if zmax == zmin or third is None else (third - zmin) / (zmax - zmin)
        return _lerp(lo, hi, f)

    # -- 布局 -------------------------------------------------------------
    def _third_dim(self, item):
        v = item.get("value") if isinstance(item, dict) else item
        if _is_data_row(v) and len(v) >= 3:
            return _to_float(v[2], None)
        return None

    def layout(self, rect: QRectF) -> None:
        self._dots = []
        self._dot_index = self._scatter_scale = None
        self._aggregated = False
        coord = self.chart.coord_for(self.opt)
        if coord is None:
            return
        single = getattr(coord, "kind", "") == "singleAxis"
        # symbolSize 允许标量（固定点径）或 [min, max]（第三维映射区间）
        _sz = self.opt.get("symbolSize")
        fixed = _to_float(_sz, None) if not isinstance(_sz, (list, tuple)) else _sz
        # large 模式：百万级散点逐点绘制既不可行也无意义（远超屏幕可分辨
        # 能力），改为按像素桶聚合，每桶一个图元。阈值与折线同源：可见点数
        # 未超视口像素量级时不聚合。
        if self._large_enabled() and not single:
            dots = self._large_dots(coord, rect, fixed)
            if dots is not None:
                self._dots = dots
                self._index_dots(coord)
                return
        self._single_offset = _to_float(self.opt.get("offset"), 0.) if single else 0.
        thirds = [self._third_dim(it) for it in self.data_view()]
        known = [t for t in thirds if t is not None]
        zmin = min(known) if known else 0.0
        zmax = max(known) if known else 1.0
        for i, item in enumerate(self.data_view()):
            x, y = parse_data_point(item, i)
            if y is None:
                continue
            try:
                pt = coord.map_point(y) if single else coord.map_point(x, y)
            except Exception:
                continue
            if single:
                pt.setY(pt.y()+self._single_offset)
            r = self._symbol_radius(fixed, thirds[i], zmin, zmax)
            self._dots.append({"pt": pt, "r": r, "value": y,
                               "index": i, "x": x})
        self._index_dots(coord)
        if single and self.visible:
            radius = max((d["r"] for d in self._dots), default=0.0)
            if isinstance(self, EffectScatterSeriesRenderer) and radius:
                radius = max(3.0, radius) * self._scale
            coord._reserve_symbol_radius(radius + abs(self._single_offset))

    def _index_dots(self,coord):
        from .styles import preset
        if preset(self.chart._option) and isinstance(coord,GridCoord):
            from .cartesian_style import DotIndex
            from .extensions import native
            if native(self.opt.get("type")):
                self._dot_index = DotIndex(self,coord)

    # -- 绘制 -------------------------------------------------------------
    def paint(self, p: QPainter, anim_t: float) -> None:
        if not self._dots or self._paint_styled(p,anim_t):
            return
        p.save()
        coord = self.chart.coord_for(self.opt)
        if isinstance(coord, GridCoord):
            p.setClipRect(coord.plot)
        color = self.color()
        if self._aggregated:
            # 聚合模式：每像素桶一个方块，桶内点数越多越不透明——这是密度
            # 语义，与逐点绘制大小无关；尺寸取像素级 2px 保证列间不重叠。
            p.setPen(Qt.NoPen)
            scale = max(0.0, anim_t)
            for d in self._dots:
                # 桶内点数越多越不透明（密度语义），上限 235 留出叠加余地
                alpha = 90 + min(145, 12 * int(math.log2(max(1, d["count"]))))
                p.setBrush(_with_alpha(color, alpha))
                pt = d["pt"]
                side = 2.0 * scale
                if side <= 0:
                    continue
                p.drawRect(QRectF(pt.x() - side / 2, pt.y() - side / 2,
                                  side, side))
            p.restore()
            return
        p.setPen(QPen(_with_alpha(color, 230), 1))
        p.setBrush(_with_alpha(color, 190))
        scale = max(0.0, anim_t)
        for d in self._dots:
            r = d["r"] * scale
            if r <= 0:
                continue
            p.drawEllipse(d["pt"], r, r)
        p.restore()

    # -- 交互 -------------------------------------------------------------
    def hit_test(self, pos: QPointF):
        best = None
        best_d = 1e9
        index = getattr(self,"_dot_index",None)
        coord = self.chart.coord_for(self.opt)
        if (index or isinstance(coord, GridCoord)) and not coord.plot.contains(pos):
            return None
        for d in index.near(pos) if index else self._dots:
            if d["r"] <= 0 or "color" in d and not d["color"].alpha():
                continue
            dist = math.hypot(d["pt"].x() - pos.x(), d["pt"].y() - pos.y())
            if dist <= max(d["r"], 4.0) + 3 and (dist < best_d or (
                    best and dist==best_d and d["index"]<best["index"])):
                best_d = dist
                best = d
        if best is None:
            return None
        return {"name": self.name, "value": best["value"],
                "series": self.name, "dataIndex": best["index"], "x": best["x"],
                "pos": QPointF(best["pt"]), "color": best.get("color")}

    def value_at_index(self, index: int):
        coord = self.chart.coord_for(self.opt)
        if isinstance(coord, GridCoord) and coord.x_axis.type == "category":
            point = _category_point(self.data_view(), coord.x_axis, index)
            if point is None:
                return None
            x, y, idx = point
            return {"name": self.name, "value": y, "series": self.name,
                    "pos": coord.map_point(x, y), "dataIndex": idx, "x": x}
        idx = self._full_index(index)
        for d in self._dots:
            if d["index"] == idx:
                return {"name": self.name, "value": d["value"],
                        "series": self.name, "pos": d["pt"], "x": d["x"], "dataIndex": idx,
                        "color": d.get("color")}
        return None


# ---------------------------------------------------------------------------
# effectScatter 涟漪散点
# ---------------------------------------------------------------------------

class EffectScatterSeriesRenderer(_AnimatedSeries, ScatterSeriesRenderer):
    """涟漪散点：散点 + QTimer 驱动的扩散圆动画。

    option 键：
    - ``rippleEffect``: {"period": 秒（默认 3）, "scale": 扩散倍数（默认 2.6）}；
    - 其余同 scatter（symbolSize / 第三维映射）。

    动画仅在图表激活且系列可见时推进，配置重建时立即停止并释放定时器。
    """

    _TICK_MS = 40

    def __init__(self, chart, opt):
        super().__init__(chart, opt)
        self._phase = 0.0
        ripple = self.opt.get("rippleEffect") or {}
        self._period = max(0.2, _to_float(ripple.get("period"), 3.0))
        self._scale = max(1.2, _to_float(ripple.get("scale"), 2.6))
        from .routes import data_clock
        from .styles import preset
        static = bool(preset(chart._option)) and ripple.get("static",False)
        if not static and not data_clock(chart,ripple):
            self._create_effect_timer(self._TICK_MS)

    def _tick(self):
        """推进涟漪相位并请求重绘（测试可手动调用）。"""
        self._phase = (self._phase + self._TICK_MS / (self._period * 1000.0)) % 1.0
        self.chart.update()

    def paint(self, p: QPainter, anim_t: float) -> None:
        if self._paint_styled(p,anim_t):
            return
        super().paint(p, anim_t)
        if not self._dots:
            return
        color = self.color()
        p.save()
        coord = self.chart.coord_for(self.opt)
        if isinstance(coord, GridCoord):
            p.setClipRect(coord.plot)
        p.setBrush(Qt.NoBrush)
        for d in self._dots:
            r0 = max(d["r"], 3.0)
            rr = r0 * (1.0 + self._phase * (self._scale - 1.0))
            alpha = 140 * (1.0 - self._phase)
            p.setPen(QPen(_with_alpha(color, alpha), 1.6))
            p.drawEllipse(d["pt"], rr, rr)
        p.restore()


# ---------------------------------------------------------------------------
# candlestick K线
# ---------------------------------------------------------------------------

class CandlestickSeriesRenderer(SeriesRenderer):
    """K线（OHLC）。数据项：[开, 收, 最低, 最高]（或 {"value": [...]}）。

    配色遵循 A 股习惯：红涨绿跌 —— 涨（收 ≥ 开）用 ``color.danger``，
    跌用 ``color.success``；可用 option 键 ``colorUp`` / ``colorDown``
    覆盖（如美股习惯可传 colorUp=绿色、colorDown=红色）。

    option 键：``barWidth``（实体宽 px，缺省为 band 的 60%，上限 24）、
    ``colorUp`` / ``colorDown``；``update_option`` 同长度数据逐值插值。
    """

    def __init__(self, chart, opt):
        super().__init__(chart, opt)
        self._items = []   # [dict(cx, open, close, low, high, w, x, index, prev)]

    # -- 布局 -------------------------------------------------------------
    def layout(self, rect: QRectF) -> None:
        self._items = []
        coord = self.chart.coord_for(self.opt)
        if not isinstance(coord, GridCoord):
            return
        band = coord.x_axis.band_width(coord.plot.left(), coord.plot.right())
        if band <= 0:
            band = coord.plot.width() / max(1, len(self.data()))
        w = _to_float(self.opt.get("barWidth"), None)
        from .cartesian_style import enabled
        if enabled(self):
            from .financial import layout_candles
            layout_candles(self,coord)
            return
        w = max(3.0, min(w, band * 0.9)) if w else min(band * 0.6, 24.0)
        prev = self.prev_data if isinstance(self.prev_data, list) else None
        for i, item in enumerate(self.data()):
            nums = _datum_list(item)
            if not nums or len(nums) < 4:
                continue
            o, c, lo, hi = nums[0], nums[1], nums[2], nums[3]
            x = i  # OHLC 数组不含类别，按下标对位 xAxis 类别
            cx = coord.x_axis.map(x, coord.plot.left(), coord.plot.right())
            prev_nums = None
            if prev is not None and i < len(prev):
                prev_nums = _datum_list(prev[i])
            self._items.append({
                "cx": cx, "open": o, "close": c, "low": lo, "high": hi,
                "w": w, "x": x, "index": i,
                "prev": prev_nums[:4] if prev_nums and len(prev_nums) >= 4 else None,
            })

    # -- 配色 -------------------------------------------------------------
    def _up_color(self):
        c = self.opt.get("colorUp")
        return QColor(c) if isinstance(c, str) and c else QColor(T("color.danger"))

    def _down_color(self):
        c = self.opt.get("colorDown")
        return QColor(c) if isinstance(c, str) and c else QColor(T("color.success"))

    # -- 绘制 -------------------------------------------------------------
    def paint(self, p: QPainter, anim_t: float) -> None:
        if not self._items:
            return
        coord = self.chart.coord_for(self.opt)
        if not isinstance(coord, GridCoord):
            return
        if self._paint_styled(p,anim_t):
            return
        ax = coord.y_axis
        up, down = self._up_color(), self._down_color()
        p.save()
        p.setClipRect(coord.plot)
        for it in self._items:
            if it["prev"] is not None and anim_t < 1.0:
                o, c, lo, hi = (
                    _lerp(it["prev"][k], v, anim_t)
                    for k, v in enumerate((it["open"], it["close"],
                                           it["low"], it["high"]))
                )
            elif anim_t < 1.0:
                # 入场：自开盘价向四周生长
                o = it["open"]
                c = _lerp(it["open"], it["close"], anim_t)
                lo = _lerp(it["open"], it["low"], anim_t)
                hi = _lerp(it["open"], it["high"], anim_t)
            else:
                o, c, lo, hi = it["open"], it["close"], it["low"], it["high"]
            yo = ax.map(o, coord.plot.bottom(), coord.plot.top())
            yc = ax.map(c, coord.plot.bottom(), coord.plot.top())
            yl = ax.map(lo, coord.plot.bottom(), coord.plot.top())
            yh = ax.map(hi, coord.plot.bottom(), coord.plot.top())
            rising = c >= o
            color = up if rising else down
            cx, w = it["cx"], it["w"]
            # 影线
            p.setPen(QPen(color, 1.2))
            p.drawLine(QPointF(cx, yh), QPointF(cx, yl))
            # 实体
            body = QRectF(cx - w / 2, min(yo, yc), w, max(1.0, abs(yc - yo)))
            p.setPen(QPen(color, 1))
            p.setBrush(color)
            p.drawRect(body)
        p.restore()

    # -- 交互 -------------------------------------------------------------
    def hit_test(self, pos: QPointF):
        coord = self.chart.coord_for(self.opt)
        if not isinstance(coord, GridCoord):
            return None
        from .financial import hit_candle
        return hit_candle(self, coord, pos)

    def value_at_index(self, index: int):
        if hasattr(self,"_quote_groups"):
            from .financial import lookup
            return lookup(self,index)
        coord = self.chart.coord_for(self.opt)
        idx = self._full_index(index)  # dataZoom 窗口偏移换算
        for it in self._items:
            if it["index"] == idx:
                pos = None
                if isinstance(coord, GridCoord):
                    yc = coord.y_axis.map(it["close"], coord.plot.bottom(),
                                          coord.plot.top())
                    pos = QPointF(it["cx"], yc)
                return {"name": _axis_label(coord.x_axis, it["x"]),
                        "value": it["close"], "up": it["close"]>=it["open"],
                        "series": self.name, "pos": pos, "dataIndex": it["index"]}
        return None


# ---------------------------------------------------------------------------
# boxplot 箱线
# ---------------------------------------------------------------------------

class BoxplotSeriesRenderer(SeriesRenderer):
    """箱线图。数据项：[min, Q1, 中位, Q3, max]（或 {"value": [...]}）。

    option 键：``barWidth``（箱体宽 px，缺省 band 的 50%，上限 28）。
    绘制：箱体（Q1~Q3 半透明填充 + 描边）+ 中位线 + 上下须线（含端帽）。
    """

    def __init__(self, chart, opt):
        super().__init__(chart, opt)
        self._items = []   # [dict(cx, w, vals=[5], x, index)]

    def layout(self, rect: QRectF) -> None:
        self._items = []
        coord = self.chart.coord_for(self.opt)
        if not isinstance(coord, GridCoord):
            return
        band = coord.x_axis.band_width(coord.plot.left(), coord.plot.right())
        if band <= 0:
            band = coord.plot.width() / max(1, len(self.data()))
        w = _to_float(self.opt.get("barWidth"), None)
        w = max(4.0, min(w, band * 0.9)) if w else min(band * 0.5, 28.0)
        from .cartesian_style import enabled
        self._box_style = enabled(self)
        data = self.data_view()
        start,stop = 0,len(data)
        if self._box_style:
            from .financial import _window
            start,stop,_ = _window(coord,len(data))
        for i in range(start,stop):
            item = data[i]
            nums = _datum_list(item)
            if not nums or len(nums) < 5:
                continue
            x = i  # 五元数组不含类别，按下标对位 xAxis 类别
            cx = coord.x_axis.map(x, coord.plot.left(), coord.plot.right())
            if self.opt.get("bandOffset") is not None and self.chart._option.get("chartStyle"):
                cx += band * _to_float(self.opt["bandOffset"], 0.)
            self._items.append({"cx": cx, "w": w, "vals": nums[:5],
                                "x": x, "index": i})
            if self._box_style:
                self._items[-1]["meta"] = item if isinstance(item,dict) else {}

    def paint(self, p: QPainter, anim_t: float) -> None:
        if not self._items:
            return
        coord = self.chart.coord_for(self.opt)
        if not isinstance(coord, GridCoord):
            return
        if self._paint_styled(p,anim_t):
            return
        ax = coord.y_axis
        color = self.color()
        p.save()
        p.setClipRect(coord.plot)
        for it in self._items:
            vmin, q1, med, q3, vmax = it["vals"]
            mid = (q1 + q3) / 2
            if anim_t < 1.0:  # 入场：自箱体中线向两端展开
                vmin = _lerp(mid, vmin, anim_t)
                vmax = _lerp(mid, vmax, anim_t)
                q1 = _lerp(mid, q1, anim_t)
                q3 = _lerp(mid, q3, anim_t)
                med = _lerp(mid, med, anim_t)
            y_min = ax.map(vmin, coord.plot.bottom(), coord.plot.top())
            y_q1 = ax.map(q1, coord.plot.bottom(), coord.plot.top())
            y_med = ax.map(med, coord.plot.bottom(), coord.plot.top())
            y_q3 = ax.map(q3, coord.plot.bottom(), coord.plot.top())
            y_max = ax.map(vmax, coord.plot.bottom(), coord.plot.top())
            cx, w = it["cx"], it["w"]
            # 须线 + 端帽
            p.setPen(QPen(color, 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawLine(QPointF(cx, y_max), QPointF(cx, y_min))
            p.drawLine(QPointF(cx - w / 4, y_min), QPointF(cx + w / 4, y_min))
            p.drawLine(QPointF(cx - w / 4, y_max), QPointF(cx + w / 4, y_max))
            # 箱体
            box = QRectF(cx - w / 2, min(y_q1, y_q3), w, max(1.0, abs(y_q3 - y_q1)))
            p.setPen(QPen(color, 1.4))
            p.setBrush(_with_alpha(color, 60))
            p.drawRect(box)
            # 中位线
            p.setPen(QPen(color, 2))
            p.drawLine(QPointF(cx - w / 2, y_med), QPointF(cx + w / 2, y_med))
        p.restore()

    def hit_test(self, pos: QPointF):
        coord = self.chart.coord_for(self.opt)
        if not isinstance(coord, GridCoord):
            return None
        from .boxes import hit
        return hit(self, coord, pos)

    def value_at_index(self, index: int):
        coord = self.chart.coord_for(self.opt)
        idx = self._full_index(index)  # dataZoom 窗口偏移换算
        for it in self._items:
            if it["index"] == idx:
                if getattr(self,"_box_style",False):
                    from .boxes import info
                    return info(self,coord,it)
                pos = None
                if isinstance(coord, GridCoord):
                    y_med = coord.y_axis.map(it["vals"][2], coord.plot.bottom(),
                                             coord.plot.top())
                    pos = QPointF(it["cx"], y_med)
                return {"name": _axis_label(coord.x_axis, it["x"]),
                        "value": it["vals"][2],
                        "series": self.name, "pos": pos}
        return None


# ---------------------------------------------------------------------------
# heatmap 热力（grid 直角 + calendar 日历）
# ---------------------------------------------------------------------------

class HeatmapSeriesRenderer(SeriesRenderer):
    """热力图。

    - Grid 直角热力：xAxis / yAxis 均为 category，数据项 [x, y, value]
      （x/y 为类别名或下标），按 band 填格；
    - 日历热力：``coordinateSystem: "calendar"``，数据项 [日期, value]，
      GitHub 风格逐格填充（圆角小格）。

    色带：默认 ``color.primary.subtle`` → ``color.primary`` 按值线性插值；
    option 含 ``visualMap``（顶层，经 chart 内部 option 引用读取）时按
    ``visualMap.min/max`` 与 ``visualMap.inRange.colors`` 映射。
    """

    def __init__(self, chart, opt):
        super().__init__(chart, opt)
        self._cells = []   # [dict(rect, value, label)]
        self._calendar = False

    # -- 数据 -------------------------------------------------------------
    def _parse_items(self):
        """同时记录过滤前的下标，以便从格子取回同一份原始值。"""
        out = []
        self._cell_indices = []
        for index,item in enumerate(self.data()):
            v = item.get("value") if isinstance(item, dict) else item
            if not isinstance(v, (list, tuple)) or len(v) < 2:
                continue
            if self._calendar:
                val = _to_float(v[1], None)
                if val is not None:
                    out.append((v[0], None, val))
                    self._cell_indices.append(index)
            else:
                if len(v) < 3:
                    continue
                val = _to_float(v[2], None)
                if val is not None:
                    out.append((v[0], v[1], val))
                    self._cell_indices.append(index)
        return out

    def _colors_and_range(self, items):
        """→ (colors, vmin, vmax)：visualMap 优先，否则默认色带 + 数据范围。"""
        vm = self.chart._option_ref().get("visualMap")
        colors = None
        vmin = vmax = None
        if isinstance(vm, dict):
            in_range = vm.get("inRange") or {}
            if isinstance(in_range.get("colors"), list) \
                    and in_range["colors"]:
                colors = in_range["colors"]
            vmin = _to_float(vm.get("min"), None)
            vmax = _to_float(vm.get("max"), None)
        if colors is None:
            colors = [T("color.primary.subtle"), T("color.primary")]
        vals = [v for _, _, v in items]
        if vmin is None:
            vmin = min(vals) if vals else 0.0
        if vmax is None:
            vmax = max(vals) if vals else 1.0
        return colors, vmin, vmax

    # -- 布局 -------------------------------------------------------------
    def layout(self, rect: QRectF) -> None:
        self._cells = []
        self._heat_index = None
        coord = self.chart.coord_for(self.opt)
        self._calendar = isinstance(coord, CalendarCoord)
        from .cartesian_style import enabled
        if enabled(self) and isinstance(coord,(CalendarCoord,GridCoord)):
            from .cells import heat
            heat(self,coord,rect)
            return
        items = self._parse_items()
        if not items or coord is None:
            return
        colors, vmin, vmax = self._colors_and_range(items)
        span = vmax - vmin
        for index,(x, y, val) in zip(self._cell_indices,items):
            t = 0.5 if span == 0 else (val - vmin) / span
            color = _ramp_color(colors, t)
            if self._calendar:
                r = coord.cell_rect(x)
                if r.isNull():
                    continue
                label = str(x)
                cell = r.adjusted(1, 1, -1, -1)
            else:
                if not isinstance(coord, GridCoord):
                    continue
                px = coord.x_axis.map(x, coord.plot.left(), coord.plot.right())
                py = coord.y_axis.map(y, coord.plot.bottom(), coord.plot.top())
                bw = coord.x_axis.band_width(coord.plot.left(), coord.plot.right()) or 10.0
                bh = coord.y_axis.band_width(coord.plot.bottom(), coord.plot.top()) or 10.0
                label = f"{_axis_label(coord.x_axis, x)}, {_axis_label(coord.y_axis, y)}"
                cell = QRectF(px - bw / 2 + 1, py - bh / 2 + 1,
                              bw - 2, bh - 2)
            self._cells.append({"rect": cell, "value": val, "index": index,
                                "label": label, "color": color})

    # -- 绘制 -------------------------------------------------------------
    def paint(self, p: QPainter, anim_t: float) -> None:
        if self._paint_styled(p,anim_t) or not self._cells:
            return
        p.save()
        coord = self.chart.coord_for(self.opt)
        if isinstance(coord, GridCoord):
            p.setClipRect(coord.plot)
        p.setPen(Qt.NoPen)
        radius = 2.0 if self._calendar else 0.0
        for cell in self._cells:
            c = QColor(cell["color"])
            c.setAlpha(int(255 * max(0.15, anim_t)))
            p.setBrush(c)
            if radius:
                p.drawRoundedRect(cell["rect"], radius, radius)
            else:
                p.drawRect(cell["rect"])
        p.restore()

    # -- 交互 -------------------------------------------------------------
    def hit_test(self, pos: QPointF):
        if hasattr(self,"_cell_rows"):
            from .cells import info
            if self._cell_rect.contains(pos):
                for cell in reversed(self._cells):
                    if cell["rect"].contains(pos):
                        return info(self,cell)
            return None
        coord = self.chart.coord_for(self.opt)
        if isinstance(coord, GridCoord) and not coord.plot.contains(pos):
            return None
        # 无效项和日历范围外日期已经过滤。以绘制时保留的源行号反查，重叠时取最上层。
        if len(self._cells)>=512 and not self._calendar:
            from .heat_tiles import Index
            if self._heat_index is None:
                self._heat_index = Index(self._cells)
            candidates = self._heat_index.candidates(pos)
        else:
            candidates = reversed(self._cells)
        for cell in candidates:
            if cell["rect"].adjusted(-1, -1, 1, 1).contains(pos):
                return {"name": cell["label"], "value": cell["value"],
                        "series": self.name, "dataIndex": cell["index"],
                        "pos": cell["rect"].center(), "color": QColor(cell["color"])}
        return None


# ---------------------------------------------------------------------------
# parallel 平行坐标
# ---------------------------------------------------------------------------

class ParallelSeriesRenderer(SeriesRenderer):
    """平行坐标：自带多条垂直轴，每行数据一条折线穿轴，半透明多系列。

    维度名来源：顶层 option ``parallelAxis``（[{"name":..,"min":..,"max":..}
    或字符串列表]）；缺省时若本系列 data 第一行全为字符串则取其为维度名
    （该行不参与绘制），否则自动生成 dim0..dimN。
    数据：每行一个等长数值列表。
    """

    def __init__(self, chart, opt):
        super().__init__(chart, opt)
        self._axes = []    # [dict(name, x, vmin, vmax)]（vmin/vmax 数据范围）
        self._rows = []    # [dict(pts=[QPointF], values=[float], index)]
        self._area = QRectF()

    # -- 维度 -------------------------------------------------------------
    def _raw_rows(self):
        rows = []
        for item in self.data():
            nums = _datum_list(item)
            if nums is not None:
                rows.append(nums)
                continue
            v = item.get("value") if isinstance(item, dict) else item
            if isinstance(v, (list, tuple)) and v \
                    and all(isinstance(x, str) for x in v):
                rows.append(list(v))  # 字符串行：候选维度名
        return rows

    def _dims(self, rows):
        pa = self.chart._option_ref().get("parallelAxis")
        dims = []
        if isinstance(pa, list) and pa:
            for d in pa:
                if isinstance(d, dict):
                    dims.append({"name": str(d.get("name") or f"dim{len(dims)}"),
                                 "min": _to_float(d.get("min"), None),
                                 "max": _to_float(d.get("max"), None)})
                else:
                    dims.append({"name": str(d), "min": None, "max": None})
            return dims, rows
        if rows and all(isinstance(x, str) for x in rows[0]):
            names = rows[0]
            return [{"name": n, "min": None, "max": None} for n in names], rows[1:]
        n = max((len(r) for r in rows), default=0)
        return [{"name": f"dim{i}", "min": None, "max": None} for i in range(n)], rows

    # -- 布局 -------------------------------------------------------------
    def layout(self, rect: QRectF) -> None:
        self._axes = []
        self._rows = []
        rows = self._raw_rows()
        dims, rows = self._dims(rows)
        rows = [r for r in rows if all(_to_float(x, None) is not None for x in r)]
        if not dims or not rows:
            return
        n = len(dims)
        self._area = QRectF(rect.left() + 40, rect.top() + 34,
                            max(40.0, rect.width() - 80),
                            max(30.0, rect.height() - 34 - 26))
        for j, dim in enumerate(dims):
            x = self._area.left() + (self._area.width() * j / (n - 1) if n > 1
                                     else self._area.width() / 2)
            col = [r[j] for r in rows if j < len(r)]
            lo = dim["min"] if dim["min"] is not None else (min(col) if col else 0.0)
            hi = dim["max"] if dim["max"] is not None else (max(col) if col else 1.0)
            if lo == hi:
                hi = lo + 1.0
            self._axes.append({"name": dim["name"], "x": x,
                               "vmin": lo, "vmax": hi})
        for i, r in enumerate(rows):
            pts = []
            for j, ax in enumerate(self._axes):
                v = r[j] if j < len(r) else ax["vmin"]
                f = (v - ax["vmin"]) / (ax["vmax"] - ax["vmin"])
                f = max(0.0, min(1.0, f))
                pts.append(QPointF(ax["x"],
                                   self._area.bottom() - f * self._area.height()))
            self._rows.append({"pts": pts, "values": list(r), "index": i})

    # -- 绘制 -------------------------------------------------------------
    def paint(self, p: QPainter, anim_t: float) -> None:
        if not self._axes:
            return
        p.save()
        # 兜底 grid 坐标系对平行坐标无意义，覆盖其轴线背景
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T("color.bg.base")))
        p.drawRect(QRectF(self._area.left() - 40, self._area.top() - 34,
                          self._area.width() + 80, self._area.height() + 60))
        color = self.color()
        # 数据线（半透明，多条重叠可见）
        pen = QPen(_with_alpha(color, 110), 1.6)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        reveal = max(0.0, min(1.0, anim_t))
        for row in self._rows:
            pts = row["pts"]
            if len(pts) < 2:
                continue
            if reveal < 1.0:
                # 入场：按进度自左向右揭示
                total = len(pts) - 1
                upto = reveal * total
                seg = []
                for k, pt in enumerate(pts):
                    if k <= int(upto):
                        seg.append(pt)
                    elif k == int(upto) + 1:
                        f = upto - int(upto)
                        seg.append(QPointF(_lerp(pts[k - 1].x(), pt.x(), f),
                                           _lerp(pts[k - 1].y(), pt.y(), f)))
                if len(seg) >= 2:
                    p.drawPolyline(seg)
            else:
                p.drawPolyline(pts)
        # 轴 + 标签
        c_axis = QColor(T("color.border.strong"))
        c_text = QColor(T("color.text.secondary"))
        font = chart_font(T("font.xs"))
        p.setFont(font)
        fm = QFontMetricsF(font)
        for ax in self._axes:
            p.setPen(QPen(c_axis, 1))
            p.drawLine(QPointF(ax["x"], self._area.top()),
                       QPointF(ax["x"], self._area.bottom()))
            p.setPen(c_text)
            p.drawText(QRectF(ax["x"] - 50, self._area.top() - fm.height() - 6,
                              100, fm.height()),
                       Qt.AlignHCenter | Qt.AlignBottom, ax["name"])
            p.drawText(QRectF(ax["x"] - 50, self._area.top() + 2, 100, fm.height()),
                       Qt.AlignHCenter | Qt.AlignTop, format_value(ax["vmax"]))
            p.drawText(QRectF(ax["x"] - 50,
                              self._area.bottom() - fm.height() - 2, 100, fm.height()),
                       Qt.AlignHCenter | Qt.AlignBottom, format_value(ax["vmin"]))
        p.restore()

    # -- 交互 -------------------------------------------------------------
    def hit_test(self, pos: QPointF):
        best = None
        best_d = 6.0
        for row in self._rows:
            pts = row["pts"]
            for a, b in zip(pts, pts[1:]):
                d = _dist_to_segment(pos, a, b)
                if d <= best_d:
                    best_d = d
                    best = row
        if best is None:
            return None
        return {"name": f"{self.name} #{best['index']}",
                "value": best["values"], "series": self.name,
                "dataIndex": best["index"]}


# ---------------------------------------------------------------------------
# themeRiver 主题河
# ---------------------------------------------------------------------------

class ThemeRiverSeriesRenderer(SeriesRenderer):
    """主题河：时间 × 系列的流带图。

    数据：``[[时间, 值, 系列名], ...]``（时间为字符串，ISO 日期可排序）。
    流带平滑（贝塞尔）、居中基线（各时刻总宽关于绘图区中线对称），
    自带底部时间轴标签（约 5 个均布刻度）。
    """

    def __init__(self, chart, opt):
        super().__init__(chart, opt)
        self._streams = []   # [dict(name, top=[QPointF], bot=[QPointF], color_idx)]
        self._times = []
        self._matrix = {}    # (name, t_idx) -> value
        self._area = QRectF()

    # -- 数据 -------------------------------------------------------------
    def _parse(self):
        times = []
        names = []
        matrix = {}
        for item in self.data():
            v = item.get("value") if isinstance(item, dict) else item
            if not isinstance(v, (list, tuple)) or len(v) < 3:
                continue
            t, val, name = v[0], _to_float(v[1], None), str(v[2])
            if val is None:
                continue
            t = str(t)
            if t not in times:
                times.append(t)
            if name not in names:
                names.append(name)
            matrix[(name, t)] = matrix.get((name, t), 0.0) + val
        times.sort()
        return times, names, matrix

    # -- 布局 -------------------------------------------------------------
    def layout(self, rect: QRectF) -> None:
        self._streams = []
        self._times = []
        self._matrix = {}
        times, names, matrix = self._parse()
        if not times or not names:
            return
        self._times = times
        self._matrix = matrix
        self._area = QRectF(rect.left() + 24, rect.top() + 20,
                            max(40.0, rect.width() - 48),
                            max(30.0, rect.height() - 20 - 30))
        n = len(times)
        xs = [self._area.left() + self._area.width() * (i + 0.5) / n
              for i in range(n)]
        totals = [sum(matrix.get((name, t), 0.0) for name in names)
                  for t in times]
        max_total = max(totals) if totals else 1.0
        scale = (self._area.height() * 0.9) / max(1e-9, max_total)
        cy = self._area.center().y()
        for k, name in enumerate(names):
            top = []
            bot = []
            for i, t in enumerate(times):
                base_cum = sum(matrix.get((names[j], t), 0.0) for j in range(k))
                v = matrix.get((name, t), 0.0)
                y0 = cy - totals[i] * scale / 2 + base_cum * scale
                y1 = y0 + v * scale
                top.append(QPointF(xs[i], y0))
                bot.append(QPointF(xs[i], y1))
            shape = _smooth_path(top)
            shape.connectPath(_smooth_path(bot).toReversed())
            shape.closeSubpath()
            self._streams.append({"name": name, "top": top, "bot": bot,
                                  "color_idx": k, "shape": shape})

    # -- 绘制 -------------------------------------------------------------
    def paint(self, p: QPainter, anim_t: float) -> None:
        if not self._streams:
            return
        p.save()
        # 覆盖兜底 grid 轴线背景
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T("color.bg.base")))
        p.drawRect(QRectF(self._area.left() - 24, self._area.top() - 20,
                          self._area.width() + 48, self._area.height() + 50))
        palette = self.chart.palette()
        grow = max(0.0, min(1.0, anim_t))
        for s in self._streams:
            color = QColor(palette[s["color_idx"] % len(palette)])
            top = []
            bot = []
            for a, b in zip(s["top"], s["bot"]):
                mid = (a.y() + b.y()) / 2
                top.append(QPointF(a.x(), mid + (a.y() - mid) * grow))
                bot.append(QPointF(b.x(), mid + (b.y() - mid) * grow))
            if len(top) >= 2:
                path = _smooth_path(top, 0.5)
                bottom_path = _smooth_path(bot, 0.5)
                # 反向拼接下缘
                rev = QPainterPath()
                elems = [bottom_path.elementAt(i)
                         for i in range(bottom_path.elementCount())]
                rev.moveTo(elems[-1].x, elems[-1].y)
                i = len(elems) - 1
                while i >= 3:  # 贝塞尔段逆放（控制点交换）
                    rev.cubicTo(QPointF(elems[i - 1].x, elems[i - 1].y),
                                QPointF(elems[i - 2].x, elems[i - 2].y),
                                QPointF(elems[i - 3].x, elems[i - 3].y))
                    i -= 3
                path.connectPath(rev)
                path.closeSubpath()
            else:
                path = QPainterPath()
            p.setPen(QPen(_with_alpha(color, 200), 1))
            p.setBrush(_with_alpha(color, 150))
            if not path.isEmpty():
                p.drawPath(path)
        # 底部时间轴标签（约 5 个均布）
        n = len(self._times)
        font = chart_font(T("font.xs"))
        p.setFont(font)
        fm = QFontMetricsF(font)
        p.setPen(QColor(T("color.text.secondary")))
        tick_n = min(5, n)
        for k in range(tick_n):
            i = round(k * (n - 1) / max(1, tick_n - 1))
            x = self._area.left() + self._area.width() * (i + 0.5) / n
            p.drawText(QRectF(x - 60, self._area.bottom() + 8, 120, fm.height()),
                       Qt.AlignHCenter | Qt.AlignTop, self._times[i])
        p.restore()

    # -- 交互 -------------------------------------------------------------
    def hit_test(self, pos: QPointF):
        if not self._streams or not self._times:
            return None
        n = len(self._times)
        # 最近时间列
        best_i = None
        best_dx = 1e9
        for i in range(n):
            x = self._area.left() + self._area.width() * (i + 0.5) / n
            if abs(pos.x() - x) < best_dx:
                best_dx = abs(pos.x() - x)
                best_i = i
        if best_i is None or best_dx > self._area.width() / n:
            return None
        palette = self.chart.palette()
        for s in reversed(self._streams):
            if s["shape"].contains(pos) and (s["name"], self._times[best_i]) in self._matrix:
                return {"name": s["name"],
                        "value": self._matrix.get((s["name"],
                                                   self._times[best_i]), 0.0),
                        "series": self.name,
                        "color": QColor(palette[s["color_idx"] % len(palette)]),
                        "x": self._times[best_i]}
        return None


# ---------------------------------------------------------------------------
# 注册（line 完整版覆盖 core 自检版：同名后注册覆盖先注册）
# ---------------------------------------------------------------------------

register_series("bar", BarSeriesRenderer)
register_series("pictorialBar", PictorialBarSeriesRenderer)
register_series("line", LineSeriesRenderer)
register_series("scatter", ScatterSeriesRenderer)
register_series("effectScatter", EffectScatterSeriesRenderer)
register_series("candlestick", CandlestickSeriesRenderer)
register_series("boxplot", BoxplotSeriesRenderer)
register_series("heatmap", HeatmapSeriesRenderer)
register_series("parallel", ParallelSeriesRenderer)
register_series("themeRiver", ThemeRiverSeriesRenderer)
