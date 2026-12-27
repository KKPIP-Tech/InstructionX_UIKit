# -*- coding: utf-8 -*-
"""带帧、处理版本与区域凭证的视频统计。桶保留原始码值，切换量程只改变投影。"""

from dataclasses import dataclass, replace

import numpy as np

from .frames import MediaFrame


@dataclass(frozen=True, slots=True)
class SignalRange:
    """未知参考电平时保留位深，禁止从图像范围反推黑白参考。"""

    bits: int
    black: int | None = None
    white: int | None = None
    center: int | None = None
    space: str = ""
    transfer: str = ""
    chroma_width: int | None = None

    def __post_init__(self):
        if type(self.bits) is not int or not 1 <= self.bits <= 16:
            raise ValueError("位深不在支持范围")
        if (self.black is None) != (self.white is None):
            raise ValueError("黑白参考须成对提供")
        if self.black is not None and not 0 <= self.black < self.white < 2**self.bits:
            raise ValueError("黑白参考超出码值范围")
        if self.center is not None and not 0 <= self.center < 2**self.bits:
            raise ValueError("色度中心超出码值范围")
        if self.chroma_width is not None and self.chroma_width <= 0:
            raise ValueError("色度跨度无效")

    def ire(self, code):
        if self.black is None:
            return None
        return (code-self.black)*100/(self.white-self.black)


def scope_region(rect, size):
    """源像素的 (x, y, w, h)，接受反向拖动。"""
    if rect is None:
        return 0, 0, *size
    if len(rect) != 4 or not all(type(x) is int for x in rect):
        raise ValueError("区域须为整数像素")
    x, y, w, h = rect
    left, right = max(0, min(x, x+w)), min(size[0], max(x, x+w))
    top, bottom = max(0, min(y, y+h)), min(size[1], max(y, y+h))
    if left >= right or top >= bottom:
        raise ValueError("区域与原片不相交")
    return left, top, right-left, bottom-top


@dataclass(frozen=True, slots=True)
class AnalysisKey:
    """不可变统计请求。所有影响分析的配置都参与匹配。"""

    identity: tuple
    size: tuple
    grade_version: int
    region_version: int
    region: tuple
    signal_range: SignalRange
    step: int = 1
    bypass: bool = False
    color_version: int = 0
    draft_id: str = ""
    draft_version: int = 0

    def __post_init__(self):
        if (len(self.identity) != 5 or len(self.size) != 2 or any(type(v) is not int or v < 1 for v in self.size)
                or any(type(v) is not int or v < 0 for v in
                       (self.grade_version, self.region_version, self.color_version, self.draft_version))
                or not isinstance(self.draft_id, str) or bool(self.draft_version) != bool(self.draft_id)
                or type(self.step) is not int or self.step < 1 or not isinstance(self.signal_range, SignalRange)):
            raise ValueError("无效分析配置")
        object.__setattr__(self, "identity", tuple(self.identity))
        object.__setattr__(self, "size", tuple(self.size))
        object.__setattr__(self, "region", scope_region(self.region, self.size))

    @classmethod
    def for_frame(cls, frame: MediaFrame, signal_range, *, grade_version=0, region=None, region_version=0,
                  step=1, bypass=False, color_version=0, draft_id="", draft_version=0):
        return cls(frame.identity, frame.source_size, grade_version, region_version, region, signal_range,
                   step, bypass, color_version, draft_id, draft_version)

    @property
    def frame_id(self):
        return self.identity[3]

    def with_region(self, region):
        return replace(self, region=region, region_version=self.region_version+1)


def _frozen(values, ndim):
    data = np.asarray(values)
    if (data.ndim != ndim or data.size == 0 or data.dtype.kind not in "iu"
            or data.max() > np.iinfo(np.uint32).max or data.min() < 0):
        raise ValueError("统计须为非负整数桶")
    return np.frombuffer(data.astype(np.uint32, copy=False).tobytes(), dtype=np.uint32).reshape(data.shape)


@dataclass(frozen=True, slots=True, eq=False)
class ScopeFrame:
    """行从低码到高码。waveform、vectorscope 和 RGB 密度图可独立提供。"""

    key: AnalysisKey
    histogram: object
    waveform: object = None
    vectorscope: object = None
    rgb: object = None
    clipped: bool = False
    proxy_size: tuple | None = None

    def __post_init__(self):
        histogram = _frozen(self.histogram, 1)
        if len(histogram) != 2**self.key.signal_range.bits:
            raise ValueError("直方图须覆盖所有原始码值")
        object.__setattr__(self, "histogram", histogram)
        if self.proxy_size is not None:
            w, h = self.proxy_size
            if type(w) is not int or type(h) is not int or min(w, h) < 1:
                raise ValueError("代理尺寸无效")
            object.__setattr__(self, "proxy_size", (w, h))
        for name in ("waveform", "vectorscope", "rgb"):
            value = getattr(self, name)
            if value is None:
                continue
            data = _frozen(value, 3 if name == "rgb" else 2)
            if (name == "rgb" and data.shape[0] != 3) or (name == "vectorscope" and data.shape[0] != data.shape[1]):
                raise ValueError("分析缓冲维度无效")
            if not np.all(data.sum(axis=(-1, -2), dtype=np.uint64) == self.count):
                raise ValueError("样本数与直方图不一致")
            object.__setattr__(self, name, data)

    @property
    def count(self):
        return int(self.histogram.sum(dtype=np.uint64))

    @property
    def outside(self):
        r = self.key.signal_range
        if self.clipped or r.black is None:
            return None
        return int(self.histogram[:r.black].sum()), int(self.histogram[r.white+1:].sum())

    @classmethod
    def from_planes(cls, key, luma, *, cb=None, cr=None, rgb=None, columns=448, bins=256):
        """从宿主的整幅整数平面按块生成参考桶。高吞吐场景可直接传入上游分析结果。"""
        planes = _Samples.select(key, luma, cb=cb, cr=cr, rgb=rgb, columns=columns, bins=bins)
        return planes.counts(cls)


@dataclass(frozen=True, slots=True, eq=False)
class _Samples:
    """先按源坐标裁到代理网格，再取样。统计路径共享列分配与实际样本范围。"""

    key: AnalysisKey
    values: tuple
    chroma: bool
    columns: int
    bins: int
    span: int
    proxy_size: tuple | None

    @classmethod
    def select(cls, key, luma, *, cb=None, cr=None, rgb=None, columns=448, bins=256):
        if not isinstance(key, AnalysisKey):
            raise TypeError("需要 AnalysisKey")
        x, y, w, h = key.region
        size = 2**key.signal_range.bits
        sy, sx = key.size[::-1]
        if (type(columns) is not int or type(bins) is not int or not 0 < columns <= 4096
                or not 0 < bins <= 2048 or (cb is None) != (cr is None)):
            raise ValueError("统计维度或色度平面无效")
        luma = np.asarray(luma)
        if luma.ndim != 2 or not luma.size:
            raise ValueError("亮度平面须为二维")
        py, px = luma.shape
        x1, x2 = x*px//sx, ((x+w)*px+sx-1)//sx
        y1, y2 = y*py//sy, ((y+h)*py+sy-1)//sy
        step = key.step

        def plane(data):
            a = np.asarray(data)
            if a.shape != (py, px) or a.dtype.kind not in "iu":
                raise ValueError("平面尺寸或格式不符")
            b = a[y1:y2:step, x1:x2:step]
            if (a.dtype.kind == "i" and b.min() < 0) or (np.iinfo(a.dtype).max >= size and b.max() >= size):
                raise ValueError("存在超出位深的码值")
            return b

        values = [plane(luma)]
        if values[0].size > np.iinfo(np.uint32).max:
            raise ValueError("样本总数超出单桶计数范围")
        if cb is not None:
            values.extend((plane(cb), plane(cr)))
        if rgb is not None:
            rgb = np.asarray(rgb)
            if rgb.shape != (py, px, 3):
                raise ValueError("RGB 数据需要三个分量")
            values.extend(plane(rgb[..., i]) for i in range(3))
        return cls(key, tuple(values), cb is not None, min(columns, x2-x1), min(size, bins), x2-x1,
                   (px, py) if key.size != (px, py) else None)

    @property
    def codes(self):
        return 2**self.key.signal_range.bits

    @property
    def has_rgb(self):
        return len(self.values) > 3

    @property
    def shapes(self):
        b, c = self.bins, self.columns
        return ((self.codes,), (b, c), (b, b) if self.chroma else None,
                (3, b, c) if self.has_rgb else None)

    def counts(self, kind=ScopeFrame):
        lum = self.values[0]
        size, columns, bins = self.codes, self.columns, self.bins
        hist = np.zeros(size, dtype=np.int64)
        wave = np.zeros((bins, columns), dtype=np.int64)
        vectors = np.zeros((bins, bins), dtype=np.int64) if self.chroma else None
        channels = np.zeros((3, bins, columns), dtype=np.int64) if self.has_rgb else None
        col = np.arange(lum.shape[1], dtype=np.int64)*self.key.step*columns//self.span
        for i in range(0, lum.shape[0], 128):
            def scaled(a):
                return a[i:i+128].astype(np.int32)*bins//size

            def count2(a, b, n):
                return np.bincount((a*n+b).ravel(), minlength=bins*n).reshape(bins, n)

            hist += np.bincount(lum[i:i+128].ravel().astype(np.int32), minlength=size)
            wave += count2(scaled(lum), col, columns)
            if self.chroma:
                vectors += count2(scaled(self.values[2]), scaled(self.values[1]), bins)
            if self.has_rgb:
                for index, channel in enumerate(self.values[-3:]):
                    channels[index] += count2(scaled(channel), col, columns)
        return kind(self.key, hist, wave, vectors, channels, proxy_size=self.proxy_size)
