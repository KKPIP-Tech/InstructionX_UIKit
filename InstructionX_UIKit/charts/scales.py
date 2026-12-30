# -*- coding: utf-8 -*-
"""直角坐标的扩展量纲。数据与公共接口始终使用原始数值或 UTC 毫秒。"""

from math import ceil, floor, isfinite
from numbers import Real

from PySide6.QtCore import QDateTime, QRectF, QTimeZone

from .axes import (AxisModel, _LogFrequency, _financial_extent, _lines_extent,
                   _series_extent, format_value)
from .data import _data_sequence


def kind(spec):
    value = spec.get("type") if isinstance(spec, dict) else None
    return value if value in ("time", "log") else None


def extended(option):
    return any(kind(spec) for key in ("xAxis", "yAxis")
               for spec in (option[key] if isinstance(option.get(key), list) else (option.get(key),)))


def _zone(spec):
    name = spec.get("timeZone", "UTC")
    if not isinstance(name, str) or not name:
        raise ValueError("timeZone 需要时区标识")
    zone = QTimeZone(name.encode("utf8"))
    if not zone.isValid():
        raise ValueError(f"timeZone 无效 {name!r}")
    return zone


class TimeAxis(AxisModel):
    """刻度按时间间隔生成，夏令时回拨产生相同文字时补 UTC 偏移。"""

    temporal = True

    def __init__(self, spec):
        super().__init__(dict(spec, type="value"))
        self.zone = _zone(spec)
        self.pattern = spec.get("timeFormat")
        self._repeat = set()

    def set_extent(self, data_min=None, data_max=None, segments=5):
        lo = self.min if self.min is not None else data_min
        hi = self.max if self.max is not None else data_max
        if lo is None:
            lo = hi-1000 if hi is not None else 0
        if hi is None:
            hi = lo+1000
        if hi <= lo:
            if self.max is not None:
                lo = hi-1000
            else:
                hi = lo+1000
        self.vmin, self.vmax = float(lo), float(hi)

    def ticks(self):
        steps = (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 15000,
                 30000, 60000, 120000, 300000, 600000, 900000, 1800000, 3600000,
                 7200000, 10800000, 21600000, 43200000, 86400000, 172800000, 604800000)
        span = self.vmax - self.vmin
        if span <= 0:
            return []
        step = next((x for x in steps if x >= span/6), None)
        if step is None:
            ticks = self._calendar(span)
        else:
            offset = self._stamp(self.vmin).offsetFromUtc()*1000 if step >= 3600000 else 0
            first = ceil((self.vmin+offset)/step)*step-offset
            ticks = list(range(first, floor(self.vmax)+1, step))
        if not ticks:
            ticks = [self.vmin, self.vmax]
        self._repeat.clear()
        strings = [self.label(v) for v in ticks]
        if not self.pattern:
            self._repeat = {s for s in strings if strings.count(s)>1}
        return ticks

    def _stamp(self, value):
        return QDateTime.fromMSecsSinceEpoch(round(value), self.zone)

    def _calendar(self, span):
        months = span / 2629746000
        step = next((s for s in (1, 2, 3, 6, 12, 24, 60, 120, 240, 600) if s >= months/6),
                    1200*ceil(months/7200))
        start = self._stamp(self.vmin).date()
        start = start.addDays(1-start.day())
        start = start.addMonths(-((start.month()-1+start.year()*12) % step))
        ticks = []
        for i in range(10):
            stamp = start.addMonths(step*i).startOfDay(self.zone)
            if stamp.isValid():
                value = stamp.toMSecsSinceEpoch()
                if self.vmin <= value <= self.vmax:
                    ticks.append(value)
        return ticks

    def label(self, value):
        span = self.vmax-self.vmin
        pattern = self.pattern or ("HH:mm:ss.zzz" if span < 6000 else
                                   "HH:mm:ss" if span < 360000 else
                                   "HH:mm" if span < 86400000 else
                                   "MM-dd HH:mm" if span <= 4*86400000 else
                                   "yyyy-MM-dd" if span < 2678400000*3 else
                                   "yyyy-MM" if span < 31557600000*5 else "yyyy")
        stamp = self._stamp(value)
        label = stamp.toString(pattern)
        if label in self._repeat:
            label += " " + stamp.toString("ttt")
        return label


class LogAxis(_LogFrequency):
    """十进对数位置。量程由有限正数推断，端点可由调用方锁定。"""

    def __init__(self, spec):
        super().__init__(dict(spec, type="value"))

    def set_extent(self, data_min=None, data_max=None, segments=5):
        lo = self.min if self.min is not None else data_min
        hi = self.max if self.max is not None else data_max
        if lo is None or lo <= 0:
            lo = hi/10 if hi is not None and hi > 0 else 1.
        if hi is None or hi <= lo:
            if self.max is not None:
                lo = hi/10
            else:
                hi = lo*10
        self.vmin, self.vmax = float(lo), float(hi)

    def label(self, value):
        return f"{value:.6g}"


def make_axis(option, key, default_type):
    spec = dict(option.get(key) or {})
    if kind(spec) == "time":
        return TimeAxis(spec)
    if kind(spec) == "log":
        return LogAxis(spec)
    if key == "xAxis" and spec.get("scale") == "log" and option.get("chartStyle"):
        return _LogFrequency(spec)
    return AxisModel(spec, default_type)


def label(axis, value):
    return axis.label(value) if hasattr(axis, "label") else format_value(value)


def tick_layout(coord, fm):
    """共用横轴文字边界，时间和对数轴跳过发生重叠的文字，保留网格线。"""
    axis, plot = coord.x_axis, coord.plot
    boundary = coord.rect.left()
    for value in axis.ticks():
        px = axis.map(value, plot.left(), plot.right())
        text = label(axis, value)
        rect = QRectF(px - 40, plot.bottom() + 4, 80, fm.height())
        if hasattr(axis, "label"):
            width = min(coord.rect.width(), fm.horizontalAdvance(text) + 6)
            x = min(max(coord.rect.left(), px-width*.5), coord.rect.right()-width)
            rect.setX(x)
            rect.setWidth(width)
            if x < boundary:
                text = None
            else:
                boundary = x+width+6
        yield px, rect, text


def _limits(item, key):
    from .extensions import adapter
    kind_name = item.get("type", "line")
    data = item.get("data")
    cls = adapter(item)
    if cls is not None and hasattr(cls, "bounds"):
        return _series_extent(cls.bounds(item), key)
    if kind_name == "lines":
        return _lines_extent(data, key)
    if kind_name in ("candlestick", "boxplot"):
        return _financial_extent(data, 4 if kind_name == "candlestick" else 5) if key == "y" else None
    return _series_extent(data, key)


def validate(option):
    """仅校验明确选择扩展坐标的直角系列，不解释第三方注册项。"""
    from .core import _needs_grid_coord
    from .extensions import native, adapter
    for key in ("x", "y"):
        name = key + "Axis"
        spec = option.get(name)
        scale = kind(spec)
        if not scale:
            continue
        def check(v, path):
            if not isinstance(v, Real) or isinstance(v, bool) or not isfinite(v):
                raise ValueError(f"{path} 需要有限数")
            if scale == "log" and v <= 0:
                raise ValueError(f"{path} 对数轴只接受正值")
            if scale == "time" and abs(v) > 8640000000000000:
                raise ValueError(f"{path} 超出 UTC 毫秒时间范围")
        if scale == "time":
            try:
                _zone(spec)
            except ValueError as exc:
                raise ValueError(f"{name}.{exc}") from exc
            if "timeFormat" in spec and (not isinstance(spec["timeFormat"], str) or not spec["timeFormat"]):
                raise ValueError(f"{name}.timeFormat 需要非空 Qt 时间格式")
        lo, hi = spec.get("min"), spec.get("max")
        if lo is not None:
            check(lo, name + ".min")
        if hi is not None:
            check(hi, name + ".max")
        if lo is not None and hi is not None and hi <= lo:
            raise ValueError(f"{name}.max 必须大于 min")
        for i, item in enumerate(option.get("series") or ()):
            if (not isinstance(item, dict) or not _needs_grid_coord([item])
                    or not (native(item.get("type", "line")) or adapter(item))):
                continue
            path = f"series[{i}].data.{key}"
            ext = _limits(item, key)
            if key=="y" and item.get("type")=="boxplot" and option.get("chartStyle") and native("boxplot"):
                from .boxes import extent
                outliers = extent(item.get("data",[]))
                if outliers is not None:
                    for v in outliers:
                        check(v,path+".outliers")
            if ext is not None:
                for v in ext:
                    check(v, path)
            elif scale == "log" and key == "x" and len(_data_sequence(item.get("data"))):
                raise ValueError(f"{path} 对数横轴需要显式正坐标")
            for group in ("markPoint", "markLine", "markArea"):
                config = item.get(group)
                if not isinstance(config, dict):
                    continue
                for j, record in enumerate(config.get("data") or ()):
                    for rec in record if isinstance(record, (tuple, list)) else [record]:
                        if not isinstance(rec, dict):
                            continue
                        coord = rec.get("coord")
                        index = 0 if key=="x" else 1
                        if name in rec:
                            check(rec[name], f"series[{i}].{group}.data[{j}].{name}")
                        elif isinstance(coord, (list, tuple)) and len(coord)>index:
                            check(coord[index], f"series[{i}].{group}.data[{j}].coord")
