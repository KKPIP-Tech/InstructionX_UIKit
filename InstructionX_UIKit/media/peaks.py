# -*- coding: utf-8 -*-
"""按物理列保留极值、索引、缺口和过零位置。输入由宿主按单声道采样序号提供。"""

from dataclasses import dataclass, field
from math import ceil

import numpy as np

from .edits import identity


@dataclass(frozen=True, slots=True)
class PeakRequest:
    source_id: str
    revision: int
    stream_id: str
    channel: str
    start: int
    end: int
    bucket: int
    request_id: str = field(default_factory=identity)


@dataclass(frozen=True, slots=True)
class SourceRange:
    """选择帧或采样范围。终点为排除端，保留源版本及宿主指定的声道组。"""

    source_id: str
    revision: int
    start: int
    end: int
    unit: str = "frame"
    stream_id: str = ""
    channels: tuple = ()
    gesture_id: str = field(default_factory=identity)

    def __post_init__(self):
        if (type(self.start) is not int or type(self.end) is not int or self.end <= self.start
                or self.unit not in ("frame", "sample")):
            raise ValueError("源选区无效")
        object.__setattr__(self, "channels", tuple(self.channels))


class PeakBlock:
    """原始数据或指定桶宽的峰谷摘要。缺样用 NaN 表示，静音用有限零表示。"""

    def __init__(self, start, minimum, maximum=None, *, bucket=1, low_index=None, high_index=None,
                 end=None):
        if type(start) is not int or type(bucket) is not int or start < 0 or bucket <= 0:
            raise ValueError("无效波形块")
        self.start, self.bucket = start, bucket
        self.minimum = np.array(minimum, dtype=np.float32, copy=True, order="C")
        self.maximum = self.minimum if maximum is None else np.array(maximum, dtype=np.float32, copy=True)
        n = self.minimum.size
        if (not n or self.minimum.ndim != 1 or self.maximum.shape != (n,) or
                np.any(self.minimum > self.maximum) or np.isinf(self.minimum).any() or
                np.isinf(self.maximum).any() or np.any(np.isnan(self.minimum) != np.isnan(self.maximum))):
            raise ValueError("波形峰谷无效")
        self.end = start+n*bucket if end is None else end
        if not start+(n-1)*bucket < self.end <= start+n*bucket:
            raise ValueError("波形边界无效")
        self.low_index = self.high_index = None
        if bucket != 1:
            if low_index is None or high_index is None:
                raise ValueError("摘要需要两个原始采样序号")
            self.low_index, self.high_index = (np.array(x, dtype=np.int64, copy=True)
                                               for x in (low_index, high_index))
            first = start+np.arange(n, dtype=np.int64)*bucket
            for x in (self.low_index, self.high_index):
                if x.shape != (n,) or np.any((x < first) | (x >= first+bucket) | (x >= self.end)):
                    raise ValueError("峰谷索引越界")
                x.setflags(write=False)
        elif not np.array_equal(self.minimum, self.maximum, equal_nan=True):
            raise ValueError("原始样本须为单值")
        self.missing = int(np.isnan(self.minimum).sum())*bucket
        if np.isnan(self.minimum[-1]):
            self.missing -= self.start+n*bucket-self.end
        self.minimum.setflags(write=False)
        self.maximum.setflags(write=False)

    @property
    def nbytes(self):
        return self.minimum.nbytes if self.bucket == 1 else self.minimum.size*24

    def zero_crossing(self, target, radius):
        """按距离、较早采样位置排序。间隙两侧不视为符号翻转。"""
        if radius <= 0 or self.bucket != 1 or not self.start <= target < self.end:
            return target
        return self._crossing(self.minimum, self.start, target, radius)

    @staticmethod
    def _crossing(samples, start, target, radius):
        a = max(start, target-radius)
        b = min(start+len(samples), target+radius+1)
        data = samples[a-start:b-start]
        valid = np.isfinite(data)
        if not valid[target-a]:
            return target
        valid[:target-a] &= np.logical_and.accumulate(valid[:target-a][::-1])[::-1]
        valid[target-a:] &= np.logical_and.accumulate(valid[target-a:])
        mask = data == 0
        prev = samples[max(0, a-start-1):b-start-1]
        if len(prev):
            cur = data[-len(prev):]
            mask[-len(prev):] |= ((prev > 0) & (cur < 0)) | ((prev < 0) & (cur > 0))
        indices = np.flatnonzero(mask & valid)+a
        return int(indices[np.abs(indices-target).argmin()]) if len(indices) else target

    def _missing_in(self, start, end):
        """调用方已将边界限制在当前块内。首尾两个桶按可见采样数计。"""
        if not self.missing:
            return 0
        if (start, end) == (self.start, self.end):
            return self.missing
        first = (start-self.start)//self.bucket
        last = (end-self.start-1)//self.bucket
        count = int(np.isnan(self.minimum[first:last+1]).sum())*self.bucket
        if np.isnan(self.minimum[first]):
            count -= start-(self.start+first*self.bucket)
        if np.isnan(self.minimum[last]):
            count -= self.start+(last+1)*self.bucket-end
        return count

    def columns(self, start, end, width):
        """返回有效物理列号、最小/大值与对应样本。含缺口的列拆为独立段。"""
        if width <= 0 or end <= start:
            raise ValueError("视区无效")
        return self._columns(start, end, width, start, end)

    def _columns(self, start, end, width, first_sample, after_sample):
        """只读取有效子区间，仍用整个视窗计算列号。"""
        lo = max(0, (first_sample-self.start)//self.bucket)
        hi = min(len(self.minimum), ceil((after_sample-self.start)/self.bucket))
        if hi <= lo:
            return ()
        if self.bucket == 1:
            data = self.minimum[lo:hi]
            a, b = self.start+lo, self.start+hi
            if len(data) > width*2 and not np.isfinite(data).all():
                mask = np.isfinite(data)
                edges = np.flatnonzero(np.diff(np.r_[False, mask, False]))
                result = []
                for i, j in zip(edges[::2], edges[1::2]):
                    part = PeakBlock(a+int(i), data[i:j])
                    result.extend(part.columns(start, end, width))
                return tuple(result)
            if len(data) > width*2:
                # 按样本所属列分段归约。向量化回取第一次达到极值的原始索引。
                step = end-start
                x = np.arange(width, dtype=np.int64)
                left = np.maximum(a, start+(x*step+width-1)//width)
                right = np.minimum(b, start+((x+1)*step+width-1)//width)
                live = left < right
                x, left, right = x[live], left[live], right[live]
                low = np.minimum.reduceat(data, left-a)
                high = np.maximum.reduceat(data, left-a)
                if len(x) == 1:
                    return ((int(x[0]), float(low[0]), float(high[0]),
                             int(data.argmin())+a, int(data.argmax())+a),)
                counts = right-left
                def first(values):
                    hits = np.flatnonzero(data == np.repeat(values, counts))+a
                    return hits[np.searchsorted(hits, left)]
                return tuple(zip(x.tolist(), low.tolist(), high.tolist(), first(low).tolist(), first(high).tolist()))
        out = []
        previous = None
        for i in range(lo, hi):
            low, high = float(self.minimum[i]), float(self.maximum[i])
            if low != low:
                previous = None
                continue
            index = self.start+i*self.bucket
            left = index if self.bucket == 1 else int(self.low_index[i])
            right = index if self.bucket == 1 else int(self.high_index[i])
            if not first_sample <= left < after_sample:
                if not first_sample <= right < after_sample:
                    continue
                left, low = right, high
            elif not first_sample <= right < after_sample:
                right, high = left, low
            x = max(0, min(width-1, (max(first_sample, index)-start)*width//(end-start)))
            if x == previous:
                _, v, w, p, q = out[-1]
                out[-1] = (x, min(low, v), max(high, w), left if low < v else p, right if high > w else q)
            else:
                out.append((x, low, high, left, right))
            previous = x
        return tuple(out)
