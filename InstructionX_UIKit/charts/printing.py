# -*- coding: utf-8 -*-
"""二维图表导出。独立排版，不调整屏幕窗口和实时会话。"""

import json
from math import isfinite
from numbers import Integral, Real

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from ..theme import T
from .axes import GridCoord
from .core import ChartWidget


class _PrintView(ChartWidget):
    """仅在同步绘制期间存在，不把导出窗口显示到桌面。"""

    _print_view = True

    def devicePixelRatioF(self):
        return getattr(self, "_ratio", 1.)

    def prepare(self, original, size, ratio):
        self._ratio = ratio
        self.on_ui_deactivated()
        self.setAttribute(Qt.WA_DontShowOnScreen)
        self.setFixedSize(size)
        self._series_state = original._series_state.copy()
        self._interaction.selected = original._interaction.selected.copy()
        self._timeline_index = getattr(original, "_timeline_index", 0)
        self._timeline_playing = getattr(original, "_timeline_playing", None)
        hook = getattr(original, "_section_overlay", None)
        if hook is not None:
            self._section_overlay = hook
        # 同线程内同步排版。按引用读取已验证数据，不在导出时再拷贝一份全量数组。
        self._option = dict(original._option, animation=False)
        self._rebuild()
        self.anim._finish_silently()
        for source, dest in zip(original._series, self._series):
            dest.visible = source.visible
            from .extensions import direct, transfer_state
            if direct(source) and type(source) is type(dest):
                transfer_state(source,dest,{})
            for attr in ("current_path", "_domain", "_domain_view", "threshold", "active",
                         "_cell_domain", "_scatter_domain", "_colors_by_name", "_phase"):
                if hasattr(source, attr):
                    setattr(dest, attr, getattr(source, attr))
        for old, new in zip(original._components, self._components):
            if getattr(old, "option_key", None) == "dataZoom":
                new.start, new.end = old.start, old.end
        for old, new in zip(original._coords, self._coords):
            if isinstance(old, GridCoord):
                new._stream_y_range = old._stream_y_range
        self._links.bounds = original._links.bounds
        self._refresh_axes_extent()
        self._layout_all(force=True)


def _size(value, fallback):
    if value is None:
        return QSize(fallback)
    if isinstance(value, QSize):
        result = QSize(value)
    elif (isinstance(value, (tuple,list)) and len(value)==2 and
          all(isinstance(x, Integral) and not isinstance(x,bool) for x in value)):
        result = QSize(*map(int, value))
    else:
        raise TypeError("size 需要 QSize 或逻辑宽高整数对")
    if result.width()<1 or result.height()<1:
        raise ValueError("导出宽高必须为正数")
    return result


def render(chart, size=None, dpr=None, background=None):
    logical = _size(size, chart.size())
    ratio = chart.devicePixelRatioF() if dpr is None else dpr
    if not isinstance(ratio, Real) or isinstance(ratio, bool) or not isfinite(ratio) or ratio<=0:
        raise ValueError("dpr 需要有限正数")
    if max(logical.width(),logical.height()) > 32767 or max(logical.width(),logical.height())*ratio>32767:
        raise ValueError("目标边长超过绘制设备上限")
    physical = logical * float(ratio)
    if physical.isEmpty() or physical.width()*physical.height()>67108864:
        raise ValueError("目标图像为空或超过 64 兆像素")
    bg = QColor(T("color.bg.base") if background is None else background)
    if not bg.isValid():
        raise ValueError("background 需要有效颜色")
    image = QImage(physical, QImage.Format_ARGB32_Premultiplied)
    if image.isNull():
        raise MemoryError("图表导出图像分配失败")
    image.setDevicePixelRatio(float(ratio))
    image.fill(bg)
    # 仅作为原窗口的非显示子控件。同步释放，循环导出不会堆积待删除的绘图设备。
    from shiboken6 import delete
    stage = _PrintView(chart)
    try:
        stage.prepare(chart, logical, ratio)
        if stage.overload_limited():
            raise ValueError("图表超出安全几何容量，无法完整导出")
        painter = QPainter(image)
        try:
            stage._paint_static_prefix(painter)
            stage._paint_dynamic(painter)
        finally:
            painter.end()
        ranges = []
        for c in stage._coords:
            if isinstance(c, GridCoord):
                from .links import _window
                ranges.append(dict(x=_window(c),y=(c.y_axis.vmin,c.y_axis.vmax)))
        metadata = dict(ranges=json.dumps(ranges, default=float),
                        dataRevisions=json.dumps(chart._frames.display_versions()),
                        retainedSources=json.dumps(chart.data_status()["retainedSources"]),
                        sourceGeneration=str(chart._frames.display_generation()),
                        optionVersion=str(chart._opt_version), backend="software-reference",
                        dpr=str(float(ratio)))
        for key, value in metadata.items():
            image.setText(key, value)
        return image
    finally:
        stage.close()
        delete(stage)
