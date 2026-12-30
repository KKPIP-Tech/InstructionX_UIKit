# -*- coding: utf-8 -*-
"""时深与侧扫剖面共享的冻结、时间轴间隔及二维采样。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timezone
from math import ceil, floor
from statistics import median_low

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QImage

from .base import EchoInstrument
from .channels import Channels, member, sequence
from .drawing import ink
from .viewport import LayeredViewport


_ECHO = ("instrument.scope", "instrument.grid", "instrument.actual",
         "instrument.echo.2", "instrument.echo.3")
AMBER = ("instrument.scope", "instrument.ground", "instrument.echo.2",
         "instrument.draft", "instrument.airframe")


@dataclass(frozen=True, slots=True)
class Section:
    """物理像素范围与对应的原始列、行索引。负索引表示超出覆盖。"""

    rect: QRect
    levels: object
    columns: object
    rows: object
    palette: tuple = _ECHO

    def paint(self, painter, dpr):
        import numpy as np
        box = QRectF(*(v / dpr for v in self.rect.getRect()))
        raster(painter, box, dpr, self.levels, np.maximum(0, self.columns), np.maximum(0, self.rows),
               valid_x=self.columns >= 0, valid_y=self.rows >= 0, palette=self.palette)


def _samples(box, dpr):
    """分别对齐两端，在设备像素中心反算原始逻辑矩形中的位置，不二次缩放。"""
    import numpy as np

    def axis(start, length):
        left = floor(start*dpr+.5)
        size = max(1, floor((start+length)*dpr+.5)-left)
        centers = (np.arange(size) + (left+.5-start*dpr)) / (length*dpr)
        return left, size, centers.clip(0, np.nextafter(1., 0.))

    x, w, columns = axis(box.x(), box.width())
    y, h, rows = axis(box.y(), box.height())
    return QRect(x, y, w, h), columns, rows


class SonarViewport(LayeredViewport):
    """设备仅承载回波，刻度、趋势、选择与输入仍由原仪表处理。"""

    def _create_viewport(self):
        from .sonar_rhi import SonarSurface
        return SonarSurface(self)

    def _echo_layer(self):
        if not self._details and self._scan is not None:
            sections = self._sections(self.devicePixelRatioF())
            if sections:
                return self._scan, sections


class SonarHistory(EchoInstrument):
    """最新帧一直更新，冻结仅额外持有一份显示帧，独立有效期持续生效。"""

    _identity_fields = ()

    def __init__(self,parent=None,*,clock=None):
        self._held = None
        self._identity = None
        self._scan = None
        self._reason = "missing"
        self._selection = None
        super().__init__(parent,clock=clock)

    def is_frozen(self) -> bool:
        """查询本地历史窗是否冻结。"""
        return self._held is not None

    def set_frozen(self,paused: bool) -> None:
        """保留同一时刻画面或直接跳至最新输入。断源、换源和过期时不保留旧图。"""
        self._check_thread()
        self.refresh_data()
        if paused and self._held is None and self._scan is not None:
            self._held = Channels(self._fields,self._payload)
            now = self._now()
            self._held.publish(self.echo_frame(),now)
            self._held.refresh(now)
        elif not paused and self._held is not None:
            self._held = None
            self._reload()
        self._schedule(self._now())
        self._accessible()
        self.update()

    def _schedule(self,now):
        super()._schedule(now)
        if self._held and self._held.deadline is not None and self._running():
            delay = max(1,ceil(min(2_000_000,self._held.deadline-now)*1000))
            if not self._expiry.isActive() or delay<self._expiry.remainingTime():
                self._expiry.start(delay)

    def _sync(self,now,previous,published):
        if self._held and (self._held.refresh(now) or self._held.member_expired):
            self._held = None
            published = True
        super()._sync(now,previous,published)

    def _read(self,key):
        return (self._held or self._channels).value(key,trusted=True)

    def _changed(self,previous):
        frame = self.echo_frame()
        meta = frame.meta if frame is not None else None
        identity = (meta.source,meta.channel,meta.session,
                    *(self._value(k,trusted=True) for k in self._identity_fields)) if meta else None
        if identity!=self._identity or not frame or frame.meta.status(self._now())!="valid":
            self._held = None
        self._identity = identity
        if not self._held:
            self._reload()

    def _configured(self,previous):
        if self._config!=previous:
            self._reload()

    def _reload(self):
        self._selection = None
        self._static.clear()
        self._scan = None
        values = self._held or self._channels
        self._reason = next((v for v in values.states.values() if v!="valid"),"invalid")
        try:
            self._scan = self._parse(values)
        except (TypeError,ValueError,OverflowError,IndexError):
            self._reason = "invalid"
        self._accessible()

    def keyPressEvent(self,event):
        if not self._details and event.key()==Qt.Key_Space and not event.isAutoRepeat():
            self.set_frozen(not self.is_frozen())
            return
        if not self._details and event.key()==Qt.Key_Escape and self._selection is not None:
            self._selection = None
            self._accessible()
            self.update()
            return
        super().keyPressEvent(event)


def timeline(raw,now,cadence=0):
    """秒偏移以最近一列为零。严格递增，长缺口绝不外推邻列。"""
    import numpy as np
    stamps = tuple(member(v,"datetime",now,trusted=True)[0] for v in sequence(raw))
    if not stamps or None in stamps:
        raise ValueError("时间轴需要带时区的有效时刻")
    end = stamps[-1].astimezone(timezone.utc)
    seconds = np.asarray([(v.astimezone(timezone.utc)-end).total_seconds() for v in stamps])
    steps = np.diff(seconds)
    if np.any(steps<=0):
        raise ValueError("时间轴必须严格递增")
    interval = cadence or (float(median_low(steps)) if steps.size else 1.)
    return stamps,seconds,interval


def nearest(axis,values):
    """单点拾取和像素采样使用一致的最近邻，等距时向后取。"""
    import numpy as np
    right = np.searchsorted(axis,values).clip(0,len(axis)-1)
    left = np.maximum(0,right-1)
    return np.where(values-axis[left] < axis[right]-values,left,right)


def depth_axis(raw,now,datum=None):
    """没有逐行深度就没有可靠的深度尺。"""
    import numpy as np
    values = np.asarray([member(v,"m",now,trusted=True)[0] if not datum or getattr(
        v,"reference","") in ("",datum) else None for v in sequence(raw)],dtype=float)
    if (not values.size or not np.isfinite(values).all() or values[0]<0
            or values[-1]>1.e8 or np.any(np.diff(values)<=0)):
        raise ValueError("深度或距离轴须为严格升序的非负米数")
    return values


def matrix(raw,shape):
    """校验深度行、时间列或门距列。负强度保留为无效值。"""
    import numpy as np
    data = np.asarray(raw)
    if data.dtype.kind not in "iu" or data.shape!=shape:
        raise ValueError("回波网格应为与坐标轴相符的整数矩阵")
    return np.minimum(data,4).clip(-1,4).astype(np.int8)


def raster(p, box, dpr, levels, x_index, y_index, *, valid_x=None, valid_y=None, palette=None):
    """按原坐标的最近邻展开。每个色阶用两个色槽，只有缺测槽随斜纹交替。"""
    import numpy as np
    width, height = len(x_index), len(y_index)
    if not width or not height:
        return
    image = QImage(width, height, QImage.Format_Indexed8)
    if image.isNull():
        return
    colors = palette or _ECHO
    table = [ink(role).rgba() for role in colors for _ in range(2)]
    # 有符号 -1 的字节左移一位成为 254，最低位只表示斜纹相位。
    table.extend([0] * (254 - len(table)))
    table.extend((ink("bg.muted").rgba(), ink("instrument.uncovered").rgba()))
    image.setColorTable(table)
    out = np.frombuffer(image.bits(), np.uint8).reshape(height, image.bytesPerLine())[:, :width]

    # 先按列定位，再整行展开。同一深度或时次的多行无需重复采样和判别有效性。
    # 源图远大于视口时只取可见的行列，避免构造源高乘目标宽的中间图。
    source = levels.view(np.uint8)
    if len(source) <= height and source.size <= width * height:
        lines = np.take(source << 1, x_index, axis=1, mode="clip")
        rows = y_index
    else:
        unique, rows = np.unique(y_index, return_inverse=True)
        lines = source[np.ix_(unique, x_index)] << 1
    if valid_x is not None:
        lines[:, ~valid_x] = 254
    np.take(lines, rows, axis=0, out=out, mode="clip")
    if valid_y is not None:
        out[~valid_y] = 254

    period = max(1, round(8 * dpr))
    # 一周期的所有相位均为同一行的滑窗，纹理对齐物理像素原点。
    phases = min(period, height)
    line = ((np.arange(width + phases - 1) % period) < 1.6 * dpr).astype(np.uint8)
    pattern = np.lib.stride_tricks.sliding_window_view(line, width)
    whole = height // period * period
    if whole:
        out[:whole].reshape(-1, period, width)[:] |= pattern
    out[whole:] |= pattern[:height - whole]
    # 这一层已经逐物理像素采样。按设备坐标贴图，避免分数缩放再次取整导致末行、末列混色。
    p.save()
    try:
        p.scale(1/dpr, 1/dpr)
        p.drawImage(round(box.x()*dpr), round(box.y()*dpr), image)
    finally:
        p.restore()


class TimeDepth:
    """强度按深度行和时间列排列，纯水深趋势则每列仅有一个深度。"""

    def __init__(self,owner,channels):
        import numpy as np
        now = owner._now()
        self.at,self.seconds,self.period = timeline(owner._read("at"),now,owner._config["cadence_s"])
        self.sensor = owner._read("sensor")
        self.datum = owner._read("datum")
        if not self.sensor or not self.datum:
            raise ValueError("缺少传感器或深度基准")
        levels = owner._read("strength")
        depth = owner._read("depth")
        flags = sequence(owner._read("valid"))
        if len(flags)!=len(self.at) or channels.readings["depth"].reference not in ("",self.datum):
            raise ValueError("深度基准或列标志不匹配")
        self.valid = np.asarray([member(v,"bool",now,trusted=True)[0] is True for v in flags])
        self.levels = None
        if levels is None and channels.states["strength"]!="missing":
            raise ValueError("强度矩阵不可用")
        if levels is None or np.asarray(levels).size==0:
            readings = sequence(depth)
            if len(readings)!=len(self.at):
                raise ValueError("趋势线需要每个时次的水深")
            self.depth = np.asarray([member(v,"m",now,trusted=True)[0] if getattr(v,"reference","")
                                     in ("",self.datum) else None for v in readings],float)
            self.valid &= np.isfinite(self.depth)&(self.depth>=0)&(self.depth<=1.e8)
            self.maximum = max(self.depth[self.valid],default=0)*1.1
        else:
            self.depth = depth_axis(depth,now,self.datum)
            self.levels = matrix(levels,(len(self.depth),len(self.at)))
            self.maximum = self.depth[-1]
        self.maximum = max(self.maximum,.01) if owner._config["auto_range"] else owner._config["range_m"]

    def columns(self,t):
        import numpy as np
        indices = nearest(self.seconds,t)
        valid = self.valid[indices] & (np.abs(t-self.seconds[indices])<=self.period*.75)
        return indices,valid

    def section(self, box, dpr, window):
        import numpy as np
        rect, horizontal, vertical = _samples(box, dpr)
        x, mask = self.columns((horizontal-1)*window)
        mask &= self.seconds[x] >= -window
        x[~mask] = -1
        if self.levels is not None:
            y = vertical*self.maximum
            rows = nearest(self.depth, y)
            rows[(y < self.depth[0]) | (y > self.depth[-1])] = -1
            return Section(rect, self.levels, x, rows)
        return Section(rect, np.zeros((1, len(self.at)), np.int8), x, np.zeros(rect.height(), int))


class ForwardScan:
    """前方垂直截面。深度行、前距列，非均匀物理坐标和掩码使用相同索引。"""

    def __init__(self, owner, channels):
        import numpy as np
        if not owner._read("sensor"):
            raise ValueError("缺少换能器标识")
        now = owner._now()
        self.x = depth_axis(owner._read("ahead"), now)
        self.z = depth_axis(owner._read("depth"), now)
        if self.x[-1] <= 0 or self.z[-1] <= 0:
            raise ValueError("截面必须有正的距离和深度范围")
        shape = (len(self.z), len(self.x))
        mask = np.asarray(owner._read("covered"))
        if mask.shape != shape or mask.dtype.kind != "b":
            raise ValueError("每个测点必须提供布尔覆盖信息")
        self.levels = matrix(owner._read("bins"), shape)
        self.levels[~mask] = -1
        self.uncovered = self.x[0] > 0 or self.z[0] > 0 or bool((self.levels < 0).any())

    def section(self, box, dpr):
        rect, horizontal, vertical = _samples(box, dpr)
        x, z = horizontal*self.x[-1], vertical*self.z[-1]
        columns, rows = nearest(self.x, x), nearest(self.z, z)
        columns[x < self.x[0]] = -1
        rows[z < self.z[0]] = -1
        return Section(rect, self.levels, columns, rows)


class SideScan:
    """两舷共用时间行和近至远的斜距列。单侧不可用时仍可浏览另一侧。"""

    def __init__(self, owner):
        import numpy as np
        self.times, self.seconds, self.period = timeline(owner._read("times"), owner._now())
        self.distance = owner._read("slant_range")
        if self.distance is None or not .0001 <= self.distance <= 1.e8:
            raise ValueError("斜距应为正数")
        self.valid = np.asarray(owner._read("valid"))
        if self.valid.dtype.kind != "b" or self.valid.shape != (len(self.times), 2):
            raise ValueError("每个时刻必须有两个有效标记")
        self.sides = {}
        for i, key in enumerate(("port", "starboard")):
            try:
                raw = np.asarray(owner._read(key))
                if raw.ndim != 2 or raw.shape[1] < 1:
                    continue
                values = matrix(raw, (len(self.times), raw.shape[1]))
            except (ValueError, TypeError, OverflowError):
                continue
            values[~self.valid[:, i], :] = -1
            self.sides[key] = values
        self.duration = self.period-self.seconds[0]

    def rows(self, t):
        import numpy as np
        idx = nearest(self.seconds, t)
        return idx, np.abs(t-self.seconds[idx]) <= self.period*.75

    def section(self, box, dpr, key, down, palette):
        import numpy as np
        values = self.sides[key]
        rect, horizontal, fraction = _samples(box, dpr)
        time = self.period/2-(1-fraction if down else fraction)*self.duration
        indices, valid = self.rows(time)
        indices[~valid] = -1
        if key == "port":
            horizontal = 1-horizontal
        x = np.floor(horizontal*values.shape[1]).astype(int).clip(0, values.shape[1]-1)
        return Section(rect, values, x, indices, palette or _ECHO)
