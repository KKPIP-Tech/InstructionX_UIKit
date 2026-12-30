# -*- coding: utf-8 -*-
"""InstructionX_UIKit.charts 支持直接 Canvas 与 QRhi，保留 QPainter 参考绘制。

包级导出：``ChartWidget`` / ``register_series`` / ``register_component`` /
注册表 / 协议基类 / 坐标系 / 内置组件。

``series_cartesian`` / ``series_hierarchy`` / ``components`` / ``interact``
在导入时注册各自的内置类型。子模块不可用时保留核心渲染器并记录一次诊断。
"""

from .core import (
    CHART_OPTION_SCHEMA_VERSION,
    COMPONENT_REGISTRY,
    SERIES_REGISTRY,
    ChartAnimation,
    ChartWidget,
    Legend,
    SeriesRenderer,
    SimpleLineSeriesRenderer,
    Title,
    Tooltip,
    default_palette,
    format_value,
    nice_ticks,
    parse_data_point,
    register_component,
    register_series,
)
from .model import ChartOptionModel
from .axes import (
    AxisModel,
    CalendarCoord,
    Coord,
    GridCoord,
    PolarCoord,
    SingleAxisCoord,
    chart_font,
)

__all__ = [
    "CHART_OPTION_SCHEMA_VERSION",
    "ChartOptionModel",
    "ChartWidget",
    "ChartAnimation",
    "SeriesRenderer",
    "Coord",
    "Title",
    "Legend",
    "Tooltip",
    "AxisModel",
    "GridCoord",
    "PolarCoord",
    "SingleAxisCoord",
    "CalendarCoord",
    "SERIES_REGISTRY",
    "COMPONENT_REGISTRY",
    "register_series",
    "register_component",
    "default_palette",
    "nice_ticks",
    "format_value",
    "parse_data_point",
    "chart_font",
    "SimpleLineSeriesRenderer",
]

# ---------------------------------------------------------------------------
# 子模块导入时完成注册，保留既有覆盖顺序。
# ---------------------------------------------------------------------------

import importlib as _importlib

from ._utils import warn_once

for _mod in ("series_cartesian", "series_hierarchy", "components", "interact",
             "series_interval", "series_field", "series_flow", "series_distribution",
             "series_spectrum",
             "series_volume",
             "series_quality",
             "series_events",
             "series_density",
             "series_hex",
             "series_horizon",
             "series_chord",
             "series_capacity",
             "series_swarm",
             "series_sets",
             "series_renko",
             "series_gantt",
             "series_dendrogram",
             "series_tensor",
             "series_particle",
             "template_layers",
             "template_path",
             "quotes",
             "parallel",
             "river",
             "shares",
             "meter",
             "compare",
             "sun",
             "mosaic",
             "branch_tree",
             "ribbon",
             "directed",
             "capacity",
             "projections"):
    try:
        _importlib.import_module(f"{__name__}.{_mod}")
    except Exception as _exc:  # noqa: BLE001 —— 契约要求失败不影响 core
        warn_once(f"import:{_mod}",
                  f"charts 子模块导入失败 {_mod}: {_exc!r}")
del _importlib, _mod

# 在宿主有机会覆盖注册前按类身份记录原生适配器，不按名字猜测。
from .extensions import capture_adapters as _capture_adapters
_capture_adapters()
del _capture_adapters
