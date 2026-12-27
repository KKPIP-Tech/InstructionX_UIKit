# -*- coding: utf-8 -*-
"""空间数据的状态文案与无障碍说明。只在语义变化时更新 Qt 属性。"""

from ..accessibility import set_accessible


class Feedback:
    def _init_feedback(self):
        self._spoken = ("", "")
        self._was_present = set()
        self._sync_reason = self._rejection_reason = ""
        self._loop_revision = None
        self._page_status = ""
        self._surface_warning = ""
        self._follow_warning = False
        self._update_feedback()

    def _retranslate(self):
        self._update_feedback()
        self._refresh()

    def _status_channels(self):
        # 宿主可以主动停用扫描图层。仅省略该通道的空状态，保留真实异常及独立诊断。
        for channel, state in self._states.items():
            if channel == "scan" and state.quality == "missing" and not self.layer_visible("scan"):
                continue
            yield channel, state

    def _status_key(self):
        if self._resync:
            return "resync"
        if self._rejection_reason:
            return "noTransform" if self._rejection_reason in (
                "missing_transform", "extrapolation", "gap", "parent/order", "cycle") else "unusable"
        for quality, key in (("invalid", "unusable"), ("stale", "expired"), ("missing", "missing"),
                             ("suspect", "suspect")):
            if any(s.quality == quality and (k in self._was_present or
                    k == "pose" and self._follow_target is None and self._follow_warning)
                   for k, s in self._status_channels()):
                return key
        if self._follow_warning:
            return "followLost"
        return ""

    def _status_details(self):
        result = []
        if self._resync:
            result.append(self._text("resyncDetail", revision=self.scene.revision, reason=self._sync_reason))
        if self._rejection_reason:
            result.append(self._text("rejection", reason=self._rejection_reason))
        for key, state in self._status_channels():
            if state.quality == "valid" or state.sample_ns is None and key not in self._was_present:
                continue
            reason = state.reason
            if reason in ("missing", "clock", "ttl", "age"):
                reason = self._text("cause_"+reason)
            text = self._text("sourceDetail", source=state.source or "—", channel=self._text(key+"Channel"),
                              status=self._text("state_"+state.quality),
                              time="—" if state.sample_ns is None else f"{state.sample_ns/1.e9:.3f}",
                              reason=reason)
            result.append(text.strip())
        if self._follow_warning:
            result.append(self._text("followLost"))
        if self._failure:
            result.append(self._text("fallback", reason=self._failure))
        if self._loop_revision is not None:
            result.append(self._text("loop", revision=self._loop_revision))
        return result

    def _status_transition(self):
        lost = self.camera.camera == 2 and self._follow_position() is None
        if lost != self._follow_warning:
            self._follow_warning = lost
            self._update_feedback()

    def _set_hit_hint(self, key):
        """让拾取与目标操作的临时提示在画面和读屏摘要中同时变化。"""
        if key != self._hint:
            self._hint = key
            self._update_feedback()
            self._refresh()

    def _update_feedback(self):
        if not hasattr(self, "_spoken"):
            return
        text = self._text
        scene = self.scene
        counts = (sum(len(b.xyz) for b in scene.clouds), len(scene.entities),
                  sum(len(b.centers) for b in scene.gaussians), self._index.count if self._index else 0)
        details = [text("summary", points=counts[0], objects=counts[1], gaussians=counts[2], indexed=counts[3])
                   if any(counts) else text(self.runtime_policy.mode if self._frame else "empty")]
        hit = self.selection
        if hit is not None:
            details.append(text("selected", layer=hit.layer, object=hit.object_id, frame=hit.frame_id,
                                index="—" if hit.source_id is None else hit.source_id))
        if (m := self.measurement) is not None:
            details.append(text("measured", distance=f"{m.distance:.3f}", horizontal=f"{m.horizontal:.3f}",
                                dz=f"{m.delta_z:+.3f}"))
        details.extend(self._status_details())
        for key in dict.fromkeys((self._page_status, self._surface_warning, self._hint)):
            if key:
                details.append(text(key))
        if self._index is not None and self._pressure:
            details.append(text("adjusted", level=self._pressure))
        if self.intent_state.phase != "idle":
            details.extend((text(self.intent_state.phase), self.intent_state.reason))
        details.append(text("help"))
        name, description = self._spoken
        new = text("name"), " · ".join(filter(None, details))
        # 尊重宿主通过 QWidget setter 单独指定的名称和说明。
        if new[0] != name and self.accessibleName() == name:
            set_accessible(self, name=new[0])
        if new[1] != description and self.accessibleDescription() == description:
            set_accessible(self, description=new[1])
        self._spoken = new

    def _feedback_pages(self):
        key = ("pageError" if self._faults or self._exhausted else "pageLoading" if self._plan.holes
               else "partial" if self._plan.coarse else "")
        if key != self._page_status:
            self._page_status = key
            self._update_feedback()

    def _feedback_surface(self, key):
        if self._surface_warning != key:
            self._surface_warning = key
            self._update_feedback()
