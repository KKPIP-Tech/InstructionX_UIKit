# -*- coding: utf-8 -*-
"""实时数据接入：定长环形缓冲与帧合并（CHART_SPEC §8.4 流式形态）。

**用途**：让高速采集的数据不阻塞界面，又能及时入图。

**定长环形缓冲（** :class:`RingBuffer` **）**

- 采集线程写入和界面线程复制窗口时使用同一把锁，避免环绕覆盖时读到半批数据。
- 数据转换和图表更新在锁外执行。写满时丢弃最旧的点并计入 ``dropped``。

**帧合并（** :class:`FrameCoalescer` **）**

- 采集线程可以远快于重绘（例如 1 kHz 采样、90 fps 重绘）。逐点触发重绘会
  让事件队列堆积、界面反而更卡。
- 合并器按最小间隔聚合数据：一次投递把窗口内积压的点**成批**送达，重绘
  请求也随之合并。
- 与 :class:`RingBuffer` 配合：生产者只管写，消费者按节奏取。
"""

import math
import threading
import time

from .data import _series_position

__all__ = ["RingBuffer", "FrameCoalescer", "StreamSession"]
try:  # pragma: no cover - 环境相关分支
    import numpy as _np
except Exception:  # noqa: BLE001
    _np = None

from array import array as _array


class RingBuffer:
    """定长环形缓冲，写满丢最旧，读取结果独立于后续写入。

    参数:
        capacity: 容量（点数）。滚动窗口长度即由此确定。
        dtype: ``"float64"``（默认）。
    """

    __slots__ = ("_buf", "_cap", "_len", "_write", "_total", "_dropped", "_lock")

    def __init__(self, capacity: int = 4096, dtype: str = "float64") -> None:
        cap = int(capacity)
        if cap <= 0:
            raise ValueError(f"RingBuffer: capacity 必须为正，收到 {capacity!r}")
        self._cap = cap
        self._lock = threading.Lock()
        if _np is not None:
            self._buf = _np.zeros(cap, dtype=_np.float64)
        else:
            self._buf = _array("d", bytes(8 * cap))
        self._len = 0        # 有效长度（最后更新，消费者据此判断可读范围）
        self._write = 0      # 写指针
        self._total = 0      # 累计写入（含被覆盖的）
        self._dropped = 0    # 因写满被覆盖的旧点数

    # -- 属性 -------------------------------------------------------------
    @property
    def capacity(self) -> int:
        return self._cap

    @property
    def dropped(self) -> int:
        """因容量不足被覆盖的旧点数（>0 表示窗口小于数据速率）。"""
        return self._dropped

    @property
    def total_written(self) -> int:
        return self._total

    def __len__(self) -> int:
        return self._len

    # -- 生产者 -----------------------------------------------------------
    def write(self, values) -> int:
        """写入一批数值，返回本批保留在窗口中的点数。"""
        vals = _as_1d(values)
        if vals is None or not len(vals):
            return 0
        with self._lock:
            return self._write_batch(vals)

    def _write_batch(self, vals):
        """调用方已持锁，转换和采样均不进入临界区。"""
        n = len(vals)
        if _np is None:
            vals = _array("d", vals[-self._cap:])
        if n >= self._cap:
            # 一次写入超过容量：只保留最新的 capacity 个点
            self._buf[:] = vals[-self._cap:]
            self._write = 0
            self._dropped += self._len + n - self._cap
            self._len = self._cap
            self._total += n
            return self._cap
        end = self._write + n
        if end <= self._cap:
            self._buf[self._write:end] = vals
            self._write = end % self._cap
        else:
            head = self._cap - self._write
            self._buf[self._write:] = vals[:head]
            self._buf[:n - head] = vals[head:]
            self._write = n - head
        if self._len + n > self._cap:
            self._dropped += self._len + n - self._cap
            self._len = self._cap
        else:
            self._len += n
        self._total += n
        return n

    # -- 消费者 -----------------------------------------------------------
    def read(self, count: int = None):
        """按时间顺序读取最近 ``count`` 个点（缺省读全部有效数据）。

        返回 numpy 数组（无 numpy 时为 list）；无数据返回 ``None``。
        连续区间只复制一次，跨越缓冲末端时按时间顺序拼接。
        """
        limit = None if count is None else max(0, int(count))
        with self._lock:
            return self._snapshot(limit)

    def _snapshot(self, count=None):
        """由持锁的消费者取得一致的窗口副本。"""
        n = self._len
        if count is not None:
            n = min(n, count)
        if n == 0:
            return None
        start = (self._write - n) % self._cap
        if start + n <= self._cap:
            out = self._buf[start:start + n]
            return out.copy() if _np is not None else list(out)
        head = self._cap - start
        if _np is not None:
            return _np.concatenate((self._buf[start:], self._buf[:n - head]))
        return list(self._buf[start:]) + list(self._buf[:n - head])

    def clear(self) -> None:
        """清空窗口，保留历史累计计数。"""
        with self._lock:
            self._len = 0
            self._write = 0


def _as_1d(values):
    """把输入规范为一维 float64 数组；不可转换返回 ``None``。"""
    if values is None:
        return None
    if _np is not None:
        try:
            arr = _np.asarray(values, dtype=_np.float64)
        except (TypeError, ValueError):
            return None
        if arr.ndim == 0:
            arr = arr.reshape(1)
        elif arr.ndim != 1:
            arr = arr.reshape(-1)
        return arr
    if isinstance(values, (int, float)) and not isinstance(values, bool):
        return [float(values)]
    try:
        return [float(v) for v in values]
    except (TypeError, ValueError):
        return None


class FrameCoalescer:
    """把高频投递合并到目标重绘节奏，避免事件队列堆积。

    用法（生产者线程）::

        coal = FrameCoalescer(min_interval=1 / 90)
        coal.push(values)          # 高频调用，内部按时间窗口聚合

    消费者（GUI 线程）在定时器里调用 :meth:`take` 取出待处理数据；返回
    ``None`` 表示本帧无新数据（**此时不要重绘**）。

    线程安全：``push`` 可在任意线程调用；``take`` 只应由一个线程调用。
    """

    __slots__ = ("_interval", "_lock", "_pending", "_last", "_batches",
                 "_points", "_frames")

    def __init__(self, min_interval: float = 1.0 / 90.0) -> None:
        self._interval = max(0.0, float(min_interval))
        self._lock = threading.Lock()
        self._pending = []
        self._last = 0.0
        self._batches = 0
        self._points = 0
        self._frames = 0

    @property
    def pending_points(self) -> int:
        with self._lock:
            return sum(len(b) if not hasattr(b, "size") else int(b.size)
                       for b in self._pending)

    @property
    def stats(self) -> dict:
        """``{"batches": 投递批次数, "points": 累计点数, "frames": 实际取帧数,
        "merged": 被合并掉的投递次数}``。"""
        with self._lock:
            return {"batches": self._batches, "points": self._points,
                    "frames": self._frames,
                    "merged": max(0, self._batches - self._frames)}

    def push(self, values) -> bool:
        """投递一批数据；返回是否**立即**通过（未处于合并窗口内）。

        未通过的数据不会丢失，会留在待处理队列等待 :meth:`take`。
        """
        arr = _as_1d(values)
        if arr is None or len(arr) == 0:
            return False
        with self._lock:
            self._pending.append(arr)
            return self._record(len(arr))

    def _record(self, count):
        """在同一临界区内登记实际投递点数和节拍。"""
        self._batches += 1
        self._points += count
        now = time.monotonic()
        if now - self._last >= self._interval:
            self._last = now
            return True
        return False

    def take(self):
        """取出并合并当前待处理数据；无数据返回 ``None``。

        合并语义：把队列中所有批次按到达顺序拼接（时间序），保证不丢点。
        """
        with self._lock:
            if not self._pending:
                return None
            batches = self._pending
            self._pending = []
            self._frames += 1
        if len(batches) == 1:
            return batches[0]
        if _np is not None:
            return _np.concatenate([_as_1d(b) for b in batches])
        out = []
        for b in batches:
            out.extend(b)
        return out

    def reset(self) -> None:
        with self._lock:
            self._pending = []
            self._last = 0.0


class _WindowCoalescer(FrameCoalescer):
    """实时会话只记录待消费的范围，数据仅由定长窗口持有。"""

    __slots__ = ("_ring", "_waiting", "_closed")

    def __init__(self, ring, interval):
        super().__init__(interval)
        self._ring = ring
        self._lock = ring._lock
        self._waiting = 0
        self._closed = False

    @property
    def pending_points(self) -> int:
        with self._lock:
            return self._waiting

    def push(self, values) -> bool:
        return self._write(values)[1]

    def _write(self, values):
        """写入和登记在同一临界区完成，界面线程不会重复消费同一批数据。"""
        data = _as_1d(values)
        if data is None or not len(data):
            return 0, False
        with self._lock:
            if self._closed:
                return 0, False
            count = self._ring._write_batch(data)
            self._waiting = min(self._waiting + count, self._ring.capacity)
            return count, self._record(len(data))

    def take(self):
        """取出整段最新窗口，避免为判断有无新数据合并所有原始批次。"""
        with self._lock:
            if self._closed or not self._waiting:
                return None
            self._waiting = 0
            self._frames += 1
            return self._ring._snapshot()

    def reset(self):
        with self._lock:
            self._waiting = 0
            self._last = 0.0

    def _close(self):
        with self._lock:
            self._closed = True
            self._waiting = 0


class StreamSession:
    """把一个图表接到实时数据源（**任意线程**可写，合并后按节奏入图）。

    典型用法::

        chart.set_option({"xAxis": {...}, "series": [{"type": "line",
                                                      "name": "信号"}]})
        sess = chart.stream(series="信号", window=20000)

        # 采集线程（每秒 50 点、1 kHz 都可以）
        sess.write(value)          # 或 sess.write([v1, v2, ...])

        # 结束时
        sess.close()

    设计要点：

    - **写侧有界**：``write`` 只写定长环形缓冲并登记待处理点数，读取窗口时短暂互斥；
    - **读侧在 GUI 线程**：由本会话创建的定时器按 ``interval``（默认 1/90 秒）
      取数并调用 ``option 追加 + 重绘``，因此不跨线程操作 Qt 对象；
    - **帧合并**：投递频率高于刷新节奏时按时间窗口聚合，一次投递成批入图，
      避免事件队列堆积（堆积会让界面反而更卡）；
    - **空闲期按需更新**：仅在最后一批量程仍待校正时补算一次。

    参数:
        chart: 目标 ``ChartWidget``。
        series: 系列名（``series[].name``）或 0 起序号；缺省取第一个系列。
        window: 保留的最近点数（决定环形缓冲容量与内存上界）。
        interval: 入图节奏（秒），默认 1/90。
        auto_scale: 自动跟随数据范围（默认 True），独立量程计算最多每秒 8 次。
    """

    def __init__(self, chart, series=0, window: int = 20000,
                 interval: float = 1.0 / 90.0, auto_scale: bool = True) -> None:
        from PySide6.QtCore import QTimer
        self.chart = chart
        self.ring = RingBuffer(window)
        self.coalescer = _WindowCoalescer(self.ring, interval)
        self.auto_scale = bool(auto_scale)
        self._series_key = series
        self._alive = True
        self._active = True
        self._last_axis_sync = None
        self._pending_axis = None
        self._axis_version = None
        #: 上一次入图的实际计算耗时（秒），见 :meth:`_on_tick`
        self.last_apply_seconds = 0.0
        #: 相邻两次真正入图的间隔（秒），见 :meth:`_on_tick`
        self.last_apply_interval = 0.0
        self._last_apply_at = 0.0
        self._apply_intervals = []
        self._INTERVAL_WINDOW = 60
        self._timer = QTimer(chart)
        self._timer.setInterval(max(1, int(interval * 1000)))
        self._timer.timeout.connect(self._on_tick)
        # 图表销毁时，连接到图表自身的槽可能已被 Qt 断开。定时器由
        # 图表持有，直接监听其销毁即可让外部仍持有的会话同步失效。
        self._timer.destroyed.connect(self._detach)
        self._timer.start()

    # -- 写侧（任意线程） -------------------------------------------------
    def write(self, values) -> int:
        """写入一个或多个点并返回本批保留点数，可在任意线程调用。"""
        if not self._alive:
            return 0
        return self.coalescer._write(values)[0]

    # -- 读侧（GUI 线程） -------------------------------------------------
    def _on_tick(self) -> None:
        if not self._alive:
            return
        if not self._active:
            self.coalescer.reset()
            self.chart._perf.count("stream_hidden_skip")
            return
        data = self.coalescer.take()
        if data is None:
            if self._pending_axis is not None:
                self._settle_axis()
            return
        t0 = time.perf_counter()
        try:
            self._apply(data)
        except Exception as exc:  # noqa: BLE001 - 单次入图失败不应终止会话
            from ._utils import warn_once
            warn_once("stream-apply", f"实时入图失败: {exc!r}")
        finally:
            now = time.perf_counter()
            #: 上一次入图的实际计算耗时（秒）。它是**纯计算**：不含窗口合成与
            #: 帧缓冲交换的等待，因此与「入图间隔」之差就是合成阻塞——这个
            #: 差额是判断「瓶颈在算法还是在合成」的关键依据。
            self.last_apply_seconds = now - t0
            #: 相邻两次**真正入图**的间隔（秒）；由会话自己记录，因为调用方的
            #: 计时器节奏未必等于入图节奏。瞬时值抖动大（生产者成批到达时
            #: 相邻两次可能只差一两毫秒），故同时维护最近 ``_INTERVAL_WINDOW``
            #: 次的样本，读数应使用 :meth:`mean_apply_interval`。
            if self._last_apply_at:
                dt = now - self._last_apply_at
                self.last_apply_interval = dt
                self._apply_intervals.append(dt)
                del self._apply_intervals[:-self._INTERVAL_WINDOW]
            self._last_apply_at = now

    def mean_apply_interval(self) -> float:
        """最近若干次入图间隔的平均值（秒）；样本不足时回退瞬时值。

        读数应使用本方法而不是 ``last_apply_interval``：后者是瞬时值，在
        「生产者成批到达」时会被压到极小（实测报出过 432 Hz 的假读数），
        平均后才是屏幕每秒真正前进多少次。
        """
        if not self._apply_intervals:
            return self.last_apply_interval
        return sum(self._apply_intervals) / len(self._apply_intervals)

    def set_active(self, active: bool) -> None:
        """切换页面激活状态；恢复后只使用有界缓冲中的最新窗口。"""
        active = bool(active)
        if not self._alive or active == self._active:
            return
        self._active = active
        if not active:
            self._timer.stop()
            self._last_apply_at = 0.0
            return
        self._timer.start()
        self._last_axis_sync = None
        self._pending_axis = None
        data = self.coalescer.take()
        if data is None:
            data = self.ring.read()
        if data is not None:
            self._apply(data)

    def _axis_mode(self, renderer):
        """只有单条自由量程折线可按自身范围加边距，其余由所属坐标系统一统计。"""
        coord = self.chart.coord_for(renderer.opt)
        if coord is None:
            return None
        if coord.kind == "grid":
            axis = coord.x_axis if coord._horizontal_bars else coord.y_axis
        elif coord.kind == "singleAxis":
            axis = coord.axis
        elif coord.kind == "polar":
            axis = coord.radius_axis
        else:
            return None
        if axis.type != "value" or axis._fixed_range():
            return None
        if (coord.kind == "grid" and not coord._horizontal_bars
                and len(self.chart.series_renderers) == 1
                and renderer.opt.get("type", "line") == "line"
                and axis.min is None and axis.max is None):
            return "line"
        return "shared"

    def _settle_axis(self, *, closing=False):
        """最后一批落在限频间隔内时，只校正仍属本次写入的坐标，不重放数据。"""
        pending = self._pending_axis
        if pending is None or self._last_axis_sync is None:
            return
        if not closing and time.monotonic() - self._last_axis_sync < 0.125:
            return
        self._pending_axis = None
        idx = self._resolve_series_index()
        if not self.auto_scale or idx < 0:
            return
        renderer = self.chart.series_renderers[idx]
        if pending != (self.chart._opt_version, idx, renderer._stream_revision):
            return
        mode = self._axis_mode(renderer)
        if not mode:
            return
        coord = self.chart.coord_for(renderer.opt)
        if mode == "line":
            bounds = self._auto_axis_range(renderer.data_view())
            if bounds == coord._stream_y_range:
                return
            coord._stream_y_range = bounds
        self.chart._settle_stream_axes()
        self._last_axis_sync = time.monotonic()

    def _auto_axis_range(self, values):
        """计算带 5% 边距的有限值范围；无有效值时返回 None。"""
        if _np is not None:
            array = _np.asarray(getattr(values, "raw", values), dtype=_np.float64)
            finite = array[_np.isfinite(array)]
            if finite.size == 0:
                return None
            low, high = float(finite.min()), float(finite.max())
        else:
            finite = [float(value) for value in values
                      if math.isfinite(float(value))]
            if not finite:
                return None
            low, high = min(finite), max(finite)
        padding = (high - low) * 0.05 or 1.0
        return low - padding, high + padding

    def _apply(self, data) -> None:
        """把缓冲内容写入系列并请求重绘（保持既有调用语义）。

        ``vals`` 直接透传 ``RingBuffer`` 的窗口快照（独立 ndarray）：
        ``_deep_merge`` 会把 ndarray 按引用包成 ``NumericBuffer``，省掉每帧把
        整个窗口转成 list 的成本（实测 2 万点窗口：``update_option`` 由
        8.75 ms 降到 6.14 ms），同时保住渲染器的矢量映射快路径。

        **补丁必须带上该系列的完整 option**（渲染器当前的 ``opt`` 加新 data），
        而不是只给 ``{"data": ...}``：``update_option`` 的契约是 **list 值整体
        替换**（见 core._deep_merge），只给 ``data`` 会把 ``type`` / ``name`` /
        ``lineStyle`` / ``gpuDirect`` 等调用方选项一并抹掉。RHI 不改变这一语义。
        """
        vals = data
        chart = self.chart
        idx = self._resolve_series_index()
        if idx < 0:
            return
        atomic = getattr(chart, "_apply_stream_data", None)
        if callable(atomic):
            self._pending_axis = None
            renderer = chart.series_renderers[idx]
            mode = self._axis_mode(renderer) if self.auto_scale and len(vals) else None
            if not mode:
                return atomic(vals, series=idx, refresh_axes=False)
            now = time.monotonic()
            if (self._axis_version == chart._opt_version and self._last_axis_sync is not None
                    and now - self._last_axis_sync < 0.125):
                if atomic(vals, series=idx, refresh_axes=False):
                    self._pending_axis = (chart._opt_version, idx, renderer._stream_revision)
                return
            bounds = self._auto_axis_range(vals) if mode == "line" else None
            if atomic(vals, series=idx, y_range=bounds, refresh_axes=True):
                self._last_axis_sync = now
                self._axis_version = chart._opt_version
            return
        # 旧宿主若不支持原子提交，完整保留其他系列及样式。
        setter = getattr(chart, "set_stream_data", None)
        if callable(setter) and not (self.auto_scale and len(vals)):
            return setter(vals, series=idx)
        renderers = chart.series_renderers
        series = [dict(renderer.opt) for renderer in renderers]
        series[idx]["data"] = vals
        patch = {"series": series}
        if self.auto_scale and len(vals):
            bounds = self._auto_axis_range(vals)
            if bounds is not None:
                patch["yAxis"] = {"min": bounds[0], "max": bounds[1]}
        chart.update_option(patch)
        animation = getattr(chart, "anim", None)
        if animation is not None:
            animation.stop()
            animation.set_progress(1.0)

    def _resolve_series_index(self) -> int:
        return _series_position(self.chart.series_renderers, self._series_key)

    # -- 生命周期 ---------------------------------------------------------
    def _detach(self, *_args) -> None:
        """结束后不再参与图表的停用和恢复，也不保留待处理批次。"""
        self._alive = False
        self._active = False
        self._pending_axis = None
        self.coalescer._close()
        sessions = getattr(self.chart, "_streams", None)
        if sessions and self in sessions:
            sessions.remove(self)

    def close(self) -> None:
        """在界面线程结束会话，仅补齐已入图数据的量程，丢弃尚未入图的批次。"""
        if not self._alive:
            return
        try:
            self._settle_axis(closing=True)
        finally:
            self._detach()
            try:
                self._timer.stop()
                self._timer.timeout.disconnect(self._on_tick)
                self._timer.deleteLater()
            except (RuntimeError, TypeError):
                pass

    @property
    def alive(self) -> bool:
        return self._alive

    @property
    def stats(self) -> dict:
        s = self.coalescer.stats
        s["dropped"] = self.ring.dropped
        s["buffered"] = len(self.ring)
        return s
