# -*- coding: utf-8 -*-
"""按需读取当前图表快照。表格关闭或图表销毁时不留订阅。"""

from bisect import bisect_right
from weakref import ref

import numpy as np
from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex
from PySide6.QtWidgets import QTableView, QHeaderView
from shiboken6 import isValid

from ..i18n import tr, watch
from .field_data import Field
from .readout import render, settings


def _label(value):
    if isinstance(value, dict):
        return "   ".join(f"{key} = {_label(v)}" for key, v in value.items())
    if isinstance(value, (np.ndarray, list, tuple)):
        return ", ".join(map(str, value))
    return str(value)


def _matrix(item, renderer):
    from .extensions import direct
    if not direct(renderer) or item["selection"] != "raw":
        return None
    data = item["data"]
    if data is None or not len(data):
        return None
    if item["type"] == "spectrogram":
        from .series_spectrum import Spectrum
        return Spectrum.read(dict(renderer.opt, data=data))
    if item["type"] == "streamline" and "fieldRef" in renderer.opt:
        return Field.read(data, 2)
    if item["type"] in ("scalarField","contour","vectorField","tensorField"):
        if item["type"] in ("scalarField","contour") or (
                isinstance(data,dict) and "stations" not in data or getattr(data,"ndim",0)==3):
            return Field.read(data, getattr(renderer,"components",1))
    return None


def _entry(item, i, config):
    data = item.get("data")
    field = item["_matrix"]
    if field is not None:
        row, col = divmod(i, field.valid.shape[1])
        if isinstance(field, Field):
            x, y = field.source(col, row)
            coords = field.world(field.x[x], field.y[y])
        else:
            x, y = col, row
            coords = field.t[row], field.f[col]
        value = field.values[y,x] if field.valid[y,x] else None
        return _label((row,col)), _label(coords), render(value, config)
    if isinstance(data, dict):
        name = item["_keys"][i]
        return "", str(name), _label(data[name])
    if data is None:
        return "", "", _label({k:v for k,v in item.items() if k in ("count","validCount","minimum","maximum")})
    ids = item.get("sourceIndices")
    source = ids[i] if ids is not None else i
    row = data[i]
    if item["selection"] == "sampleCenters":
        return _label(source), _label(item["coordinates"][i]), render(row if item["valid"][i] else None, config)
    offset = item["sourceOffset"]
    if item["selection"] == "buckets":
        source = row.get("sourceIndices", [])
        label = row.get("bounds", row.get("axial", row.get("timeRange", "")))
        return _label([int(j)+offset for j in source]), _label(label), _label({
            k: v for k, v in row.items() if k not in ("sourceIndices", "index", "dataIndex")})
    name = row.get("name", row.get("id")) if isinstance(row, dict) else None
    value = row.get("value", row) if isinstance(row, dict) else row
    if isinstance(value, dict):
        return str(source+offset), str(name if name is not None else ""), _label(value)
    kind = item["type"]
    interval = kind in ("rangeArea","rangeBar")
    if kind in ("line","scatter","effectScatter","bar","heatmap","rangeArea","rangeBar",
                "errorBar","vectorField") and isinstance(value,(list,tuple,np.ndarray)) and len(value)>=2:
        if kind in ("heatmap","vectorField") and len(value)>=3:
            name, value = value[:2], value[2:]
        else:
            name, value = value[0], value[1:]
    if name is None:
        labels = item["_categories"]
        name = labels[source] if source < len(labels) else source+offset
    return str(source+offset), _label(name), render(value, config, interval)


class _Rows(QAbstractTableModel):
    def __init__(self, table):
        super().__init__(table)
        self.ends = []
        self.groups = []
        self.snapshot = None

    def load(self, chart, scope, series):
        snap = chart.export_data(scope, series=series)
        renderers = {r._series_index:r for r in chart.series_renderers}
        groups, ends = [], []
        for item in snap["series"]:
            r = renderers[item["seriesIndex"]]
            data = item.get("data")
            matrix = item["_matrix"] = _matrix(item, r)
            if isinstance(data, dict):
                item["_keys"] = tuple(data)
            coord = chart.coord_for(r.opt)
            axis = getattr(coord, "y_axis" if getattr(coord, "_horizontal_bars", False) else "x_axis", None)
            item["_categories"] = tuple(getattr(axis, "_all_categories", ()))
            groups.append((item, dict(settings(chart, r, {}), _source=True)))
            count = matrix.valid.size if matrix is not None else (1 if data is None else len(data))
            ends.append((ends[-1] if ends else 0) + count)
        self.replace(groups, ends, (snap["generation"], snap["lastFrame"]))

    def replace(self, groups, ends, snapshot):
        if ends and ends[-1] > 2**31 - 1:
            raise ValueError("数据量超出 Qt 行数上限，请按系列分表")
        self.beginResetModel()
        self.groups, self.ends = groups, ends
        self.snapshot = snapshot
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return self.ends[-1] if self.ends and not parent.isValid() else 0

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else 4

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or role not in (Qt.DisplayRole, Qt.AccessibleTextRole, Qt.ToolTipRole):
            return None
        group = bisect_right(self.ends, index.row())
        item, config = self.groups[group]
        row = index.row() - (self.ends[group-1] if group else 0)
        if index.column() == 0:
            return self._series_label(item)
        return self._entry(item, row, config)[index.column()-1]

    _entry = staticmethod(_entry)

    def _series_label(self, item):
        return item["name"]

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role in (Qt.DisplayRole, Qt.AccessibleTextRole):
            titles = self.parent().headers
            return titles[section] if 0 <= section < len(titles) else None
        return super().headerData(section, orientation, role)


class DataTable(QTableView):
    """图表数据的独立只读视图。refresh 获取新版本，不在绘制循环复制数据。"""

    def __init__(self, chart, parent, scope, series, headers):
        if headers is not None and (not isinstance(headers,(list,tuple)) or len(headers)!=4
                                    or not all(isinstance(s,str) for s in headers)):
            raise ValueError("headers 需要四个字符串")
        super().__init__(parent)
        self._chart = ref(chart)
        self._scope, self._series = scope, series
        self._titles = tuple(headers) if headers else ()
        self._name = self._caption(chart)
        self.headers = ()
        self.setModel(self._model_type(self))
        self.setEditTriggers(QTableView.NoEditTriggers)
        self.setSelectionBehavior(QTableView.SelectRows)
        self.setTextElideMode(Qt.ElideRight)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.horizontalHeader().setStretchLastSection(True)
        self._retranslate()
        watch(self)
        self.refresh()

    _model_type = _Rows

    @staticmethod
    def _caption(chart):
        return chart.title.text

    def _retranslate(self):
        self.headers = self._titles or (tr(self,"chart.table_series"), tr(self,"chart.table_index"),
                                         tr(self,"chart.table_position"), tr(self,"chart.table_value"))
        self.setAccessibleName(self._name or tr(self, "chart.table"))
        self.model().headerDataChanged.emit(Qt.Horizontal, 0, 3)

    def refresh(self):
        chart = self._chart()
        if chart is None or not isValid(chart):
            return False
        self.model().load(chart, self._scope, self._series)
        self._name = self._caption(chart)
        self.setAccessibleName(self._name or tr(self, "chart.table"))
        return True
