# -*- coding: utf-8 -*-
"""按渲染器真实类型选择可选适配器。插件覆盖注册后不会误走内置实现。"""

from __future__ import annotations

from .core import SERIES_REGISTRY, SeriesRenderer, register_series
from .primitives import Geometry


_TYPES = {}
_NATIVE = {}
_MODES = {}


def capture_adapters():
    """只收录 UIKit 自身的渲染类，不向外暴露可修改的注册表。"""
    for name, cls in SERIES_REGISTRY.items():
        if cls.__module__ in {__package__ + "." + mod for mod in
                             ("series_cartesian", "series_hierarchy", "components")}:
            _NATIVE.setdefault(name, cls)


def native(kind):
    return isinstance(kind, str) and kind in _NATIVE and _NATIVE[kind] is SERIES_REGISTRY.get(kind)


def capabilities(view):
    from .styles import PRESETS
    from .core import COMPONENT_REGISTRY
    viewport = view._viewport
    active = getattr(viewport, "active_backend", lambda: "")() == "canvas-widget"
    ready = active and viewport.isVisible() and viewport.rhi() is not None
    registered = tuple(sorted(SERIES_REGISTRY))
    supported = tuple(k for k in registered if SERIES_REGISTRY[k] is _NATIVE.get(k)
                      or SERIES_REGISTRY[k] is _TYPES.get(k))
    return {
        "schemaVersions": (1,), "presets": PRESETS, "series": registered,
        "components": tuple(sorted(COMPONENT_REGISTRY)),
        "directCanvas": supported, "canvasActive": bool(ready),
        "backend": type(viewport).__name__,
        "graphicsApi": viewport.rhi_api() if ready else None,
        "fallbackReason": getattr(view, "_backend_fallback_reason", ""),
        "options": ("set_series_data", "append_series_data", "patch_series_data",
                    "submit_frame", "patch_frame", "update_series", "data_channel", "set_view_range", "set_cursor",
                    "export_image", "save_png", "export_data", "create_data_table", "focused_item",
                    "set_brush_range", "set_series_selected", "is_series_selected",
                    "parallel_axes", "set_parallel_axes","drill_to"),
    }


def builtin(name):
    def add(cls):
        _TYPES[name] = cls
        register_series(name, cls)
        return cls
    return add


def mode(base, key):
    """只在宿主显式指定组合的几何变体时启用，不注册新的系列名。"""
    def add(cls):
        _MODES[base, key] = cls
        return cls
    return add


def adapter(option):
    key = option.get("type")
    variant = option.get("chartMode")
    if isinstance(variant, str) and native(key):
        return _MODES.get((key, variant))
    cls = _TYPES.get(key) if isinstance(key, str) else None
    return cls if cls is not None and SERIES_REGISTRY.get(key) is cls else None


def direct(renderer):
    return type(renderer) is adapter(renderer.opt)


def preview(option, patch):
    """只复制有改动的字典路径，列表和数组只读引用。校验与实际递归更新看到同一配置。"""
    candidate = dict(option)
    for key, value in patch.items():
        previous = candidate.get(key)
        candidate[key] = (preview(previous, value) if isinstance(value, dict) and isinstance(previous, dict)
                          else value)
    return candidate


def validate(option):
    """检查已安装的新系列，旧类型与宿主扩展的未知字段继续透传。"""
    if "dataset" in option:
        from .dataset import bind
        option, _ = bind(option)
    from .panels import Panels, indexed
    from .readout import validate as validate_readout
    validate_readout(option.get("tooltip"), "tooltip")
    if indexed(option):
        Panels(option).validate()
        return
    series = option.get("series")
    from .scales import extended
    if not isinstance(series, (list, tuple)):
        if extended(option):
            from .scales import validate as validate_scales
            validate_scales(dict(option, series=[]))
        return
    from . import styles
    mode = styles.preset(option)
    grid = option.get("grid")
    if mode and isinstance(grid,dict) and "aspect" in grid:
        from math import isfinite
        if not isfinite(grid["aspect"]) or grid["aspect"]<=0:
            raise ValueError("grid.aspect 需要有限正数")
    axis = option.get("xAxis")
    if mode and isinstance(axis, dict) and axis.get("scale") == "log":
        from math import isfinite
        lo, hi = axis.get("min"), axis.get("max")
        if (axis.get("type", "value") != "value" or lo is None or hi is None or
                not 0 < lo < hi or not isfinite(hi)):
            raise ValueError("xAxis.scale 对数频率需要明确的正 min、max")
    if any(isinstance(s, dict) and s.get("alignedField") for s in series):
        from .series_field import validate_alignment
        validate_alignment(series, adapter)
    for index, item in enumerate(series):
        if not isinstance(item, dict):
            continue
        cls = adapter(item)
        if cls is not None or native(item.get("type","line")):
            validate_readout(item, f"series[{index}]")
        if cls is not None or mode and native(item.get("type", "line")):
            styles.validate(item, f"series[{index}]")
        if mode and item.get("progressFrame") is True and item.get("type")=="pie" and native("pie"):
            from .templates import check_progress
            try:
                check_progress(item)
            except (TypeError,ValueError,KeyError) as exc:
                raise ValueError(f"series[{index}].pie {exc}") from exc
        if (item.get("relationFrame") is True and item.get("type") in ("sankey","graph")
                and native(item["type"])):
            from .relation_data import relation
            try:
                relation(item)
            except (ValueError,TypeError) as exc:
                raise type(exc)(f"series[{index}].{item['type']} {exc}") from exc
        if cls is not None:
            try:
                cls.validate(item, option)
            except (ValueError, TypeError) as exc:
                raise type(exc)(f"series[{index}].{item['type']} {exc}") from exc
    if extended(option):
        from .scales import validate as validate_scales
        validate_scales(option)


def extent_series(series):
    """仅替换量程计算所见的输入，不改变原始记录、索引或图层顺序。"""
    result = []
    for item in series:
        cls = adapter(item)
        if cls is not None and cls.grid and hasattr(cls, "bounds"):
            if hasattr(cls,"extent_and_count"):
                bounds,count = cls.extent_and_count(item)
            else:
                bounds = cls.bounds(item)
                count = cls.category_count(item) if hasattr(cls,"category_count") else len(bounds)
            result.append({"type": "line", "data": bounds, "_extentCount": count,
                           "coordinateSystem": item.get("coordinateSystem")})
        else:
            result.append(item)
    return result


class Layer(SeriesRenderer):
    """派生类型只计算一次屏幕几何。动画帧可用同一接口生成过渡形状。"""

    grid = True

    def __init__(self, chart, opt):
        super().__init__(chart, opt)
        self._geometry = Geometry(chart.rect())
        self._geometry_version = 0
        self._hits = []

    def layout(self, rect):
        self._coord = self.chart.coord_for(self.opt)
        plot = self._coord.plot if self.grid and self._coord is not None else rect
        self._hits = []
        self._geometry = Geometry(plot)
        self._geometry_version += 1
        if not plot.isEmpty():
            self.build(self._geometry)

    def geometry(self, progress):
        return self._geometry

    def paint(self, p, anim_t):
        self.geometry(anim_t).reference(p)

    _point_hits = False

    def hit_test(self, pos):
        if not self._geometry.plot.contains(pos):
            return None
        best, distance = None, float("inf")
        for shape, info in reversed(self._hits):
            if not shape.contains(pos):
                continue
            if not self._point_hits:
                return dict(info)
            from .links import point_distance
            delta = point_distance(pos, info)
            if delta < distance:
                best, distance = info, delta
                if not delta:
                    break
        return dict(best) if best is not None else None

    def hit(self, shape, index, value, pos, **fields):
        self._hits.append((shape, dict(series=self.name, dataIndex=index, index=index,
                                       value=value, pos=pos, **fields)))


class TrailLayer(Layer):
    """流线和粒子以实际轨迹段的距离排序，跨系列也使用同一标准。"""

    def _trail_hit(self, pos):
        if not self._geometry.plot.contains(pos) or not len(self._hits):
            return None
        if hasattr(self._hits, "nearest"):
            return self._hits.nearest(pos)
        from ._utils import dist_point_segment
        best = None
        for (shape, info), (a, b) in zip(self._hits, self._segments):
            if shape.contains(pos):
                distance = dist_point_segment(pos, a, b)**2
                if not best or distance <= best[0]:
                    best = distance, dict(info)
        return best

    def hit_test(self, pos):
        hit = self._trail_hit(pos)
        return hit[1] if hit else None


def transfer_state(source,dest,patch):
    """外观切换和导出只沿用渲染器声明的交互值。完整换表、类型变更不传递。"""
    from copy import deepcopy
    for attr,key in getattr(source,"view_state",()):
        if key not in patch and hasattr(source,attr):
            setattr(dest,attr,deepcopy(getattr(source,attr)))
