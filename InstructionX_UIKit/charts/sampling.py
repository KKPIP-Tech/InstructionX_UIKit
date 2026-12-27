# -*- coding: utf-8 -*-
"""大规模数据的运行时降采样与保真承诺（CHART_SPEC §8.2 采样）。

**保真承诺（首要条款）**：当某系列在当前视口内的可见点数不超过视口像素
宽度时，**不进行任何降采样**——全部点按原始分辨率参与绘制。采样阈值是
运行时按视口宽度实时计算的，因此调用方无需预先知道轴范围或图表尺寸。

超过阈值时采用**逐桶保留极值**（min/max 包络，等价于 ECharts 的
``sampling: 'minmax'``）：

- 把数据按 x 顺序切成 ``threshold`` 个桶，每桶输出该桶 y 的最小值与最大值
  所在的原始点，并**按 x 顺序还原**，从而完整保留尖峰与毛刺；
- 丢掉的只是「同一像素列内部的中间起伏顺序」——那部分在屏幕上不可分辨；
- 因此降采样后的**逐像素列 y 极值与全量直绘一致**，这正是可验证的判据
  （见 temp/verify_sampling.py 与将来的 tests/test_chart_large.py）。

**只对数值型数据生效**：折线/面积/柱状/散点的原始数值序列可直接采样；
candlestick / boxplot / pie / sankey 等**结构型数据**（列表项为 ``[o,c,l,h]``
或字典）一律原样返回，由各渲染器自行处理（它们的点数通常很小）。
"""

import math
import numbers
from operator import itemgetter

from .data import NumericBuffer

__all__ = [
    "SamplingOptions",
    "sampling_options",
    "visible_threshold",
    "bucket_count",
    "bucket_sample",
    "sample_indices",
    "sample_entries",
    "column_aggregate",
]

try:  # pragma: no cover - 环境相关分支
    import numpy as _np
except Exception:  # noqa: BLE001
    _np = None

#: 采样方式（当前实现 minmax；lttb/average 保留选项名以便后续扩展）
_METHODS = ("minmax", "lttb", "average")

#: 每个显示像素允许承载的最大点数（阈值 = 视口像素宽 × 该系数）
_DEFAULT_SAFETY = 2.0

#: safety 系数上限。safety 是「每像素承载点数」的放大倍数，本身已很宽裕
#: （默认 2.0 即两倍过采样）；再往上放大只是把不可见的点重新画一遍，
#: 没有任何可见收益，却会把绘制成本推向驱动超时阈值。
_MAX_SAFETY = 4.0

#: 是否启用「像素级分辨率下限」（见 :func:`sampling_options`）。
#: 置 ``False`` 仅供逐列极值比对等验证脚本构造对照组使用，**不要**在
#: 生产路径下关闭。
_PIXEL_FLOOR = True

#: 低于该点数不做任何采样判断（小数据的开销不值得引入分支）
_MIN_CANDIDATES = 512


class SamplingOptions:
    """一次性解析出的采样参数（避免逐帧反复解析 option）。"""

    __slots__ = ("method", "safety")

    def __init__(self, method="minmax", safety=_DEFAULT_SAFETY) -> None:
        self.method = method
        self.safety = float(safety)

    @property
    def enabled(self) -> bool:
        return self.method is not None

    def __repr__(self) -> str:
        return f"SamplingOptions(method={self.method!r}, safety={self.safety})"


def sampling_options(series_opt: dict) -> SamplingOptions:
    """解析系列 option 的采样配置。

    - ``sampling``: ``"minmax"``（默认）/ ``"lttb"`` / ``"average"`` /
      ``None``（请求关闭）/ 缺省（自动）；
    - ``samplingSafety``: 阈值系数，默认 2.0，上限 4.0（:data:`_MAX_SAFETY`）。

    **像素级分辨率下限（不可关闭）**：``sampling: None`` 只表示「不做额外
    降采样」，并不豁免屏幕像素这一物理下限——阈值仍取
    ``绘图区像素宽 × samplingSafety``。

    为什么必须有这条下限（早期实现允许真正关闭，已被实测推翻）：

    - 绘图区只有约 1600 像素宽时，150 万点里每列有 900 多个点落在**同一个
      像素列**上；逐桶保留极值后的**逐像素列 y 极值与全量直绘严格一致**，
      多出来的点既看不到、也点不到（悬停命中同样按采样点位置判定）；
    - 代价却是实打实的：QPainter 百万点级别为秒级（实测 150 万点单帧
      2.7~3.2 秒、最坏 12 秒），而 GPU 侧把超长路径交给 GL paint engine
      后，驱动 CPU 侧展平**超过 Windows 的 TDR 超时（默认 2 秒）**，驱动
      复位会直接杀掉进程——表现为「切到全分辨率即卡死」；
    - 因此 ``sampling: None`` 如今只在**小数据**上有意义（低于
      :data:`_MIN_CANDIDATES` 本来就不做判断），大数据上自动落到像素下限。

    未知取值回退为默认，不抛异常（与 charts 包既有的容灾风格一致）。
    """
    opt = series_opt if isinstance(series_opt, dict) else {}
    safety = opt.get("samplingSafety", _DEFAULT_SAFETY)
    try:
        safety = float(safety)
    except (TypeError, ValueError):
        safety = _DEFAULT_SAFETY
    if not math.isfinite(safety) or safety <= 0:
        safety = _DEFAULT_SAFETY
    safety = min(safety, _MAX_SAFETY)

    raw = opt.get("sampling", "minmax")
    requested_off = raw is None or raw is False
    if requested_off:
        method = None
    else:
        name = str(raw).strip().lower()
        method = name if name in _METHODS else "minmax"
    if requested_off and _PIXEL_FLOOR:
        # 只对「请求关闭」这一档兜底；显式给出 method 名的一律照旧生效
        method = "minmax"
    return SamplingOptions(method, safety)


def visible_threshold(viewport_px, safety: float = _DEFAULT_SAFETY) -> int:
    """由视口像素宽推导采样**判定阈值**（可见点数超过它才降采样）。"""
    try:
        px = float(viewport_px)
    except (TypeError, ValueError):
        return 0
    if not math.isfinite(px) or px <= 0:
        return 0
    return max(2, int(px * max(0.1, float(safety))))


def bucket_count(viewport_px) -> int:
    """由视口像素宽推导**产出桶数**（= 视口像素宽）。

    为什么桶数必须等于视口像素宽而不是阈值：桶是「一个像素列的样本」，
    只有桶边界与像素列边界对齐，抽样结果的**逐像素列极值才与全量直绘严格
    一致**。若桶数取阈值（= 2×像素宽），每列会跨两个桶，桶内极值可能落在
    列边界外侧，该列的极值随即丢失（实测 300 列中有 8 列出现此偏差）。
    """
    try:
        px = float(viewport_px)
    except (TypeError, ValueError):
        return 0
    if not math.isfinite(px) or px <= 0:
        return 0
    return max(2, int(px))


def _bucket_bounds(n: int, threshold: int):
    """把 ``n`` 个点切成 ``threshold`` 个桶，返回 (start, end) 对。

    **桶区间即像素列区间**，由列边界正向推导，二者恒等：

    - 像素列 c 覆盖 ``[ceil(c·n/m), ceil((c+1)·n/m))``（m = 像素列数）；
    - 故 ``lo = ceil(c·n/m)``，``hi = ceil((c+1)·n/m)``（末桶取 n）。

    这一步**必须**如此推导，先前三种朴素写法均被实测证伪：
    ``int(b·(n/m))`` 有 1/300 列丢极值；``int(b·n/m)`` 有 200/300 桶错位；
    ``floor((c+1)·n/m)`` 作上界时每桶比列区间少一个元素（首桶 [0,666) 而列区间
    为 [0,667)），导致约 1/3 的下标落在所有桶之外、其极值从输出中消失。
    """
    if threshold >= n or threshold < 2:
        return None
    ceil_div = lambda a, b: -((-a) // b)   # noqa: E731 - 局部小工具
    out = []
    for c in range(threshold):
        lo = ceil_div(c * n, threshold)
        hi = n if c == threshold - 1 else ceil_div((c + 1) * n, threshold)
        if hi <= lo:
            lo = min(c, n - 1)
            hi = min(lo + 1, n)
        out.append((lo, hi))
    return out


def _bucket_windows(values, width):
    """只创建滑窗视图，按桶起点读取连续行，避免为每个样本构造整型下标。"""
    if values.flags.c_contiguous:
        # 最后一行从 n-width 开始，末元素恰好是 values[-1]。
        stride = values.itemsize
        return _np.ndarray((len(values) - width + 1, width), values.dtype,
                           buffer=values, strides=(stride, stride))
    return _np.lib.stride_tricks.sliding_window_view(values, width)


def _blocked_numpy_extrema(values, bounds, block=64):
    """逐桶返回首个最小值和最大值的原始下标，保持 NaN 语义。

    同宽的桶分批聚集，超大桶直接从原始切片读取。
    ``block`` 仅为旧调用签名保留，不影响分桶边界。
    """
    del block
    if not bounds:
        return []
    count = len(bounds)
    starts = _np.fromiter(map(itemgetter(0), bounds), dtype=_np.int64, count=count)
    ends = _np.fromiter(map(itemgetter(1), bounds), dtype=_np.int64, count=count)
    lengths = ends - starts
    min_indices = _np.empty(count, dtype=_np.int64)
    max_indices = _np.empty(count, dtype=_np.int64)
    for width in _np.unique(lengths):
        width = int(width)
        selected = _np.flatnonzero(lengths == width)
        batch = _SAMPLE_BATCH_VALUES // width
        if batch <= 1:
            for i in selected:
                start = starts[i]
                row = values[start:start + width]
                min_indices[i] = start + row.argmin()
                max_indices[i] = start + row.argmax()
            continue
        windows = _bucket_windows(values, width)
        for offset in range(0, len(selected), batch):
            columns = selected[offset:offset + batch]
            begin = starts[columns]
            rows = windows[begin]
            min_indices[columns] = begin + rows.argmin(axis=1)
            max_indices[columns] = begin + rows.argmax(axis=1)
            del rows
    return list(zip(min_indices.tolist(), max_indices.tolist()))


_SAMPLE_PLAN_CACHE = {}
_SAMPLE_PLAN_CACHE_MAX = 8
# 每批最多聚集 65536 个数。大桶直接在原数据切片上求极值。
_SAMPLE_BATCH_VALUES = 65_536


def _sample_plan(n, buckets):
    """只保留各宽度的桶序号及起点，计划大小随像素列数增长。"""
    key = (n, buckets)
    cached = _SAMPLE_PLAN_CACHE.get(key)
    if cached is not None:
        return cached
    # 与 _bucket_bounds 的整数上取整严格一致。浮点步长会把恰为整数的
    # 边界向右推一格，例如 50 点分 22 桶时，第 11 条边界必须落在 25。
    columns = _np.arange(buckets + 1, dtype=_np.int64)
    bounds = -((-columns * n) // buckets)
    starts, ends = bounds[:-1], bounds[1:]
    lengths = ends - starts
    groups = []
    for width in _np.unique(lengths):
        selected = _np.flatnonzero(lengths == width)
        groups.append((int(width), selected, starts[selected]))
    if len(_SAMPLE_PLAN_CACHE) >= _SAMPLE_PLAN_CACHE_MAX:
        _SAMPLE_PLAN_CACHE.pop(next(iter(_SAMPLE_PLAN_CACHE)))
    cached = tuple(groups)
    _SAMPLE_PLAN_CACHE[key] = cached
    return cached


def sample_indices(values, buckets: int):
    """数值序列的像素桶极值下标，保留原顺序、首命中与有效端点。"""
    if _np is None:
        raise NotImplementedError("数值下标采样需要 numpy")
    raw = values.raw if isinstance(values, NumericBuffer) else values
    values = _np.asarray(raw, dtype=_np.float64)
    n = len(values)
    if buckets < 2 or buckets >= n or values.ndim != 1:
        return _np.arange(n, dtype=_np.int64)
    # 桶互不交叠，桶内按先后顺序填入两个下标即可，首末各预留一位。
    indices = _np.empty(2 * buckets + 2, dtype=_np.int64)
    first, last = indices[1:-1:2], indices[2:-1:2]
    for width, selected, starts in _sample_plan(n, buckets):
        if len(selected) == buckets and values.flags.c_contiguous:
            matrix = values.reshape(buckets, width)
            low = starts + matrix.argmin(axis=1)
            high = starts + matrix.argmax(axis=1)
            _np.minimum(low, high, out=first)
            _np.maximum(low, high, out=last)
            continue
        batch = _SAMPLE_BATCH_VALUES // width
        if batch <= 1:
            for index, start in zip(selected.tolist(), starts.tolist()):
                segment = values[start:start + width]
                low = start + segment.argmin()
                high = start + segment.argmax()
                first[index], last[index] = (low, high) if low < high else (high, low)
            continue
        windows = _bucket_windows(values, width)
        for offset in range(0, len(selected), batch):
            columns = selected[offset:offset + batch]
            begin = starts[offset:offset + batch]
            rows = windows[begin]
            low = begin + rows.argmin(axis=1)
            high = begin + rows.argmax(axis=1)
            first[columns] = _np.minimum(low, high)
            last[columns] = _np.maximum(low, high)
            del rows
    indices[0], indices[-1] = 0, n - 1
    left = 0 if first[0] != 0 and _np.isfinite(values[0]) else 1
    right = len(indices) - int(last[-1] == n - 1 or not _np.isfinite(values[-1]))
    result = indices[left:right]
    if (first == last).any():
        keep = _np.empty(result.size, dtype=bool)
        keep[0] = True
        keep[1:] = result[1:] != result[:-1]
        result = result[keep]
    return result


def _line_sample_indices(values, buckets, xs=None):
    """只对含断点的桶重新选点，保持整列有效极值和折线的断开关系。"""
    values = _np.asarray(values, dtype=_np.float64)
    if xs is not None:
        # 横坐标缺失也必须断开，不能原地修改调用方的数组。
        finite_x = _np.isfinite(xs)
        if not finite_x.all():
            values = _np.where(finite_x, values, _np.nan)
    indices = sample_indices(values, buckets)
    if not 2 <= buckets < len(values):
        return indices
    # 原极值算法在含 NaN 的桶会选中首个 NaN，正负无穷也必为极值。
    # 因此可从有界的输出识别异常桶，常规折线无需额外扫描原始纵坐标。
    missing = ~_np.isfinite(values[indices])
    if not missing.any():
        return indices
    n = len(values)
    columns = indices * buckets // n
    affected = _np.unique(columns[missing])
    result = []
    for column in affected.tolist():
        start = -(-column * n // buckets)
        stop = -(-(column + 1) * n // buckets)
        row = values[start:stop]
        finite = _np.isfinite(row)
        if not finite.any():
            result.append(start)
            continue
        # 至多四个锚点。两点之间遇到缺测时，保留两侧相邻值和一个断点。
        # 即使整列连续交替缺测，也不会按原始样本量构造路径。
        first = int(finite.argmax())
        last = len(row) - 1 - int(finite[::-1].argmax())
        low = int(_np.where(finite, row, _np.inf).argmin())
        high = int(_np.where(finite, row, -_np.inf).argmax())
        anchors = sorted({first, last, low, high})
        if first:
            result.append(start)
        result.append(start + first)
        for left, right in zip(anchors, anchors[1:]):
            gaps = ~finite[left:right]
            if gaps.any():
                left_gap = left + int(gaps.argmax())
                right_gap = right - 1 - int(gaps[::-1].argmax())
                if left_gap - 1 > left:
                    result.append(start + left_gap - 1)
                result.append(start + left_gap)
                if right_gap + 1 < right:
                    result.append(start + right_gap + 1)
            result.append(start + right)
        if last < len(row) - 1:
            result.append(stop - 1)
    return _np.sort(_np.concatenate((indices[~_np.isin(columns, affected)],
                                     _np.asarray(result, dtype=_np.int64))))


def bucket_sample(values, threshold: int, x_values=None):
    """逐桶保留极值（min/max 包络）。

    参数:
        values: 数值序列（``NumericBuffer`` / list / ndarray）。
        threshold: 目标桶数（约等于目标输出点数）。
        x_values: 可选，与 ``values`` 等长的 x 序列；传入时输出
                  ``[(x, y), ...]``，否则输出 ``[(index, y), ...]``。

    返回 ``(sampled, sampled_count)``；未发生采样时 ``sampled`` 为 ``None``
    （调用方应继续使用原始数据）。输出的 x 顺序与输入一致（极值按原位置
    还原），保证折线形状保真且单调。
    """
    try:
        n = len(values)
    except TypeError:
        return None, 0
    bounds = _bucket_bounds(n, threshold)
    if bounds is None:
        return None, 0

    use_np = _np is not None
    if use_np:
        v = values.raw if isinstance(values, NumericBuffer) else values
        x = None
        if x_values is not None:
            x = x_values.raw if isinstance(x_values, NumericBuffer) else x_values
        try:
            v = _np.asarray(v, dtype=_np.float64)
            if v.ndim != 1:
                return None, 0
            if x is not None:
                x = _np.asarray(x, dtype=_np.float64)
        except (TypeError, ValueError):
            # 判别与转换不一致时安全放弃采样（绝不因数据形态误判而中断绘制）
            return None, 0
    else:
        v = values
        x = x_values

    extrema = _blocked_numpy_extrema(v, bounds) if use_np else None
    out = []
    ap = out.append
    for bucket_index, (s, e) in enumerate(bounds):
        if use_np:
            imin, imax = extrema[bucket_index]
        else:
            imin = s
            imax = s
            lo = hi = v[s]
            for j in range(s + 1, e):
                val = v[j]
                if val < lo:
                    lo, imin = val, j
                if val > hi:
                    hi, imax = val, j
        if imin == imax:
            idxs = (imin,)
        elif imin < imax:
            idxs = (imin, imax)
        else:
            idxs = (imax, imin)
        for j in idxs:
            if x is None:
                ap((j, float(v[j])))
            else:
                ap((float(x[j]), float(v[j])))
    return out, len(out)


def column_aggregate(values, buckets: int, x_values=None):
    """``large`` 模式：按像素桶**聚合**散点/柱状数据。

    与逐桶保留极值的 :func:`bucket_sample` 不同，本函数把百万级图元压成
    「每像素桶一个图元」——散点与柱状在百万点量级下逐点绘制既无意义
    （远超屏幕可分辨能力）又不可行，聚合后每桶输出:

    ``{"value": 桶内均值, "min": 桶内最小值, "max": 桶内最大值,
       "count": 桶内点数, "x": 代表 x}``

    其中 ``x`` 取该桶的**中点下标**（散点的 y 为聚合值、x 为轴位置，
    故用中点即可；这与折线不同——折线必须保留极值点的原始 x 以维持形状）。

    返回 ``(buckets_list, True)``；未发生聚合时返回 ``(None, False)``。
    """
    try:
        n = len(values)
    except TypeError:
        return None, False
    bounds = _bucket_bounds(n, buckets)
    if bounds is None:
        return None, False
    if _np is not None:
        v = values.raw if isinstance(values, NumericBuffer) else values
        x = None
        if x_values is not None:
            x = x_values.raw if isinstance(x_values, NumericBuffer) else x_values
        try:
            v = _np.asarray(v, dtype=_np.float64)
            if v.ndim != 1:
                return None, False
            if x is not None:
                x = _np.asarray(x, dtype=_np.float64)
        except (TypeError, ValueError):
            return None, False
        out = []
        for s, e in bounds:
            if e <= s:
                continue
            seg = v[s:e]
            mid = (s + e - 1) // 2
            out.append({
                "value": float(seg.mean()),
                "min": float(seg.min()),
                "max": float(seg.max()),
                "count": int(e - s),
                "index": mid,
                "x": float(x[mid]) if x is not None else mid,
            })
        return (out, True) if out else (None, False)
    # 纯 Python 回退
    out = []
    for s, e in bounds:
        if e <= s:
            continue
        if isinstance(values[s], (list, tuple, dict)):
            return None, False
        lo = hi = values[s]
        total = 0.0
        for j in range(s, e):
            val = values[j]
            if isinstance(val, (list, tuple, dict)):
                return None, False
            total += val
            if val < lo:
                lo = val
            if val > hi:
                hi = val
        mid = (s + e - 1) // 2
        out.append({
            "value": total / (e - s), "min": lo, "max": hi,
            "count": e - s,
            "index": mid,
            "x": (x_values[mid] if x_values is not None else mid),
        })
    return (out, True) if out else (None, False)


def _sample_kind(obj) -> str:
    """抽样判别数据承载形态：``scalar`` 可采样，其余不采样。

    抽样**必须覆盖首尾**：只按固定步长从前向后抽样时，形如
    ``[数值×300] + [None×300] + [字典×300]`` 的混合数据会被误判为纯数值
    （抽样点全落在前段），随后在 ``asarray`` 处抛异常。前后各抽一段并覆盖
    尾部即可识别这类结构。
    """
    if _np is not None and isinstance(obj, _np.ndarray):
        if obj.ndim == 2 and obj.shape[1] >= 2:
            return "pair"
        return "scalar" if obj.ndim == 1 else "other"
    if isinstance(obj, NumericBuffer):
        return "scalar"
    if not isinstance(obj, (list, tuple)):
        return "other"
    n = len(obj)
    if n == 0:
        return "other"
    # 抽样下标：前 24 个 + 等距 16 个 + 后 24 个，保证尾部结构可见
    idxs = set(range(min(24, n)))
    step = max(1, n // 16)
    idxs.update(range(0, n, step))
    idxs.update(range(max(0, n - 24), n))
    seen_scalar = False
    for i in sorted(idxs):
        v = obj[i]
        if v is None:
            continue
        if isinstance(v, bool):
            return "other"
        # 用 numbers.Real 而非 (int, float)：numpy 标量（np.float64 等）
        # 不是 Python float 的子类，只认原生类型会把数值数据误判为不可采样，
        # 表现为「明明是大数组却完全不降采样」。
        if isinstance(v, numbers.Real):
            seen_scalar = True
            continue
        if isinstance(v, (list, tuple)) and len(v) >= 2:
            return "pair"
        return "other"
    # 注意：必须在这里显式判定，不能依赖循环自然结束后的 return——
    # 那样会落到函数末尾的 "other"，使数值序列永远判不出 scalar、
    # 采样形同未接入（此缺陷曾实际发生并被本节测试捕获）。
    return "scalar" if seen_scalar else "other"


def _sample_columns(data):
    """分离可采样的横纵坐标，标量序列用原始下标作横坐标。"""
    kind = _sample_kind(data)
    if kind == "scalar":
        return None, data
    if kind != "pair":
        return None, None
    try:
        if _np is not None:
            arr = _np.asarray(data, dtype=_np.float64)
            if arr.ndim != 2 or arr.shape[1] < 2:
                return None, None
            return arr[:, 0], arr[:, 1]
        return [item[0] for item in data], [float(item[1]) for item in data]
    except (TypeError, ValueError, IndexError):
        return None, None


def sample_entries(data, threshold: int, buckets: int = None,
                   x_of_index=None, x_values=None):
    """按数据承载形态选择采样路径。

    参数:
        data: 系列数据。
        threshold: **判定阈值**——点数不超过它时一律不采样（保真承诺）。
        buckets: **产出桶数**，默认与 ``threshold`` 相同；调用方应传入
                 ``bucket_count(视口像素宽)`` 以获得逐像素列对齐的桶边界。
        x_of_index: 可调用对象，把下标映射为 x（缺省用下标本身）。
        x_values: 已解析好的 x 序列（与 ``data`` 等长）。数值 x 轴下渲染器
                 需要传真实 x 坐标，此时用本参数直传；**不要**误用
                 ``x_of_index`` 传序列——那会在内部被当函数调用并抛
                 ``'list' object is not callable``。

    返回 ``(entries, sampled)``：``entries`` 为 ``[(x, y), ...]`` 或 ``None``
    （``None`` 表示未采样，调用方应走原始逐点路径）；``sampled`` 为是否发生
    了降采样。

    仅 ``scalar``（数值序列）与 ``pair``（``[x, y]`` 数值对序列）会采样；
    ``other``（字典项、含 None 混合、缺 y 等）一律不采样。
    """
    if x_values is not None and x_of_index is not None:
        raise ValueError("sample_entries: x_values 与 x_of_index 不可同时传入")
    try:
        n = len(data)
    except TypeError:
        return None, False
    if n <= threshold or threshold < 2:
        return None, False
    if buckets is None:
        buckets = threshold

    xs, ys = _sample_columns(data)
    if ys is None:
        return None, False
    if xs is None:
        xs = [x_of_index(i) for i in range(n)] if x_of_index is not None else x_values
    entries, _ = bucket_sample(ys, buckets, xs)
    return entries, entries is not None
