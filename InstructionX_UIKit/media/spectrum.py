# -*- coding: utf-8 -*-
"""单边实频谱的物理量、频带与有界样本时钟。窗函数和 FFT 由宿主提供。"""

from dataclasses import dataclass, field
from fractions import Fraction
from math import ceil, floor, isfinite, log

import numpy as np


@dataclass(frozen=True, slots=True)
class SpectrumFormat:
    version: int
    sample_rate: int
    points: int
    window: str
    hop: int
    quantity: str = "amplitude"
    reference: float | None = None
    corrected: bool = False

    def __post_init__(self):
        if (any(type(x) is not int or x < 1 for x in (self.sample_rate, self.points, self.hop))
                or self.points % 2 or self.quantity not in ("amplitude", "power")
                or type(self.version) is not int or self.version < 0 or not self.window
                or self.reference is not None and not (isfinite(self.reference) and self.reference > 0)):
            raise ValueError("分析格式无效")

    @property
    def size(self):
        return self.points//2+1

    @property
    def resolution(self):
        return Fraction(self.sample_rate, self.points)

    @property
    def calibrated(self):
        return self.reference is not None and self.corrected

    def hz(self, index):
        if not 0 <= index < self.size:
            raise IndexError(index)
        return self.resolution*index

    def decibels(self, bins):
        raw = np.asarray(bins, dtype=np.float64)
        if raw.shape != (self.size,) or not np.isfinite(raw).all() or np.any(raw < 0):
            raise ValueError("单边频谱数量或数值不正确")
        reference = self.reference if self.calibrated else max(float(raw.max()), np.finfo(float).tiny)
        with np.errstate(divide="ignore"):
            values = ((20. if self.quantity == "amplitude" else 10.) *
                      (np.log10(raw)-log(reference, 10))).astype(np.float32)
        values.flags.writeable = False
        return values

    def band(self, low, high, *, closed=False):
        if not 0 <= low <= high <= self.sample_rate/2:
            raise ValueError("频带超出分析范围")
        first = ceil(Fraction(low)/self.resolution)
        end = Fraction(high)/self.resolution
        return SpectrumBand(self.version, low, high, closed, tuple(range(first, floor(end)+1 if closed else ceil(end))))


@dataclass(frozen=True, slots=True)
class SpectrumAxis:
    low: float
    high: float
    kind: str = "log"

    def __post_init__(self):
        if (self.kind not in ("log", "linear") or not (isfinite(self.high) and 0 <= self.low < self.high)
                or (self.kind == "log" and self.low <= 0)):
            raise ValueError("频率坐标无效")

    def project(self, hz):
        if self.kind == "linear":
            return (hz-self.low)/(self.high-self.low)
        return log(hz/self.low)/log(self.high/self.low) if hz > 0 else -1.

    def unproject(self, relative):
        if relative <= 0:
            return self.low
        if relative >= 1:
            return self.high
        if self.kind == "linear":
            return self.low+relative*(self.high-self.low)
        return self.low*(self.high/self.low)**relative


@dataclass(frozen=True, slots=True)
class SpectrumBand:
    version: int
    low: float
    high: float
    closed: bool
    indices: tuple


@dataclass(frozen=True, slots=True)
class SpectrumFrame:
    version: int
    serial: int
    sample: int
    levels: np.ndarray = field(repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class SpectrumProbe:
    version: int
    serial: int | None
    index: int | None
    hz: float
    db: float | None
    time: Fraction | None
    state: str


class SpectrumHistory:
    """保留最近若干分析步长。空白占据真实行；冻结期间仍接收最新样本。"""

    def __init__(self, fmt, history_rows=512):
        if type(history_rows) is not int or not 1 <= history_rows <= 16384 or history_rows*fmt.size > 16*1024*1024:
            raise ValueError("频谱历史容量无效，单份频谱历史最多 64 MiB")
        self.format, self.capacity = fmt, history_rows
        self._live = [None]*history_rows
        self._first, self._held, self._peaks = 0, None, None
        self._generation = 0

    @property
    def frozen(self):
        return self._held is not None

    @property
    def first(self):
        return self._held[0] if self.frozen else self._first

    @property
    def generation(self):
        return self._held[3] if self.frozen else self._generation

    @property
    def peaks(self):
        return self._held[2] if self.frozen else self._peaks

    def at(self, row=0):
        if not 0 <= row < self.capacity:
            raise IndexError(row)
        data = self._held[1] if self.frozen else self._live
        return data[(self.first+row) % self.capacity]

    def freeze(self, enabled):
        if enabled and self._held is None:
            if self.at() is None:
                return False
            self._held = self._first, tuple(self._live), self._peaks, self._generation
        elif not enabled:
            self._held = None
        return True

    def push(self, bins, *, version, serial, sample):
        previous = self._live[self._first]
        if version != self.format.version or (previous and (serial <= previous.serial or sample <= previous.sample)):
            return False
        if type(serial) is not int or type(sample) is not int or serial < 0 or sample < 0:
            raise ValueError("帧序号与起始样本须为非负整数")
        steps = 1
        if previous:
            steps, remainder = divmod(sample-previous.sample, self.format.hop)
            if remainder:
                raise ValueError("起始样本未对齐本分析流的步长")
        values = self.format.decibels(bins)
        first = (self._first-steps) % self.capacity
        for i in range(1, min(steps, self.capacity)):
            self._live[(first+i) % self.capacity] = None
        self._live[first] = SpectrumFrame(version, serial, sample, values)
        self._peaks = values if self._peaks is None else np.maximum(self._peaks, values)
        self._peaks.flags.writeable = False
        self._first = first
        self._generation += steps
        return True

    def probe(self, hz, row=0):
        fmt = self.format
        if not 0 <= hz <= fmt.sample_rate/2:
            return SpectrumProbe(fmt.version, None, None, hz, None, None, "outside")
        i = min(fmt.size-1, floor(Fraction(hz)/fmt.resolution+Fraction(1, 2)))
        f = self.at(row)
        if f is None:
            return SpectrumProbe(fmt.version, None, i, float(fmt.hz(i)), None, None, "gap")
        return SpectrumProbe(fmt.version, f.serial, i, float(fmt.hz(i)),
                             float(f.levels[i]) if fmt.calibrated else None, Fraction(f.sample, fmt.sample_rate),
                             "ok" if fmt.calibrated else "uncalibrated")


class FrequencyColumns:
    """宽度为物理像素。按频点中心分桶，不让窄峰在缩小时消失。"""

    def __init__(self, fmt, axis, width):
        self.width = width
        idx = np.arange(fmt.size)
        frequencies = idx*float(fmt.resolution)
        mask = (axis.low <= frequencies) & (frequencies <= axis.high)
        f = frequencies[mask]
        if axis.kind == "log":
            u = np.log(f/axis.low)/log(axis.high/axis.low)
        else:
            u = (f-axis.low)/(axis.high-axis.low)
        self.indices = idx[mask]
        self.columns, self.begins = np.unique(np.minimum((u*width).astype(int), width-1), return_index=True)
        self.dc = axis.kind == "log"
        self.lookup = np.zeros(width, dtype=int)
        if len(self.columns):
            cuts = (self.columns[:-1]+self.columns[1:]+1)//2
            self.lookup = np.searchsorted(cuts, np.arange(width), side="right")

    def maxima(self, levels):
        return np.maximum.reduceat(levels[self.indices], self.begins)

    def raster(self, levels):
        if not len(self.columns):
            return np.full(self.width, -np.inf)
        return self.maxima(levels)[self.lookup]
