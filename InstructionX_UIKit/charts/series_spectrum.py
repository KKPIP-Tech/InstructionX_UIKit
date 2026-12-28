# -*- coding: utf-8 -*-
"""时频列的显示与反查。输入为宿主计算好的频谱，不在组件中做信号处理。"""

from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QRectF

from .extensions import Layer, builtin
from .field_data import finite_array, ordered, _cell_edges
from .intensity import Scale
from .series_field import FieldLayer, _axes, _empty


def edges(axis, step):
    if step is not None:
        if not np.isfinite(step) or step <= 0:
            raise ValueError("采样步距必须为正数")
        if len(axis) > 1 and np.any(np.diff(axis) < step*(1.-1e-7)):
            raise ValueError("样本间距小于采样步距")
        return axis-step*.5, axis+step*.5
    if len(axis) == 1:
        return axis-.5, axis+.5
    bounds = _cell_edges(axis)
    return bounds[:-1], bounds[1:]


@dataclass
class Spectrum:
    t: np.ndarray
    f: np.ndarray
    values: np.ndarray
    valid: np.ndarray
    times: tuple
    frequencies: tuple

    @classmethod
    def read(cls, opt):
        data = opt.get("data")
        if _empty(data):
            return None
        if isinstance(data, dict):
            t = data.get("time", data.get("t"))
            f = data.get("frequency", data.get("f", opt.get("frequency")))
            raw = data.get("values", data.get("A"))
        else:
            if len(data) == 0:
                return None
            rows = finite_array(data, "data", 2, allow_missing=True)
            t, f, raw = rows[:, 0], opt.get("frequency"), rows[:, 1:]
        a = finite_array(raw, "values", 2, allow_missing=True)
        t, f = ordered(t, "time"), ordered(f, "frequency")
        if a.shape != (len(t), len(f)) or not len(f):
            raise ValueError("频谱需要时间 × 频率的二维矩阵")
        if not len(t):
            return None
        valid = np.isfinite(a)
        if isinstance(data, dict) and "mask" in data:
            mask = np.asarray(data["mask"])
            if mask.shape != a.shape or mask.dtype.kind not in "biu":
                raise ValueError("mask 需与 values 一致")
            valid &= ~mask.astype(bool)
        return cls(t, f, a, valid, edges(t, opt.get("timeStep")), edges(f, opt.get("frequencyStep")))

    def bounds(self):
        return [[float(self.times[0][0]), float(self.frequencies[0][0])],
                [float(self.times[1][-1]), float(self.frequencies[1][-1])]]

    def probe(self, time, frequency):
        result = []
        for x, (low, high) in ((time, self.times), (frequency, self.frequencies)):
            i = int(np.searchsorted(low, x, side="right"))-1
            if i < 0 or not np.isfinite(x) or x > high[i] or (x == high[i] and i != len(low)-1):
                return None
            result.append(i)
        i, j = result
        if not self.valid[i, j]:
            return None
        return i, j

    @staticmethod
    def spans(domain,length,a,b):
        low,high = domain
        cuts = np.linspace(a,b,length+1)
        return (np.searchsorted(high,cuts[:-1],side="right"),
                np.searchsorted(low,cuts[1:],side="left"))

    def raster(self, nx, ny, bounds):
        """每个物理像素取相交采样单元的峰值；时间缺口保留透明。"""
        x0, y0, x1, y1 = bounds
        values = np.where(self.valid, self.values, -np.inf)
        for axis, length, domain, (a, b) in ((0, nx, self.times, (x0, x1)),
                                           (1, ny, self.frequencies, (y0, y1))):
            low = domain[0]
            first,last = self.spans(domain,length,a,b)
            hits = last > first
            ids = first.clip(0, len(low)-1)
            out = np.take(values, ids, axis=axis)
            view = np.moveaxis(out, axis, 0)
            view[~hits] = -np.inf
            original = np.moveaxis(values, axis, 0)
            for i in np.flatnonzero(last-first > 1):
                view[i] = original[first[i]:last[i]].max(axis=0)
            values = out
        return values.T[::-1]


@builtin("spectrogram")
class Spectrogram(Layer):
    supports_scale = True

    @staticmethod
    def validate(opt, option):
        from .core import default_palette
        s = Spectrum.read(opt)
        if s is not None:
            Scale(opt, s.values, s.valid, default_palette())

    @staticmethod
    def bounds(opt):
        s = Spectrum.read(opt)
        return [] if s is None else s.bounds()

    def build(self, geom):
        s = self._spectrum = Spectrum.read(self.opt)
        if s is None:
            return
        scale = Scale(self.opt, s.values, s.valid, self.chart.palette(), getattr(self, "_domain", None))
        if s.valid.any():
            self._domain = scale.domain
        (l, b), (r, t) = s.bounds()
        p = QRectF(self._coord.map_point(l, t), self._coord.map_point(r, b)).normalized()
        target = p.intersected(geom.plot)
        if target.isEmpty():
            return
        dpr = self.chart.devicePixelRatioF()
        nx, ny = max(1, round(target.width()*dpr)), max(1, round(target.height()*dpr))
        whole = (len(s.t) <= nx and len(s.f) <= ny and target == p
                and all(np.allclose(np.linspace(axis[0][0], axis[1][-1], len(axis[0])+1)[1:], axis[1])
                        and np.allclose(axis[0][1:], axis[1][:-1]) for axis in (s.times, s.frequencies)))
        from .field_plane import numeric_range
        from .spectrum_rhi import SpectrumPlane
        bounds = (*_axes(self._coord,target.bottomLeft()),*_axes(self._coord,target.topRight()))
        offset = self.chart._frames.offsets.get(self._series_index,0)
        plane = SpectrumPlane(self._series_index,s,scale,target,(nx,ny),bounds,offset,whole)
        if (getattr(getattr(self.chart,"_viewport",None),"field_passes",None) is not None
                and numeric_range(s.values,s.valid,scale)):
            geom.items.append(plane)
        else:
            geom.texture(target,plane.reference())
        FieldLayer.color_bar(self, geom, scale)

    def probe(self, x, y):
        s = getattr(self, "_spectrum", None)
        index = None if s is None else s.probe(x, y)
        if index is None:
            return None
        i, j = index
        time, frequency = float(s.t[i]), float(s.f[j])
        amplitude = float(s.values[i, j])
        unit = self.opt.get("unit", (self.opt.get("colorScale") or {}).get("unit", ""))
        return dict(series=self.name, dataIndex=i, time=time, frequency=frequency,
                    timeUnit=self.opt.get("timeUnit", "s"), frequencyUnit=self.opt.get("frequencyUnit", "Hz"),
                    value=amplitude, rawValue=amplitude, unit=unit, bin=j, pos=self._coord.map_point(time, frequency))

    def hit_test(self, pos):
        if self._geometry.plot.contains(pos):
            return self.probe(*_axes(self._coord, pos))
        return None

    @staticmethod
    def tooltip_value(hit):
        return (f"{hit['time']:.6g} {hit['timeUnit']}   {hit['frequency']:.6g} {hit['frequencyUnit']}"
                f"   {hit['value']:.6g} {hit['unit']}").rstrip()
