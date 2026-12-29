# -*- coding: utf-8 -*-
"""图表引擎核心（CHART_SPEC §2 公开 API / §3 注册表与协议）。

对外契约（供 C2/C3/C4 与用户代码使用）：

- ``ChartWidget``：``set_option`` 全量设置 / ``update_option`` 合并更新并
  动画过渡 / resizeEvent 自动重排 / 主题感知重绘。
- 注册表：``SERIES_REGISTRY`` / ``COMPONENT_REGISTRY`` +
  ``register_series(type_name, cls)`` / ``register_component(name, cls)``。
  后注册覆盖先注册（同名键直接替换）。
- 协议基类：``SeriesRenderer``（系列）、``Coord``（坐标，见 axes.py）。
- ``ChartAnimation``：0→1 进度动画（QVariantAnimation，DURATION.slow，
  EASING.standard），渲染器经 ``anim_t`` 插值。
- 组件：``Title`` / ``Legend`` / ``Tooltip``。
- ``default_palette()``：默认调色板（T() 实时取，主题感知）。

C4 组件协议（components.py / interact.py）：
组件类需声明类属性 ``option_key``（如 ``"markLine"`` / ``"dataZoom"``），
构造签名 ``(chart, opt)``；ChartWidget 重建时扫描：
- 顶层 option 中与 ``option_key`` 同名的键 → 实例化一次，``opt`` 为该键值；
- 每个 series 字典中的同名键（markPoint/markLine/markArea）→ 每系列实例化，
  ``opt`` 为该键值，并额外设置 ``comp.series_opt`` 指向所属系列字典。
组件实现 SeriesRenderer 协议（layout/paint/hit_test），另可挂鼠标钩子
``on_mouse_press(pos)`` / ``on_mouse_move(pos)`` / ``on_mouse_release(pos)``，
返回 True 表示事件已消费。
"""

import copy
import math
import os
import time
from numbers import Real

from PySide6.QtCore import (
    QObject,
    QPointF,
    QRect,
    QRectF,
    Qt,
    QTimer,
    Signal,
    SIGNAL,
    QVariantAnimation,
)
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QWidget

from ..i18n import tr, watch
from ..theme import T, ThemeManager
from ..tokens import DURATION, EASING, TokenState
from .._shadow import PathShadow, shadow_margin
from .._metrics import MetricRing
from .._resize_preview import ResizePreview
from ._utils import warn_once
from .data import (
    NumericBuffer, _finite_value, _is_data_row, _series_position, is_array_like as _is_array_like,
    to_buffer,
)
from .sampling import (
    bucket_count,
    sample_entries,
    sampling_options,
    visible_threshold,
)
from .axes import (
    CalendarCoord,
    Coord,
    GridCoord,
    PolarCoord,
    SingleAxisCoord,
    chart_font,
    format_value,
    nice_ticks,
)
from .viewport import create_viewport
from .schema import CHART_OPTION_SCHEMA_VERSION
from .schema import validate_option_schema as _validate_option_schema
from .model import ChartOptionModel
from . import frames, links, styles

__all__ = [
    "CHART_OPTION_SCHEMA_VERSION",
    "SERIES_REGISTRY",
    "COMPONENT_REGISTRY",
    "register_series",
    "register_component",
    "default_palette",
    "nice_ticks",
    "format_value",
    "parse_data_point",
    "SeriesRenderer",
    "Coord",
    "ChartAnimation",
    "Title",
    "Legend",
    "Tooltip",
    "ChartWidget",
    "SimpleLineSeriesRenderer",
]

_MAX_GEOMETRY_POINTS = 4_000_000

# ---------------------------------------------------------------------------
# 注册表（CHART_SPEC §3）
# ---------------------------------------------------------------------------

#: "bar" -> BarSeriesRenderer 等；同名后注册覆盖先注册
SERIES_REGISTRY: dict = {}

#: "markLine" -> MarkLineComponent 等（C4 注册）
COMPONENT_REGISTRY: dict = {}


def register_series(type_name: str, cls) -> None:
    """注册系列渲染器：``type_name``（如 "bar"）→ SeriesRenderer 子类。

    同名重复注册时后者覆盖前者（C2 完整版 line 即以此覆盖 core 自检版）。
    """
    if not type_name:
        raise ValueError("register_series: type_name 不能为空")
    SERIES_REGISTRY[str(type_name)] = cls


def register_component(name: str, cls) -> None:
    """注册图表组件：``name``（如 "markLine"）→ 组件类（C4 协议见模块docstring）。"""
    if not name:
        raise ValueError("register_component: name 不能为空")
    COMPONENT_REGISTRY[str(name)] = cls


#: 默认调色板令牌键（CHART_SPEC §2）。每项 (主键, 回退键)：
#: 回退机制保留给旧版令牌集（如早期 LIGHT/DARK 缺 "color.warning.hover"）；
#: 当前 tokens 已补齐该键，正常路径直接取主键，不再触发回退。
_PALETTE_KEYS = (
    ("color.primary", None),
    ("color.success", None),
    ("color.warning", None),
    ("color.danger", None),
    ("color.text.secondary", None),
    ("color.primary.hover", "color.primary"),
    ("color.success.hover", "color.success"),
    ("color.warning.hover", "color.warning"),
)


def default_palette() -> list:
    """默认调色板（T() 实时取，主题切换后下一次绘制自动生效）。

    令牌缺失时按 ``_PALETTE_KEYS`` 的回退键取色（容灾，不抛 KeyError）。
    """
    out = []
    for key, fallback in _PALETTE_KEYS:
        try:
            out.append(T(key))
        except KeyError:
            if fallback is None:
                raise
            out.append(T(fallback))
    return out


def parse_data_point(item, index: int = 0):
    """解析系列数据项 → ``(x, y)``。

    支持：``number``（x=index）、``[x, y]``、``{"value": ...}``；
    纵坐标缺失或数字坐标非有限时保留横坐标并返回空值，折线在此断开。
    """
    if item is None:
        return index, None
    v = item.get("value") if isinstance(item, dict) else item
    if _is_data_row(v):
        if len(v) == 0:
            return index, None
        x = v[0]
        y = v[1] if len(v) >= 2 else None
        if x is None or (isinstance(x, Real) and _finite_value(x) is None):
            return x, None
        return x, _finite_value(y)
    return index, _finite_value(v)


#: coordinateSystem 缺省（None / "cartesian2d" / "grid"）时落在 grid 直角
#: 坐标系的系列类型名单。无坐标系列（pie / radar / gauge / funnel /
#: sunburst / treemap / tree / sankey / graph / map / parallel /
#: themeRiver 等）不在其列：纯无坐标 option 不再兜底创建 GridCoord。
GRID_SERIES_TYPES = frozenset({
    "bar", "pictorialBar", "line", "scatter", "effectScatter",
    "candlestick", "boxplot", "heatmap", "lines",
})


def _needs_grid_coord(series_opts) -> bool:
    """是否存在 coordinateSystem 缺省且落在 grid 的系列（决定是否创建 GridCoord）。

    heatmap 等类型显式 ``coordinateSystem: "calendar"`` / ``"polar"`` /
    ``"singleAxis"`` 时不视为 grid 系列。
    """
    for s in series_opts or []:
        if not isinstance(s, dict):
            continue
        if s.get("coordinateSystem") not in (None, "cartesian2d", "grid"):
            continue
        if str(s.get("type") or "line") in GRID_SERIES_TYPES:
            return True
        from .extensions import adapter
        cls = adapter(s)
        if cls is not None and cls.grid:
            return True
    return False


def _deep_merge(dst: dict, src: dict) -> dict:
    """递归合并 src 到 dst（dict 深合并，list / 标量整体替换），返回 dst。

    大数组特例：``src`` 中已是紧凑缓冲区的值按**引用**替换（不深拷贝），
    并在替换前尝试就地包装 ``dst`` 中同位置的旧大数组——把「每帧 deepcopy
    百万点」的成本降为零。是否包装只由长度与数值性决定，不改语义。

    **list 值必须整体替换，不要逐项融合其中的 dict**。``series`` 是
    「dict 组成的 list」，看起来很适合按项合并，但那是错的：``update_option``
    把旧渲染器的数据视图作为 ``prev_data`` 注入新渲染器用于动画插值，而
    ``dst`` 里的旧项是**同一个对象**——逐项融合会原地改写它，``prev_data``
    于是变成新值（实测 gauge 的插值起点从 66 变成 30，动画直接从终点开始）。
    整体替换 + ``copy.deepcopy`` 保证了新旧彻底分离。
    """
    for k, v in (src or {}).items():
        if isinstance(v, NumericBuffer):
            dst[k] = v
            continue
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _deep_merge(dst[k], v)
        else:
            if to_buffer(v) is not None:
                # 紧凑数组（numpy 数组 / array('d')）：按引用持有。
                # 缺了这条分支，ndarray 既不是 list/tuple/dict 也不是
                # NumericBuffer，会落到下面的标量兜底被原样塞进 option，
                # 下游 data_view() 判定为「数据缺失」——表现为
                # ``update_option({"series": [{"data": ndarray}]})`` 后整条
                # 曲线消失（流式入图曾因此一个点都不画）。
                dst[k] = to_buffer(v)
                continue
            if not isinstance(v, (dict, list, tuple)):
                dst[k] = v
                continue
            if isinstance(v, list):
                buf = to_buffer(v)
                if buf is not None:
                    # 就地包装：避免 deepcopy(v)，也避免拷贝旧值
                    dst[k] = buf
                    continue
                # 小列表/含结构项：旧值若已是缓冲区，先还原再整体替换
                if isinstance(dst.get(k), NumericBuffer):
                    dst[k] = dst[k].to_list()
                dst[k] = copy.deepcopy(v)
                continue
            dst[k] = copy.deepcopy(v)
    return dst


def _unwrap_option(value):
    """递归把 option 中的紧凑缓冲区还原为 list（``option()`` 输出用）。"""
    if isinstance(value, NumericBuffer):
        return value.to_list()
    if isinstance(value, dict):
        return {k: _unwrap_option(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_unwrap_option(v) for v in value]
    return copy.deepcopy(value)


def _prev_view(renderer):
    """取渲染器当前数据的只读视图，供 ``prev_data`` 注入。

    大数组下**不得**调用 ``data()``——那是 O(n) 还原；返回缓冲区即可，
    渲染器的插值分支会自行判断 ``isinstance(prev_data, list)`` 并跳过
    百万点级别的逐点插值（那本就不现实）。
    """
    view = renderer.data_view()
    if getattr(view, "ndim", 0) == 2:
        return view
    return list(view) if not isinstance(view, NumericBuffer) else view


class _StrippedData:
    """大数组被摘出后的占位类型。

    用**类型身份**而非实例身份判别：``copy.deepcopy`` 对普通 ``object()``
    会创建新实例（``is`` 与 ``==`` 双双失配），而深拷贝后的对象仍是同一个
    类，``isinstance`` 恒定成立。这是本机制唯一可靠的判别方式。
    """

    __slots__ = ()


#: 摘除大数组时的占位实例（判别只看类型，不看实例）
_STRIPPED = _StrippedData()


def _strip_big_data(option: dict):
    """拆出 option 中的大数组。

    返回 ``(浅拷贝的 option, {series 下标: 缓冲区})``：

    - 浅拷贝只重建 series 列表与含大数组的元素 dict，其余键保持引用——
      随即交给 ``copy.deepcopy``，因此不会修改调用方传入的 option；
    - 判定与包装**只做一次**，结果随返回值传递，避免「摘除」与「回填」两处
      各自判定导致条件不一致时占位符残留（那会让下游拿到不可迭代对象）。
    """
    series = option.get("series")
    if not isinstance(series, list):
        return option, {}
    buffers = {}
    new_series = None
    for i, s in enumerate(series):
        if not isinstance(s, dict) or "data" not in s:
            continue
        from .quote_columns import structured
        buf = None if structured(s) else to_buffer(s.get("data"))
        if buf is None:
            continue
        buffers[i] = buf
        if new_series is None:
            new_series = list(series)
        s2 = dict(s)
        s2["data"] = _STRIPPED
        new_series[i] = s2
    if new_series is None:
        return option, {}
    out = dict(option)
    out["series"] = new_series
    return out, buffers


def _reattach_big_data(dst: dict, buffers: dict) -> None:
    """把 ``_strip_big_data`` 拆出的缓冲区按引用回填到已深拷贝的 option。"""
    dst_series = dst.get("series")
    if not isinstance(dst_series, list):
        return
    for i, buf in buffers.items():
        if i >= len(dst_series):
            continue
        d = dst_series[i]
        if isinstance(d, dict) and isinstance(d.get("data"), _StrippedData):
            d["data"] = buf


# ---------------------------------------------------------------------------
# 系列渲染器协议
# ---------------------------------------------------------------------------

_SCREEN_GROUPS = {
    "bar": ("_bars",), "pictorialBar": ("_bars",),
    "scatter": ("_dots",), "effectScatter": ("_dots",),
    "candlestick": ("_items",), "boxplot": ("_items",), "heatmap": ("_cells",),
    "parallel": ("_rows",), "themeRiver": ("_streams",),
    "pie": ("_sectors",), "radar": ("_polys",), "gauge": ("_entries",),
    "funnel": ("_layers",), "sunburst": ("_nodes",), "treemap": ("_nodes",),
    "tree": ("_nodes", "_edges"), "sankey": ("_nodes", "_bands"),
    "graph": ("_nodes", "_edges"), "lines": ("_segments",), "map": ("_polys",),
}


def _screen_primitives(renderer):
    """沿用折线屏幕点数，其他内置类型按实际布局图元计数。插件可无几何统计。"""
    geometry = getattr(renderer, "_gpu_geometry", None)
    if geometry is not None:
        return len(geometry[0])
    segmented = getattr(renderer, "_segmented_geometry", None)
    if segmented is not None:
        import numpy as np
        return int(np.count_nonzero(np.isfinite(segmented[1])))
    points = getattr(renderer, "_points", None)
    if points is not None:
        return len(points)
    if hasattr(renderer, "_geometry_version") and hasattr(getattr(renderer, "_geometry", None), "items"):
        return len(renderer._geometry.items)
    groups = _SCREEN_GROUPS.get(renderer.opt.get("type"), ())
    if groups and all(hasattr(renderer, key) for key in groups):
        return sum(len(getattr(renderer, key)) for key in groups)
    return None


def _screen_point_count(renderer):
    return _screen_primitives(renderer) or 0


class _AnimatedSeries:
    """涟漪和移动亮点共用的定时器，生命周期由所在图表管理。"""

    _timer = None

    def _create_effect_timer(self, interval):
        self._timer = QTimer(self.chart)
        self._timer.setInterval(interval)
        self._timer.timeout.connect(self._on_tick)

    def _release_effect_timer(self):
        if self._timer is not None:
            self._timer.stop()
            self._timer.deleteLater()
            self._timer = None

    def _on_visible_changed(self):
        timer = self._timer
        if timer is None:
            return
        active = self.visible and self.chart._ui_active and not self.chart._resize_preview.active
        if active and not timer.isActive():
            timer.start()
        elif not active and timer.isActive():
            timer.stop()

    def _on_tick(self):
        if self._timer is not None and self._timer.isActive():
            self._tick()


class SeriesRenderer:
    """系列渲染器协议基类（CHART_SPEC §3）。

    子类实现 ``layout(rect)`` / ``paint(p, anim_t)`` / ``hit_test(pos)``。
    坐标映射经 ``self.chart.coord_for(self.opt)`` 取得 Coord 后
    ``coord.map_point(x, y)``。

    可选扩展：
    - ``value_at_index(index)`` → dict（{"name","value","series","color"}），
      供 tooltip axis 触发取数；
    - ``self.prev_data``：update_option 前的旧 data 列表（core 自动注入），
      用于旧→新插值动画。
    """

    def __init__(self, chart: "ChartWidget", opt: dict):
        self.chart = chart
        self.opt = dict(opt or {})
        self.name = str(self.opt.get("name") or "")
        self._stream_revision = 0
        #: 系列显隐（legend 点击切换；默认显示）
        self.visible = bool(self.opt.get("selected", True))
        #: update_option 前的旧数据（core 注入，用于动画插值）
        self.prev_data = None

    # -- 协议 ------------------------------------------------------------
    def layout(self, rect: QRectF) -> None:
        """计算几何（坐标映射经 coord）。"""

    def paint(self, p: QPainter, anim_t: float) -> None:
        """绘制。anim_t ∈ [0,1]，入场 / 更新动画进度。"""
        raise NotImplementedError

    def hit_test(self, pos: QPointF):
        """命中检测 → {"name","value","series",...} 或 None。"""
        return None

    # -- 辅助 ------------------------------------------------------------
    def data(self) -> list:
        """系列原始 data 列表（None 容灾）。

        大数组在内部以紧凑缓冲区持有（见 data.py），此处统一还原为 list，
        对外语义与历史一致。**这是 O(n) 操作**：百万点量级约 50~100 ms，
        因此内部热路径请改用 ``data_view()``。
        """
        d = self.opt.get("data")
        if isinstance(d, NumericBuffer):
            return d.to_list()
        if _is_array_like(d):
            if getattr(d, "ndim", 1) != 1:
                return d.tolist() if getattr(d, "ndim", 0) == 2 else []
            return [float(x) for x in d]
        from .quote_columns import QuoteRows
        if isinstance(d,QuoteRows):
            return copy.deepcopy(d)
        return d if isinstance(d, list) else []

    def data_view(self):
        """系列数据的**只读视图**（内部热路径专用，无拷贝）。

        返回 ``NumericBuffer`` / 原始 list / 短数组或二维数据表。三者都支持 ``len()``
        / 下标 / 迭代，因此渲染器无需关心底层承载形式。
        """
        d = self.opt.get("data")
        if isinstance(d, NumericBuffer) or isinstance(d, list):
            return d
        if _is_array_like(d) and getattr(d, "ndim", 1) in (1, 2):
            # 短数组不做缓冲包装（阈值见 data.py）：仍要作为数据视图返回，
            # 否则 3~255 点的 ndarray 会被判成「数据缺失」而整条曲线消失。
            return d
        return []

    def _paint_styled(self, painter, anim_t):
        if not self.chart._option.get("chartStyle"):
            return False
        from .cartesian_style import enabled, geometry
        if not enabled(self):
            return False
        geometry(self,anim_t).reference(painter)
        return True

    def sampled_entries(self, data_length: int, viewport_px):
        """按当前视口宽度对该系列做运行时降采样，返回 ``[(x, y), ...]``。

        ``None`` 表示**未采样**（点数未超阈值、或数据形态不适合采样），
        调用方应继续逐点走原始数据——这正是「保真承诺」的落点：可见点数
        不超过视口像素量级时不做任何降采样。

        阈值与桶数都由 ``viewport_px``（当前坐标区像素宽）实时推导，因此
        渲染器无需预知轴范围或控件尺寸。注意 ``sampling: None`` **不再**能
        绕过阈值（像素级分辨率下限不可关闭，理由见
        :func:`sampling.sampling_options`）。

        返回的 x 是各点**原始**的 x（数值数据通常即数据下标），故
        ``value_at_index`` 与 tooltip 仍能对应到正确的原始数据项。
        """
        opts = sampling_options(self.opt)
        if not opts.enabled or not viewport_px:
            return None
        threshold = visible_threshold(viewport_px, opts.safety)
        if threshold < 2 or data_length <= threshold:
            return None
        entries, sampled = sample_entries(
            self.data_view(), threshold, bucket_count(viewport_px))
        if not sampled or not entries:
            return None
        return entries

    def color(self) -> QColor:
        """系列主色（option color 覆盖 → 全局调色板）。"""
        return self.chart.color_for_series(self)

    def value_at_index(self, index: int):
        """tooltip axis 触发：返回 {"name","value","series","color"} 或 None。"""
        return None

    def _full_index(self, index):
        """tooltip 局部下标 → 全量数据下标（dataZoom category 窗口偏移换算）。

        ``coord.invert_x`` 返回窗口内下标；本方法经 ``AxisModel.window_offset``
        加回窗口起始偏移，使 ``value_at_index`` 按全量数据取数。
        """
        if not isinstance(index, int):
            return index
        coord = self.chart.coord_for(self.opt)
        axis = getattr(coord, "x_axis", None)
        if axis is not None and getattr(axis, "type", "") == "category":
            return index + axis.window_offset()
        return index


# ---------------------------------------------------------------------------
# 动画驱动
# ---------------------------------------------------------------------------

class ChartAnimation(QObject):
    """0→1 进度动画（QVariantAnimation，DURATION.slow，EASING.standard）。

    渲染器在 ``paint(p, anim_t)`` 中经 ``anim_t`` 插值。
    ``set_progress(v)`` 支持无事件循环环境（测试）手动推进。
    """

    def __init__(self, on_update=None, parent: QObject = None):
        super().__init__(parent)
        self._t = 0.0
        self._on_update = on_update
        self._suspended = False
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(int(DURATION["slow"]))
        self._anim.setEasingCurve(EASING["standard"])
        self._anim.valueChanged.connect(self._on_value)

    @property
    def t(self) -> float:
        """当前进度 ∈ [0,1]。"""
        return self._t

    def start(self) -> None:
        """从头播放（set_option / update_option 时调用）。"""
        self._anim.stop()
        # 前一组配置可能手动置为末帧，此时 Qt 内部值仍为零，不会发出变化信号。
        self._t = 0.0
        self._anim.start()
        if self._suspended and self.is_running():
            self._anim.pause()

    def _set_suspended(self, suspended: bool) -> None:
        """暂停时保留 Qt 的时间轴，只有仍在暂停的动画可以续播。"""
        self._suspended = suspended
        if suspended and self.is_running():
            self._anim.pause()
        elif not suspended and self._anim.state() == QVariantAnimation.Paused:
            self._anim.resume()

    def stop(self) -> None:
        self._anim.stop()

    def _finish_silently(self) -> None:
        """调用方将统一请求绘制时，直接结束动画并切到最终值。"""
        self.stop()
        self._t = 1.0

    def is_running(self) -> bool:
        return self._anim.state() == QVariantAnimation.Running

    def set_progress(self, v: float) -> None:
        """手动设置进度并触发重绘回调（测试 / 无动画路径用）。"""
        self._apply(max(0.0, min(1.0, float(v))))

    def _on_value(self, v) -> None:
        self._apply(float(v))

    def _apply(self, v: float) -> None:
        self._t = v
        if callable(self._on_update):
            self._on_update()


# ---------------------------------------------------------------------------
# 标题组件
# ---------------------------------------------------------------------------

class Title:
    """标题组件：{"text": str, "subtext": str, "left": "left|center|right"}。"""

    def __init__(self, opt: dict = None):
        self.opt = dict(opt or {})

    def set_option(self, opt: dict) -> None:
        self.opt = dict(opt or {})

    @property
    def text(self) -> str:
        return str(self.opt.get("text") or "")

    @property
    def subtext(self) -> str:
        return str(self.opt.get("subtext") or "")

    def height(self) -> float:
        """标题区总高（无 text 时为 0）。"""
        if not self.text:
            return 0.0
        h = T("font.title.md") * 1.3 + 6
        if self.subtext:
            h += T("font.sm") * 1.5 + 2
        return h + 4

    def paint(self, p: QPainter, rect: QRectF) -> None:
        """在顶部条带内绘制（rect 为标题区）。"""
        if not self.text or rect.height() <= 0:
            return
        p.save()
        align = str(self.opt.get("left") or "left")
        title_font = chart_font(T("font.title.md"), T("font.weight.semibold"))
        sub_font = chart_font(T("font.sm"))
        fm_t = QFontMetricsF(title_font)
        fm_s = QFontMetricsF(sub_font)
        text_w = fm_t.horizontalAdvance(self.text)
        sub_w = fm_s.horizontalAdvance(self.subtext) if self.subtext else 0.0
        w = max(text_w, sub_w)
        if align == "center":
            x = rect.center().x() - w / 2
        elif align == "right":
            x = rect.right() - w - 8
        else:  # "left"（含数值 px 简化处理）
            try:
                x = rect.left() + float(align)
            except (TypeError, ValueError):
                x = rect.left() + 8
        y = rect.top() + 2
        p.setFont(title_font)
        p.setPen(QColor(T("color.text.primary")))
        p.drawText(QRectF(x, y, text_w + 4, fm_t.height()),
                   Qt.AlignLeft | Qt.AlignVCenter, self.text)
        if self.subtext:
            y += fm_t.height() + 2
            p.setFont(sub_font)
            p.setPen(QColor(T("color.text.secondary")))
            p.drawText(QRectF(x, y, sub_w + 4, fm_s.height()),
                       Qt.AlignLeft | Qt.AlignVCenter, self.subtext)
        p.restore()


# ---------------------------------------------------------------------------
# 图例组件
# ---------------------------------------------------------------------------

class Legend:
    """图例组件：横/纵排布、点击切换系列显隐、主题感知。

    option：{"show": True, "orient": "horizontal|vertical",
    "top|bottom|left|right": ...}。条目由 ChartWidget 按系列名注入
    （``set_items([(name, color), ...])``，color 仅为兜底值）——绘制时色块
    经 chart 实时取系列当前色，主题切换后无需重建即生效。
    """

    #: 条目点击回调：chart 注入 ``legend.on_toggle = chart.set_series_visible``
    on_toggle = None

    def __init__(self, chart: "ChartWidget", opt: dict = None):
        self.chart = chart
        self.opt = {"show": True, "orient": "horizontal"}
        self.set_option(opt)
        self._items = []       # [(name, QColor)]
        self._item_rects = []  # [QRectF] 与 _items 对齐
        self.rect = QRectF()

    def set_option(self, opt: dict) -> None:
        if isinstance(opt, dict):
            merged = {"show": True, "orient": "horizontal"}
            merged.update(opt)
            self.opt = merged
        else:
            self.opt = {"show": True, "orient": "horizontal"}

    def set_items(self, items: list) -> None:
        self._items = [(str(n), c) for n, c in (items or []) if str(n)]

    def _item_color(self, name: str):
        """条目实时色：按系列名从 chart 当前渲染器取色（主题感知），
        找不到渲染器时返回 None（调用方退回 set_items 的兜底色）。"""
        for r in self.chart.series_renderers:
            if r.name == name:
                return r.color()
        return None

    @property
    def shown(self) -> bool:
        return bool(self.opt.get("show", True)) and bool(self._items)

    @property
    def orient(self) -> str:
        return "vertical" if str(self.opt.get("orient")) == "vertical" \
            else "horizontal"

    # -- 布局 -------------------------------------------------------------
    @staticmethod
    def _entry_width(fm, name: str):
        """色块、间距、文字和条目间距的总宽度。"""
        return 14 + 6 + fm.horizontalAdvance(name) + 14

    def _rows_for(self, widths, space):
        rows = [[]]
        total = 0
        for width in widths:
            width = min(width, max(14, space + 14))
            if rows[-1] and total + width > space + 14:
                rows.append([])
                total = 0
            rows[-1].append(width)
            total += width
        return rows

    def label(self, name, rect, fm):
        if self.opt.get("overflow") != "wrap":
            return name
        return fm.elidedText(name, Qt.ElideRight, max(0, int(rect.width() - 14)))

    def preferred_size(self, avail_w: float, avail_h: float):
        """按可用空间返回 (w, h)：横向为整行高度，纵向为列宽。"""
        if not self.shown:
            return 0.0, 0.0
        fm = QFontMetricsF(chart_font(T("font.xs")))
        if self.orient == "horizontal":
            if self.opt.get("overflow") == "wrap":
                widths = [self._entry_width(fm, name) for name, _ in self._items]
                n = len(self._rows_for(widths, avail_w))
                return avail_w, n * (max(18., fm.height() + 6) + 2) + 2
            # 所有条目共用同一行高，预留高度不需逐项测量文字。
            return avail_w, max(18.0, fm.height() + 6) + 4
        w = max(self._entry_width(fm, n) for n, _ in self._items)
        return w, avail_h

    def layout(self, rect: QRectF) -> None:
        """在已分配条带 rect 内排布条目（横向居中 / 纵向顶对齐）。"""
        self.rect = QRectF(rect)
        self._item_rects = []
        if not self.shown or rect.isNull():
            return
        fm = QFontMetricsF(chart_font(T("font.xs")))
        entry_h = max(18.0, fm.height() + 6)
        # 只在本次布局内复用测量值，不跨字体、屏幕或主题保留旧宽度。
        widths = [self._entry_width(fm, name) for name, _ in self._items]
        if self.orient == "horizontal":
            if self.opt.get("overflow") == "wrap":
                y = rect.top() + 2
                for row in self._rows_for(widths, rect.width()):
                    x = rect.left() + max(0., (rect.width() - sum(row) + 14) / 2)
                    for w in row:
                        self._item_rects.append(QRectF(x, y, w - 14, entry_h))
                        x += w
                    y += entry_h + 2
                return
            total = sum(widths) - 14
            x = rect.left() + max(0.0, (rect.width() - total) / 2)
            y = rect.top() + (rect.height() - entry_h) / 2
            for w in widths:
                self._item_rects.append(QRectF(x, y, w - 14, entry_h))
                x += w
        else:
            x = rect.left() + 4
            y = rect.top() + 4
            for w in widths:
                self._item_rects.append(QRectF(x, y, w - 14, entry_h))
                y += entry_h + 2

    # -- 交互 -------------------------------------------------------------
    def hit_test(self, pos: QPointF):
        """命中条目名或 None。"""
        for (name, _), r in zip(self._items, self._item_rects):
            if r.contains(pos):
                return name
        return None

    def toggle(self, name: str) -> None:
        if callable(self.on_toggle):
            self.on_toggle(name, not self.chart.is_series_visible(name))

    # -- 绘制 -------------------------------------------------------------
    def paint(self, p: QPainter) -> None:
        if not self.shown or not self._item_rects:
            return
        p.save()
        font = chart_font(T("font.xs"))
        p.setFont(font)
        fm = QFontMetricsF(font)
        for (name, fallback), r in zip(self._items, self._item_rects):
            enabled = self.chart.is_series_visible(name)
            live = self._item_color(name) if enabled else None
            swatch = QColor(live) if live is not None else QColor(fallback)
            if not enabled:
                swatch = QColor(T("color.text.disabled"))
            text_c = QColor(T("color.text.primary")) if enabled \
                else QColor(T("color.text.disabled"))
            # 色块（圆角小方块）
            p.setPen(Qt.NoPen)
            p.setBrush(swatch)
            box = QRectF(r.left(), r.center().y() - 4.5, 9, 9)
            p.drawRoundedRect(box, 2, 2)
            p.setPen(text_c)
            p.drawText(QRectF(box.right() + 5, r.top(),
                              r.width() - 14, r.height()),
                       Qt.AlignLeft | Qt.AlignVCenter, self.label(name, r, fm))
        p.restore()


# ---------------------------------------------------------------------------
# 提示框组件
# ---------------------------------------------------------------------------

class Tooltip:
    """提示框组件：{"show": True, "trigger": "item|axis"}。

    - trigger=item：命中单个数据点（系列 hit_test）；
    - trigger=axis：类别轴按类别取值，数值轴上的折线和散点查找最近横坐标。
      十字线经 ``coord.paint_tooltip_marker`` 绘制；
    - 按 shadow.sm 令牌绘制跟随鼠标的圆角浮层，边缘自动翻转。
    """

    def __init__(self, chart: "ChartWidget", opt: dict = None):
        self.chart = chart
        self.opt = {"show": True, "trigger": "item"}
        self.set_option(opt)
        self._active = False
        self._active_row = None
        self._crosshair = True
        self._outline = None
        self._pos = QPointF()        # 鼠标位置（跟随）
        self._marker_pos = None      # 十字线锚点（None 用 _pos）
        self._lines = []             # [(QColor, name, value_str)]
        self._shadow = PathShadow("sm")

    def set_option(self, opt: dict) -> None:
        if isinstance(opt, dict):
            merged = {"show": True, "trigger": "item"}
            merged.update(opt)
            self.opt = merged
        else:
            self.opt = {"show": True, "trigger": "item"}

    @property
    def shown(self) -> bool:
        return bool(self.opt.get("show", True))

    @property
    def trigger(self) -> str:
        return "axis" if str(self.opt.get("trigger")) == "axis" else "item"

    @property
    def active(self) -> bool:
        return self._active and bool(self._lines)

    # -- 状态 -------------------------------------------------------------
    def show_at(self, pos: QPointF, lines: list, marker_pos: QPointF = None) -> None:
        """显示浮层。lines: [(color, name, value_str), ...]。"""
        self._active = True
        self._pos = QPointF(pos)
        self._marker_pos = QPointF(marker_pos) if marker_pos is not None else None
        self._lines = list(lines or [])
        self._active_row = None
        self._crosshair = True
        self._outline = None

    def _show_hover(self, pos, lines, marker_pos=None, *, active_row=None, crosshair=True):
        """内置命中可突出某一行或隐藏十字线，宿主覆写仍接收原有的三个参数。"""
        self.show_at(pos, lines, marker_pos=marker_pos)
        if active_row is not None and 0 <= active_row < len(self._lines):
            self._active_row = active_row
        self._crosshair = crosshair

    def hide(self) -> None:
        self._active = False
        self._lines = []
        self._active_row = None
        self._crosshair = True
        self._outline = None
        self._marker_pos = None

    def focus_dot(self):
        """两种视口在同一原始样本处绘制带底色描边的色点。"""
        if self._active_row is not None and self._marker_pos is not None:
            return self._marker_pos, self._lines[self._active_row][0]

    def _layout(self):
        """两种视口共用提示框、标记点与文字行的逻辑坐标。"""
        font = chart_font(T("font.xs"))
        fm = QFontMetricsF(font)
        pad_x, pad_y, line_gap, dot = 10.0, 8.0, 3.0, 8.0
        line_h = fm.height()
        rows = [(color, tr(self.chart, "chart.tooltip_item", name=name, value=value) if name else str(value))
                for color, name, value in self._lines]
        marker_w = dot + 5 if any(c is not None for c, _ in rows) else 0
        # 图例过多时保留全部原始读数，只收敛屏幕上的文字区域。
        available = max(1, int(self.chart.width()-2*pad_x-marker_w-4))
        max_rows = max(1, int((self.chart.height()-2*pad_y-4+line_gap)/(line_h+line_gap)))
        active = self._active_row
        if len(rows)>max_rows:
            if active is not None and active>=max_rows-1:
                row = rows.pop(active)
                active = max(0, max_rows-2)
                rows.insert(active, row)
            rows = rows[:1] if max_rows==1 else rows[:max_rows-1]+[(None, f"… +{len(rows)-max_rows+1}")]
        rows = [(c, fm.elidedText(t, Qt.ElideMiddle, available) if fm.horizontalAdvance(t)>available else t)
                for c,t in rows]
        text_w = min(available, max((fm.horizontalAdvance(t) for _,t in rows), default=0.0))
        w = pad_x * 2 + marker_w + text_w
        h = pad_y * 2 + len(rows) * line_h + max(0, len(rows) - 1) * line_gap
        margin = shadow_margin("sm")

        def place(mouse, span, limit):
            # 空间不足时优先保住正文，只收窄投影留白。
            inset = min(margin, max(0.0, (limit - span) / 2))
            start = mouse + 14
            if start + span > limit - inset:
                start = mouse - span - 14
            return min(max(start, inset), max(inset, limit - span - inset))

        box = QRectF(place(self._pos.x(), w, self.chart.width()),
                     place(self._pos.y(), h, self.chart.height()), w, h)
        ty = box.top() + pad_y
        lines = []
        for i, (color, label) in enumerate(rows):
            tx = box.left() + pad_x
            marker = None
            if color is not None:
                marker = QRectF(tx, ty + (line_h - dot) / 2, dot, dot)
                if i == active:
                    marker = marker.adjusted(-2, -2, 2, 2)
                tx += dot + 5
            bounds = QRectF(tx, ty, box.right() - pad_x - tx, line_h)
            lines.append((color, marker, label, bounds))
            ty += line_h + line_gap
        return box, float(T("radius.md")), font, lines

    def paint(self, p: QPainter) -> None:
        if not self.shown or not self.active:
            return
        marker = self._marker_pos if self._marker_pos is not None else self._pos
        coord = self.chart._coord_at(marker)
        if self._crosshair and coord is not None:
            coord.paint_tooltip_marker(p, marker)

        if self._outline is not None:
            from .hover_scale import outlines
            for path, color, width in outlines(self):
                p.strokePath(path, QPen(color, width))
        self._paint_panel(p)

    def _paint_panel(self, p: QPainter) -> None:
        if (focus := self.focus_dot()) is not None:
            pt, color = focus
            p.save()
            p.setPen(Qt.NoPen)
            for radius, ink in ((5., QColor(T("color.bg.elevated"))), (3.5, color)):
                p.setBrush(ink)
                p.drawEllipse(pt, radius, radius)
            p.restore()
        p.save()
        box, radius, font, lines = self._layout()
        self._shadow.draw_panel(p, box, radius)
        p.setBrush(QColor(T("color.bg.elevated")))
        p.setPen(QPen(QColor(T("color.border")), 1))
        p.drawRoundedRect(box, radius, radius)
        p.setFont(font)
        for color, dot, label, bounds in lines:
            if dot is not None:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(color))
                p.drawEllipse(dot)
            p.setPen(QColor(T("color.text.primary")))
            p.drawText(bounds, Qt.AlignLeft | Qt.AlignVCenter, label)
        p.restore()


# ---------------------------------------------------------------------------
# 图表主控件
# ---------------------------------------------------------------------------

class ChartWidget(QWidget):
    """类 ECharts 图表控件（CHART_SPEC §2）。

    用法::

        chart = ChartWidget(parent)
        chart.set_option({"title": {"text": "销量"},
                          "xAxis": {"type": "category", "data": ["一", "二"]},
                          "series": [{"type": "line", "name": "A", "data": [3, 5]}]})
        chart.update_option({"series": [{"data": [4, 6]}]})  # 合并 + 动画过渡

    resizeEvent 自动重排；构造时连接
    ``ThemeManager.instance().theme_changed`` → 重取 T() 配色并 update()。

    性能：``_layout_all`` 带布局缓存 + 脏标记（见 ``invalidate_layout``），
    悬停 / 无动画重绘不再全量重排；动画进行中按历史行为每帧重算。
    """

    item_clicked = Signal(object)
    threshold_changed = Signal(object)
    cursor_changed = Signal(object)
    selection_changed = Signal(object)
    view_range_changed = Signal(object)

    def __init__(self, parent: QWidget = None):
        super().__init__(parent)
        self._keyboard = None
        self._keyboard_policy = None
        self._links = links.Links()
        self._layer_drag = None
        self.setMouseTracking(True)
        self.setMinimumSize(200, 150)
        self._base_min_height = self._managed_min_height = self.minimumHeight()
        self._perf = MetricRing()
        self._option = {}
        self._mapped_columns = frozenset()
        self._option_model: ChartOptionModel | None = None
        self._syncing_option_model = False
        self._series = []        # [SeriesRenderer]
        self._coords = []        # [Coord]
        self._panels = None
        self._components = []    # [C4 组件实例]
        self._interaction = styles.Interaction()
        self._series_state = {}  # name -> bool（legend 显隐状态）
        self._label_revision = 0
        self._opt_version = 0    # option 版本号（set_option/update_option 递增）
        self._layout_key = None  # 布局缓存键（脏标记，见 invalidate_layout）
        #: 会话限制自动量程更新频率时，长度变化仍要立即同步横轴。
        self._stream_len = {}
        self._frames = frames.FrameState()
        self.title = Title()
        self.legend = Legend(self)
        self.tooltip = Tooltip(self)
        self._hover_pos = None
        self.legend.on_toggle = self.set_series_visible
        self.anim = ChartAnimation(self.update, self)
        # 静态层缓存（底色/坐标轴/图例/标题）：键为 option 版本 + 尺寸 + 主题，
        # 命中时整段以位图贴回，避免悬停与动画帧重复排版绘制轴刻度文字。
        self._static_key = None
        self._static_pixmap_cache = None
        self._static_dpr = 1.0
        # 系列层缓存（同上思路，覆盖最贵的折线/柱体路径重建）。
        self._series_key = None
        self._series_pixmap_cache = None
        self._series_dpr = 1.0
        self._series_was_running = False
        self._ui_active = True
        self._restoring_streams = False
        #: 数据/主题变更后置位：下一帧直接绘制、不为建缓存多渲染一帧
        self._paint_only_dirty = False
        #: GL 后端因点数超安全上限而暂停绘制（由视口置位，见 viewport.py）
        self._overload_limited = False
        self._preview_capturing = False
        self._resize_preview = ResizePreview(
            self, on_settle=self._finish_resize_preview)
        # 真实窗口由 RHI 子视口承载；离屏测试使用同一绘制体的软件视口。
        # 本控件自身只铺底色，避免与子视口重复绘制。
        self._viewport = create_viewport(self)
        self._viewport.setGeometry(self.rect())
        self._viewport.show()
        self._viewport.raise_()
        # 主题连接：接收者为本控件（PySide 以接收者销毁自动断连）；另在
        # destroyed 时显式 disconnect（保守双保险，防单例信号强引用滞留）
        self._theme_slot = self._on_theme_changed
        ThemeManager.instance().theme_changed.connect(self._theme_slot)
        self.destroyed.connect(self._disconnect_theme)
        TokenState.instance().token_changed.connect(self._on_tooltip_token)
        watch(self)

    def _on_tooltip_token(self, key: str) -> None:
        if key == "shadow.sm" and self.tooltip.active:
            self.update()
        elif key.startswith(("color.", "font.")) and styles.preset(self._option):
            self._label_revision += 1
            self._on_theme_changed(None)

    def _disconnect_theme(self, *_args) -> None:
        """销毁路径显式断开主题单例信号连接（保守处理，见 §七.21）。"""
        try:
            ThemeManager.instance().theme_changed.disconnect(self._theme_slot)
        except (RuntimeError, TypeError):
            pass

    def _perf_snapshot(self):
        """返回有界诊断指标，不用于替代系统实际呈现统计。"""
        from .geometry_stats import measure
        result = self._perf.snapshot()
        layers = tuple(measure(r) for r in self._series)
        viewport = self._viewport
        dpr = float(viewport.devicePixelRatioF())
        physical = viewport.size() * dpr
        get_api = getattr(viewport, "rhi_api", None)
        result.update({
            "backend": type(viewport).__name__,
            "graphics_api": get_api() if callable(get_api) else "software",
            "draw_ms": viewport._draw_snapshot() if self._ui_active else {},
            "dpr": dpr,
            "physical_width": physical.width(),
            "physical_height": physical.height(),
            "raw_points": sum(row["raw_rows"] for row in layers),
            "screen_points": sum(row["primitives"] or 0 for row in layers),
            "series_primitives": tuple(row["primitives"] for row in layers),
            "series_geometry": layers,
        })
        return result

    # ------------------------------------------------------------------ API
    @property
    def option_model(self) -> ChartOptionModel | None:
        """返回当前绑定的 option 模型。"""
        return self._option_model

    def set_option_model(self, model: ChartOptionModel | None) -> None:
        """绑定或解除独立 option 模型。

        绑定后模型和控件保持双向同步。模型负责保存配置快照，控件负责
        校验渲染、动画和主题呈现。传入 ``None`` 只解除绑定，不清空当前图表。
        """
        if model is not None and not isinstance(model, ChartOptionModel):
            raise TypeError("option 模型必须是 ChartOptionModel 或 None")
        if model is self._option_model:
            return
        if model is not None:
            from .extensions import validate
            validate(model._option)
        if self._option_model is not None:
            self._option_model._views.discard(self)
            try:
                self._option_model.option_changed.disconnect(
                    self._on_option_model_changed
                )
            except (RuntimeError, TypeError):
                pass
        self._option_model = model
        if model is None:
            return
        model._views.add(self)
        model.option_changed.connect(self._on_option_model_changed)
        self._syncing_option_model = True
        try:
            self._apply_option(model.option())
        finally:
            self._syncing_option_model = False

    def _on_option_model_changed(self, option: object) -> None:
        """把模型快照应用到控件，避免模型信号再次回写模型。"""
        if not isinstance(option, dict):
            return
        self._syncing_option_model = True
        try:
            context = getattr(self._option_model, "_patch_context", None)
            if context is None:
                self._apply_option(option)
            else:
                self._apply_series_patch(*context)
        finally:
            self._syncing_option_model = False

    def set_option(self, option: dict) -> None:
        """全量设置 option（dict，schema 见 CHART_SPEC §4）并播放入场动画。

        大数组优化：先把 series 中达到阈值的数值 ``data`` **摘出**（置为
        占位），再深拷贝剩余的小结构，最后把紧凑缓冲区按引用挂回原位。
        这样 ``copy.deepcopy`` 永远不会遍历百万级数组——实测 150 万点由
        约 2.1 s 降至毫秒级。其余结构照旧深拷贝，语义与历史一致。
        """
        if self._option_model is not None and not self._syncing_option_model:
            self._option_model.set_option(option)
            return
        self._apply_option(option)

    def create_data_table(self, parent=None, *, scope="visible", series=None, headers=None):
        """为当前快照创建只读表格。行按需取值，更新数据后可用表格的 refresh 刷新。"""
        from .table import DataTable
        return DataTable(self, parent, scope, series, headers)

    def export_data(self, scope="raw", *, series=None):
        """返回独立的数据快照。raw 为全部数据，visible 使用当前视窗，summary 给出桶或统计。"""
        from .data_export import snapshot
        return snapshot(self, scope, series)

    def export_image(self, *, size=None, dpr=None, background=None):
        """按逻辑尺寸和像素比重新排版输出 QImage。保留当前视窗、图例可见性与数据版本。"""
        from .printing import render
        return render(self, size, dpr, background)

    def save_png(self, filename, *, size=None, dpr=None, background=None):
        """一次性导出 PNG，写入失败返回 False。"""
        return self.export_image(size=size, dpr=dpr, background=background).save(str(filename), "PNG")

    def set_view_range(self, start, end, *, origin=None):
        """设置横轴闭区间。类目使用全量下标，越界部分会被裁剪。"""
        return self._links.range(self, start, end, origin)

    def set_cursor(self, x, *, origin=None):
        """移动数据域游标，None 清除。重复值不产生联动。"""
        return self._links.move(self, x, origin)

    def set_series_selected(self, series, selected=True):
        """选中或取消显式配置 select 的系列，None 切换。保持图例显隐和数据版本。"""
        i = _series_position(self._series,series)
        if i<0 or selected is not None and type(selected) is not bool:
            return False
        return self._interaction.choose(self,self._series[i]._series_index,selected)

    def is_series_selected(self, series):
        """按名称或整数位置读取系列的交互选择状态。"""
        i = _series_position(self._series,series)
        return i>=0 and self._series[i]._series_index in self._interaction.selected

    def set_brush_range(self, x=None, y=None, *, origin=None):
        """为已配置的矩形刷选设置数据区间。省略纵轴即选整列，两个参数都省略时清空。"""
        from .selection import select
        return select(self, x, y, origin)

    def _parallel_layer(self,series):
        from .extensions import direct
        i = _series_position(self._series,series)
        if i>=0:
            layer = self._series[i]
            if layer.opt.get("chartMode")=="axes" and layer.opt.get("type")=="parallel" and direct(layer):
                return layer

    def set_parallel_axes(self, *, series=0, order=None, filters=None):
        """按源列序号更改平行轴顺序和筛选区间。传空字典清除筛选。"""
        layer = self._parallel_layer(series)
        return bool(layer and layer.configure(order,filters))

    def parallel_axes(self, *, series=0):
        """返回平行轴的排列、筛选和通过所有条件的源行下标。"""
        layer = self._parallel_layer(series)
        if layer:
            self._layout_all()
            return layer.state()
        return None

    def drill_to(self, path=(), *, series=0):
        """按稳定标识进入子树；空路径返回根。无此层级时保留当前显示。"""
        from .extensions import direct
        i = _series_position(self._series, series)
        if i < 0:
            return False
        renderer = self._series[i]
        fn = getattr(renderer, "drill", None) if direct(renderer) else None
        return bool(callable(fn) and fn(tuple(path)))

    def probe(self, x, y, *, series=0):
        """在场坐标系中读取源值、单位、插值和有效域信息。"""
        pos = _series_position(self._series, series)
        if pos < 0:
            return None
        self._layout_all()
        fn = getattr(self._series[pos], "probe", None)
        return frames.owned(fn(x, y)) if callable(fn) else None

    def project(self, values, *, series=0):
        """把组合坐标的成分或阻抗投影为控件内位置。超出定义域时返回 None。"""
        return self._projected("project",values,series)

    def unproject(self, pos, *, series=0):
        """在三角形或反射圆盘内反算数据值。"""
        return self._projected("unproject",pos,series)

    def _projected(self, method, arg, series):
        from .extensions import direct
        pos = _series_position(self._series,series)
        if pos<0:
            return None
        self._layout_all()
        layer = self._series[pos]
        fn = getattr(layer,method,None) if direct(layer) else None
        return fn(arg) if callable(fn) else None

    def focused_item(self):
        """返回方向键当前聚焦的数据项。焦点与刷选、鼠标选择独立。"""
        self._layout_all()
        if self._keyboard and self._keyboard.info is not None:
            from .frames import owned
            return dict(owned(self._keyboard.info), pinned=self._keyboard.pinned)
        return None

    def item_at(self, pos):
        """按屏幕距离和图元遮挡命中，返回本次数据版本的独立快照。"""
        self._layout_all()
        return links.pick(self, QPointF(pos))

    @staticmethod
    def validate_option(option):
        """显式预检版本和原生扩展字段。不会创建窗口或改写 option。"""
        from .schema import preflight
        return preflight(option)

    def capabilities(self) -> dict:
        """返回注册类型、直接绘制适配范围及当前设备的独立快照。"""
        from .extensions import capabilities
        return capabilities(self)

    def update_series(self, series, patch) -> bool:
        """只更新指定系列的配置。重名选择首项，类型、名称与坐标系不可换。"""
        from collections.abc import Mapping
        if not isinstance(patch, Mapping):
            raise TypeError("patch 必须是映射")
        pos = _series_position(self._series, series)
        if pos < 0:
            return False
        index = self._series[pos]._series_index
        if self._option_model is not None:
            self._option_model._patch_series(index, patch)
        else:
            self._apply_series_patch(index, patch)
        return True

    def _apply_series_patch(self, index, patch):
        from .model import series_change
        from .dataset import bind
        remap = "dataset" in self._option and ("encode" in patch or "datasetIndex" in patch)
        updated = series_change(self._input_option() if remap else self._option, index, patch)
        if remap:
            updated, mapped = bind(updated)
            for other in mapped.intersection(self._mapped_columns).difference((index,)):
                updated["series"][other] = self._option["series"][other]
            self._mapped_columns = mapped
            if index in mapped:
                self._frames.drop(index)
        if "data" in patch and index in self._mapped_columns:
            self._mapped_columns = self._mapped_columns.difference((index,))
        if "data" in patch:
            item = updated["series"][index]
            from .quote_columns import structured
            buf = None if structured(item) else to_buffer(item["data"])
            if buf is not None:
                item["data"] = buf
            self._frames.drop(index)
        self._option = updated
        self._opt_version += 1
        self._rebuild(changed=index, preserve=patch)
        self.invalidate_series_layer()
        self.update()

    def _apply_option(self, option: dict) -> None:
        """应用 option 到渲染器，调用方通常使用 ``set_option``。"""
        started = time.perf_counter()
        if not isinstance(option, dict):
            self._option = {}
            self._mapped_columns = frozenset()
        else:
            _validate_option_schema(option)
            from .extensions import validate
            validate(option)
            stripped, buffers = _strip_big_data(option)
            candidate = copy.deepcopy(stripped)
            _reattach_big_data(candidate, buffers)
            from .dataset import bind
            self._option, self._mapped_columns = bind(candidate)
        if self._keyboard:
            self._keyboard.clear(self,notify=False)
        self._hover_pos = None
        self.tooltip.hide()
        self._links.reset()
        self._interaction.reset()
        self._frames.reset()
        self._opt_version += 1
        self._rebuild()
        if self._option.get("animation", True):
            self.anim.start()
        else:
            self.anim._finish_silently()
        self.update()
        self._perf.add("option_update_ms", time.perf_counter() - started)

    def update_option(self, option: dict) -> None:
        """合并更新 option 并播放旧→新数据插值动画。

        合并语义：dict 深合并；**list 值（如 ``series``）整体替换**而非
        按项合并（ECharts 的按 id/name 合并为简化语义，未实现）。旧系列
        数据注入新渲染器的 ``prev_data`` 供 anim_t 插值：**优先按 name
        匹配**（增删 / 重排后不错位）；名字缺省或匹配不到时**按渲染器
        序号回退**取同位旧系列数据（series 整体替换语义下典型调用不带
        name，序号对位是常态路径），序号越界（系列数变少）才不插值。

        大数组优化：新数据在合并时就地包装为缓冲区（``_deep_merge``），
        旧数据以只读视图注入 ``prev_data``，均不复制。
        """
        if self._option_model is not None and not self._syncing_option_model:
            self._option_model.update_option(option)
            return
        self._apply_update_option(option)

    def _apply_update_option(self, option: dict) -> None:
        """应用增量 option 到渲染器，调用方通常使用 ``update_option``。"""
        started = time.perf_counter()
        if not isinstance(option, dict):
            return
        _validate_option_schema(option)
        from .extensions import preview, validate
        remap = "dataset" in option or "series" in option and "dataset" in self._option
        previous = self._input_option() if remap else self._option
        candidate = preview(previous, option)
        validate(candidate)
        prev_list = [_prev_view(r) for r in self._series]
        # 仅非空 name 参与名字匹配：空名是缺省态，入字典会互相覆盖错配
        prev_by_name = {r.name: prev_list[i]
                        for i, r in enumerate(self._series) if r.name}
        if remap:
            from .dataset import bind
            # 表格是独立快照，源矩阵不可被单列缓冲包装或后续宿主写入改变。
            merged = _deep_merge(previous, {k: v for k, v in option.items() if k != "dataset"})
            if "dataset" in option:
                merged["dataset"] = copy.deepcopy(candidate["dataset"])
            self._option, self._mapped_columns = bind(merged)
        else:
            _deep_merge(self._option, option)
        if "series" in option:
            self._interaction.reset()
            self._frames.reset()
        self._opt_version += 1
        self._rebuild(preserve=None if "series" in option or "parallelAxis" in option else {})
        # 旧数据注入新渲染器：name 匹配优先，匹配不到按序号回退
        for i, r in enumerate(self._series):
            prev = prev_by_name.get(r.name) if r.name else None
            if prev is None and i < len(prev_list):
                prev = prev_list[i]
            r.prev_data = prev
        if self._option.get("animation", True):
            self.anim.start()
        else:
            self.anim._finish_silently()
        self.update()
        self._perf.add("option_update_ms", time.perf_counter() - started)

    def _input_option(self):
        if not self._mapped_columns:
            return self._option
        from .dataset import original
        return original(self._option, self._mapped_columns)

    def option(self) -> dict:
        """当前 option（深拷贝快照，公共 API 契约）。

        内部每帧热路径请用 ``_option_ref()``（无拷贝），避免逐帧 deepcopy。
        紧凑缓冲区在此统一还原为 list，调用方观察不到内部承载形式。

        注意：大数组的还原是 O(n)（150 万点约 50~100 ms），因此**不要在
        高频路径调用本方法**；它面向「取一份当前配置」的常规用法。
        """
        snapshot = _unwrap_option(self._input_option())
        coord = self.primary_coord()
        if self._panels is not None:
            for pair, current in self._panels.coords.items():
                if current._stream_y_range is None:
                    continue
                low, high = current._stream_y_range
                specs = snapshot.get("yAxis")
                if isinstance(specs, list):
                    specs[pair.y] = dict(specs[pair.y], min=low, max=high)
                else:
                    snapshot["yAxis"] = dict(specs or {}, min=low, max=high)
        elif isinstance(coord, GridCoord) and coord._stream_y_range is not None:
            low, high = coord._stream_y_range
            snapshot["yAxis"] = dict(snapshot.get("yAxis") or {}, min=low, max=high)
        return snapshot

    def _option_ref(self) -> dict:
        """当前 option 的内部引用（无拷贝；仅 charts 包内部热路径使用）。"""
        return self._option

    @property
    def series_renderers(self) -> list:
        """系列渲染器列表（含隐藏系列，``r.visible`` 标记）。"""
        return list(self._series)

    @property
    def coords(self) -> list:
        """坐标系列表。"""
        return list(self._coords)

    @property
    def components(self) -> list:
        """C4 组件实例列表。"""
        return list(self._components)

    def palette(self) -> list:
        """当前生效调色板：option["color"] 覆盖，否则默认调色板（T() 实时取）。"""
        custom = self._option.get("color")
        if isinstance(custom, list) and custom:
            return [str(c) for c in custom]
        return styles.colors(self._option, default_palette())

    def color_for_series(self, series) -> QColor:
        """系列主色：series opt 的 "color" → 全局调色板按序号取色。

        ``series`` 可以是渲染器实例，也可以是调色板序号。判别优先用
        **协议特征**（有 ``opt`` 字典）而非 ``isinstance``——渲染器类可能
        因模块重载等原因与当前 ``SeriesRenderer`` 不是同一对象，此时
        ``isinstance`` 失配会让 ``int(series)`` 抛出 TypeError 并中断整幅
        绘制。序号分支同样做兜底，任何无法解析的输入回落到 0 号色。
        """
        own = None
        opt = getattr(series, "opt", None)
        if isinstance(opt, dict):
            self_idx = None
            for i, r in enumerate(self._series):
                if r is series:
                    self_idx = i
                    break
            idx = self_idx if self_idx is not None else 0
            own = opt.get("color")
            if styles.preset(self._option):
                specific = "lineStyle" if opt.get("type", "line") in ("line", "lines") else "itemStyle"
                explicit = (opt.get(specific) or {}).get("color")
                if isinstance(explicit, (str, QColor)):
                    return QColor(explicit)
        else:
            try:
                idx = int(series)
            except (TypeError, ValueError):
                idx = 0
        if isinstance(own, str) and own:
            return QColor(own)
        pal = self.palette()
        return QColor(pal[idx % len(pal)])

    def primary_coord(self):
        """主坐标系（coords[0]，无则 None）。"""
        return self._coords[0] if self._coords else None

    def _coord_at(self, pos):
        if self._panels is not None and pos is not None:
            return self._panels.at(pos) or self.primary_coord()
        return self.primary_coord()

    def gpu_claims(self, renderer) -> bool:
        """返回系列是否已由 RHI 几何层接管，防止与纹理层重复绘制。"""
        owner = getattr(self, "_rhi_owner", None)
        return owner is not None and renderer in owner

    def set_gpu_owner(self, renderers) -> None:
        """记录由 RHI 几何层接管的系列；完整纹理快照中为空。"""
        self._rhi_owner = list(renderers) if renderers else None

    def coord_for(self, series_opt: dict = None):
        """按 series 的 coordinateSystem 匹配坐标系（默认首个）。"""
        want = None
        if isinstance(series_opt, dict):
            want = series_opt.get("coordinateSystem")
            if self._panels is not None and want in (None, "cartesian2d", "grid"):
                return self._panels.for_item(series_opt) or self.primary_coord()
        alias = {"cartesian2d": "grid", "grid": "grid", "polar": "polar",
                 "singleAxis": "singleAxis", "calendar": "calendar", None: None}
        want = alias.get(want, want)
        if want:
            for c in self._coords:
                if c.kind == want:
                    return c
        return self.primary_coord()

    def set_series_visible(self, name, visible: bool = None) -> None:
        """按名称设置系列显隐（legend 点击；visible 缺省为取反）。

        显隐影响堆叠基线等布局结果 → 失效布局缓存；并通知定时器驱动型
        渲染器（lines trailEffect / effectScatter）恢复或暂停动画。
        """
        name = str(name)
        if visible is None:
            visible = not self._series_state.get(name, True)
        self._series_state[name] = bool(visible)
        for r in self._series:
            if r.name == name:
                r.visible = bool(visible)
                hook = getattr(r, "_on_visible_changed", None)
                if callable(hook):
                    try:
                        hook()
                    except Exception:
                        pass
        self._interaction._apply(self)
        self._layout_key = None
        self.update()

    def is_series_visible(self, name) -> bool:
        return bool(self._series_state.get(str(name), True))

    def add_component(self, comp) -> None:
        """挂接外部组件实例（C4 interact 可手动追加）。"""
        self._components.append(comp)
        self._opt_version += 1
        self.invalidate_layout()
        self._sync_minimum_height()
        self.update()

    def stream(self, series=0, window: int = 20000,
               interval: float = 1.0 / 90.0, auto_scale: bool = True):
        """把本图表接到实时数据源，返回 :class:`StreamSession`。

        加法式扩展：既有 ``set_option`` / ``update_option`` 语义完全不变；
        本方法只是把「高频数据 → 合并 → 定期 ``update_option``」这套样板
        封装起来，并保证写侧线程安全（任意线程可调用 ``session.write``）。

        典型用法::

            chart.set_option({"xAxis": {"type": "category", "data": [...]},
                              "series": [{"type": "line", "name": "信号"}]})
            sess = chart.stream(series="信号", window=20000)
            sess.write(value)        # 采集线程里高频调用

        参数见 :class:`~InstructionX_UIKit.charts.stream.StreamSession`。
        """
        from .stream import StreamSession
        sess = StreamSession(self, series=series, window=window,
                             interval=interval, auto_scale=auto_scale)
        # 仅保留未关闭的会话，切页时不能把历史数据重新写回图表。
        self._streams = getattr(self, "_streams", None) or []
        self._streams.append(sess)
        sess.set_active(self._ui_active and self.isVisible() and not self._resize_preview.active)
        return sess

    # ------------------------------------------------------------- 内部构建
    def _rebuild(self, changed=None, *, preserve=None) -> None:
        """按当前 option 重建组件 / 坐标系 / 系列渲染器（并使布局缓存失效）。"""
        started = time.perf_counter()
        opt = self._option
        self._layout_key = None
        self._cancel_layer_drag()
        self._stream_len.clear()
        if opt.get("keyboardNavigation") is True:
            if self._keyboard_policy is None:
                from .keyboard import Keyboard
                self._keyboard_policy = self.focusPolicy()
                self._keyboard = Keyboard(self)
            self.setFocusPolicy(Qt.StrongFocus)
        elif self._keyboard_policy is not None:
            self._keyboard.restore(self)
            self._keyboard = None
            self.setFocusPolicy(self._keyboard_policy)
            self._keyboard_policy = None
        self.title.set_option(opt.get("title") or {})
        if self._keyboard:
            self._keyboard.configure(self)
        legend = opt.get("legend") or {}
        if styles.preset(opt) == "report" and isinstance(legend, dict):
            legend = {"overflow": "wrap", **legend}
        self.legend.set_option(legend)
        self.tooltip.set_option(opt.get("tooltip") or {})
        series_opts = [s for s in (opt.get("series") or []) if isinstance(s, dict)]

        # 坐标系：calendar > polar > singleAxis > grid。grid 仅在
        # ①option 显式给出 xAxis/yAxis/grid，或 ②存在 coordinateSystem
        # 缺省且落在 grid 的直角系列（bar/line/scatter/... 见
        # GRID_SERIES_TYPES）时创建；纯无坐标 option（pie/radar/gauge/
        # sankey/...）不创建任何 Coord，不再兜底绘制轴线网格。
        # 单个坐标构造失败降级跳过并记录（坐标构造自身已对非法输入容灾）。
        self._coords = []
        if "calendar" in opt:
            c = self._make_coord(CalendarCoord, "calendar")
            if c is not None:
                self._coords.append(c)
        if "polar" in opt or "radiusAxis" in opt or "angleAxis" in opt:
            c = self._make_coord(PolarCoord, "polar")
            if c is not None:
                self._coords.append(c)
        if "singleAxis" in opt:
            c = self._make_coord(SingleAxisCoord, "singleAxis")
            if c is not None:
                self._coords.append(c)
        need_grid = ("xAxis" in opt or "yAxis" in opt or "grid" in opt
                     or _needs_grid_coord(series_opts))
        from .panels import Panels, indexed
        self._panels = Panels(opt) if need_grid and indexed(opt) else None
        if self._panels is not None:
            self._coords[0:0] = self._panels.build(self)
            self._panels.set_series(series_opts)
        elif need_grid:
            grid = self._make_coord(GridCoord, "grid")
            if grid is not None:
                self._coords.insert(0, grid)
        for c in self._coords:
            if not hasattr(c, "_panel"):
                c.set_series(series_opts)

        # 重建时立即释放旧定时器。隐藏时不再有下一次 timeout 可用于清理。
        reusable = {}
        previous = {r._series_index:r for r in self._series} if preserve is not None else {}
        for old in self._series:
            if changed is not None and old._series_index != changed:
                reusable[old._series_index] = old
                continue
            if isinstance(old, _AnimatedSeries):
                old._release_effect_timer()

        # 系列渲染器
        self._series = []
        for i, s in enumerate(opt.get("series") or []):
            if not isinstance(s, dict):
                continue
            type_name = str(s.get("type") or "line")
            from .extensions import adapter
            cls = adapter(s) or SERIES_REGISTRY.get(type_name)
            if cls is None:
                continue  # 未注册类型（C2/C3 尚未提供）安全跳过
            if i in reusable:
                self._series.append(reusable[i])
                continue
            try:
                r = cls(self, styles.effective(opt, s, i))
            except Exception as exc:
                # 单个系列构造失败不拖垮整图，但至少可见一次
                warn_once(f"series-ctor:{type_name}",
                          f"系列构造失败（type={type_name}）: {exc!r}")
                continue
            # 注入 option 内序号：bar 槽位等按序号定位自身，不依赖字典相等
            r._series_index = i
            old = previous.get(i)
            if old is not None and type(r) is type(old) and type(r) is adapter(s):
                from .extensions import transfer_state
                transfer_state(old,r,preserve)
            if not r.name:
                r.name = f"series{i}"
                r.opt.setdefault("name", r.name)
            r.visible = self.is_series_visible(r.name)
            self._series.append(r)
            if isinstance(r, _AnimatedSeries):
                r._on_visible_changed()

        self._volume_series = tuple(r for r in self._series if getattr(type(r), "_quote_volume", False))
        # 组件（C4 协议：类属性 option_key + 构造 (chart, opt)）
        # 即使新配置没有时间轴，也要回收旧的自动播放定时器。
        timer = getattr(self, "_timeline_timer", None)
        if timer is not None:
            timer.stop()
            timer.deleteLater()
            self._timeline_timer = None
        self._components = []
        for key, cls in list(COMPONENT_REGISTRY.items()):
            option_key = getattr(cls, "option_key", key)
            if isinstance(opt.get(option_key), (dict, list)):
                self._spawn_component(cls, opt[option_key], None)
            for s in series_opts:
                if isinstance(s.get(option_key), (dict, list)):
                    self._spawn_component(cls, s[option_key], s)
        if timer is not None and self._timeline_timer is None:
            self._timeline_index = 0
            self._timeline_playing = None

        self._interaction.bind(self)
        # 图例条目
        items = []
        for i, r in enumerate(self._series):
            items.append((r.name, self.color_for_series(r)))
        self.legend.set_items(items)
        self._sync_minimum_height()
        self._layout_all(force=True)
        self._perf.add("_rebuild_ms", time.perf_counter() - started)

    def _make_coord(self, cls, kind: str):
        """构造单个坐标系：失败降级为 None 并记录一次（不拖垮整图）。"""
        try:
            return cls(self, self._option)
        except Exception as exc:
            warn_once(f"coord-ctor:{kind}",
                      f"坐标构造失败（{kind}）: {exc!r}")
            return None

    def _spawn_component(self, cls, comp_opt, series_opt) -> None:
        try:
            comp = cls(self, comp_opt)
        except Exception as exc:
            warn_once(f"component-ctor:{getattr(cls, '__name__', cls)!r}",
                      f"组件构造失败（{getattr(cls, 'option_key', '')}）: {exc!r}")
            return
        if series_opt is not None:
            comp.series_opt = series_opt
        self._components.append(comp)

    def _sync_minimum_height(self):
        """按实际条带计算默认最小高度，保留宿主指定的最小、最大和固定尺寸。"""
        bands = toolbar = 0.0
        for comp in self._components:
            for name in ("_footer_height", "_bottom_reserve"):
                measure = getattr(comp, name, None)
                if callable(measure):
                    bands += measure()
            measure = getattr(comp, "_top_reserve", None)
            if callable(measure):
                toolbar = max(toolbar, measure())
        if self.legend.shown and self.legend.orient == "horizontal":
            bands += self.legend.preferred_size(self.width(), self.height())[1]
        required = self._base_min_height
        if bands or self._panels is not None:
            grid_height = (self._panels.heights(toolbar) if self._panels is not None else
                           max((coord._reserve_labels(toolbar) for coord in self._coords
                                if isinstance(coord, GridCoord)), default=toolbar))
            required = max(required, math.ceil(self.title.height() + bands + grid_height))
        if (self.minimumHeight() != self._managed_min_height
                or self.minimumHeight() == self.maximumHeight()):
            return
        # 不能把宿主的高度上限变成固定尺寸，否则移除组件后布局无法收缩。
        target = required if required <= self.maximumHeight() else self._base_min_height
        if target != self.minimumHeight():
            self._managed_min_height = target
            self.setMinimumHeight(target)

    def _content_rect(self, *, component_rects=None) -> QRectF:
        """扣除标题、图例、色带和底部交互条后可用于绘图的区域。"""
        rect = QRectF(0, 0, max(1, self.width()), max(1, self.height()))
        th = self.title.height()
        content = QRectF(rect.left(), rect.top() + th,
                         rect.width(), max(1.0, rect.height() - th))
        if self.legend.shown:
            lw, lh = self.legend.preferred_size(content.width(), content.height())
            lo = self.legend.opt
            if self.legend.orient == "horizontal":
                if "top" in lo:
                    band = QRectF(content.left(), content.top(), content.width(), lh)
                    content.setTop(content.top() + lh)
                else:  # 默认 bottom
                    band = QRectF(content.left(), content.bottom() - lh,
                                  content.width(), lh)
                    content.setBottom(content.bottom() - lh)
            else:
                if "left" in lo:
                    band = QRectF(content.left(), content.top(), lw, content.height())
                    content.setLeft(content.left() + lw)
                else:  # 默认 right
                    band = QRectF(content.right() - lw, content.top(),
                                  lw, content.height())
                    content.setRight(content.right() - lw)
            self.legend.layout(band)
        # 组件让位：visualMap 等组件要在内容区边上占一条带子，若不让出，
        # 色带会直接压在绘图区上（heatmap 最右一列被盖住）。
        for comp in self._components:
            reserve = getattr(comp, "content_reserve", None)
            if not callable(reserve):
                continue
            try:
                r, b = reserve(content)
            except Exception as exc:
                warn_once(f"component-reserve:{comp.__class__.__name__}",
                          f"组件让位计算异常（{comp.__class__.__name__}）: {exc!r}")
                continue
            if r:
                content.setRight(content.right() - max(0.0, r))
            if b:
                content.setBottom(content.bottom() - max(0.0, b))
        # 色带紧邻已让出的区域。其余底部组件逐个分配互不重叠的条带，
        # 坐标系与系列只使用剩下的空间，不依赖宿主猜测控件总高。
        if not self._components:
            return content
        outer = QRectF(content)
        for comp in self._components:
            if component_rects is not None and callable(getattr(comp, "content_reserve", None)):
                component_rects[id(comp)] = outer
            measure = getattr(comp, "_footer_height", None)
            if not callable(measure):
                continue
            height = min(measure(), max(0.0, content.height() - 1))
            if height <= 0:
                continue
            content.setBottom(content.bottom() - height)
            if component_rects is not None:
                component_rects[id(comp)] = QRectF(
                    content.left(), content.bottom(), content.width(), height)
        return content

    def invalidate_layout(self) -> None:
        """使布局缓存失效（下次绘制 / 布局时全量重排）。

        失效来源汇总（与缓存键同构）：set_option / update_option / _rebuild
        （option 版本）、resizeEvent（视口尺寸）、主题切换、dataZoom 窗口
        交互（滚轮 / 拖拽 / restore，见 interact.py）、系列显隐（堆叠基线）。
        动画进行中不缓存（每帧重算，与历史行为一致）。

        静态层与系列层缓存与布局同源（option / 尺寸 / 主题 / dataZoom 窗口），
        故一并失效——否则会出现「布局已重排、贴的却仍是旧位图」的错位。
        同时置脏标记：下一帧直接绘制，避免「为建缓存多渲染一帧」的重复开销。
        """
        self._paint_only_dirty = True
        self._layout_key = None
        self._static_key = None
        self._static_pixmap_cache = None
        self._series_key = None
        self._series_pixmap_cache = None

    def _series_layer_key(self):
        """系列层缓存键：沿用布局缓存键（option/尺寸/主题/dataZoom 窗口）。

        系列几何完全由布局决定，因此键与布局缓存同构即为充分条件。
        """
        return self._layout_cache_key()

    def _layout_cache_key(self):
        """布局缓存键：option 版本 / 视口尺寸 / 主题 / dataZoom 窗口状态。

        键命中即可安全跳过布局——所有布局输入（option、坐标 rect、dataZoom
        窗口、图例条目标题几何）都被上述成员覆盖；缓存只跳过、绝不跳过
        *已经发生变更* 的重排（保守策略：宁可缓存不生效也不可缓存陈旧结果）。
        """
        try:
            theme = ThemeManager.instance().mode
        except Exception:
            theme = None
        dz = tuple((getattr(c, "start", 0.0), getattr(c, "end", 100.0))
                   for c in self._components
                   if getattr(c, "option_key", "") == "dataZoom")
        # 系列显隐必须计入：set_series_visible 不改 option 版本号，但它会改变
        # 系列可见性（并影响堆叠基线）。静态层/系列层缓存的键都复用本函数，
        # 漏掉该项会导致「隐藏系列后画面不变」的错位。
        sel = tuple(sorted((str(k), bool(v))
                           for k, v in self._series_state.items()))
        return (self._opt_version, self.width(), self.height(), theme, dz, sel)

    def data_channel(self, series=None, *, mode="snapshot", capacity=None, max_batches=32,
                     max_bytes=128 << 20, first_sequence=None, max_gap_ms=200, stale_ms=None):
        """在界面线程开通一路有界输入。生产线程只调用返回对象的 post。"""
        from .channel import DataChannel
        return DataChannel(self, series=series, mode=mode, capacity=capacity,
                           max_batches=max_batches, max_bytes=max_bytes,
                           first_sequence=first_sequence, max_gap_ms=max_gap_ms,
                           stale_ms=stale_ms)

    def set_series_data(self, series, data, *, revision=None):
        """替换单个系列的完整快照。按渲染器序号或唯一名称定位。"""
        return frames.replace(self, series, data, revision)

    def append_series_data(self, series, rows, *, sequence, capacity=None):
        """向有容量上限的行窗口追加一个连续批次，拒绝重复或缺号。"""
        return frames.append(self, series, rows, sequence, capacity)

    def patch_series_data(self, series, patch, *, base_revision, revision):
        """以源版本为条件修订若干行、对象或网格块。"""
        return frames.patch_data(self, series, patch, base_revision, revision)

    def patch_frame(self, patches, *, base_revision, revision, sequence, timestamp_ns):
        """按同一帧号修订多个系列。基准版本可为统一整数或按名称给出的映射。"""
        return frames.patch_frame(self, patches, base_revision, revision, sequence, timestamp_ns)

    def submit_frame(self, frame, *, sequence, timestamp_ns):
        """同一时刻的系列快照整体通过或拒绝。时间戳使用同源单调纳秒。"""
        return frames.submit(self, frame, sequence, timestamp_ns)

    def data_status(self):
        """返回独立的已接收版本及拒绝原因，实际呈现需另行测量。"""
        return self._frames.snapshot()

    def reset_data_source(self):
        """切换至新序号域，保留上一幅完整画面。"""
        if self._keyboard:
            self._keyboard.clear(self)
        return self._frames.reconnect(r._series_index for r in self._series if "fieldRef" not in r.opt)

    def _frame_targets(self):
        return [(r._series_index, r.name) for r in self._series]

    def _retire_rows(self, index, current, batch, count, previous=None):
        from .extensions import adapter
        option = self._option["series"][index]
        retire = getattr(adapter(option), "retire", None)
        if retire is not None:
            prefix = list(current[:count]) + list(batch[:max(0, count-len(current))])
            if previous:
                option = dict(option, **previous[index])
            return {index: retire(option, prefix, count)}
        return None

    def _validate_batch(self, changes, retired=None):
        for i, (value, _) in changes.items():
            frames.validate_container(value, i)
        from .extensions import validate
        series = list(self._option["series"])
        for i, (value, _) in changes.items():
            series[i] = dict(series[i], data=value, **(retired or {}).get(i, {}))
        groups = {series[i].get("frameGroup") for i in changes if series[i].get("alignedField")}
        if groups and any(isinstance(s, dict) and s.get("alignedField")
                          and s.get("frameGroup") in groups and i not in changes
                          for i, s in enumerate(series)):
            raise ValueError("同域场图请使用 submit_frame 同步提交全部源")
        validate({**self._option, "series": series})

    def _accept_batch(self, changes, retired=None):
        # 各系列共享一次量程计算和一次重绘，保留布局实例与既有流式调用语义。
        for r in self._series:
            index = r._series_index
            if index not in changes:
                continue
            value, _ = changes[index]
            if retired and index in retired:
                self._option["series"][index].update(retired[index])
                r.opt.update(retired[index])
            from .quote_columns import structured
            # 空档行即使占满整个交易窗口，也不能转成一列标量 NaN。
            buf = None if structured(r.opt) else to_buffer(value)
            data = buf if buf is not None else value
            if (self._option.get("chartStyle") and r.opt.get("type")=="pie" and r.opt.get("progressFrame")
                    and isinstance(data,list) and data and isinstance(data[0],dict)
                    and isinstance(data[0].get("progress"),dict)):
                r.opt["progress"] = self._option["series"][index]["progress"] = data[0]["progress"]
            r.opt["data"] = self._option["series"][index]["data"] = data
            if index in self._mapped_columns:
                self._mapped_columns = self._mapped_columns.difference((index,))
            r._stream_revision += 1
        for coord in self._coords:
            if isinstance(coord, GridCoord):
                coord._stream_y_range = None
        self._refresh_axes_extent()
        self._layout_key = None
        self.invalidate_series_layer()
        self._paint_only_dirty = True
        self.anim._finish_silently()
        self.update()

    def set_stream_data(self, values, series=0) -> bool:
        """**流式数据专用入口**：只把新数据交给某个系列并请求重绘。

        与 ``update_option({"series": [{"data": ...}]})`` 的区别在于**不做
        option 级的重建**：``set_option`` 要深拷贝 option、``update_option``
        要合并再 ``_rebuild()`` 重建全部渲染器与坐标系。实时流每帧都在换数据，
        那套开销是纯浪费——实测 1400x500 / DPR 1.5 / 2 万点：每帧 ``_rebuild``
        6.83 ms + layout 11.40 ms（3 次，其中 1 次强制），而其中只有「把新数据
        交给渲染器」是必须的。

        本方法的行为：

        - 数据按引用持有（``NumericBuffer``，零拷贝），与 ``set_option`` 一致；
        - 即使长度不变也同步自动范围和显式横坐标，轴与刻度不变时复用静态层；
        - 不启动入场动画（动画会让新点延迟可见，且会禁用布局缓存）；
        - 不重建渲染器实例，故调用方持有的 ``opt`` 增量（如 ``gpuDirect``）
          与 RHI 资源身份都保持稳定。

        ``series`` 可用当前渲染器序号或系列名，重名时选择第一项。
        找不到目标或数据不可用时返回 ``False``，保留原图。
        """
        return self._apply_stream_data(values, series)

    def _apply_stream_data(self, values, series=0, y_range=None,
                           refresh_axes=None) -> bool:
        """原子提交流式数据与可选轴范围，保留原渲染器和静态缓存。"""
        renderers = self._series
        idx = _series_position(renderers, series)
        if idx < 0 or values is None:
            return False
        buffer = to_buffer(values)
        data = buffer if buffer is not None else values
        try:
            length = len(data)
            series_option = self._option["series"][renderers[idx]._series_index]
            if not isinstance(series_option, dict):
                return False
        except (TypeError, KeyError, IndexError):
            return False
        from .extensions import direct
        from .scales import extended
        if direct(renderers[idx]) or extended(self._option):
            try:
                self._validate_batch({renderers[idx]._series_index: (values, None)})
            except (TypeError, ValueError):
                return False
        previous = series_option.get("data")
        self._frames.received(renderers[idx]._series_index)
        renderers[idx].opt["data"] = data
        renderers[idx]._stream_revision += 1
        series_option["data"] = data
        if renderers[idx]._series_index in self._mapped_columns:
            self._mapped_columns = self._mapped_columns.difference((renderers[idx]._series_index,))
        length_changed = self._stream_len.get(idx) != length
        self._stream_len[idx] = length
        coord = self.coord_for(series_option)
        if isinstance(coord, GridCoord) and (refresh_axes is not False or y_range is not None):
            # 自动量程只属于当前画面，切换配置时不能把上次算出的边界当成调用方约束。
            coord._stream_y_range = None if hasattr(coord.y_axis, "label") else y_range
        if refresh_axes is None:
            # 公开入口也接受同长度的新横坐标和量程。固定纵轴的标量流只需看长度。
            refresh_axes = not (
                isinstance(coord, GridCoord) and coord.y_axis.type == "value"
                and coord.y_axis._fixed_range()
                and isinstance(previous, NumericBuffer) and isinstance(data, NumericBuffer))
        if length_changed or refresh_axes or y_range is not None:
            self._refresh_axes_extent()
        self._layout_key = None
        self._paint_only_dirty = True
        # 会话重新激活时会同步写回最新窗口，保留调用方暂停前启动的动画。
        if not self._restoring_streams:
            self.anim._finish_silently()
        self.update()
        return True

    def _settle_stream_axes(self) -> None:
        """刷新限频期间收到的最新量程，坐标未变时保留已有帧。"""
        previous = self._static_layer_key()
        self._refresh_axes_extent()
        if previous != self._static_layer_key():
            self._layout_key = None
            self.invalidate_series_layer()
            if self._ui_active and self.isVisible() and not self._resize_preview.active:
                self.update()

    def _refresh_axes_extent(self) -> None:
        """让各坐标系按当前 option 重算轴范围，同步可视窗口。

        复用 ``set_series`` 的既有实现，避免两处范围推导逻辑分叉；坐标系
        各自已对数据形态做容灾，异常只记录不抛出（与布局路径一致）。
        """
        opts = [s for s in (self._option.get("series") or [])
                if isinstance(s, dict)]
        if self._panels is not None:
            self._panels.set_series(opts)
        for c in self._coords:
            if hasattr(c, "_panel"):
                continue
            fn = getattr(c, "set_series", None)
            if not callable(fn):
                continue
            try:
                fn(opts)
            except Exception as exc:  # noqa: BLE001
                warn_once(f"stream-extent:{c.__class__.__name__}",
                          f"流式轴范围重算异常（{c.__class__.__name__}）: {exc!r}")
        self._prepare_axes()

    def _prepare_axes(self):
        """在轴范围重算后立即恢复缩放，随后系列和交互共用同一窗口。"""
        for comp in self._components:
            prepare = getattr(comp, "_prepare_axes", None)
            if callable(prepare):
                prepare()
        self._links.apply(self)

    def _layout_all(self, force: bool = False) -> None:
        """全量布局：坐标系 / 系列 / 组件几何。

        布局缓存：键命中直接返回（悬停 / 无动画重绘零成本）；动画进行中
        不缓存（每帧重算，ChartAnimation 视觉行为与历史一致）。
        """
        started = time.perf_counter()
        if force:
            self._layout_key = None
        elif not self.anim.is_running():
            key = self._layout_cache_key()
            if key == self._layout_key:
                self._perf.count("layout_cache_hit")
                return
            self._layout_key = key
        component_rects = {}
        content = self._content_rect(component_rects=component_rects)
        from .intensity import reserve_scales
        reserve_scales(content, self._series)
        if self._panels is not None:
            self._panels.layout(content)
        for c in self._coords:
            if not hasattr(c, "_panel"):
                c.layout(content)
        # 先确定可视窗口，避免首帧和流式刷新按旧坐标放点、再按新坐标画轴。
        self._prepare_axes()
        if getattr(self, "_volume_series", ()):
            from .financial import prepare_volume
            prepare_volume(self, content)
        for r in self._series:
            try:
                r.layout(content)
            except Exception as exc:
                warn_once(f"series-layout:{r.__class__.__name__}",
                          f"系列布局异常（{r.name}）: {exc!r}")
        for comp in self._components:
            layout = getattr(comp, "layout", None)
            if callable(layout):
                try:
                    layout(component_rects.get(id(comp), content))
                except Exception as exc:
                    warn_once(f"component-layout:{comp.__class__.__name__}",
                              f"组件布局异常（{comp.__class__.__name__}）: {exc!r}")
        # 鼠标静止时也要更新旧浮层。只在几何完成后取数，不能在绘制中再次请求重绘。
        if self._keyboard and self._keyboard.info is not None:
            self._keyboard.refresh(self)
        elif self._hover_pos is not None:
            # 一帧缺测会隐藏浮层，下一帧即使鼠标没动也要重新命中。
            self._resolve_tooltip(self._hover_pos)
        elif self.tooltip.active:
            self._resolve_tooltip(self.tooltip._pos)
        self._perf.add("layout_ms", time.perf_counter() - started)

    # ------------------------------------------------------------- Qt 事件
    def update(self, *args) -> None:
        """重绘请求转发到内部绘制视口（保持外部 ``chart.update()`` 习惯）。

        完整内容由 RHI 子视口承载；离屏平台使用软件视口。
        构造期视口尚未创建时回落基类。
        """
        if not getattr(self, "_ui_active", True):
            self._perf.count("hidden_update")
            return
        vp = getattr(self, "_viewport", None)
        if vp is not None:
            vp.update(*args)
            return
        super().update(*args)

    def _preview_enabled(self):
        return os.environ.get("UIKIT_RESIZE_PREVIEW", "on").lower() not in (
            "off", "0", "false", "no")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        vp = getattr(self, "_viewport", None)
        enabled = self._preview_enabled()
        if vp is not None and getattr(vp, "supports_direct_resize", False):
            if self._resize_preview.active:
                self._resize_preview.finish()
            self._resize_preview.cancel()
            self._preview_capturing = False
            self._layout_all()
            vp._resize_from_owner(self.rect())
            return
        if self._preview_capturing:
            if vp is not None:
                vp.setGeometry(self.rect())
            return
        started = False
        has_content = any(getattr(renderer, "_points", None)
                          for renderer in self._series)
        if vp is not None and enabled and not self._resize_preview.active \
                and has_content:
            self._preview_capturing = True
            try:
                started = self._resize_preview.capture(vp, self.rect())
            finally:
                self._preview_capturing = False
        elif vp is not None:
            vp.setGeometry(self.rect())
        if started:
            self._sync_playback()
        elif enabled and self._resize_preview.active:
            self._resize_preview.touch()
        else:
            self._layout_all()
        self.update()

    def _finish_resize_preview(self):
        self._sync_playback()
        self._layout_all(force=True)
        self._static_key = None
        self._series_key = None
        self.update()

    def _sync_playback(self) -> None:
        """缩放预览和页面停用可重叠，两个条件都解除后才恢复。"""
        active = self._ui_active and not self._resize_preview.active
        self._restoring_streams = active and self.anim._anim.state() == QVariantAnimation.Paused
        try:
            for session in getattr(self, "_streams", []):
                session.set_active(active)
        finally:
            self._restoring_streams = False
        self._frames.set_active(active)
        self.anim._set_suspended(not active)
        for renderer in self._series:
            if isinstance(renderer, _AnimatedSeries):
                renderer._on_visible_changed()
        if getattr(self, "_timeline_timer", None) is not None:
            for component in self._components:
                sync = getattr(component, "_sync_timeline_timer", None)
                if callable(sync):
                    sync()

    def on_ui_deactivated(self) -> None:
        # 图表、Canvas 子视口和顶层窗口可能连续发出停用通知。
        if not self._ui_active:
            return
        self._cancel_layer_drag()
        self._clear_pointer()
        self._ui_active = False
        self._viewport._draw_times.clear()
        if self._keyboard and not self._keyboard.pinned:
            self._keyboard.clear(self,notify=False)
        if not self._keyboard or not self._keyboard.pinned:
            self.tooltip.hide()
        self._resize_preview.cancel()
        self._sync_playback()

    def on_ui_activated(self) -> None:
        if self.window().isMinimized():
            self.on_ui_deactivated()
            return
        self._ui_active = True
        self._sync_playback()
        # 子视口和父图显示时可能连续激活。流式恢复、换肤和数据更新会
        # 使布局失效；尺寸、缩放及显隐由缓存键核对，动画仍逐帧计算。
        self._layout_all()
        self.update()

    def closeEvent(self, event) -> None:
        for channel in tuple(self._frames.channels):
            channel.close()
        super().closeEvent(event)

    def hideEvent(self, event) -> None:
        self.on_ui_deactivated()
        super().hideEvent(event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        vp = getattr(self, "_viewport", None)
        if vp is not None:
            vp.setGeometry(self.rect())
            vp.raise_()
        self.on_ui_activated()

    def _retranslate(self) -> None:
        if self._keyboard:
            self._keyboard.configure(self)
        # 日历轴与标线都依赖文案度量。保留 option、选区、流式缓存和动画。
        self._label_revision += 1
        self._on_theme_changed(None)

    def _on_theme_changed(self, _mode) -> None:
        if self._resize_preview.active:
            self._resize_preview.finish()
        for coord in self._coords:
            if isinstance(coord, GridCoord):
                coord.x_axis._tick_widths = None
        # 配色全部经 T() 实时取，重绘即生效；主题可能影响字体度量等布局
        # 输入，保守失效布局缓存与静态层缓存（下一次绘制全量重排一次）
        self._layout_key = None
        self._static_key = None
        self._static_pixmap_cache = None
        self._series_key = None
        self._series_pixmap_cache = None
        self._paint_only_dirty = False
        self._sync_minimum_height()
        self.update()

    def invalidate_all_caches(self) -> None:
        """使全部图层缓存失效，并标记「下一帧必须重建系列层」。

        与 :meth:`invalidate_static_layer` / :meth:`invalidate_series_layer`
        的区别：本方法同时置脏标记，使下一帧**不**走「为建缓存而多渲染一帧」
        的路径——数据变更时直接绘制到目标设备即可，省掉一次全额重画。
        """
        self._layout_key = None
        self._static_key = None
        self._static_pixmap_cache = None
        self._series_key = None
        self._series_pixmap_cache = None
        self._paint_only_dirty = True

    # ------------------------------------------------------- 性能测量
    def benchmark(self, frames: int = 8, force_layout: bool = True) -> dict:
        """测量参考绘制的单帧耗时；这不是 RHI 实际呈现帧率。

        保留原返回字段以兼容调用方，并新增 ``rhi`` 报告实际平台后端。
        ``cpu_ms`` 是 QPainter 参考绘制耗时；真实性能须使用窗口交换帧测量。
        """
        from PySide6.QtGui import QImage

        viewport = getattr(self, "_viewport", None)
        get_api = getattr(viewport, "rhi_api", None)
        api = get_api() if callable(get_api) else "software"
        info = {
            "points": 0,
            "series": len(self._series),
            "cpu_ms": None,
            "gpu_ms": None,
            "gpu_active": api not in ("software", "pending"),
            "gl": False,
            "rhi": api,
            "budget_ms": 1000.0 / 90.0,
            "ok": False,
            "overload": False,
        }
        image = QImage(max(1, self.width()), max(1, self.height()),
                       QImage.Format.Format_RGB32)
        reps = max(1, int(frames))
        best = None
        for index in range(reps + 1):
            if force_layout:
                self._layout_all(force=True)
            started = time.perf_counter()
            painter = QPainter(image)
            try:
                self._paint_contents(painter)
            finally:
                painter.end()
            elapsed = (time.perf_counter() - started) * 1000.0
            if index > 0:
                best = elapsed if best is None else min(best, elapsed)
        # 以当前尺寸最终布局为准，避免把上次窗口尺寸或空兼容点列计入结果。
        info["points"] = max((_screen_point_count(r) for r in self._series if r.visible),
                             default=0)
        info["overload"] = self.overload_limited()
        info["cpu_ms"] = best
        info["ok"] = bool(best is not None and best <= info["budget_ms"])
        return info

    def grab(self, rectangle=QRect()):
        pixmap = self._viewport.grab()
        if rectangle.isNull():
            return pixmap
        dpr = self.devicePixelRatioF()
        return pixmap.copy(QRect(rectangle.topLeft() * dpr, rectangle.size() * dpr))

    def paintEvent(self, event) -> None:
        """父控件只铺底色，完整内容由重合的子视口绘制，避免整窗更新时画两遍。"""
        p = QPainter(self)
        try:
            p.fillRect(self.rect(), QColor(T("color.bg.base")))
        finally:
            p.end()

    def _paint_contents(self, p: QPainter) -> None:
        """图表内容的唯一绘制体，RHI 快照与离屏软件视口共用。

        绘制顺序（不可调换，画家算法）：

        1. **静态前缀**：底色 → 坐标轴/网格 → 图例 → 标题。该段只依赖
           option / 尺寸 / 主题，且位于所有系列之下，因此可整体缓存为位图
           （见 ``_paint_static_prefix`` 与 ``static_layer_valid``）。
        2. **动态层**：系列与组件（tooltip 例外），逐帧变化，必须重画。
        3. **覆盖层**：tooltip 永远最后，压在一切之上。

        分层依据：轴的刻度文字是每帧最贵的部分（典型图 21 次 drawText），
        而鼠标移动、动画帧都会触发整控件重绘；缓存静态前缀后，悬停与动画
        帧不再重复排版与绘制文字。
        """
        p.setRenderHint(QPainter.Antialiasing)
        if self.overload_limited():
            # 兜底护栏（见 overload_limited）：放这里而不是只放视口，因为
            # benchmark 等路径会直接调用本方法而绕过视口。
            self._overload_limited = True
            self._paint_overload_notice(p)
            return
        self._overload_limited = False
        pixmap = self._static_pixmap(p)
        if pixmap is not None:
            p.drawPixmap(0, 0, pixmap)
        else:
            p.fillRect(self.rect(), QColor(T("color.bg.base")))
            self._paint_static_prefix(p)
        self._paint_dynamic(p)

    def overload_limited(self) -> bool:
        """阻止异常输入生成无界几何；常规输入始终执行像素级采样。"""
        for renderer in self._series:
            if not renderer.visible:
                continue
            try:
                if _screen_point_count(renderer) > _MAX_GEOMETRY_POINTS:
                    return True
            except (AttributeError, TypeError):
                continue
        return False

    def _paint_overload_notice(self, p: QPainter) -> None:
        """绘制「已暂停绘制」提示（说明原因与可行的做法）。"""
        p.fillRect(self.rect(), QColor(T("color.bg.base")))
        p.setPen(QColor(T("color.text.tertiary")))
        p.drawText(
            self.rect().adjusted(24, 24, -24, -24),
            Qt.AlignCenter | Qt.TextWordWrap,
            tr(self, "chart.overload", limit=_MAX_GEOMETRY_POINTS))

    def _paint_dynamic(self, p: QPainter) -> None:
        """动态层 + 覆盖层：系列与组件 → tooltip。

        绘制顺序与历史一致（画家算法不可调换）；调用方需已完成静态前缀
        （缓存贴图或直接绘制）与抗锯齿设置。

        系列层同样可缓存：其几何只随 option / 尺寸 / 主题 / dataZoom 窗口 /
        动画进度变化，而鼠标移动、tooltip 跟随并不改变系列。命中缓存时整幅
        系列位图直接贴回，避免逐帧重建折线路径（大数据量下这是主要开销）。
        动画运行期间不缓存（每帧都在变）。
        """
        self._layout_all()
        t = self.anim.t
        if self.overload_limited():
            # 兜底护栏：静态层命中时走的正是本方法，只守 _paint_contents
            # 会漏掉这条路径。
            self._overload_limited = True
            self._paint_overload_notice(p)
            return
        series_pm = self._series_pixmap(p, t) if self._series_cacheable(t) else None
        if series_pm is not None:
            p.drawPixmap(0, 0, series_pm)
        else:
            for r in self._series:
                if not r.visible or self.gpu_claims(r):
                    continue                       # GPU 接管的系列留给视口直绘
                try:
                    r.paint(p, t)
                except Exception as exc:
                    # 单系列绘制异常不影响整图，但至少可见一次
                    warn_once(f"series-paint:{r.__class__.__name__}",
                              f"系列绘制异常（{r.name}）: {exc!r}")
        for comp in self._components:
            paint = getattr(comp, "paint", None)
            if callable(paint):
                try:
                    paint(p, t)
                except TypeError:
                    try:
                        paint(p)
                    except Exception as exc:
                        warn_once(f"component-paint:{comp.__class__.__name__}",
                                  f"组件绘制异常（{comp.__class__.__name__}）: {exc!r}")
                except Exception as exc:
                    warn_once(f"component-paint:{comp.__class__.__name__}",
                              f"组件绘制异常（{comp.__class__.__name__}）: {exc!r}")
        # 覆盖层：tooltip 压在最上（历史绘制顺序的最后一步）
        self._links.draw(self, p)
        if self._keyboard:
            self._keyboard.paint(p)
        self.tooltip.paint(p)

    def _series_cacheable(self, t) -> bool:
        """静态系列可缓存；RHI 数据帧沿用原有缓存光栅路径保持像素一致。"""
        if self.anim.is_running():
            self._series_was_running = True
            return False
        if self._series_was_running:
            self._series_was_running = False
            self.invalidate_series_layer()
        if self._paint_only_dirty:
            self._paint_only_dirty = False
            self._series_key = None
            self._series_pixmap_cache = None
            return bool(getattr(self, "prefer_raster_series", False))
        del t
        return True

    def invalidate_series_layer(self) -> None:
        """使系列层缓存失效。"""
        self._series_key = None
        self._series_pixmap_cache = None

    def _series_pixmap(self, p: QPainter, t):
        """系列层位图：缓存无效时离屏重建（可能较贵，仅数据/尺寸/主题变化时发生）。"""
        dpr = 1.0
        try:
            dev = p.device()
            if dev is not None:
                dpr = float(dev.devicePixelRatio())
        except Exception:
            dpr = 1.0
        key = (self._series_layer_key(), round(t, 6))
        if (self._series_pixmap_cache is not None and self._series_key == key
                and abs(dpr - self._series_dpr) <= 1e-6):
            return self._series_pixmap_cache
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return None
        try:
            pm = QPixmap(self.size() * dpr)
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            p2 = QPainter(pm)
            try:
                p2.setRenderHint(QPainter.Antialiasing)
                for r in self._series:
                    if not r.visible:
                        continue
                    try:
                        r.paint(p2, t)
                    except Exception as exc:
                        warn_once(f"series-paint:{r.__class__.__name__}",
                                  f"系列绘制异常（{r.name}）: {exc!r}")
            finally:
                p2.end()
        except Exception as exc:
            warn_once("series-layer",
                      f"系列层缓存构建失败，退回逐帧绘制: {exc!r}")
            self._series_pixmap_cache = None
            self._series_key = None
            return None
        self._series_pixmap_cache = pm
        self._series_key = key
        self._series_dpr = dpr
        return pm

    # ------------------------------------------------------------ 静态层缓存
    def _static_layer_key(self):
        """按配置版本、轴解析结果、视口尺寸、主题和显隐状态复用静态层。

        全量设置与合并配置会递增版本，即使刻度不变也要更新标题、图例和网格。
        流式入口保留版本，轴范围与刻度稳定时仍可复用同一张位图。
        """
        try:
            theme = ThemeManager.instance().mode
        except Exception:
            theme = None
        axes = []
        for c in self._coords:
            if isinstance(c, SingleAxisCoord):
                axes.append((c.line_y, c.label_y))
            for ax in (getattr(c, "x_axis", None), getattr(c, "y_axis", None),
                       getattr(c, "angle_axis", None),
                       getattr(c, "radius_axis", None),
                       getattr(c, "axis", None)):
                if ax is None:
                    continue
                try:
                    ticks = ax.ticks()
                except Exception:  # noqa: BLE001
                    ticks = None
                try:
                    ticks = tuple(ticks) if ticks is not None else None
                except TypeError:
                    ticks = None
                axes.append((getattr(ax, "type", None), getattr(ax, "name", ""),
                             getattr(ax, "vmin", None), getattr(ax, "vmax", None),
                             ticks))
        sel = tuple(sorted((str(k), bool(v))
                           for k, v in self._series_state.items()))
        dz = tuple((getattr(c, "start", 0.0), getattr(c, "end", 100.0))
                   for c in self._components
                   if getattr(c, "option_key", "") == "dataZoom")
        return (self._opt_version, self.width(), self.height(), theme, sel, dz,
                tuple(axes), self._label_revision)

    def invalidate_static_layer(self) -> None:
        """使静态层缓存失效（option / 尺寸 / 主题变化时调用）。"""
        self._static_key = None
        self._static_pixmap_cache = None

    def static_layer_valid(self, p: QPainter = None) -> bool:
        """静态层缓存是否仍然有效（含目标设备像素比一致性检查）。"""
        if self._static_pixmap_cache is None:
            return False
        if p is not None:
            dpr = p.device().devicePixelRatio() if p.device() is not None else 1.0
            if abs(dpr - self._static_dpr) > 1e-6:
                return False
        return self._static_key == self._static_layer_key()

    def _static_pixmap(self, p: QPainter):
        """返回静态前缀位图；缓存无效时离屏重建一次。

        离屏绘制使用与目标设备相同的 devicePixelRatio，保证高 DPI 下
        文字与线条的清晰度和直接绘制一致。
        """
        dpr = 1.0
        try:
            dev = p.device()
            if dev is not None:
                dpr = float(dev.devicePixelRatio())
        except Exception:
            dpr = 1.0
        key = self._static_layer_key()
        if (self._static_pixmap_cache is not None and self._static_key == key
                and abs(dpr - self._static_dpr) <= 1e-6):
            return self._static_pixmap_cache
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return None
        try:
            # QSize 与 QWidget.grab 在半像素处采用相同的舍入方式。
            pm = QPixmap(self.size() * dpr)
            pm.setDevicePixelRatio(dpr)
            # 先填满物理像素，避免抗锯齿填充逻辑矩形时最末一列或一行只覆盖一部分。
            pm.fill(QColor(T("color.bg.base")))
            p2 = QPainter(pm)
            try:
                self._paint_static_prefix(p2)
            finally:
                p2.end()
        except Exception as exc:
            # 缓存失败不得影响出图：退回直接绘制
            warn_once("static-layer",
                      f"静态层缓存构建失败，退回逐帧绘制: {exc!r}")
            self._static_pixmap_cache = None
            self._static_key = None
            return None
        self._static_pixmap_cache = pm
        self._static_key = key
        self._static_dpr = dpr
        return pm

    def _paint_static_prefix(self, p: QPainter) -> None:
        """在已铺好底色的设备上绘制坐标轴、网格、图例和标题。

        调用方需已设置好抗锯齿（缓存路径在自己构造的 QPainter 上设置，
        直接绘制路径由 ``_paint_contents`` 设置）。
        """
        if not p.testRenderHint(QPainter.Antialiasing):
            p.setRenderHint(QPainter.Antialiasing)
        self._layout_all()
        for c in self._coords:
            if isinstance(c, GridCoord) and styles.preset(self._option) and not (c.option.get(
                    "grid") or {}).get("show", True):
                continue
            c.paint_axes(p)
        self.legend.paint(p)
        title_rect = QRectF(0, 0, self.width(), self.title.height())
        self.title.paint(p, title_rect)

    # -- 鼠标：legend 点击 / tooltip 跟随 / C4 组件钩子 --------------------
    def _cancel_layer_drag(self):
        layer,self._layer_drag = self._layer_drag,None
        if layer is not None and hasattr(layer,"cancel_drag"):
            layer.cancel_drag()

    def keyPressEvent(self, event):
        if event.key()==Qt.Key_Escape and self._layer_drag is not None:
            self._cancel_layer_drag()
            event.accept()
            return
        if self._keyboard and event.modifiers() == Qt.NoModifier:
            self._layout_all()
            if self._keyboard.key(self, event.key()):
                self._hover_pos = None
                self._hover_extensions(None)
                event.accept()
                return
        super().keyPressEvent(event)

    def focusOutEvent(self, event):
        self._cancel_layer_drag()
        if self._keyboard and self._keyboard.info is not None and not self._keyboard.pinned:
            self._keyboard.clear(self)
            self.update()
        super().focusOutEvent(event)

    def wheelEvent(self, event) -> None:
        """视口和父控件只把滚轮交给当前配置中的组件。"""
        for comp in self._components:
            hook = getattr(comp, "on_wheel", None)
            if callable(hook) and hook(event):
                event.accept()
                return
        super().wheelEvent(event)

    def mousePressEvent(self, event) -> None:
        if self._keyboard and event.button() == Qt.LeftButton:
            self.setFocus(Qt.MouseFocusReason)
        pos = event.position()
        self._links.press = QPointF(pos) if event.button() == Qt.LeftButton else None
        if self._links.press is not None:
            from .extensions import direct
            for r in reversed(self._series):
                if r.visible and hasattr(r, "begin_drag") and direct(r) and r.begin_drag(pos):
                    self.setFocus(Qt.MouseFocusReason)
                    self._layer_drag = r
                    self._links.press = None
                    self._clear_pointer()
                    event.accept()
                    return
        for comp in self._components:
            hook = getattr(comp, "on_mouse_press", None)
            if callable(hook) and hook(pos):
                self._clear_pointer()
                super().mousePressEvent(event)
                return
        if self.legend.shown:
            name = self.legend.hit_test(pos)
            if name is not None:
                self._links.press = None
                self._clear_pointer()
                self.legend.toggle(name)
                self.update()
        super().mousePressEvent(event)

    def _hover_extensions(self, pos):
        self._interaction.move(self,pos)
        from .extensions import direct
        for r in self._series:
            if r.visible and hasattr(r, "hover_item") and direct(r) and r.hover_item(pos):
                self.invalidate_layout()
                self.invalidate_series_layer()
                self.update()

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        if self._layer_drag is not None:
            event.accept()
            self._layer_drag.drag_item(pos)
            return
        consumed = False
        for comp in self._components:
            hook = getattr(comp, "on_mouse_move", None)
            if callable(hook) and hook(pos):
                consumed = True
        if consumed:
            self._clear_pointer()
        elif not (self._keyboard and self._keyboard.pinned):
            if self._keyboard and self._keyboard.info is not None:
                self._keyboard.clear(self)
            if self._layout_key is None and not self.anim.is_running():
                self._layout_all()
            self._hover_pos = QPointF(pos)
            self._links.track(self, pos)
            self._hover_extensions(pos)
            self._update_tooltip(pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        pos = event.position()
        if self._layer_drag is not None and event.button() == Qt.LeftButton:
            event.accept()
            renderer, self._layer_drag = self._layer_drag, None
            if hasattr(renderer,"end_drag"):
                renderer.end_drag(pos)
            else:
                renderer.drag_item(pos)
            return
        for comp in self._components:
            hook = getattr(comp, "on_mouse_release", None)
            if callable(hook) and hook(pos):
                break
        press, self._links.press = self._links.press, None
        if (press is not None and (pos - press).manhattanLength() < 4
                and (self._interaction.click or self.receivers(SIGNAL("item_clicked(PyObject)"))
                     or any(hasattr(r, "activate_item") for r in self._series))):
            info = self.item_at(pos)
            if info is not None:
                from .extensions import direct
                r = next((item for item in self._series if item._series_index == info["seriesIndex"]), None)
                if self._interaction.click and r:
                    self._interaction.choose(self,r._series_index,None)
                if r and direct(r) and hasattr(r, "activate_item"):
                    r.activate_item(info)
                self.item_clicked.emit(info)
        super().mouseReleaseEvent(event)

    def _clear_pointer(self):
        self._hover_pos = None
        self._hover_extensions(None)
        if not self._keyboard or self._keyboard.info is None:
            self._links.track(self, None)
            if self.tooltip.active:
                self.tooltip.hide()
                self.update()

    def leaveEvent(self, event) -> None:
        self._clear_pointer()
        super().leaveEvent(event)

    # -- tooltip 聚合 ------------------------------------------------------
    def _update_tooltip(self, pos: QPointF) -> None:
        if not self.tooltip.active and (not self.tooltip.shown or not self._series):
            return
        self._resolve_tooltip(pos)
        self.update()

    def _resolve_tooltip(self, pos: QPointF) -> None:
        if not self.tooltip.shown or not self._series or not QRectF(self.rect()).contains(pos):
            self.tooltip.hide()
            return
        from .hover_parts import annotation, area, controls
        from .hover_scale import hover_scale
        if controls(self, pos) or hover_scale(self, pos) or self._components and annotation(self, pos):
            return
        if self.tooltip.trigger == "axis":
            self._tooltip_axis(pos)
        else:
            self._tooltip_item(pos)
        if self._components:
            area(self, pos)

    def _tooltip_item(self, pos: QPointF) -> None:
        from .readout import item_lines
        match = links.target(self, pos, tolerant=True)
        if not match:
            self.tooltip.hide()
            return
        r, hit = match
        lines = item_lines(self, r, hit)
        marker = hit.get("pos")
        coord = self.coord_for(r.opt)
        if (marker is not None and r.opt.get("type", "line") in ("line", "scatter", "effectScatter")
                and isinstance(coord, (GridCoord, PolarCoord, SingleAxisCoord))
                and (not isinstance(coord, GridCoord) or coord.plot.contains(marker))
                and len(lines) == 1 and lines[0][0] is not None):
            self.tooltip._show_hover(pos, lines, marker_pos=marker, active_row=0)
        else:
            self.tooltip.show_at(pos, lines)

    def _tooltip_axis(self, pos: QPointF) -> None:
        from .panels import same_panel
        from .readout import axis_rows, missing_at, polar_rows
        from .series_field import FieldLayer, MeshField
        coord = self._coord_at(pos)
        if isinstance(coord, PolarCoord) and polar_rows(self, coord, pos):
            return
        if not isinstance(coord, GridCoord):
            # 单轴的数值是分数等实际读数，不能把它转为原始数组下标。
            self._tooltip_item(pos)
            return
        if not coord.plot.contains(pos):
            self.tooltip.hide()
            return
        horizontal = coord._horizontal_bars
        lines = []
        marker = None
        anchor = None
        if coord is not None:
            try:
                if horizontal:
                    anchor = coord.y_axis.invert(pos.y(), coord.plot.top(), coord.plot.bottom())
                else:
                    anchor = coord.invert_x(pos)
            except Exception:
                anchor = None
        if anchor is not None:
            idx = int(anchor) if isinstance(anchor, (int, float)) else anchor
            numeric = isinstance(coord, GridCoord) and not horizontal and coord.x_axis.type == "value"
            candidates = []
            for r in self._series:
                own_coord = self.coord_for(r.opt)
                if not r.visible or not same_panel(own_coord, coord):
                    continue
                info = None
                try:
                    at_pixel = getattr(r, "_axis_value_at", None) if numeric else None
                    if isinstance(r, (FieldLayer, MeshField)):
                        info = r.hit_test(pos)
                    elif at_pixel:
                        info = at_pixel(pos)
                    else:
                        lookup = getattr(r, "_nearest_value", None) if numeric else None
                        info = lookup(own_coord, anchor) if lookup else r.value_at_index(idx)
                    if not horizontal and (info is None or numeric and info.get("x") != anchor):
                        info = missing_at(self, r, own_coord, anchor, idx) or info
                    if info is None and numeric and r.opt.get("type", "line") == "line":
                        # 放大后区间内可能只有穿过窗口的线段，不含原始端点。
                        info = r.hit_test(pos)
                except Exception:
                    info = None
                if info:
                    candidates.append((r, info))
            lines, selected, marker, active = axis_rows(self, coord, pos, candidates, numeric, anchor)
        else:
            # 坐标系不支持反查：退化为 item 模式
            self._tooltip_item(pos)
            return
        if not lines:
            # 退化：尝试 item 命中
            self._tooltip_item(pos)
            return
        title = None
        if isinstance(coord, GridCoord):
            axis = coord.y_axis if horizontal else coord.x_axis
            cats = axis.categories if axis.type == "category" else []
            if isinstance(idx, int) and 0 <= idx < len(cats):
                title = cats[idx]
            elif numeric and selected is not None:
                if axis.opt.get("unit"):
                    from .readout import render
                    title = render(selected, {"unit": str(axis.opt["unit"]), "_source":True, "_significant":6})
                elif hasattr(axis, "label"):
                    title = axis.label(selected)
        if title:
            lines.insert(0, (None, "", title))
            if active is not None:
                active += 1
        self.tooltip._show_hover(pos, lines, marker_pos=marker if marker is not None else pos,
                                 active_row=active)


# ---------------------------------------------------------------------------
# 内置自检用简易 line 系列
# ---------------------------------------------------------------------------

class SimpleLineSeriesRenderer(SeriesRenderer):
    """内置自检用简易 line 渲染器（核心链路自测）。

    注意：本实现刻意保持简单（直线段 + 圆点，无 smooth/areaStyle/step）。
    C2 的 ``InstructionX_UIKit.charts.series_cartesian`` 会实现完整版 line，并在其模块
    导入时调用 ``register_series("line", ...)`` 覆盖本实现 —— 注册表同名
    后注册覆盖先注册，core 无需任何改动。
    """

    def __init__(self, chart, opt):
        super().__init__(chart, opt)
        self._points = []   # [QPointF]（当前数据）
        self._prev_points = []  # [QPointF]（旧数据，update_option 动画用）
        self._entries = []  # [(x, y)] 解析后的数据

    def layout(self, rect: QRectF) -> None:
        coord = self.chart.coord_for(self.opt)
        self._prev_points = list(self._points)
        self._points = []
        self._entries = []
        if coord is None:
            return
        single = getattr(coord, "kind", "") == "singleAxis"
        for i, item in enumerate(self.data()):
            x, y = parse_data_point(item, i)
            self._entries.append((x, y))
            if y is None:
                self._points.append(None)
                continue
            try:
                if single:
                    # 单轴：数值即轴上位置（y 为解析出的数值）
                    self._points.append(coord.map_point(y))
                else:
                    self._points.append(coord.map_point(x, y))
            except Exception:
                self._points.append(None)

    def _animated_points(self, anim_t: float):
        """旧→新插值：长度一致时逐点 lerp；否则返回当前点列。"""
        cur = self._points
        prev_src = self._prev_points
        # update_option 路径：prev_data 与当前 data 等长时按数据值重映射旧点
        if self.prev_data is not None and len(self.prev_data) == len(self._entries):
            coord = self.chart.coord_for(self.opt)
            prev = []
            for i, item in enumerate(self.prev_data):
                x, y = parse_data_point(item, i)
                if y is None or coord is None:
                    prev.append(None)
                    continue
                try:
                    prev.append(coord.map_point(x, y))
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
                out.append(QPointF(a.x() + (b.x() - a.x()) * anim_t,
                                   a.y() + (b.y() - a.y()) * anim_t))
        return out

    def paint(self, p: QPainter, anim_t: float) -> None:
        pts = self._animated_points(anim_t)
        valid = [pt for pt in pts if pt is not None]
        if not valid:
            return
        p.save()
        color = self.color()
        pen = QPen(color, 2)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        # 折线（跳过 None 断点）
        seg = []
        for pt in pts:
            if pt is None:
                if len(seg) >= 2:
                    p.drawPolyline(seg)
                seg = []
            else:
                seg.append(pt)
        if len(seg) >= 2:
            p.drawPolyline(seg)
        # 数据点
        p.setBrush(QColor(T("color.bg.elevated")))
        for pt in valid:
            p.drawEllipse(pt, 3.0, 3.0)
        p.restore()

    def hit_test(self, pos: QPointF):
        best = None
        best_d = 10.0  # 命中半径 px
        for i, pt in enumerate(self._points):
            if pt is None:
                continue
            d = ((pt.x() - pos.x()) ** 2 + (pt.y() - pos.y()) ** 2) ** 0.5
            if d <= best_d:
                best_d = d
                best = i
        if best is None:
            return None
        x, y = self._entries[best]
        return {"name": self.name, "value": y, "series": self.name,
                "dataIndex": best, "x": x}

    def value_at_index(self, index: int):
        idx = self._full_index(index)  # dataZoom 窗口偏移换算
        if not isinstance(idx, int) or not (0 <= idx < len(self._entries)):
            return None
        x, y = self._entries[idx]
        if y is None:
            return None
        pos = self._points[idx] if idx < len(self._points) else None
        return {"name": self.name, "value": y, "series": self.name, "pos": pos}


#: 内置自检注册（C2 完整版 line 导入时将覆盖，见 SimpleLineSeriesRenderer docstring）
register_series("line", SimpleLineSeriesRenderer)
