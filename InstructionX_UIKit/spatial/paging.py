# -*- coding: utf-8 -*-
"""按可见区域申请不可变页。宿主选择磁盘、网络或内存，控件只发请求与取消。"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from time import monotonic_ns

from PySide6.QtCore import QTimer, Qt

from .camera import _vector
from .gaussian import GaussianBlock
from .index import BlockRequest, PagePlan, PagingPolicy, SceneIndex, _contains
from .model import CloudBlock
from .render import CloudDraw


_EMPTY = PagePlan((), (), (), (), frozenset(), frozenset(), ())


@dataclass(frozen=True, slots=True, eq=False)
class _Page:
    payload: object
    draw: object
    size: int


class Paging:
    """有界后台请求、分帧上传与精度切换。所有 QWidget 调用均在 GUI 线程。"""

    def _init_paging(self):
        self._page_timer = QTimer(self)
        self._page_timer.setSingleShot(True)
        self._page_timer.setTimerType(Qt.PreciseTimer)
        self._page_timer.timeout.connect(self._plan_pages)
        self._index = None
        self._paging = PagingPolicy()
        self._pages = OrderedDict()
        self._ready = set()
        self._wanted = {}
        self._faults = {}
        self._request_serial = self._cancelled = self._late = self._evictions = 0
        self._peak_pages = self._pressure = self._pressure_begin = self._pressure_duration = 0
        self._hotspots = ()
        self._plan = _EMPTY
        self._plan_queued = self._planning = self._exhausted = False
        self._refine = None

    @property
    def scene_index(self):
        return self._index

    @property
    def paging_policy(self):
        return self._paging

    def _page_stats(self):
        index = self._index
        if index is None:
            return {}
        plan = self._plan
        used = sum(p.size for p in self._pages.values())
        return dict(total=index.count, resident=sum(index.by_id[k].count for k in self._pages),
                    visible=sum(index.by_id[k].count for k in plan.display),
                    target=sum(index.by_id[k].count for k in plan.target), index_version=index.version,
                    ready=len(self._ready), resident_bytes=used, peak_bytes=self._peak_pages,
                    plan_pending=self._plan_queued or self._planning, pending=len(self._wanted),
                    display=plan.display, coarse=plan.coarse, holes=plan.holes,
                    prefetch=len(plan.prefetch), prefetch_ready=sum(k in self._ready for k in plan.prefetch),
                    levels=tuple(sorted({index.levels[k] for k in plan.display})),
                    late=self._late, cancelled=self._cancelled, evictions=self._evictions,
                    failures=dict(self._faults), exhausted=self._exhausted, pressure=self._pressure,
                    degraded_ns=self._pressure_duration + (
                        monotonic_ns()-self._pressure_begin if self._pressure_begin else 0))

    def _cancel_pages(self, keys):
        removed = tuple(self._wanted.pop(k) for k in tuple(keys) if k in self._wanted)
        if removed:
            self._cancelled += len(removed)
            self.blocks_cancelled.emit(removed)

    def _cancel_refinement(self):
        self._refine = None
        if self._hint == "partial":
            self._hint = ""
            self._update_feedback()

    @staticmethod
    def _page_point(hit, keys):
        return hit is not None and hit.snap == "point" and not hit.dynamic and hit.object_id in keys

    def _branch_contains(self, parent, key):
        while key is not None:
            if key == parent:
                return True
            key = self._index.by_id[key].parent
        return False

    def _hide_pages(self):
        self._page_timer.stop()
        self._plan_queued = False
        self._cancel_pages(tuple(self._wanted))
        self._cancel_refinement()

    def _reset_pages(self):
        self._index = None
        self._hide_pages()
        self._plan = _EMPTY
        self._pages.clear()
        self._ready.clear()
        self._faults.clear()
        self._hotspots = ()
        self._pressure = self._pressure_begin = self._pressure_duration = 0
        self._peak_pages = self._cancelled = self._late = self._evictions = 0
        self._exhausted = False

    def _device_changed(self):
        self._ready.clear()
        self._plan = _EMPTY
        self._hide_pages()
        self._schedule_pages()

    def set_scene_index(self, index, *, policy=None):
        """绑定当前场景。传 None 清除分层资源。相同版本只允许同一不可变对象。"""
        self._check_thread()
        if index is None:
            if self._index is None:
                return
            if any(self._page_point(s, self._index.by_id) for s in self._endpoints()):
                self._measurement = self._anchor = None
            if self._page_point(self.selection, self._index.by_id):
                self.clear_selection()
            self._reset_pages()
            self._feedback_pages()
            self._update_feedback()
            self._refresh()
            return
        if not isinstance(index, SceneIndex) or policy is not None and not isinstance(policy, PagingPolicy):
            raise TypeError("index")
        previous = self._index
        if (self._session is None or index.frame_id != self._fixed
                or any(b.block_id in index.by_id for b in (*self.scene.clouds, *self.scene.gaussians))
                or previous is not None and previous is not index and index.version <= previous.version):
            raise ValueError("scope/version")
        if previous is not None and previous is not index:
            changed = index.invalidated(previous)
            for key in changed:
                self._pages.pop(key, None)
                self._ready.discard(key)
            if self._page_point(self.selection, changed):
                self.clear_selection()
            if any(self._page_point(s, changed) for s in self._endpoints()):
                self._measurement = self._anchor = None
        self._index = index
        self._hide_pages()
        self._faults.clear()
        self._plan = _EMPTY
        if policy is not None:
            self._paging = policy
        if sum(p.size for p in self._pages.values()) > self._paging.available:
            self._ready.clear()
            self._pages.clear()
        self._plan_pages()
        self._update_feedback()
        self._refresh()

    def _endpoints(self):
        return ((self._measurement.start, self._measurement.end) if self._measurement is not None
                else (self._anchor,))

    def set_hotspots(self, points):
        """以世界坐标指定需优先细化的区域，半径取自 PagingPolicy。"""
        self._check_thread()
        locations = tuple(_vector(p) for p in points)
        if len(locations) > 256:
            raise ValueError("hotspots")
        self._hotspots = locations
        self._schedule_pages()

    def report_pressure(self, overloaded):
        """宿主可按实际帧预算通知过载。固定画质不改变层级，实时优先分级降档并恢复。"""
        self._check_thread()
        if self._policy.quality != "realtime":
            return
        self._set_pressure(max(0, min(4, self._pressure+(1 if overloaded else -1))))

    def _set_pressure(self, level):
        if level == self._pressure:
            return
        if not self._pressure:
            self._pressure_begin = monotonic_ns()
        elif not level:
            self._pressure_duration += monotonic_ns()-self._pressure_begin
            self._pressure_begin = 0
        self._pressure = level
        if self._index is not None:
            self._schedule_pages()
            self._update_feedback()
            self._refresh()

    def _schedule_pages(self):
        if self._index is not None and self._active and not self._resync:
            # 超时检查也复用这个定时器，只有重新规划会使当前可见统计过期。
            self._plan_queued = True
            self._page_timer.start(0)

    def _page_context(self):
        return (self._session, self.scene.revision, self._index.version, self._generation,
                self._camera_revision, (self.width(), self.height(), self.devicePixelRatioF()))

    def _matches_request(self, request):
        if (not isinstance(request, BlockRequest) or self._index is None
                or not self._active or self._resync):
            return False
        key = request.info.block_id
        return (self._wanted.get(key) == request
                and self._page_context() == (request.scope, request.scene_revision, request.index_version,
                                              request.generation, request.camera_revision, request.viewport))

    def _current_request(self, request):
        return self._matches_request(request) and request.deadline_ns > monotonic_ns()

    def _page_fail(self, key, reason):
        self._faults[key] = str(reason)
        self._wanted.pop(key, None)
        self.block_failed.emit(key, str(reason))

    def fail_block(self, request, reason):
        """宿主可报告失败。只有显式 retry_blocks 或新索引才重新申请失败块。"""
        self._check_thread()
        if not self._current_request(request):
            return False
        self._page_fail(request.info.block_id, reason)
        self._schedule_pages()
        self._refresh()
        return True

    def retry_blocks(self):
        self._check_thread()
        self._faults.clear()
        self._schedule_pages()

    def _plan_pages(self):
        self._plan_queued = False
        if self._index is None or not self._active or self._resync:
            return
        if self._planning:
            self._schedule_pages()
            return
        self._planning = True
        try:
            self._update_pages()
        finally:
            self._planning = False

    def _update_pages(self):
        index, policy = self._index, self._paging
        old = self._plan
        if self._surface is None:
            self._ready.update(self._pages)
        pinned = {s.object_id for s in (self.selection, *self._endpoints()) if self._page_point(s, index.by_id)
                  and not s.approximate}
        hot = self._hotspots
        if self.pose is not None and policy.near_distance:
            hot += (self.pose.translation,)
        if self._refine is not None:
            hot += (self._refine[0].point,)
        dpr = self.devicePixelRatioF()
        pad = self._diameter
        if index._has_gaussians:
            pad = max(pad, self.gaussian_policy._screen_pad(dpr))
        plan = index.plan(self.camera, self._ready, dpr=dpr, policy=policy,
                          hidden=self._hidden, refined=old.refined, pinned=pinned, hotspots=hot,
                          pad=pad, realtime=self._policy.quality == "realtime", pressure=self._pressure)
        self._plan = plan
        needed = set(plan.wanted)
        necessary = needed.union(plan.target, plan.refined, plan.protected)
        expired = []
        if self._wanted:
            context = self._page_context()

            def changed():
                # 宿主可能在取消或超时回调中同步切换相机、索引或会话。
                return (self._plan is not plan or not self._active or self._resync
                        or index is not self._index or self._page_context() != context)

            for key, request in tuple(self._wanted.items()):
                if key not in needed or not self._matches_request(request):
                    expired.append(key)
                elif request.deadline_ns <= monotonic_ns():
                    expired.append(key)
                    self._faults[key] = "timeout"
                    self.block_failed.emit(key, "timeout")
                    if changed():
                        return
            self._cancel_pages(expired)
            if changed():
                return
        for key in plan.display:
            self._pages.move_to_end(key)
        self._exhausted = False
        reserved = sum(p.size for p in self._pages.values()) + sum(q.info.estimated_bytes for q in self._wanted.values())
        new = []
        for key in plan.wanted:
            if key in self._pages or key in self._wanted or key in self._faults:
                continue
            if len(self._wanted) >= policy.max_pending:
                break
            info = index.by_id[key]
            while reserved + info.estimated_bytes > policy.available:
                remove = next((k for k in self._pages if k not in necessary), None)
                if remove is None:
                    break
                reserved -= self._pages.pop(remove).size
                self._ready.discard(remove)
                self._evictions += 1
            if reserved + info.estimated_bytes > policy.available:
                self._exhausted = True
                continue
            self._request_serial += 1
            req = BlockRequest(self._request_serial, info, *self._page_context(), monotonic_ns()+policy.request_ns)
            self._wanted[key] = req
            reserved += info.estimated_bytes
            new.append(req)
        if self._wanted:
            deadline = min(q.deadline_ns for q in self._wanted.values())
            delay = (deadline-monotonic_ns()+999_999)//1_000_000
            self._page_timer.start(max(1, min(2_147_483_647, delay)))
        if new:
            self.blocks_requested.emit(tuple(new))
        if index is self._index:
            if self._refine is not None:
                self._finish_refinement()
            self._feedback_pages()
            if plan != old or self._page_uploads() or new or expired:
                self._refresh()

    def submit_cloud_blocks(self, deliveries):
        """按 (BlockRequest, CloudBlock) 对提交。返回通过校验的页数。"""
        return self._accept_pages(deliveries, "cloud")

    def submit_gaussian_blocks(self, deliveries):
        """按 (BlockRequest, GaussianBlock) 提交已解码的高斯块。"""
        return self._accept_pages(deliveries, "gaussian")

    def _accept_pages(self, deliveries, kind):
        self._check_thread()
        accepted = 0
        for request, block in deliveries:
            if not self._current_request(request):
                self._late += 1
                continue
            info = request.info
            key = info.block_id
            if info.kind != kind:
                raise ValueError("kind")
            if kind == "cloud":
                if not isinstance(block, CloudBlock) or not block.deskewed:
                    self._page_fail(key, "format")
                    continue
                count, size = len(block.xyz), max(block.nbytes, len(block.xyz)*28)
            else:
                if not isinstance(block, GaussianBlock):
                    self._page_fail(key, "format")
                    continue
                count, size = len(block.centers), block.nbytes
            if (key != block.block_id or info.revision != block.revision or count != info.count
                    or block.frame_id != self._fixed or block.layer != info.layer
                    or info.origin is not None and info.origin != block.origin
                    or not _contains(info.bounds, block.bounds)):
                self._page_fail(key, "metadata")
                continue
            if size > info.estimated_bytes:
                self._page_fail(key, "bytes")
                continue
            draw = (CloudDraw.make(block, approximate=bool(self._index.children[key]))
                    if kind == "cloud" else block)
            self._pages[key] = _Page(block, draw, size)
            self._wanted.pop(key)
            self._peak_pages = max(self._peak_pages, sum(p.size for p in self._pages.values()))
            accepted += 1
        self._schedule_pages()
        return accepted

    def _indexed_clouds(self):
        return tuple(self._pages[k].draw for k in self._plan.display if k in self._pages
                     and isinstance(self._pages[k].payload, CloudBlock) and k in self._ready
                     and self.layer_visible(self._pages[k].payload.layer))

    def _page_uploads(self):
        if self._index is None or self._resync:
            return ()
        return tuple(self._pages[k].draw for k in self._plan.wanted
                     if k in self._pages and k not in self._ready and k not in self._faults)

    def _uploaded_pages(self, completed, rejected=()):
        for block, reason in rejected:
            page = self._pages.get(block.block_id)
            if page is not None and page.payload is block:
                self._page_fail(block.block_id, reason)
        for block in completed:
            page = self._pages.get(block.block_id)
            if page is not None and page.payload is block:
                self._ready.add(block.block_id)
        if completed or rejected or self._page_uploads():
            self._schedule_pages()
