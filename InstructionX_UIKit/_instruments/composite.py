# -*- coding: utf-8 -*-
"""同一面板时钟下的独立子通道、完整快照核对与时效调度。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import timezone

from PySide6.QtCore import Qt

from .base import PanelInstrument
from .model import DataMap, FrameMeta, Reading, TargetBatch


def _inside(fields,kind):
    if isinstance(fields,Reading):
        fields = fields.value
    if not isinstance(fields,Mapping):
        return
    extra = fields.keys()-kind._fields.keys()
    if extra:
        raise TypeError(f"{kind.__name__} 包含未知字段 {extra}")
    if isinstance(fields,DataMap) and type(fields) not in (DataMap,kind._payload):
        raise TypeError(f"{kind.__name__} 需要 {kind._payload.__name__}")
    for key,cls in getattr(kind,"_parts_spec",getattr(kind,"_instruments",{})).items():
        _inside(fields.get(key),cls)


class Composite(PanelInstrument):
    """组合仪表保留固定子表，支持单独自绘、部分展开或同屏联动。"""

    _parts_spec = {}
    _preferred = (960,504)
    _minimum = (336,282)

    def __init__(self,parent=None,*,clock=None):
        self._parts = {}
        self._refreshing = False
        self._updating_parts = False
        super().__init__(parent,clock=clock)
        for key,cls in self._parts_spec.items():
            child = cls(self,clock=self._clock)
            child.setObjectName("instrument_"+key)
            child.setFocusPolicy(Qt.NoFocus)
            child.hide()
            child.installEventFilter(self)
            self._parts[key] = child
        self._layout_parts()
        self._accessible()

    def instrument(self,key: str):
        """按面板字段获得固定子表，用于配置、文字和读取。通过面板发布数据。"""
        return self._parts[key]

    def _layout_parts(self):
        """子类按当前尺寸安排可见子表。其余仅供取数。"""

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self._layout_parts()

    def _configured(self,previous):
        self._layout_parts()
        self._accessible()

    def _field(self,part,field):
        return self._parts[part]._value(field,trusted=True) if part in self._parts else None

    def _source(self,key):
        part = self._parts.get(key)
        packet = part._channels.packet if part else None
        return (packet.meta.source if packet is not None else "") or self._channels.readings[key].source

    def _provenance(self, key, field, sample=None):
        """从单项、字段、子表到面板依次获取来源及采样时刻。无时间不使用系统时间补齐。"""
        part = self if not key else self._parts[key]
        packet = part._channels.packet
        candidates = (sample, part._channels.readings[field], packet.meta if packet is not None else None,
                      self._channels.readings.get(key), self.frame().meta if self.frame() is not None else None)
        source = next((v.source for v in candidates if getattr(v, "source", "")), "")
        stamp = next((v.sampled_at for v in candidates if getattr(v, "sampled_at", None)), None)
        time = (stamp.astimezone(timezone.utc).strftime("%H:%M:%S")+" "+self._text("unit.UTC", "UTC")
                if stamp else self._text("missing"))
        return (source or self._text("unknown"))+"   ·   "+time

    def _aligned(self,*keys):
        """全无时间的静态输入可以组合，混合时钟或超差不能做空间联动。"""
        if self.frame() is None:
            return False
        stamps = []
        for key in keys:
            if self.quality(key)!="valid":
                return False
            packet = self._parts[key]._channels.packet
            if packet is None or packet.meta.status(self._now())!="valid":
                return False
            stamps.append(packet.meta.sampled_at or self._channels.readings[key].sampled_at)
        if self.frame().meta.sampled_at:
            stamps.append(self.frame().meta.sampled_at)
        return (not any(stamps) or all(stamps) and
                (max(stamps)-min(stamps)).total_seconds()*1000<=self._config["max_skew_ms"])

    def set_frame(self,payload):
        """原子提交各独立输入。未知嵌套字段在发布前报错。"""
        self._check_thread()
        _inside(payload,type(self))
        super().set_frame(payload)

    def reset_stream(self):
        """清空面板和各个子表的会话序号、数据及视觉状态。"""
        self._check_thread()
        for part in self._parts.values():
            part.reset_stream()
        super().reset_stream()

    def activate_session(self,source: str,session: str,channel: str=""):
        """对同一个来源和通道启用新会话，保留其他来源。"""
        super().activate_session(source,session,channel)
        for part in self._parts.values():
            part.activate_session(source,session,channel)

    def _accessible(self):
        # 子表先替换输入，待选中设备按新帧重新定位后，再统一发布可访问描述。
        if not self._updating_parts:
            super()._accessible()

    def _sync(self,now,previous,published):
        # 子表独立判定各自序号。父级质量变化时不可重发一个无接收时刻的旧数据来续期。
        self._refreshing = not published
        self._updating_parts = True
        try:
            super()._sync(now,previous,published)
            if not published:
                for part in self._parts.values():
                    part.refresh_data()
            self._reconcile()
            self._after_sync()
        finally:
            self._refreshing = False
            self._updating_parts = False
        self._schedule(now)
        self._accessible()
        self._update_data()

    def _after_sync(self):
        """全部子表更新后再同步联动选择和依赖子表的图层。"""

    def _next_deadline(self):
        # 复合页内的隐藏仪表不启动自己的定时器，最早过期时间逐级交给可见宿主。
        pending = [self._channels.deadline]
        for part in self._parts.values():
            end = part._next_deadline() if isinstance(part, Composite) else part._channels.deadline
            if end is not None:
                pending.append(end)
        return min((d for d in pending if d is not None), default=None)

    def _schedule(self,now):
        own = self._channels.deadline
        try:
            self._channels.deadline = self._next_deadline()
            super()._schedule(now)
        finally:
            self._channels.deadline = own

    def _deliver(self,key,child,payload):
        child._publish(payload)

    def _changed(self,previous):
        for key,child in self._parts.items():
            fields = self._value(key,trusted=True)
            if fields is not None and self._refreshing:
                continue
            if fields is None:
                self._deliver(key,child,None)
                continue
            reading = self._channels.readings[key]
            meta = fields.meta if isinstance(fields,DataMap) else FrameMeta()
            if meta.sampled_at is None and reading.sampled_at:
                meta = replace(meta,sampled_at=reading.sampled_at)
            if child._payload is not TargetBatch and not meta.source and reading.source:
                meta = replace(meta,source=reading.source)
            payload = child._payload(fields,meta=meta)
            self._deliver(key,child,payload)

    def _reconcile(self):
        packet = self.frame()
        if packet is None:
            return
        updates = {}
        for key,child in self._parts.items():
            fields = child._channels.packet
            if fields is not None and self.quality(key)=="valid" and packet.get(key) is not fields:
                raw = packet.get(key)
                updates[key] = replace(raw,value=fields) if isinstance(raw,Reading) else fields
                self._channels.readings[key] = replace(self._channels.readings[key],value=fields)
        if updates:
            self._channels.packet = type(packet)(dict(packet)|updates,meta=packet.meta)

    def _summary(self):
        return " · ".join(self._name(k)+" "+(v._summary() if self.quality(k)=="valid"
                         else self._text(self.quality(k))) for k,v in self._parts.items())
