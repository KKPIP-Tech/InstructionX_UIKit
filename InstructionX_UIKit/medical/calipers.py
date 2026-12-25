# -*- coding: utf-8 -*-
"""安装在波形或心电视口上的双卡尺。几何可缩放，锚点永远回到原样本。"""

from __future__ import annotations

from collections import deque

from PySide6.QtCore import QObject, Qt, Signal

from .annotations import decode_annotations, encode_annotations
from .documents import Annotation
from .models import DocumentRef
from .source import MedicalError
from .wave import WaveformView
from ._caliper_scene import CaliperScene


def _anchor(sample):
    channel = sample.channel
    return dict(channel=channel.key, sequence=sample.sequence, segment=sample.segment,
                stamp=sample.time_ns, revision=sample.revision, unit=channel.unit,
                scale=channel.scale, zero=channel.zero, calibration=channel.calibration)


class SignalCaliperLayer(CaliperScene, QObject):
    """在已安装的画布上绘制。每个视口同时只激活一对卡尺。"""

    interval_changed = Signal(object)

    def __init__(self, view: WaveformView, *, channels=(), channel=None):
        if not isinstance(view, WaveformView) or view._layer_tool is not None:
            raise ValueError("caliper.host")
        super().__init__(view)
        self._channels = tuple(channels)
        self._channel = channel
        self._points = {}
        self._active = "A"
        self._mode = "dual"
        self._aligned = self._snap = self._visible = True
        self._dragging = False
        self._pending = {}
        self._history = deque(maxlen=128)
        self._revision = 0
        self._origin = None
        view._layer_tool = self
        self.reset()

    @property
    def visible(self):
        """返回此层当前是否可见。"""
        return self._visible

    def set_visible(self, visible):
        """隐藏时不再截获宿主的鼠标和键盘事件。"""
        self._visible = bool(visible)
        self.parent()._refresh()

    def detach(self):
        """移除卡尺并归还宿主输入。"""
        view = self.parent()
        if view is not None and view._layer_tool is self:
            view._layer_tool = None
            view._refresh()
        self.deleteLater()

    def set_mode(self, mode):
        """选择 single、dual 或 interval。单游标模式不报告差值。"""
        if mode not in ("single", "dual", "interval"):
            raise ValueError("mode")
        self._mode = mode
        self._active = "A"
        self._emit()

    def set_aligned(self, enabled):
        """是否在所有通道绘制同一时间的游标。"""
        self._aligned = bool(enabled)
        self.parent()._refresh()

    def set_snap(self, enabled):
        """关闭吸附时拖动线跟随指针，端点读数仍明确落在最近原样本。"""
        self._snap = bool(enabled)
        self._pending.clear()
        self.parent()._refresh()

    def _names(self):
        view = self.parent()
        keys = self._channels or view._selected or tuple(view._series)
        return [name for name in keys if name in view._series]

    def reset(self):
        """丢弃旧锚点与撤销栈，在可见数据中重建游标。"""
        self._points.clear()
        self._pending.clear()
        self._history.clear()
        self._revision += 1
        self._origin = None
        self._active = "A"
        self._dragging = False
        self._ensure()
        self.parent()._refresh()

    def _ensure(self):
        view = self.parent()
        names = self._names()
        if not names or view.document is None:
            return
        if self._origin is not view.document:
            self._points.clear()
            self._history.clear()
            self._origin = view.document
            self._pending.clear()
        if self._points:
            return
        key = self._channel if self._channel in names else names[0]
        a, b = view.visible_range
        t = view._series[key]
        i, j = t.range_indices((a, b))
        if i < j:
            self._points = {k: (key, t.index_at(a+int((b-a)*fraction)))
                            for k, fraction in (("A", .30), ("B", .533333333))}

    def _emit(self):
        self._revision += 1
        self.parent()._refresh()
        self.interval_changed.emit(self.interval())

    def set_cursor(self, cursor, channel, sequence, *, segment=None):
        """按原采样序号定位。分段中重用序号时还需给出 segment。"""
        view = self.parent()
        if cursor not in ("A", "B") or channel not in self._names():
            raise ValueError("caliper.cursor")
        if view.viewing_mode == "live":
            view.freeze()
        data = view._series[channel]
        indices = [int(data.offsets[i])+sequence-block.first_seq
                   for i, (block, _) in enumerate(data.entries)
                   if block.first_seq <= sequence < block.end_seq and (segment is None or block.segment == segment)]
        if len(indices) != 1 or type(sequence) is not int:
            raise ValueError("caliper.sample")
        self._ensure()
        self._active = cursor
        self._place(channel, indices[0])

    def _place(self, channel, index, *, save=True):
        if save:
            self._history.append(dict(self._points))
        self._points[self._active] = (channel, index)
        self._channel = channel
        self._emit()

    def undo(self):
        """撤销最近一次游标操作。"""
        if self._history:
            self._points = self._history.pop()
            self._pending.clear()
            self._emit()
            return True
        return False

    def interval(self):
        """返回 B−A 的源时差与带符号的幅值差，失效时保留两个端点及原因。"""
        self._ensure()
        view = self.parent()
        samples = {k: view._series[name].sample(idx) for k, (name, idx) in self._points.items()}
        a, b = samples.get("A"), samples.get("B") if self._mode != "single" else None
        result = dict(a=a, b=b, delta_ns=None, delta_value=None, unit="", reason="", gap_ns=0,
                      token=view.document.token if view.document else None, revision=self._revision)
        if a is None or b is None:
            result["reason"] = "choose"
            return result
        lo, hi = sorted((a.time_ns, b.time_ns))
        for name in {a.channel.key, b.channel.key}:
            data = view._series[name]
            i, j = data.index_at(lo), data.index_at(hi)
            if (not data.continuous(i, j) or data.sample_at(lo) is None or data.sample_at(hi) is None):
                result["reason"] = "acrossGap"
                result["gap_ns"] = sum(v-u for u, v in data.gaps((lo, hi)))
                return result
        result["delta_ns"] = b.time_ns-a.time_ns
        if a.channel.unit != b.channel.unit:
            result["reason"] = "notSameUnit"
        elif a.value is None or b.value is None:
            result["reason"] = "noPair"
        else:
            result.update(delta_value=b.value-a.value, unit=b.channel.unit)
        return result

    def export_json(self, *, key="interval"):
        """生成包含时基、标定和序号的独立 JSON，不写入原始记录。"""
        result = self.interval()
        if not result["a"] or self._mode != "single" and not result["b"]:
            raise MedicalError("annotation.empty")
        anchors = tuple(_anchor(s) for s in (result["a"], result["b"]) if s is not None)
        item = Annotation(DocumentRef(result["token"], key), key, "signal.caliper", anchors,
                          "sample", self._revision, {"mode": self._mode})
        return encode_annotations((item,))

    def import_json(self, data):
        """核对来源代次、段、序号、校准和时间。不接受引用错位或不识别的版本。"""
        view = self.parent()
        items = decode_annotations(data)
        if len(items) != 1 or items[0].kind != "signal.caliper" or items[0].space != "sample":
            raise MedicalError("annotation.kind")
        item = items[0]
        if view.document is None or item.ref != DocumentRef(view.document.token, item.key):
            raise MedicalError("annotation.source")
        mode = item.metadata.get("mode")
        if (mode not in ("single", "dual", "interval") or len(item.metadata) != 1
                or len(item.anchors) != (1 if mode == "single" else 2)):
            raise MedicalError("annotation.fields")
        result = {}
        try:
            for k, anchor in zip(("A", "B"), item.anchors):
                name = anchor["channel"]
                if name not in self._names():
                    raise MedicalError("annotation.channel")
                t = view._series[name]
                i = t.index_at(anchor["stamp"])
                if _anchor(t.sample(i)) != dict(anchor):
                    raise MedicalError("annotation.anchor")
                result[k] = name, i
        except (KeyError, TypeError, IndexError):
            raise MedicalError("annotation.anchor") from None
        if view.viewing_mode == "live":
            raise MedicalError("annotation.freeze")
        self._history.clear()
        self._pending.clear()
        self._origin = view.document
        self._mode, self._points, self._active = mode, result, "A"
        self._revision = item.revision
        self._channel = result["A"][0]
        view._refresh()
        self.interval_changed.emit(self.interval())
