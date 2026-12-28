# -*- coding: utf-8 -*-
"""坐标系与轴模型（CHART_SPEC §3 坐标协议 / §4 schema）。

对外契约（供 C2/C3/C4 使用）：

- ``Coord``：坐标系协议基类，子类实现
  ``layout(rect)`` / ``map_point(x, y)`` / ``paint_axes(p)`` /
  ``paint_tooltip_marker(p, pos)``；可选 ``set_series(series_opts)``、
  ``invert_x(pos)``（tooltip axis 触发用）。
- ``AxisModel``：category / value 轴模型，支持 name、min/max、nice ticks。
- ``GridCoord``：直角坐标（grid 边距 + x/y 轴 + 刻度网格线）。
- ``PolarCoord``：极坐标（radiusAxis/angleAxis，多边形/圆形网格）。
- ``SingleAxisCoord``：横向单轴。
- ``CalendarCoord``：GitHub 式 周(列)×星期(行) 年历网格。
- ``nice_ticks(vmin, vmax, segments=5)``：数值轴 nice ticks 工具函数。

构造约定：``Coord`` 子类签名为 ``(chart, option)``，``option`` 为完整
图表 option 字典，各坐标系自取所需键（如 ``grid`` / ``xAxis`` …）。
所有配色经 ``T()`` 实时读取，主题切换后重绘即生效。
"""

import math
from datetime import date, timedelta
from numbers import Real

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen

from ..i18n import tr
from ..theme import T
from ..tokens import _ui_font
from ._utils import to_float as _utils_to_float
from .data import NumericBuffer, _data_sequence, _finite_value, _is_data_row
from .quote_columns import QuoteRows

try:  # pragma: no cover - 环境相关分支（无 numpy 时走纯 Python 逐点路径）
    import numpy as _np
except Exception:  # noqa: BLE001
    _np = None

__all__ = [
    "nice_ticks",
    "format_value",
    "chart_font",
    "Coord",
    "AxisModel",
    "GridCoord",
    "PolarCoord",
    "SingleAxisCoord",
    "CalendarCoord",
]


# ---------------------------------------------------------------------------
# 工具：字体 / 数值格式化 / nice ticks
# ---------------------------------------------------------------------------

def chart_font(px: int = None, weight: int = None) -> QFont:
    """构造图表用字体，默认采用界面的 font.xs 字阶。"""
    return _ui_font(px or T("font.xs"), weight or None)


def format_value(v) -> str:
    """数值标签格式化：整数不带小数点，其余保留至多两位小数。"""
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, Real):
        if not math.isfinite(v):
            return ""
        if float(v).is_integer() and abs(v) < 1e15:
            return str(int(v))
        return f"{v:.2f}".rstrip("0").rstrip(".")
    return str(v)


def nice_ticks(vmin: float, vmax: float, segments: int = 5):
    """数值轴 nice ticks。

    参数:
        vmin/vmax: 数据范围。
        segments: 目标段数，约 5 段。

    返回:
        ``(nice_min, nice_max, ticks)``，ticks 为含端点的刻度值列表。
    """
    vmin = float(vmin)
    vmax = float(vmax)
    if vmin > vmax:
        vmin, vmax = vmax, vmin
    if not math.isfinite(vmin) or not math.isfinite(vmax):
        vmin, vmax = 0.0, 1.0
    if vmin == vmax:
        if vmin == 0:
            vmax = 1.0
        else:
            pad = abs(vmin) * 0.5
            vmin -= pad
            vmax += pad
    segments = max(1, int(segments))
    span = vmax - vmin
    step0 = span / segments
    mag = 10 ** math.floor(math.log10(step0)) if step0 > 0 else 1.0
    step = mag
    for m in (1.0, 2.0, 5.0, 10.0):
        if m * mag >= step0 - 1e-12:
            step = m * mag
            break
    nice_min = math.floor(vmin / step) * step
    nice_max = math.ceil(vmax / step) * step
    if nice_min == nice_max:
        nice_max = nice_min + step
    # 用整数计数避免浮点累积误差
    n = int(round((nice_max - nice_min) / step))
    ticks = []
    for i in range(n + 1):
        t = nice_min + i * step
        ticks.append(0.0 if abs(t) < step * 1e-9 else t)
    return nice_min, nice_max, ticks


# ---------------------------------------------------------------------------
# 坐标协议基类
# ---------------------------------------------------------------------------

class Coord:
    """坐标系协议基类（CHART_SPEC §3）。

    子类必须实现 ``layout`` / ``map_point`` / ``paint_axes`` /
    ``paint_tooltip_marker``。可选：
    ``set_series(series_opts)`` 接收原始系列 option 列表用于范围统计；
    ``invert_x(pos)`` 由像素反推主轴数据值（tooltip axis 触发用）。
    """

    #: 坐标系种类名（"grid" / "polar" / "singleAxis" / "calendar"），
    #: 供 ChartWidget.coord_for 按 series.coordinateSystem 匹配。
    kind = ""

    #: 轴范围重算计数。重算结果可能相同，静态层单独核对解析后的轴与刻度。
    data_extent_version = 0

    def __init__(self, chart=None, option: dict = None):
        self.chart = chart
        self.option = dict(option or {})
        self.rect = QRectF()
        self.data_extent_version = 0

    # -- 协议 ------------------------------------------------------------
    def layout(self, rect: QRectF) -> None:
        """按可用矩形完成几何布局。"""
        self.rect = QRectF(rect)

    def map_point(self, x, y=None) -> QPointF:
        """数据 → 像素。polar 为 (angle, radius)；calendar/single 单参。"""
        raise NotImplementedError

    def paint_axes(self, p: QPainter) -> None:
        """绘制轴线 / 刻度 / 网格 / 标签（主题感知，T() 实时取色）。"""
        raise NotImplementedError

    def paint_tooltip_marker(self, p: QPainter, pos: QPointF) -> None:
        """绘制十字线 / 指示线。"""
        raise NotImplementedError

    # -- 可选 ------------------------------------------------------------
    def set_series(self, series_opts: list) -> None:
        """接收原始系列 option 列表（布局前调用，用于数值范围统计）。"""
        self.data_extent_version += 1

    def invert_x(self, pos: QPointF):
        """像素 → 主轴数据值（默认不支持，返回 None）。"""
        return None


# ---------------------------------------------------------------------------
# 轴模型
# ---------------------------------------------------------------------------

def _numeric_extent(column):
    """数组按列取有限范围。全无效的列不贡献量程，也不展开为 Python 列表。"""
    if not column.size:
        return None
    try:
        values = _np.asarray(column, dtype=_np.float64)
    except (TypeError, ValueError, OverflowError):
        return None
    finite = _np.isfinite(values)
    if finite.all():
        return float(values.min()), float(values.max())
    if not finite.any():
        return None
    # nanmin/nanmax 仍会保留正负无穷，使整条轴回落到默认范围。
    return (float(values.min(where=finite, initial=_np.inf)),
            float(values.max(where=finite, initial=-_np.inf)))


#: 类别标签之间的最小净距（px）
_LABEL_GAP = 4.0


def _label_step(cats, plot_w: float, fm) -> int:
    """类别轴标签抽稀步长：每隔 ``step`` 个类别画一个标签。

    此前每个类别都画标签且不做任何避让，K 线 30 个「10日」这种宽度接近
    band 宽的标签会连成一片糊成字墙（实测「10日11日12日」完全无缝隙）。
    这里按「最宽标签 + 净距」算出放得下的密度。
    """
    n = len(cats)
    if n <= 1 or plot_w <= 0:
        return 1
    widest = 0.0
    for c in cats:
        w = fm.horizontalAdvance(str(c))
        if w > widest:
            widest = w
    band = plot_w / n
    if widest <= 0 or band <= 0:
        return 1
    need = widest + _LABEL_GAP
    if need <= band:
        return 1
    return max(1, int(math.ceil(need / band)))


#: 带可见圆点标记的系列类型：绘制时按 coord.plot 裁剪，若轴范围正好贴着
#: 数据极值，端点上的圆会被切掉一半，故数值轴需要额外留白。
_MARKER_SERIES = ("scatter", "effectScatter")
#: 数值轴两端的留白比例（相对数据跨度）。最大点径 24px / 绘图区约 600px
#: ≈ 4%，取 3% 足够且不会让刻度明显变稀。
_MARKER_AXIS_PAD = 0.03


def _series_extent(data, key):
    """只取目标维度的有限值。标量没有显式 x，由调用方按原始长度补下标。"""
    if isinstance(data, QuoteRows) and data.ready and data.quantity:
        return None if key == "x" else data.extent
    if isinstance(data, NumericBuffer):
        if key == "x":
            return None
        data = data.raw
    if _np is not None and isinstance(data, _np.ndarray):
        if data.ndim == 2:
            column = 1 if key == "y" else 0
            return _numeric_extent(data[:, column]) if data.shape[1] > column else None
        return _numeric_extent(data) if data.ndim == 1 and key == "y" else None
    # 混合空项、字典和坐标对时也逐行按列读取。纵轴缺值不能用横坐标或点径填充。
    low = high = None
    datum = _datum_y if key == "y" else _datum_x
    for item in _data_sequence(data):
        value = datum(item)
        if value is None:
            continue
        low = value if low is None else min(value, low)
        high = value if high is None else max(value, high)
    return (low, high) if low is not None else None


def _lines_extent(data, key):
    """线图 ``coords`` 起终点的 x/y 极值；无有效坐标对时返回 ``None``。"""
    index = 0 if key == "x" else 1
    values = []
    for item in _data_sequence(data):
        if not isinstance(item, dict):
            continue
        coords = item.get("coords")
        if not isinstance(coords, (list, tuple)):
            continue
        for point in coords:
            if not isinstance(point, (list, tuple)) or len(point) <= index:
                continue
            value = point[index]
            if isinstance(value, Real) and not isinstance(value, bool) \
                    and math.isfinite(value):
                values.append(float(value))
    return (min(values), max(values)) if values else None


def _financial_extent(data, width):
    """K 线与箱线按完整记录取极值，记录内没有独立的横坐标。"""
    if width == 4 and isinstance(data, QuoteRows) and data.ready and not data.quantity:
        return data.extent
    low = high = None
    for item in _data_sequence(data):
        row = item.get("value") if isinstance(item, dict) else item
        if not _is_data_row(row) or len(row) < width:
            continue
        values = [_utils_to_float(v, None) for v in row[:width]]
        if None in values:
            continue
        lo, hi = min(values), max(values)
        low = lo if low is None else min(low, lo)
        high = hi if high is None else max(high, hi)
    return (low, high) if low is not None else None


def _grid_value_extent(series, *, padding=True):
    """在布局任一系列之前合并数值范围，同组柱按原始下标分正负累加。"""
    limits = []
    stacks = {}
    for option in series:
        kind = option.get("type")
        data = option.get("data")
        if kind == "bar" and option.get("stack"):
            name = str(option["stack"])
            for index, item in enumerate(_data_sequence(data)):
                y = _datum_y(item)
                if y is not None:
                    key = (name, index, y >= 0)
                    stacks[key] = stacks.get(key, 0.0) + y
            continue
        if kind in ("candlestick", "boxplot"):
            extent = _financial_extent(data, 4 if kind == "candlestick" else 5)
        elif kind == "lines":
            extent = _lines_extent(data, "y")
        else:
            extent = _series_extent(data, "y")
        if extent is not None:
            limits.extend(extent)
    if stacks:
        limits.extend((min(stacks.values()), max(stacks.values())))
    if not limits:
        return 0.0, 1.0
    low, high = min(limits), max(limits)
    if padding and high > low and any(s.get("type") in _MARKER_SERIES for s in series):
        pad = (high - low) * _MARKER_AXIS_PAD
        low -= pad
        high += pad
    return low, high


class AxisModel:
    """坐标轴模型：category（list[str]）或 value（自动 nice ticks）。

    参数:
        opt: option 中 ``xAxis`` / ``yAxis`` / ``radiusAxis`` 等子字典，
            支持 ``type`` / ``data`` / ``name`` / ``min`` / ``max``。
            axisLabel 字体统一取 font.xs（见 ``label_font()``）。
        default_type: opt 未给 ``type`` 时的兜底。
    """

    def __init__(self, opt: dict = None, default_type: str = "value"):
        opt = dict(opt or {})
        self.opt = opt
        self.type = str(opt.get("type") or default_type)
        self.name = str(opt.get("name") or "")
        self.categories = [str(c) for c in _data_sequence(opt.get("data"))]
        #: dataZoom 全量类别缓存：``categories`` 可能被窗口替换（interact.py
        #: 幂等重放），本属性始终保留完整列表，供窗外类别映射与窗口偏移换算
        self._all_categories = list(self.categories)
        self._window_categories = None
        self._window_start = 0
        self._tick_widths = None
        self.min = opt.get("min")
        self.max = opt.get("max")
        # value 轴：布局前由 set_extent 填充
        self.vmin = 0.0
        self.vmax = 1.0
        self._ticks = [0.0, 1.0]

    # -- 范围 ------------------------------------------------------------
    def _fixed_range(self) -> bool:
        return (_opt_bound(self.min) is not None and _opt_bound(self.max) is not None)

    def set_extent(self, data_min: float = None, data_max: float = None,
                   segments: int = 5) -> None:
        """按数据范围计算 value 轴 nice ticks（min/max 可覆盖端点）。

        非法 min/max（空字符串 / 非数值 / NaN 等 ECharts 习惯输入）降级为
        未设置（不崩溃），docstring 之外的解析不在此承诺。
        """
        if self.type != "value":
            return
        lo = 0.0 if data_min is None else float(data_min)
        hi = 1.0 if data_max is None else float(data_max)
        lo = _to_float(lo, 0.0)
        hi = _to_float(hi, 1.0)
        user_lo = _opt_bound(self.min)
        user_hi = _opt_bound(self.max)
        # 数据全为正时基线取 0、全为负时顶取 0，更符合常规图表观感。
        # 以「解析后是否有效」判断（min="" 等价于未设置，也享受基线规则）
        if user_lo is None and lo > 0:
            lo = 0.0
        if user_hi is None and hi < 0:
            hi = 0.0
        if user_lo is not None:
            lo = user_lo
        if user_hi is not None:
            hi = user_hi
        self.vmin, self.vmax, self._ticks = nice_ticks(lo, hi, segments)
        if user_lo is not None:
            self.vmin = user_lo
        if user_hi is not None:
            self.vmax = user_hi

    def ticks(self) -> list:
        """只画当前轴范围内的刻度，避免取整后的外侧网格越过绘图区。"""
        if self.type == "category":
            return list(self.categories)
        lo, hi = sorted((self.vmin, self.vmax))
        left, right = math.nextafter(lo, -math.inf), math.nextafter(hi, math.inf)
        return [max(lo, min(hi, tick)) for tick in self._ticks if left <= tick <= right]

    # -- 映射（一维：start→end 像素区间） ----------------------------------
    def local_index(self, value) -> int:
        """category 轴数据值 → 窗口内下标（dataZoom 窗口外返回越界下标）。

        数据语义：数字为**全量**下标（经 ``window_offset`` 换算）；名字在
        窗口内 → 局部下标，在全量列表但窗外 → 相对窗口的越界下标，未知名字
        → 0（历史行为）。value 轴不适用（原样返回）。
        """
        if self.type != "category":
            return value
        if isinstance(value, Real) and not isinstance(value, bool):
            return int(value) - self.window_offset()
        return self.category_index(value)

    def map(self, value, start: float, end: float, *, local: bool = False) -> float:
        """数据值 → [start, end] 区间内的像素坐标。

        category 轴不 clamp：窗口外类别返回越界坐标，由各系列的
        ``setClipRect(plot)`` 裁剪（dataZoom 窗口外数据不再坍缩到边缘 band）。
        ``local=True`` 表示 value 已是窗口内下标（轴刻度绘制用）。
        """
        if self.type == "category":
            if local and isinstance(value, Real) \
                    and not isinstance(value, bool):
                idx = int(value)
            else:
                idx = self.local_index(value)
            n = self._band_count()
            if n <= 0:
                return start + idx
            band = (end - start) / n
            return start + band * (idx + 0.5)
        v = _to_float(value, self.vmin)
        span = self.vmax - self.vmin
        frac = 0.0 if span == 0 else (v - self.vmin) / span
        return start + (end - start) * frac

    def _band_count(self):
        """隐式类别仅持有半开下标范围，大数组无需分配类别字符串。"""
        return len(self.categories) if self.categories else max(0, int(self.vmax - self.vmin))

    def band_width(self, start: float, end: float) -> float:
        """category 轴单个 band 的像素宽度（value 轴返回 0）。

        空类目时按 x 轴的隐式下标范围折算（理由见 :meth:`map`）；轴范围也
        不可用时才返回 0。
        """
        if self.type != "category":
            return 0.0
        bands = self._band_count()
        return abs(end - start) / bands if bands else 0.0

    def category_index(self, value) -> int:
        """类别值（名字或序号）→ 下标（不 clamp）。

        dataZoom 窗口外的类别（全量列表中但不在当前窗口）返回越界下标，
        配合 ``map`` 由 clipRect 裁剪；数字下标原样返回，不再钳到边缘。
        完全未知的名字仍返回 0（历史行为）。
        """
        if isinstance(value, Real) and not isinstance(value, bool):
            return int(value)
        s = str(value)
        if s in self.categories:
            return self.categories.index(s)
        all_cats = getattr(self, "_all_categories", None) or []
        if s in all_cats:
            return all_cats.index(s) - self.window_offset()
        return 0

    def _set_category_window(self, first: int, end: int) -> None:
        """保存真实切片起点，类别同名时不能从首项文字反推位置。"""
        if (self.categories is self._window_categories and self._window_start == first
                and len(self.categories) == end - first):
            return
        self._window_start = first
        self.categories = self._window_categories = self._all_categories[first:end]

    def window_offset(self) -> int:
        """dataZoom 类别窗口在全量类别中的起始下标（无窗口 / 全窗口时为 0）。

        供 tooltip axis 触发：``invert`` 返回窗口内下标，系列 ``value_at_index``
        经本偏移换算回全量数据下标。
        """
        if self.categories is self._window_categories:
            return self._window_start
        if self.type == "category" and not self.categories:
            return int(self.vmin)
        all_cats = getattr(self, "_all_categories", None) or []
        if self.categories and all_cats:
            try:
                return all_cats.index(self.categories[0])
            except ValueError:
                return 0
        return 0

    def invert(self, px: float, start: float, end: float):
        """像素 → 数据值（category 返回窗口内下标，越界收敛到窗口边缘）。"""
        if end == start:
            return 0
        frac = (px - start) / (end - start)
        if self.type == "category":
            def band_index(bands):
                position = frac * bands
                nearest = round(position)
                if math.isclose(position, nearest, rel_tol=0.0, abs_tol=1e-9):
                    position = nearest  # 映射往返的浮点误差不能造成相邻项偏移
                return min(max(int(position), 0), max(0, math.ceil(bands) - 1))

            bands = self._band_count()
            return band_index(bands) if bands else 0
        return self.vmin + frac * (self.vmax - self.vmin)

    # -- 外观 ------------------------------------------------------------
    def label_font(self) -> QFont:
        """axisLabel 字体（font.xs）。"""
        return chart_font(T("font.xs"))


def _to_float(v, default=0.0) -> float:
    """数值轴映射用宽松转换（统一语义见 ``charts._utils.to_float``：
    None / bool / NaN / Inf / 失败一律返回 default，防止 NaN 流入坐标）。"""
    return _utils_to_float(v, default)


def _opt_bound(v):
    """解析轴 min/max 选项：合法数值返回 float，非法（"" / NaN / 非数值）
    返回 None（视为未设置，不崩溃）。"""
    try:
        return _utils_to_float(v, None)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# 直角坐标系
# ---------------------------------------------------------------------------

def _parse_margin(v, default):
    """解析 grid / singleAxis 边距：数值 px 或百分比字符串（"10%"）。

    返回 ``(is_pct, value)``：百分比在 layout 时按 rect 宽 / 高换算；
    非法输入（空字符串 / 非数值 / None）降级为 default（不崩溃；
    default 可为 None 表示「未设置」）。
    """
    fallback = float(default) if default is not None else None
    if isinstance(v, str):
        s = v.strip()
        if s.endswith("%"):
            try:
                return True, float(s[:-1])
            except ValueError:
                return False, fallback
        if not s:
            return False, fallback
    if v is None:
        return False, fallback
    try:
        return False, float(v)
    except (TypeError, ValueError):
        return False, fallback


def _margin_px(spec, total):
    """把 ``_parse_margin`` 的 ``(is_pct, v)`` 换算为像素（v 为 None 时原样返回）。"""
    is_pct, v = spec
    if v is None:
        return None
    return total * v / 100.0 if is_pct else v


class _LogFrequency(AxisModel):
    """正频率坐标。对外范围和游标仍使用原始频率，窗口比例按对数距离计算。"""

    logarithmic = True

    def set_extent(self, data_min=None, data_max=None, segments=5):
        lo = float(self.min if self.min is not None else data_min or 1.)
        hi = float(self.max if self.max is not None else data_max or 10.)
        self.vmin = lo if lo>0 and math.isfinite(lo) else 1.
        self.vmax = hi if hi>self.vmin and math.isfinite(hi) else self.vmin*10

    def ticks(self):
        lo,hi = self.vmin,self.vmax
        if not 0 < lo < hi:
            return []
        a,b = math.log10(lo),math.log10(hi)
        if b-a<.65:
            return [x for x in nice_ticks(lo,hi)[-1] if lo<=x<=hi]
        factors = (1,2,5) if b-a<2.2 else (1,)
        stride = max(1,math.ceil((b-a)/8))
        return [x for k in range(math.floor(a),math.floor(b)+1,stride)
                for f in factors if lo <= (x:=f*10.**k) <= hi]

    def map(self,value,start,end,*,local=False):
        x = float(value)
        if x<=0 or self.vmax<=self.vmin or self.vmin<=0:
            return start-(end-start)
        return start+(end-start)*(math.log(x)-math.log(self.vmin))/(math.log(self.vmax)-math.log(self.vmin))

    def invert(self,px,start,end):
        if end==start or self.vmin<=0:
            return self.vmin
        if px==end:
            return self.vmax
        if px==start:
            return self.vmin
        return math.exp(math.log(self.vmin)+(px-start)/(end-start)*(math.log(self.vmax)-math.log(self.vmin)))


class GridCoord(Coord):
    """直角坐标系：grid 边距 + x/y 轴 + 刻度网格线。

    option 键：``grid`` {left,right,top,bottom}（默认 48/24/40/36）、
    ``xAxis`` / ``yAxis``。边距支持数值 px 或百分比字符串（如 ``"10%"``，
    左右相对绘图区宽度、上下相对高度；ECharts 习惯），非法输入降级默认值。
    ``map_point(x, y)``：x 为类别名/下标或数值，y 为数值。
    ``invert_x(pos)`` 供 tooltip axis 触发。
    """

    kind = "grid"

    def __init__(self, chart=None, option: dict = None):
        super().__init__(chart, option)
        xopt = dict(self.option.get("xAxis") or {})
        x_default = "category" if len(_data_sequence(xopt.get("data"))) else "value"
        from .scales import make_axis
        self.x_axis = make_axis(self.option, "xAxis", x_default)
        self._full_x_range = (self.x_axis.vmin, self.x_axis.vmax)
        self.y_axis = make_axis(self.option, "yAxis", "value")
        self._horizontal_bars = False
        self._stream_y_range = None
        grid = dict(self.option.get("grid") or {})
        self._m_left = _parse_margin(grid.get("left"), 48)
        self._m_right = _parse_margin(grid.get("right"), 24)
        self._m_top = _parse_margin(grid.get("top"), 40)
        self._m_bottom = _parse_margin(grid.get("bottom"), 36)
        self.m_left = self.m_right = self.m_top = self.m_bottom = 0.0
        self.plot = QRectF()  # 绘图区（扣除边距）
        self._compact_margins = None

    def _reserve_labels(self, toolbar_height: float) -> float:
        """有相邻组件时，给轴名、刻度和至少两段绘图区保留实际字高。"""
        h = QFontMetricsF(self.x_axis.label_font()).height()
        top = max(toolbar_height, h / 2 + (h + 4 if self.y_axis.name else 0))
        bottom = 4 + h * (2 if self.x_axis.name else 1)
        plot = 2 * (h + 2)
        self._compact_margins = top, bottom, plot
        return top + bottom + plot

    # -- 数据范围 ---------------------------------------------------------
    def set_series(self, series_opts: list) -> None:
        super().set_series(series_opts)      # 递增 data_extent_version
        grid_series = [s for s in (series_opts or [])
                       if isinstance(s, dict)
                       and s.get("coordinateSystem") in (None, "cartesian2d",
                                                        "grid")]
        from .extensions import adapter, extent_series
        for entry in grid_series:
            labels_for = getattr(adapter(entry), "category_labels", None)
            if labels_for is not None:
                settings = dict(self.option.get("yAxis") or {})
                if not len(_data_sequence(settings.get("data"))):
                    settings["data"] = labels_for(entry)
                self.y_axis = AxisModel(settings, "category")
                break
        self._horizontal_bars = self.y_axis.type == "category" and any(
            s.get("type") in ("bar", "pictorialBar")
            or getattr(adapter(s), "horizontal", False) for s in grid_series)
        # 两轴范围完全由用户给定时，仍需刷新刻度和缩放基准，无需拆解整批输入。
        x,y = self.x_axis,self.y_axis
        if (type(x) is AxisModel and type(y) is AxisModel
                and x.type=="value" and x._fixed_range()
                and ((y.type=="value" and y._fixed_range())
                     or (self._horizontal_bars and y.categories))):
            x.set_extent()
            y.set_extent()
            self._full_x_range = x.vmin,x.vmax
            return
        grid_series = extent_series(grid_series)
        value_series = grid_series
        if self.option.get("chartStyle") and any(s.get("type")=="boxplot" for s in grid_series):
            from .styles import preset
            from .extensions import native
            from .boxes import extent
            if preset(self.option) and native("boxplot"):
                extra = [extent(s.get("data",[])) for s in grid_series if s.get("type")=="boxplot"]
                value_series = grid_series+[dict(type="line",data=list(e)) for e in extra if e]
        value_axis = self.x_axis if self._horizontal_bars else self.y_axis
        if value_axis.type == "value":
            if value_axis._fixed_range():
                value_axis.set_extent()
            elif hasattr(value_axis, "label"):
                value_axis.set_extent(*_grid_value_extent(value_series, padding=False))
            elif self._stream_y_range is not None and value_axis is self.y_axis:
                low, high = self._stream_y_range
                value_axis.vmin, value_axis.vmax = low, high
                _, _, value_axis._ticks = nice_ticks(low, high)
            else:
                value_axis.set_extent(*_grid_value_extent(value_series))
        if self._horizontal_bars:
            # 水平条的值在 x 轴，必须在 dataZoom 保存并裁剪完整范围前确定。
            if not self.y_axis.categories:
                count = max((s.get("_extentCount", len(_data_sequence(s.get("data")))) for s in grid_series),
                            default=0)
                self.y_axis.vmin, self.y_axis.vmax = 0, count
            self._full_x_range = (self.x_axis.vmin, self.x_axis.vmax)
            return
        if self.x_axis.type == "value" or not self.x_axis.categories:
            # 需要补「隐式下标范围」的两种情形：
            # - value 轴：标量数据（``data: [y, ...]``）没有自带 x，各渲染器按
            #   下标取值，故坐标范围必须覆盖 [0, n-1]。历史上这里只从 [x, y]
            #   对里取 x，标量数据在数值 x 轴下会落入 else 分支取 [0, 1]，而点
            #   的 x 是 0..n-1 → 全部映射到坐标区之外，整幅只剩坐标轴与图例
            #   （实测百万散点完全空白）。
            # - **空类目的 category 轴**：``{"type": "category", "data": []}`` 是
            #   流式入图的标准写法（见 docs/USAGE.md §8.3），类目随数据增长。
            #   但空类目时 map() 没有 band 数可推，历史上退化成「整幅绘图区
            #   当一个 band」，屏幕 x 变成 idx×绘图区宽（200 点里最后一个落到
            #   x≈165000，绘图区右边界才 872），整幅图看起来只剩一条压在边缘
            #   的平线。故此处同样以隐式下标范围作为 band 依据。
            # 有类目的 category 轴不走这里：band 数由类目数决定，set_extent 对
            # category 类型也是空操作。
            xs = []
            scalar_max = None
            if getattr(self, "_shared_x_series", None) is not None:
                grid_series = extent_series(self._shared_x_series)
            for s in grid_series:
                data = s.get("data")
                if data is None or not hasattr(data, "__len__"):
                    continue
                try:
                    n = len(data)
                except TypeError:
                    continue
                if n == 0:
                    continue
                if s.get("type") == "lines":
                    ext_x = _lines_extent(data, "x")
                    if ext_x is None:
                        continue
                elif s.get("type") in ("candlestick", "boxplot"):
                    ext_x = None
                else:
                    ext_x = _series_extent(data, "x")
                if ext_x is not None:
                    xs.append(ext_x[0])
                    xs.append(ext_x[1])
                    continue
                hi = float(n - 1)
                scalar_max = hi if scalar_max is None \
                    else max(scalar_max, hi)
            if scalar_max is not None:
                xs.append(0.0)
                xs.append(scalar_max)
            if self.x_axis.type == "category":
                # 下标 0..n-1 占 n 个完整的 band；末点中心需落在绘图区内。
                low, high = _opt_bound(self.x_axis.min), _opt_bound(self.x_axis.max)
                if low is None:
                    low = _to_float(min(xs, default=0), 0)
                if high is None:
                    high = _to_float(max(xs, default=-1), -1)
                self.x_axis.vmin, self.x_axis.vmax = int(low), int(high) + 1
            elif xs:
                lo_x, hi_x = min(xs), max(xs)
                if not hasattr(self.x_axis, "label") and any(s.get("type") in _MARKER_SERIES for s in grid_series) \
                        and hi_x > lo_x:
                    pad = (hi_x - lo_x) * _MARKER_AXIS_PAD
                    lo_x -= pad
                    hi_x += pad
                self.x_axis.set_extent(lo_x, hi_x)
                user_lo = _opt_bound(self.x_axis.min)
                user_hi = _opt_bound(self.x_axis.max)
                if not getattr(self.x_axis, "logarithmic", False) and not hasattr(self.x_axis, "label"):
                    self.x_axis.vmin = lo_x if user_lo is None else user_lo
                    self.x_axis.vmax = hi_x if user_hi is None else user_hi
            elif self.x_axis.type == "value":
                self.x_axis.set_extent(0.0, 1.0)
        # 数据更新后保留新的全量范围。缩放只改可视边界，不以旧窗口反推全量。
        self._full_x_range = (self.x_axis.vmin, self.x_axis.vmax)

    # -- 协议 -------------------------------------------------------------
    def layout(self, rect: QRectF) -> None:
        super().layout(rect)
        # 百分比边距在此换算（左右相对宽、上下相对高）
        self.m_left = _margin_px(self._m_left, rect.width())
        self.m_right = _margin_px(self._m_right, rect.width())
        self.m_top = _margin_px(self._m_top, rect.height())
        self.m_bottom = _margin_px(self._m_bottom, rect.height())
        if self._compact_margins:
            top, bottom, plot = self._compact_margins
            # 空间紧张时先让出边距里的空白，刻度不能落到下方按钮上。
            self.m_bottom = max(bottom, min(self.m_bottom, rect.height() - plot - top))
            self.m_top = max(top, min(self.m_top, rect.height() - plot - self.m_bottom))
        self.plot = QRectF(
            rect.left() + self.m_left,
            rect.top() + self.m_top,
            max(10.0, rect.width() - self.m_left - self.m_right),
            max(10.0, rect.height() - self.m_top - self.m_bottom),
        )

        if hasattr(self.y_axis, "label"):
            fm = QFontMetricsF(self.y_axis.label_font())
            width = max((fm.horizontalAdvance(self.y_axis.label(t)) for t in self.y_axis.ticks()), default=0)
            self.plot.setLeft(min(self.plot.right() - 10, max(self.plot.left(), rect.left() + width + 10)))
        ratio = (self.option.get("grid") or {}).get("aspect")
        if ratio and self.option.get("chartStyle") and self.x_axis.type == self.y_axis.type == "value":
            dx, dy = self.x_axis.vmax-self.x_axis.vmin, self.y_axis.vmax-self.y_axis.vmin
            if dx > 0 and dy > 0:
                center = self.plot.center()
                scale = min(self.plot.width()/(ratio*dx), self.plot.height()/dy)
                self.plot.setWidth(scale*ratio*dx)
                self.plot.setHeight(scale*dy)
                self.plot.moveCenter(center)

    def map_point(self, x, y=None) -> QPointF:
        px = self.x_axis.map(x, self.plot.left(), self.plot.right())
        py = self.y_axis.map(_to_float(y), self.plot.bottom(), self.plot.top())
        return QPointF(px, py)

    def invert_x(self, pos: QPointF):
        return self.x_axis.invert(pos.x(), self.plot.left(), self.plot.right())

    def _measure_ticks(self, fm, font=None):
        """共用横轴的主副图只测量一次相同文字。缓存随轴释放，滚动时有界。"""
        if not isinstance(fm, QFontMetricsF):
            return fm.horizontalAdvance
        axis = self.x_axis
        dpr = self.chart.devicePixelRatioF() if hasattr(self.chart, "devicePixelRatioF") else 1.
        # 两次按相同属性构造的字体，其 QFontMetricsF 在 Qt 中仍可能不相等。
        key = (QFont(font), fm.fontDpi()) if font is not None else QFontMetricsF(fm)
        entry = getattr(axis, "_tick_widths", None)
        if entry is None or entry[0] != key or entry[1] != dpr:
            entry = (key, dpr, {})
            axis._tick_widths = entry
        widths = entry[2]

        def measure(text):
            width = widths.get(text)
            if width is None:
                width = fm.horizontalAdvance(text)
                if len(text) <= 256:
                    if len(widths) >= 1024:
                        widths.clear()
                    widths[text] = width
            return width
        return measure

    def _category_ticks(self, fm, font=None):
        """稠密类目共用网格与文字位置。只调整刻度，系列映射和命中仍遍历原始域。"""
        cats = self.x_axis.categories
        n, width = len(cats), max(1.,self.plot.width())
        dense = n * _LABEL_GAP > width
        if dense:
            # 窗口平移时避免对每一列做字体排版。测量实际候选文字，步长只增不减。
            step = max(1, math.ceil(n*(fm.height()+_LABEL_GAP)/width))
            measure = self._measure_ticks(fm, font)
            while True:
                widest = max((measure(str(cats[i])) for i in range(0,n,step)),default=0.)
                required = math.ceil(n*(widest+_LABEL_GAP)/width)
                if required <= step:
                    break
                step = required
        else:
            step = _label_step(cats, width, fm)
        for i in range(0,n,step if dense else 1):
            x = self.x_axis.map(i,self.plot.left(),self.plot.right(),local=True)
            yield x,str(cats[i]) if not i % step else None

    def _y_ticks(self, fm=None):
        """水平条从上到下排布，其余坐标保持从下到上，重复名称按位置区分。"""
        start, end = self.plot.bottom(), self.plot.top()
        if self._horizontal_bars:
            start, end = end, start
        ticks = self.y_axis.categories if self.y_axis.type == "category" else self.y_axis.ticks()
        stride = 1
        if fm is not None and self.y_axis.type == "category":
            stride = max(1,math.ceil(len(ticks)*(fm.height()+_LABEL_GAP)/max(1.,self.plot.height())))
        for i in range(0,len(ticks),stride):
            tick = ticks[i]
            value = i if self.y_axis.type == "category" else tick
            yield tick, self.y_axis.map(value, start, end, local=True)

    def paint_axes(self, p: QPainter) -> None:
        if getattr(self, "_right_axis", False):
            from .panels import paint_right
            paint_right(p, self)
            return
        p.save()
        font = self.x_axis.label_font()
        p.setFont(font)
        fm = QFontMetricsF(font)
        from .styles import grid_color
        c_grid = grid_color(self.option)
        c_axis = QColor(T("color.border.strong"))
        c_text = QColor(T("color.text.secondary"))
        c_name = QColor(T("color.text.tertiary"))

        from .scales import label, tick_layout
        # y 轴：水平网格线 + 刻度标签
        for tv, py in self._y_ticks(fm):
            p.setPen(QPen(c_grid, 1))
            p.drawLine(QPointF(self.plot.left(), py), QPointF(self.plot.right(), py))
            p.setPen(c_text)
            p.drawText(
                QRectF(self.rect.left(), py - fm.height() / 2,
                       max(8.0, self.plot.left() - self.rect.left() - 6),
                       fm.height()),
                Qt.AlignRight | Qt.AlignVCenter, label(self.y_axis, tv))
        # x 轴：类别标签 / 数值刻度 + 纵向网格线
        if self.x_axis.type == "category":
            for px, cat in self._category_ticks(fm, font):
                p.setPen(QPen(c_grid, 1))
                p.drawLine(QPointF(px, self.plot.top()), QPointF(px, self.plot.bottom()))
                if cat is None:
                    continue
                p.setPen(c_text)
                p.drawText(QRectF(px - 40, self.plot.bottom() + 4, 80, fm.height()),
                           Qt.AlignHCenter | Qt.AlignTop, str(cat))
        else:
            for px, rect, text in tick_layout(self, fm):
                p.setPen(QPen(c_grid, 1))
                p.drawLine(QPointF(px, self.plot.top()), QPointF(px, self.plot.bottom()))
                if text is not None:
                    p.setPen(c_text)
                    p.drawText(rect, Qt.AlignHCenter | Qt.AlignTop, text)
        # 轴线（下 / 左）
        p.setPen(QPen(c_axis, 1))
        p.drawLine(self.plot.bottomLeft(), self.plot.bottomRight())
        p.drawLine(self.plot.bottomLeft(), self.plot.topLeft())
        # 轴名称
        if self.x_axis.name:
            p.setPen(c_name)
            p.drawText(
                QRectF(self.plot.right() - 80,
                       self.plot.bottom() + 4 + fm.height(), 80, fm.height()),
                Qt.AlignRight | Qt.AlignTop, self.x_axis.name)
        if self.y_axis.name:
            p.setPen(c_name)
            p.drawText(
                QRectF(self.rect.left(), self.plot.top() - fm.height() - 4,
                       120, fm.height()),
                Qt.AlignLeft | Qt.AlignBottom, self.y_axis.name)
        p.restore()

    def paint_tooltip_marker(self, p: QPainter, pos: QPointF) -> None:
        p.save()
        pen = QPen(QColor(T("color.border.strong")), 1)
        pen.setStyle(Qt.DashLine)
        p.setPen(pen)
        x = min(max(pos.x(), self.plot.left()), self.plot.right())
        y = min(max(pos.y(), self.plot.top()), self.plot.bottom())
        p.drawLine(QPointF(x, self.plot.top()), QPointF(x, self.plot.bottom()))
        p.drawLine(QPointF(self.plot.left(), y), QPointF(self.plot.right(), y))
        p.restore()


def _datum_y(item):
    """取标量或坐标记录的有限纵坐标。"""
    value = item.get("value") if isinstance(item, dict) else item
    if _is_data_row(value):
        if not len(value):
            return None
        value = value[1] if len(value) > 1 else value[0]
    return _finite_value(value)


def _datum_x(item):
    """取显式有限横坐标，标量序列保留隐式下标范围。"""
    v = item.get("value") if isinstance(item, dict) else item
    if _is_data_row(v) and len(v) >= 2:
        return _finite_value(v[0])
    return None


# ---------------------------------------------------------------------------
# 极坐标系
# ---------------------------------------------------------------------------

class PolarCoord(Coord):
    """极坐标系：radiusAxis（value）+ angleAxis（category/value）。

    option 键：``polar`` {"shape": "polygon"|"circle"}、``radiusAxis``、
    ``angleAxis``。``map_point(angle, radius)``：angle 为类别名/下标或数值，
    radius 为数值；角度自正上方起顺时针。
    """

    kind = "polar"

    def __init__(self, chart=None, option: dict = None):
        super().__init__(chart, option)
        polar = dict(self.option.get("polar") or {})
        self.shape = str(polar.get("shape") or "polygon")
        aopt = dict(self.option.get("angleAxis") or {})
        a_default = "category" if len(_data_sequence(aopt.get("data"))) else "value"
        self.angle_axis = AxisModel(aopt, a_default)
        self.radius_axis = AxisModel(dict(self.option.get("radiusAxis") or {}), "value")
        self.center = QPointF()
        self.radius = 1.0

    def set_series(self, series_opts: list) -> None:
        super().set_series(series_opts)      # 递增 data_extent_version
        rs = []
        for s in series_opts or []:
            if not isinstance(s, dict) or s.get("coordinateSystem") != "polar":
                continue
            for item in _data_sequence(s.get("data")):
                r = _datum_y(item)
                if r is not None:
                    rs.append(r)
        if rs:
            self.radius_axis.set_extent(0.0, max(rs))
        else:
            self.radius_axis.set_extent(0.0, 1.0)
        if self.angle_axis.type == "value":
            self.angle_axis.set_extent(0.0, 360.0, segments=4)

    def layout(self, rect: QRectF) -> None:
        super().layout(rect)
        margin = 28.0  # 外圈类别标签预留
        self.center = rect.center()
        self.radius = max(10.0, min(rect.width(), rect.height()) / 2 - margin)

    def _angle_frac(self, angle) -> float:
        ax = self.angle_axis
        if ax.type == "category":
            n = max(1, len(ax.categories))
            return (ax.category_index(angle) % n) / n
        span = ax.vmax - ax.vmin
        return 0.0 if span == 0 else (_to_float(angle) - ax.vmin) / span

    def map_point(self, x, y=None) -> QPointF:
        """(angle, radius) → 像素。angle 类别/数值；radius 数值。"""
        frac = self._angle_frac(x)
        theta = -math.pi / 2 + frac * 2 * math.pi  # 正上方起顺时针
        r_span = self.radius_axis.vmax - self.radius_axis.vmin
        r_frac = 0.0 if r_span == 0 else \
            (_to_float(y) - self.radius_axis.vmin) / r_span
        r_frac = min(max(r_frac, 0.0), 1.0)
        r = self.radius * r_frac
        return QPointF(self.center.x() + r * math.cos(theta),
                       self.center.y() + r * math.sin(theta))

    def _ring_path(self, frac: float) -> QPainterPath:
        r = self.radius * frac
        path = QPainterPath()
        if self.shape == "circle" or self.angle_axis.type != "category" \
                or not self.angle_axis.categories:
            path.addEllipse(self.center, r, r)
            return path
        n = len(self.angle_axis.categories)
        for i in range(n):
            theta = -math.pi / 2 + i / n * 2 * math.pi
            pt = QPointF(self.center.x() + r * math.cos(theta),
                         self.center.y() + r * math.sin(theta))
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        path.closeSubpath()
        return path

    def paint_axes(self, p: QPainter) -> None:
        p.save()
        c_grid = QColor(T("color.border"))
        c_text = QColor(T("color.text.secondary"))
        font = self.radius_axis.label_font()
        p.setFont(font)
        fm = QFontMetricsF(font)
        ticks = self.radius_axis.ticks()
        span = self.radius_axis.vmax - self.radius_axis.vmin
        # 环形网格（多边形 / 圆形）
        for tv in ticks[1:]:
            frac = 1.0 if span == 0 else (tv - self.radius_axis.vmin) / span
            p.setPen(QPen(c_grid, 1))
            p.drawPath(self._ring_path(frac))
        # 角轴辐条 + 外圈类别标签
        if self.angle_axis.type == "category" and self.angle_axis.categories:
            n = len(self.angle_axis.categories)
            for i, cat in enumerate(self.angle_axis.categories):
                theta = -math.pi / 2 + i / n * 2 * math.pi
                outer = QPointF(self.center.x() + self.radius * math.cos(theta),
                                self.center.y() + self.radius * math.sin(theta))
                p.setPen(QPen(c_grid, 1))
                p.drawLine(self.center, outer)
                lx = self.center.x() + (self.radius + 14) * math.cos(theta)
                ly = self.center.y() + (self.radius + 14) * math.sin(theta)
                p.setPen(c_text)
                p.drawText(QRectF(lx - 40, ly - fm.height() / 2, 80, fm.height()),
                           Qt.AlignCenter, str(cat))
        # 半径刻度标签（沿正上方辐条）
        for tv in ticks[1:]:
            frac = 1.0 if span == 0 else (tv - self.radius_axis.vmin) / span
            p.setPen(c_text)
            p.drawText(
                QRectF(self.center.x() + 2,
                       self.center.y() - self.radius * frac - fm.height() / 2,
                       48, fm.height()),
                Qt.AlignLeft | Qt.AlignVCenter, format_value(tv))
        p.restore()

    def paint_tooltip_marker(self, p: QPainter, pos: QPointF) -> None:
        p.save()
        pen = QPen(QColor(T("color.border.strong")), 1)
        pen.setStyle(Qt.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawLine(self.center, pos)
        r = math.hypot(pos.x() - self.center.x(), pos.y() - self.center.y())
        if r > 1:
            p.drawEllipse(self.center, r, r)
        p.restore()


# ---------------------------------------------------------------------------
# 单轴坐标系
# ---------------------------------------------------------------------------

class SingleAxisCoord(Coord):
    """横向单轴坐标系（一行数值轴，系列在其上排布）。

    option 键：``singleAxis`` {left,right,top,bottom,type,min,max,name}
    （left/right 默认 40；top/bottom 不给时取可用区垂直居中）。
    ``map_point(value)`` 单参调用，返回轴线上像素点。
    """

    kind = "singleAxis"

    def __init__(self, chart=None, option: dict = None):
        super().__init__(chart, option)
        sopt = dict(self.option.get("singleAxis") or {})
        self.axis = AxisModel(sopt, "value")
        # 边距支持 px / 百分比（"10%"）；top/bottom 非法输入降级为 None（垂直居中）
        self._m_left = _parse_margin(sopt.get("left"), 40)
        self._m_right = _parse_margin(sopt.get("right"), 40)
        self._m_top = _parse_margin(sopt.get("top"), None)
        self._m_bottom = _parse_margin(sopt.get("bottom"), None)
        self.m_left = self.m_right = self.m_top = self.m_bottom = 0.0
        self.line_y = 0.0
        self.label_y = 0.0
        self.plot = QRectF()

    def set_series(self, series_opts: list) -> None:
        super().set_series(series_opts)      # 递增 data_extent_version
        vs = []
        for s in series_opts or []:
            if not isinstance(s, dict) or s.get("coordinateSystem") != "singleAxis":
                continue
            # 单轴只用标量或第二维作轴值，第三维点径不能把轴范围撑大。
            extent = _series_extent(s.get("data"), "y")
            if extent is not None:
                vs.extend(extent)
        if vs:
            self.axis.set_extent(min(vs), max(vs))
        else:
            self.axis.set_extent(0.0, 1.0)

    def layout(self, rect: QRectF) -> None:
        super().layout(rect)
        self.m_left = _margin_px(self._m_left, rect.width())
        self.m_right = _margin_px(self._m_right, rect.width())
        self.m_top = _margin_px(self._m_top, rect.height())
        self.m_bottom = _margin_px(self._m_bottom, rect.height())
        left = rect.left() + self.m_left
        right = rect.right() - self.m_right
        if self.m_top is not None:
            y = rect.top() + self.m_top
        elif self.m_bottom is not None:
            y = rect.bottom() - self.m_bottom
        else:
            y = rect.center().y()
        self.line_y = y
        self.plot = QRectF(left, y, max(10.0, right - left), 0.0)
        self._label_gap = 0.0
        self._reserve_symbol_radius(0)

    def _reserve_symbol_radius(self, radius):
        """多系列取实际最大外半径。轴下方不足一行时把刻度移到上方。"""
        gap = max(6.0, radius + 4)
        if gap <= self._label_gap:
            return
        self._label_gap = gap
        height = QFontMetricsF(self.axis.label_font()).height()
        above = self.line_y - gap - height
        self.label_y = self.line_y + gap
        if self.label_y + height > self.rect.bottom() and above >= self.rect.top():
            self.label_y = above

    def map_point(self, x, y=None) -> QPointF:
        px = self.axis.map(x, self.plot.left(), self.plot.right())
        return QPointF(px, self.line_y)

    def invert_x(self, pos: QPointF):
        return self.axis.invert(pos.x(), self.plot.left(), self.plot.right())

    def paint_axes(self, p: QPainter) -> None:
        p.save()
        c_axis = QColor(T("color.border.strong"))
        c_grid = QColor(T("color.border"))
        c_text = QColor(T("color.text.secondary"))
        font = self.axis.label_font()
        p.setFont(font)
        fm = QFontMetricsF(font)
        p.setPen(QPen(c_axis, 1))
        p.drawLine(QPointF(self.plot.left(), self.line_y),
                   QPointF(self.plot.right(), self.line_y))
        for tv in self.axis.ticks():
            px = self.axis.map(tv, self.plot.left(), self.plot.right())
            p.setPen(QPen(c_grid, 1))
            p.drawLine(QPointF(px, self.line_y - 4), QPointF(px, self.line_y + 4))
            p.setPen(c_text)
            p.drawText(QRectF(px - 40, self.label_y, 80, fm.height()),
                       Qt.AlignHCenter | Qt.AlignTop, format_value(tv))
        if self.axis.name:
            p.setPen(QColor(T("color.text.tertiary")))
            p.drawText(
                QRectF(self.plot.right() + 6, self.line_y - fm.height() / 2,
                       80, fm.height()),
                Qt.AlignLeft | Qt.AlignVCenter, self.axis.name)
        p.restore()

    def paint_tooltip_marker(self, p: QPainter, pos: QPointF) -> None:
        p.save()
        pen = QPen(QColor(T("color.border.strong")), 1)
        pen.setStyle(Qt.DashLine)
        p.setPen(pen)
        x = min(max(pos.x(), self.plot.left()), self.plot.right())
        p.drawLine(QPointF(x, self.rect.top() + 8),
                   QPointF(x, self.rect.bottom() - 8))
        p.restore()


# ---------------------------------------------------------------------------
# 日历坐标系
# ---------------------------------------------------------------------------

_WEEKDAY_KEYS = {0: "chart.monday", 2: "chart.wednesday", 4: "chart.friday"}
_MONTH_KEYS = tuple(f"chart.month_{index}" for index in range(1, 13))


class CalendarCoord(Coord):
    """日历坐标系：GitHub 式 周(列)×星期(行) 年历网格。

    option 键：``calendar`` {"year": int, "cellSize": px 或 "auto",
    "wrap": True（可选，按整周换行，数字格宽作为上限，默认不换行），
    "range": ["YYYY-MM-DD", "YYYY-MM-DD"]（可选，默认全年；支持跨年 range，
    月份标签逐月遍历）}。``year`` 非法（如 "abc"）降级为当前年份，不崩溃。
    行 = 星期（0=周一 … 6=周日），列 = 周序（首列为 start 所在周的周一）。
    ``map_point(date)`` 单参：日期（"YYYY-MM-DD" / datetime.date / (y,m,d)）
    → 单元格中心；``cell_rect(date)`` → 单元格矩形；``date_at(pos)`` 反查。
    """

    kind = "calendar"

    def __init__(self, chart=None, option: dict = None):
        super().__init__(chart, option)
        cal = dict(self.option.get("calendar") or {})
        self.cal_opt = cal
        # 非法 year（如 "abc"）降级为当前年份，不崩溃
        try:
            self.year = int(cal.get("year") or date.today().year)
        except (TypeError, ValueError):
            self.year = date.today().year
        self.cell_size_opt = cal.get("cellSize", 14)
        rng = cal.get("range")
        if isinstance(rng, (list, tuple)) and len(rng) >= 2:
            self.start = self._parse_date(rng[0]) or date(self.year, 1, 1)
            self.end = self._parse_date(rng[1]) or date(self.year, 12, 31)
        else:
            self.start = date(self.year, 1, 1)
            self.end = date(self.year, 12, 31)
        if self.end < self.start:
            self.start, self.end = self.end, self.start
        self._cell = 14.0
        self._origin = QPointF()  # 第一列（周）左上角
        self._weeks = 1
        self._columns = 1
        self._bands = 1
        self._pitch = 0.0

    # -- 日期工具 ---------------------------------------------------------
    @staticmethod
    def _parse_date(v):
        """"YYYY-MM-DD" / date / (y, m, d) → datetime.date（失败 None）。"""
        if isinstance(v, date):
            return v
        if isinstance(v, (list, tuple)) and len(v) >= 3:
            try:
                return date(int(v[0]), int(v[1]), int(v[2]))
            except (TypeError, ValueError):
                return None
        if isinstance(v, str):
            try:
                parts = v.strip().split("-")
                return date(int(parts[0]), int(parts[1]), int(parts[2]))
            except (TypeError, ValueError, IndexError):
                return None
        return None

    def _first_monday(self) -> date:
        return self.start - timedelta(days=self.start.weekday())

    def _month_dates(self) -> list:
        """start→end 逐月 1 日列表（跨年 range 正确，不依赖 self.year）。"""
        out = []
        d = date(self.start.year, self.start.month, 1)
        while d <= self.end:
            out.append(d)
            if d.year == self.end.year and d.month == self.end.month:
                break
            if d.month == 12:
                d = date(d.year + 1, 1, 1)
            else:
                d = date(d.year, d.month + 1, 1)
        return out

    # -- 协议 -------------------------------------------------------------
    def layout(self, rect: QRectF) -> None:
        super().layout(rect)
        fm = QFontMetricsF(chart_font(T("font.xs")))
        label_top = max(16.0, fm.height() + 2)
        label_left = max(28.0, max(fm.horizontalAdvance(v) for v in self._weekday_labels().values()) + 4)
        first = self._first_monday()
        self._weeks = max(1, (self.end - first).days // 7 + 1)
        avail_w = max(20.0, rect.width() - label_left - 4)
        avail_h = max(20.0, rect.height() - 4)
        gap = 6.0
        auto = str(self.cell_size_opt).lower() == "auto"
        requested = math.inf if auto else max(3.0, _to_float(self.cell_size_opt, 14.0))
        self._columns = self._weeks
        self._bands = 1
        self._cell = min(avail_w / self._weeks, (avail_h - label_top) / 7.0)
        if self.cal_opt.get("wrap"):
            # 从单行开始，优先保留指定尺寸。空间不足时取可容纳全部周的最大格宽。
            limit = min(self._weeks, int((avail_h + gap) / (label_top + 7 * 3 + gap)))
            for bands in range(2, limit + 1):
                if self._cell >= requested:
                    break
                columns = math.ceil(self._weeks / bands)
                room = ((avail_h + gap) / bands - label_top - gap) / 7.0
                if room <= self._cell:
                    break
                fit = min(avail_w / columns, room)
                if fit > self._cell:
                    self._cell = fit
                    self._columns = columns
                    self._bands = math.ceil(self._weeks / columns)
            self._cell = min(requested, self._cell)
        elif not auto:
            self._cell = requested
        self._cell = max(3.0, self._cell)
        self._pitch = self._cell * 7 + label_top + gap
        grid_w = self._cell * self._columns
        ox = rect.left() + label_left + max(0.0, (avail_w - grid_w) / 2)
        grid_h = self._bands * self._pitch - gap
        oy = rect.top() + label_top + max(0.0, (avail_h - grid_h) / 2)
        self._origin = QPointF(ox, oy)

    def cell_rect(self, day) -> QRectF:
        """日期 → 单元格矩形（无法解析 / 范围外返回空矩形）。"""
        d = self._parse_date(day)
        if d is None or d < self.start or d > self.end:
            return QRectF()
        first = self._first_monday()
        delta = (d - first).days
        band, col = divmod(delta // 7, self._columns)
        row = d.weekday()
        return QRectF(self._origin.x() + col * self._cell,
                      self._origin.y() + band * self._pitch + row * self._cell,
                      self._cell, self._cell)

    def map_point(self, x, y=None) -> QPointF:
        """日期 → 单元格中心。"""
        r = self.cell_rect(x)
        if r.isNull():
            return QPointF(self._origin)
        return r.center()

    def cell_size(self) -> float:
        """当前单元格边长（px）。"""
        return self._cell

    def weeks(self) -> int:
        """总列数（周数）。"""
        return self._weeks

    def _weekday_labels(self):
        return {row: tr(self.chart, key) for row, key in _WEEKDAY_KEYS.items()}

    def _axis_labels(self, fm):
        """按换行后的周序生成两条绘制路径共用的标签，避开跨行空隙。"""
        height = fm.height()
        first = self._first_monday()
        weekdays = self._weekday_labels()
        for band in range(self._bands):
            top = self._origin.y() + band * self._pitch
            previous = -math.inf
            for row, label in weekdays.items():
                if not label:
                    continue
                y = top + (row + 0.5) * self._cell - height / 2
                if y < previous:
                    continue
                previous = y + height
                width = max(8.0, self._origin.x() - self.rect.left() - 4)
                yield label, QRectF(self.rect.left(), y, width, height), True
        last_band, previous = -1, -math.inf
        for day in self._month_dates():
            anchor = max(day, self.start)
            band, col = divmod((anchor - first).days // 7, self._columns)
            label = tr(self.chart, _MONTH_KEYS[day.month - 1])
            if not label:
                continue
            width = fm.horizontalAdvance(label) + 2
            x = min(self._origin.x() + col * self._cell, self.rect.right() - width)
            if band == last_band and x < previous:
                continue
            last_band, previous = band, x + width
            y = self._origin.y() + band * self._pitch - height - 2
            yield label, QRectF(x, y, width, height), False

    def paint_axes(self, p: QPainter) -> None:
        p.save()
        font = chart_font(T("font.xs"))
        p.setFont(font)
        p.setPen(QColor(T("color.text.tertiary")))
        for label, box, right in self._axis_labels(QFontMetricsF(font)):
            align = Qt.AlignRight if right else Qt.AlignLeft
            p.drawText(box, align | Qt.AlignVCenter, label)
        p.restore()

    def paint_tooltip_marker(self, p: QPainter, pos: QPointF) -> None:
        p.save()
        d = self.date_at(pos)
        if d is not None:
            r = self.cell_rect(d)
            pen = QPen(QColor(T("color.primary")), 1.4)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRect(r.adjusted(0.5, 0.5, -0.5, -0.5))
        p.restore()

    def date_at(self, pos: QPointF):
        """像素 → 日期（网格外返回 None）。"""
        if self._cell <= 0:
            return None
        col = math.floor((pos.x() - self._origin.x()) / self._cell)
        dy = pos.y() - self._origin.y()
        band = math.floor(dy / self._pitch) if self._pitch else 0
        row = math.floor((dy - band * self._pitch) / self._cell)
        if not (0 <= band < self._bands and 0 <= col < self._columns and 0 <= row < 7):
            return None
        delta = (band * self._columns + col) * 7 + row
        first = self._first_monday()
        if not (self.start - first).days <= delta <= (self.end - first).days:
            return None
        return first + timedelta(days=delta)
