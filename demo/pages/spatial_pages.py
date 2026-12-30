# -*- coding: utf-8 -*-
"""按原始测站构建本机分页缓存。文件读写、取消和校验都是 Demo 的职责。"""

from concurrent.futures import CancelledError
from dataclasses import asdict, dataclass
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from uuid import uuid4

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal

from InstructionX_UIKit.spatial import BlockInfo, CloudBlock, SceneIndex

from . import spatial_data as data


@dataclass(frozen=True)
class PagedSequence(data.Sequence):
    index: SceneIndex
    folder: Path
    intensity: bool

    @property
    def count(self):
        return self.index.count

    def read(self, info):
        if self.index.by_id.get(info.block_id) != info:
            raise ValueError("索引已变化")
        path = self.folder / (info.digest+".npz")
        if (not path.resolve().is_relative_to(self.folder.resolve()) or
                path.stat().st_size != info.compressed_bytes or path.stat().st_size > 32 << 20):
            raise ValueError("分块大小异常")
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != info.digest:
            raise ValueError("缓存校验失败")
        with np.load(BytesIO(raw), allow_pickle=False) as src:
            cols = {key: src[key] for key in src.files if key != "source_offset"}
            offset = int(src["source_offset"].item())
        return CloudBlock(info.block_id, origin=info.origin, revision=info.revision,
                          layer=info.layer, source_offset=offset, **cols)


def _write(path, raw):
    if path.exists() and path.stat().st_size == len(raw) and path.read_bytes() == raw:
        return
    target = path.with_suffix("."+uuid4().hex+".part")
    try:
        target.write_bytes(raw)
        target.replace(path)
    finally:
        target.unlink(missing_ok=True)


def _store(folder, block, *, parent=None, bounds=None, error=0.):
    stream = BytesIO()
    attrs = {name: getattr(block, name) for name in
             ("xyz", "intensity", "ring", "time_offset_ns", "source_ids") if getattr(block, name) is not None}
    np.savez(stream, **attrs, source_offset=block.source_offset)
    raw = stream.getvalue()
    digest = sha256(raw).hexdigest()
    _write(folder/(digest+".npz"), raw)
    return BlockInfo(block.block_id, bounds or block.bounds, len(block.xyz), block.revision,
                     origin=block.origin, parent=parent, error=error, digest=digest, compressed_bytes=len(raw),
                     bytes_per_element=max(28, (block.nbytes+len(block.xyz)-1)//len(block.xyz)))


def _coarse(station, blocks):
    samples, locations, colors = [], [], []
    for block in blocks:
        step = max(2, len(block.xyz)//1024)
        samples.append(block.xyz[::step]+np.asarray(block.origin))
        locations.append(np.arange(0, len(block.xyz), step, dtype=np.int64)+block.source_offset)
        if block.intensity is not None:
            colors.append(block.intensity[::step])
    return CloudBlock.from_xyz(f"station/{station}", np.vstack(samples), revision=1, source_ids=np.concatenate(locations),
                               intensity=np.concatenate(colors) if len(colors) == len(blocks) else None)


def _manifest(folder, info):
    cache = folder/"index.json"
    if not cache.is_file() or cache.stat().st_size > 16 << 20:
        return None
    try:
        record = json.loads(cache.read_text(encoding="utf-8"))
        if record["source"] != info:
            return None
        index = SceneIndex(tuple(BlockInfo(**b) for b in record["blocks"]), version=1)
        if not index.count or not all(len(b.digest) == 64 and b.digest.isalnum() and
                (folder/(b.digest+".npz")).is_file() for b in index.blocks):
            return None
        bounds = np.asarray(record["bounds"], float)
        if bounds.shape != (2, 3) or not np.isfinite(bounds).all():
            return None
        return index, bounds, bool(record["intensity"])
    except (KeyError, OSError, ValueError, TypeError):
        return None


def build(path, *, cancelled, progress=None):
    """首次按站转换，随后只读取索引。所有衍生文件位于样本文件夹的隐藏子目录。"""
    path = Path(path)
    folder = path.parent/".spatial-cache"/path.stem
    if not folder.resolve().is_relative_to(path.parent.resolve()):
        raise ValueError("缓存目录异常")
    files = data._Files(path)
    try:
        positions, times, ids = data._poses(files)
    finally:
        files.close()
    paths = (path,) if path.is_file() else (path/"leica"/"pose_scanner_leica.csv",
                                             *(path/"csv_global"/f"PointCloud{i}.csv" for i in ids))
    info = [[p.stat().st_size, p.stat().st_mtime_ns] for p in paths]
    state = _manifest(folder, info)
    if state is None:
        folder.mkdir(parents=True, exist_ok=True)
        metadata, probes = [], []
        intensity = True
        for n, station in enumerate(ids):
            if cancelled():
                raise InterruptedError()
            pages = data.scan_blocks(path, station, layer="cloud")
            coarse = _coarse(station, pages)
            intensity &= coarse.intensity is not None
            probes.append(coarse.world_xyz())
            bounds = np.array([coarse.bounds, *(b.bounds for b in pages)])
            lo, hi = bounds[:, 0].min(axis=0), bounds[:, 1].max(axis=0)
            bound = float(np.linalg.norm(hi-lo))
            metadata.append(_store(folder, coarse, bounds=(lo, hi), error=bound))
            for block in pages:
                if cancelled():
                    raise InterruptedError()
                metadata.append(_store(folder, block, parent=coarse.block_id))
            if progress:
                progress(n+1, len(ids))
        index = SceneIndex(tuple(metadata), version=1)
        lo, hi = np.percentile(np.vstack(probes), [1., 99.], axis=0)
        bounds = np.array((np.minimum(lo, positions[:, :3, 3].min(axis=0)),
                           np.maximum(hi, positions[:, :3, 3].max(axis=0))))
        record = dict(source=info, intensity=intensity, bounds=bounds.tolist(), blocks=[asdict(b) for b in metadata])
        if not cancelled():
            _write(folder/"index.json", json.dumps(record, ensure_ascii=False).encode())
    else:
        index, bounds, intensity = state
    return PagedSequence(path.stem, (), positions, times, ids, tuple(bounds), True, index, folder, intensity)


class PageReader(QObject):
    """每个逻辑块同时最多一个读取任务。视角变化可复用同一不可变文件读取结果。"""

    changed = Signal()

    def __init__(self, view, executor):
        super().__init__(view)
        self.view = view
        self.executor = executor
        self.sequence = None
        self.pending = {}
        self._released = {}
        self._release = QTimer(self)
        self._release.setSingleShot(True)
        self._release.timeout.connect(self._discard)
        self._last = None
        self.timer = QTimer(self)
        self.timer.setInterval(12)
        self.timer.timeout.connect(self._drain)
        view.camera_changed.connect(self.observe)
        view.blocks_requested.connect(self._request)
        view.blocks_cancelled.connect(self._cancel)
        view.destroyed.connect(self.clear)

    def clear(self):
        self.sequence = self._last = None
        self.timer.stop()
        self._release.stop()
        self._discard()
        for _, future in self.pending.values():
            future.cancel()
        self.pending.clear()

    def observe(self, *_):
        # 完全命中缓存时不会再发加载请求，仍需在新计划生效后更新面板。
        if self.sequence is not None and self.view.isVisible() and not self.timer.isActive():
            self.timer.start()

    def _request(self, requests):
        if self.sequence is None:
            return
        for request in requests:
            info = request.info
            old = self.pending.pop(info.block_id, None) or self._released.pop(info.block_id, None)
            if old is not None:
                previous, future = old
                if (previous.scope == request.scope and previous.index_version == request.index_version
                        and previous.info == info and not future.cancelled()):
                    self.pending[info.block_id] = request, future
                    continue
                future.cancel()
            self.pending[info.block_id] = request, self.executor.submit(self.sequence.read, info)
        if not self.timer.isActive():
            self.timer.start()

    def _cancel(self, requests):
        # 旧令牌立即作废。等本次视锥规划结束再释放文件读取，保留同页已完成的解码。
        for request in requests:
            key = request.info.block_id
            old = self.pending.get(key)
            if old and old[0] == request:
                unused = self._released.pop(key, None)
                if unused:
                    unused[1].cancel()
                self._released[key] = self.pending.pop(key)
        if self._released and not self._release.isActive():
            self._release.start(0)

    def _discard(self):
        for _, future in self._released.values():
            future.cancel()
        self._released.clear()

    def _drain(self):
        deliveries = []
        revision = self.view.diagnostics()["camera_revision"]
        for key, (request, future) in tuple(self.pending.items()):
            if not future.done() or request.camera_revision != revision:
                continue
            self.pending.pop(key)
            try:
                deliveries.append((request, future.result()))
            except (CancelledError, OSError, ValueError, KeyError, EOFError, TypeError, data.BadZipFile) as error:
                self.view.fail_block(request, str(error))
        if deliveries:
            if deliveries[0][0].info.kind == "gaussian":
                self.view.submit_gaussian_blocks(deliveries)
            else:
                self.view.submit_cloud_blocks(deliveries)
        info = self.view.diagnostics()["pages"]
        current = (info.get("visible"), info.get("resident"), len(info.get("display", ())),
                   info.get("exhausted"), len(info.get("failures", {})))
        # 切换图层时旧读数可能先到，缓存全命中的新计划不会再触发读取请求。
        # 先决定是否停表，再通知宿主，避免覆盖回调中新发起的观察。
        if (not self.pending and not info.get("plan_pending")
                and (not info or info["failures"] or info["exhausted"]
                     or info["visible"] == info["target"] or not info["target"])):
            self.timer.stop()
        if current != self._last:
            self._last = current
            self.changed.emit()
