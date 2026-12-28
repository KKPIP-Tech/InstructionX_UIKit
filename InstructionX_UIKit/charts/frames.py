# -*- coding: utf-8 -*-
"""二维、三维图表共用的行窗口、局部修订和同步帧校验。"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from numbers import Integral

import numpy as np

from .data import NumericBuffer


def ordinal(value, label, minimum=0):
    if isinstance(value, bool) or not isinstance(value, Integral):
        raise TypeError(f"{label} 需要整数")
    if value < minimum:
        raise ValueError(f"{label} 小于 {minimum}")
    return int(value)


_IMMUTABLE = frozenset((type(None),bool,int,float,str,bytes,complex,np.float64,np.float32,
                        np.int32,np.int64,np.uint32,np.uint64,np.bool_))


def owned(value):
    """接收自己的数据副本。矩阵保持轴序，禁止后续原地修改。"""
    kind = type(value)
    if kind in _IMMUTABLE:
        return value
    if kind is dict:
        return {k:owned(v) for k,v in value.items()}
    if kind is list or kind is tuple:
        return [owned(v) for v in value]
    if isinstance(value, np.ndarray):
        if value.dtype.hasobject:
            raise TypeError("数组不能包含 Python 对象")
        result = np.array(value, copy=True, order="C")
        result.setflags(write=False)
        return result
    if isinstance(value, Mapping):
        return {k: owned(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [owned(v) for v in value]
    return copy.deepcopy(value)


def snapshot_data(option, value):
    """为整帧创建私有副本。只对原生状态时间线中完整的固定行复用校验。"""
    if (type(value) in (list, tuple) and len(value) >= 512
            and option.get("type") == "statusTimeline"):
        from .extensions import adapter
        from .series_events import StatusTimeline, _closed_rows
        if adapter(option) is StatusTimeline:
            result = _closed_rows(value)
            if result is not None:
                return result
    return owned(value)


def validate_container(value, index):
    if not isinstance(value, (list, dict, np.ndarray)):
        raise TypeError(f"series[{index}].data 必须是行或场数据")
    if isinstance(value, np.ndarray) and value.ndim == 0:
        raise ValueError(f"series[{index}].data 缺少行维度")


def rows(data):
    if isinstance(data, NumericBuffer):
        return data.to_list()
    if not isinstance(data, (list, tuple, np.ndarray)):
        raise TypeError("行数据必须是列表或数组")
    if isinstance(data, np.ndarray) and data.ndim == 0:
        raise ValueError("行数据缺少首维")
    return data


def _width(row):
    return len(row) if isinstance(row, (tuple, list, np.ndarray)) else None


def append_window(current, batch, capacity, *, quote=False):
    old, batch = rows(current), rows(batch)
    capacity = ordinal(capacity, "capacity", 1)
    if len(batch) == 0:
        raise ValueError("不能追加空批次")
    first = old[0] if len(old) else batch[0]
    if isinstance(old, np.ndarray) or isinstance(batch, np.ndarray):
        values = np.asarray(batch)
        if not len(old):
            if isinstance(old, np.ndarray) and old.shape[1:] != values.shape[1:]:
                raise ValueError("追加数据列数不匹配")
            return owned(values[-capacity:])
        base = np.asarray(old)
        if base.shape[1:] != values.shape[1:]:
            raise ValueError("追加数据列数不匹配")
        if isinstance(old, np.ndarray) and not np.can_cast(values.dtype, base.dtype, casting="safe"):
            raise ValueError("追加数据与窗口类型不匹配")
        retained = max(0, capacity - len(values))
        new = np.concatenate((base[max(0, len(base) - retained):], values[-capacity:]), axis=0)
        new.setflags(write=False)
        return new
    if not quote and any(_width(row) != _width(first) for row in batch):
        raise ValueError("追加数据列数不匹配")
    start = max(0, len(old) + len(batch) - capacity)
    return list(old[start:]) + owned(batch[-capacity:])


class _IncompleteBlocks(ValueError):
    """批次声明的部分块尚未到齐，不占用版本号。"""


def _complete_patch(patch):
    """按字段与起点匹配预告的块，允许乱序。完整性检查先于双缓冲写入。"""
    if not isinstance(patch, Mapping) or "blockLayout" not in patch:
        return patch
    if set(patch) != {"blocks", "blockLayout"}:
        raise ValueError("blockLayout 只能与 blocks 配合使用")
    layout, blocks = patch["blockLayout"], patch["blocks"]
    if not isinstance(layout, (list, tuple)) or not layout or not isinstance(blocks, (list, tuple)):
        raise ValueError("blockLayout 需要非空布局，blocks 需要块列表")

    def position(row):
        if not isinstance(row, Mapping) or "start" not in row:
            raise ValueError("每个块都需要 start")
        field = row.get("field", "values")
        if not isinstance(field, str):
            raise TypeError("field 必须是字段名")
        start = tuple(ordinal(i, "blocks.start") for i in row["start"])
        return field, start

    expected = {}
    for row in layout:
        key = position(row)
        if key in expected or "shape" not in row or not row.keys() <= {"field", "start", "shape"}:
            raise ValueError("blockLayout 需要唯一的字段和起点以及对应形状")
        shape = tuple(ordinal(n, "blockLayout.shape", 1) for n in row["shape"])
        if not shape or len(shape) != len(key[1]):
            raise ValueError("blockLayout 的形状与起点维度不符")
        expected[key] = shape
    for row in blocks:
        key = position(row)
        if key not in expected or "values" not in row:
            raise ValueError("收到未声明、重复或缺少 values 的块")
        if expected.pop(key) != np.shape(row["values"]):
            raise ValueError("收到的块形状与 blockLayout 不符")
    if expected:
        raise _IncompleteBlocks("incomplete-blocks")
    return {"blocks": blocks}


class _PatchBatch(dict):
    """仅在一次提交期间记录已逐项验证的块范围。元数据不进入 option 和导出。"""

    def __init__(self):
        super().__init__()
        self.blocks = {}
        self.pools = {}

    def stage(self, owner, index, patch, revision):
        patch = _complete_patch(patch)
        option = owner._option["series"][index]
        if (option.get("type") in ("slice3D", "volume3D", "isosurface3D")
                and isinstance(patch, Mapping) and set(patch) == {"blocks"}):
            prepare = getattr(owner, "_volume_patch", None)
            if prepare is None:
                touched = {}
                data = _blocks(option.get("data", []), patch["blocks"], touched)
            else:
                data, touched, pool = prepare(index, option.get("data", []), patch["blocks"])
                if pool is not None:
                    self.pools[index] = pool
            self.blocks[index] = touched
        else:
            data = _revised(option, patch)
        self[index] = data, revision


def _blocks(data, changes, touched=None, *, storage=None, seal=True):
    if not isinstance(changes, (tuple, list)) or not changes:
        raise ValueError("blocks 必须包含至少一个块")
    mapped = isinstance(data, Mapping)
    result = dict(data) if mapped else {}
    if touched is None:
        touched = {}
    for change in changes:
        if not isinstance(change, Mapping) or "start" not in change or "values" not in change:
            raise ValueError("块需要 start 和 values")
        key = change.get("field", "values")
        if mapped and key not in data or not mapped and key != "values":
            raise ValueError("未知的块字段")
        if key not in touched:
            target = storage if storage is not None else np.array(data[key] if mapped else data, copy=True)
            storage = None
            if not target.ndim or target.dtype.hasobject:
                raise ValueError("块目标必须为数值数组")
            touched[key] = []
            result[key] = target
        target = result[key]
        patch = np.asarray(change["values"])
        start = tuple(ordinal(i, "blocks.start") for i in change["start"])
        if len(start) != target.ndim or patch.ndim != target.ndim or not patch.size:
            raise ValueError("块维度不符或为空")
        end = tuple(a + size for a, size in zip(start, patch.shape))
        if any(b > n for b, n in zip(end, target.shape)):
            raise ValueError("块超出原始数据")
        if any(all(a < d and c < b for a, b, c, d in zip(start, end, lo, hi))
               for lo, hi in touched[key]):
            raise ValueError("同一修订中的数据块重叠")
        if not np.can_cast(patch.dtype, target.dtype, casting="same_kind"):
            raise ValueError("块元素类型不符")
        if target.dtype.kind in "iu":
            limits = np.iinfo(target.dtype)
            if np.min(patch) < limits.min or np.max(patch) > limits.max:
                raise ValueError("块元素溢出")
        target[tuple(slice(a, b) for a, b in zip(start, end))] = patch
        touched[key].append((start, end))
    if seal:
        for key in touched:
            result[key].setflags(write=False)
    return result if mapped else result["values"]


def revise(data, patch, *, quote=False):
    """按行区间、稳定对象 ID 或数组块修订。原始可见快照始终只读。"""
    if not isinstance(patch, Mapping):
        raise TypeError("patch 必须是映射")
    patch = _complete_patch(patch)
    if set(patch) == {"blocks"}:
        return _blocks(data, patch["blocks"])
    if set(patch) == {"items"}:
        items = patch["items"]
        if not isinstance(items, Mapping) or not items:
            raise ValueError("items 需要按 ID 提供更新字段")
        result = list(rows(data))
        positions = {}
        for index, item in enumerate(result):
            if not isinstance(item, Mapping) or "id" not in item or item["id"] in positions:
                raise ValueError("对象必须有唯一 ID")
            positions[item["id"]] = index
        for key, fields in items.items():
            if key not in positions or not isinstance(fields, Mapping) or fields.get("id", key) != key:
                raise ValueError(f"未知或无效对象 {key}")
            index = positions[key]
            result[index] = {**result[index], **owned(fields)}
        return result
    if set(patch) != {"start", "end", "rows"}:
        raise ValueError("需要行区间、对象 ID 或数组块中的一种")
    start, end = ordinal(patch["start"], "start"), ordinal(patch["end"], "end")
    current, changes = rows(data), rows(patch["rows"])
    if not start < end <= len(current) or end - start != len(changes):
        raise ValueError("修订区间越界或长度不符")
    if isinstance(current, np.ndarray):
        if current.shape[1:] != np.shape(changes)[1:]:
            raise ValueError("修订数据列数不符")
        return _blocks(current, [{"start": (start,) + (0,) * (current.ndim - 1),
                                   "values": np.asarray(changes)}])
    if not quote and any(_width(row) != _width(current[start + j]) for j, row in enumerate(changes)):
        raise ValueError("修订数据列数不符")
    result = list(current)
    result[start:end] = owned(list(changes))
    return result

class FrameState:
    """每个视口持有独立水位。完整帧可以跳号，按行追加只接受连续序号。"""

    def __init__(self):
        self.generation = 0
        self.channels = set()
        self.reset()

    def set_active(self, active):
        for channel in tuple(self.channels):
            channel.set_active(active)

    def reset(self):
        for channel in tuple(self.channels):
            channel.close()
        self.generation += 1
        self.revisions = {}
        self.sequences = {}
        self.offsets = {}
        self.groups = {}
        self.fresh_windows = set()
        self.retained = {}
        self._previous_frame = None
        self._replaced = False
        self.last = None
        self.reason = ""
        self.rejected = 0

    def reconnect(self, indices):
        """新源从头接收，暂存的只是旧画面的代次、行号与版本，不保留第二份数据。"""
        old = {i:(self.source_generation(i), self.version(i), self.offset(i)) for i in indices}
        last = self.display_frame()
        self.reset()
        self.retained = old
        self._previous_frame = last
        self.fresh_windows.update(old)
        return self.generation

    def source_generation(self, index):
        return self.retained[index][0] if index in self.retained else self.generation

    def version(self, index, default=0):
        if index in self.retained:
            return self.retained[index][1]
        return self.revisions.get(index, default)

    def offset(self, index):
        if index in self.retained:
            return self.retained[index][2]
        return self.offsets.get(index, 0)

    def display_generation(self):
        if self.retained and not self._replaced:
            generations = {old[0] for old in self.retained.values()}
            if len(generations)==1:
                return next(iter(generations))
        return self.generation

    def display_versions(self):
        if not self.retained:
            return self.revisions
        return {**{i:old[1] for i,old in self.retained.items()}, **self.revisions}

    def display_frame(self):
        return self._previous_frame if self.retained and not self._replaced else self.last

    def received(self, index):
        if self.retained.pop(index, None) is not None:
            self._replaced = True
            self._previous_frame = None
        self.fresh_windows.discard(index)

    def drop(self, index):
        """低频配置替换一份数据，只撤销此系列旧序号及其参与的同帧标识。"""
        for channel in tuple(self.channels):
            if channel._index in (None, index):
                channel.close()
        self.received(index)
        for values in (self.revisions, self.sequences, self.offsets, self.groups):
            values.pop(index, None)
        if self.last and index in self.last[2]:
            self.last = None

    def reject(self, reason):
        self.reason = reason
        self.rejected += 1
        return False

    def snapshot(self):
        return {"generation": self.generation, "revisions": self.revisions.copy(),
                "retainedSources": {i:s[0] for i,s in self.retained.items()},
                "sequences": self.sequences.copy(), "offsets": self.offsets.copy(),
                "lastFrame": self.last, "reason": self.reason, "rejected": self.rejected}

    def apply(self, owner, changes, *, frame=None, append=None, patch=False, retired=None):
        """全部数据、依赖和几何输入校验成功后才跨越提交边界。"""
        if retired is None:
            owner._validate_batch(changes)
        else:
            owner._validate_batch(changes, retired)
        for index, (value, revision) in changes.items():
            self.received(index)
            self.revisions[index] = revision
            if append is None and not patch:
                self.sequences.pop(index, None)
                self.offsets.pop(index, None)
        if append is not None:
            index, sequence, dropped = append
            self.sequences[index] = sequence
            self.offsets[index] = self.offsets.get(index, 0) + dropped
        if frame:
            group, seq, stamp = frame
            for i in group:
                self.groups[i] = seq, stamp
            self.last = seq, stamp, tuple(sorted(changes))
        self.reason = ""
        if retired is None:
            owner._accept_batch(changes)
        else:
            owner._accept_batch(changes, retired)
        return True


def _index(owner, series):
    if isinstance(series, str):
        indices = [i for i, n in owner._frame_targets() if n == series]
        if len(indices) > 1:
            raise ValueError("系列名重复，请使用渲染器序号")
        return indices[0] if indices else None
    position = ordinal(series, "series")
    targets = owner._frame_targets()
    return targets[position][0] if position < len(targets) else None


def replace(owner, series, data, revision):
    state = owner._frames
    index = _index(owner, series)
    if index is None:
        return state.reject("unknown-series")
    old = state.revisions.get(index, -1)
    rev = max(1, old + 1) if revision is None else ordinal(revision, "revision")
    if rev <= old:
        return state.reject("stale-revision")
    value = snapshot_data(owner._option["series"][index], data)
    return state.apply(owner, {index: (value, rev)})


def retirement(owner, index, current, batch, dropped, previous=None):
    if dropped <= 0:
        return previous
    hook = getattr(owner, "_retire_rows", None)
    if hook is not None:
        if previous:
            return hook(index, current, batch, dropped, previous)
        return hook(index, current, batch, dropped)
    return None


def append(owner, series, batch, sequence, capacity):
    state = owner._frames
    index = _index(owner, series)
    if index is None:
        return state.reject("unknown-series")
    option = owner._option["series"][index]
    seq = ordinal(sequence, "sequence")
    previous = state.sequences.get(index)
    if previous is not None and seq != previous + 1:
        return state.reject("duplicate" if seq <= previous else "missing-sequence")
    cap = option.get("capacity") if capacity is None else capacity
    if cap is None:
        return state.reject("capacity-required")
    current = [] if index in state.fresh_windows else option.get("data", [])
    from .quote_columns import structured
    candidate = append_window(current, batch, cap, quote=structured(option))
    dropped = len(current) + len(batch) - len(candidate)
    return state.apply(owner, {index: (candidate, state.revisions.get(index, 0) + 1)},
                       append=(index, seq, dropped),
                       retired=retirement(owner, index, current, batch, dropped))


def patch_data(owner, series, patch, base_revision, revision):
    state = owner._frames
    index = _index(owner, series)
    if index is None:
        return state.reject("unknown-series")
    base = ordinal(base_revision, "base_revision")
    rev = ordinal(revision, "revision")
    if index in state.retained:
        return state.reject("snapshot-required")
    if base != state.revisions.get(index, 0) or rev <= base:
        return state.reject("stale-revision")
    changes = _PatchBatch()
    try:
        changes.stage(owner, index, patch, rev)
    except _IncompleteBlocks:
        return state.reject("incomplete-blocks")
    return state.apply(owner, changes, patch=True)


def _line_patch(current, patch):
    """单列浮点行保留紧凑格式，缺测、对象和不同精度仍走通用行校验。"""
    raw = current.raw
    if not isinstance(raw,np.ndarray) or raw.dtype != np.float64 or raw.ndim != 1:
        return None
    if not isinstance(patch,Mapping) or set(patch)!={"start","end","rows"}:
        return None
    changes = patch["rows"]
    if isinstance(changes,np.ndarray):
        if changes.ndim!=1 or changes.dtype!=np.float64:
            return None
    elif not (isinstance(changes,(list,tuple)) and all(type(v) is float for v in changes)):
        return None
    start,end = ordinal(patch["start"],"start"),ordinal(patch["end"],"end")
    if not start < end <= len(raw) or end-start != len(changes):
        raise ValueError("修订区间越界或长度不符")
    result = raw.copy()
    result[start:end] = changes
    result.setflags(write=False)
    return result


def _revised(option, patch):
    original = option.get("data", [])
    from .extensions import adapter, native
    kind = option.get("type")
    if (kind=="line" and isinstance(original,NumericBuffer)
            and native(kind) and adapter(option) is None):
        updated = _line_patch(original,patch)
        if updated is not None:
            return updated
    relation = (kind == "chord" and adapter(option) is not None
                or kind in ("sankey","graph") and option.get("relationFrame") is True and native(kind))
    if (kind in ("sunburst","treemap","tree") and option.get("chartMode")=="branches"
            and adapter(option) is not None and isinstance(patch,Mapping) and set(patch)=={"paths"}):
        from .branches import revise as revise_paths
        data = revise_paths(original,patch["paths"])
    elif (relation and kind in ("graph","sankey") and option.get("chartMode")=="network"
            and adapter(option) is not None and isinstance(patch,Mapping) and patch and
            set(patch)<={"nodes","links","addNodes","addLinks","removeNodes","removeLinks"}):
        from .relation_data import revise_network
        data = revise_network(original,patch)
    elif (relation and isinstance(patch,Mapping) and patch and set(patch) <= {"nodes","links"}
            and isinstance(original,Mapping)):
        data = dict(original)
        for key, items in patch.items():
            data[key] = revise(original.get(key,[]),{"items":items})
    elif (option.get("type") == "voxel3D" and isinstance(patch, Mapping)
            and patch and set(patch) <= {"voxels", "remove"}):
        from .three.voxels import revise_voxels
        data = revise_voxels(original, patch)
    elif (option.get("type") == "network3D" and isinstance(patch,Mapping)
            and patch and set(patch)<= {"nodes","edges"} and isinstance(original,Mapping)):
        data = dict(original)
        for key, items in patch.items():
            data[key] = revise(original.get(key,[]),{"items":items})
    else:
        from .quote_columns import structured
        data = revise(original, patch, quote=structured(option))
        if (isinstance(data,list) and len(data) >= 512 and "start" in patch
                and option.get("chartMode") in ("ohlc","volume")):
            from .quotes import OHLC, Volume
            cls = adapter(option)
            if cls in (OHLC, Volume):
                from .quote_columns import QuoteRows
                data = QuoteRows(data,original,int(patch["start"]),int(patch["end"]),cls is Volume)
    return data


def _transaction(owner, frame, sequence, timestamp_ns):
    state = owner._frames
    seq = ordinal(sequence, "sequence")
    stamp = ordinal(timestamp_ns, "timestamp_ns")
    if not isinstance(frame, Mapping) or not all(isinstance(k, str) and k for k in frame):
        raise TypeError("frame 需要以非空系列名为键的映射")
    if not frame:
        return state.reject("empty-frame")
    mapping = {_index(owner, name): value for name, value in frame.items()}
    if None in mapping:
        return state.reject("unknown-series")
    groups = set()
    for index, _ in owner._frame_targets():
        opt = owner._option["series"][index]
        if index in mapping:
            if opt.get("fieldRef") is not None:
                return state.reject("derived-series")
            groups.add(opt.get("frameGroup"))
    for index, _ in owner._frame_targets():
        opt = owner._option["series"][index]
        group = opt.get("frameGroup")
        if group is not None and group in groups and "fieldRef" not in opt and index not in mapping:
            return state.reject("incomplete-group")
    for i in mapping:
        old, ts = state.groups.get(i, (-1, -1))
        if seq <= old or stamp < ts:
            return state.reject("stale-frame")
    return mapping, (tuple(mapping), seq, stamp)


def submit(owner, frame, sequence, timestamp_ns):
    """显式 frameGroup 约束同帧数据。未分组的系列可独立更新。"""
    result = _transaction(owner, frame, sequence, timestamp_ns)
    if not result:
        return False
    state = owner._frames
    mapping, identity = result
    options = owner._option["series"]
    changes = {i: (snapshot_data(options[i], data), max(identity[1], state.revisions.get(i, -1) + 1))
               for i, data in mapping.items()}
    return state.apply(owner, changes, frame=identity)


def patch_frame(owner, patches, base_revision, revision, sequence, timestamp_ns):
    """校验所有基准版本和增量，再一次性公布。只读的衍生系列跟随数据源。"""
    result = _transaction(owner, patches, sequence, timestamp_ns)
    if not result:
        return False
    mapping, identity = result
    state = owner._frames
    rev = ordinal(revision, "revision")
    distinct = isinstance(base_revision, Mapping)
    if distinct and base_revision.keys() != patches.keys():
        raise ValueError("基准版本需要逐一对应本次修订的系列名")
    for i, name in zip(mapping, patches, strict=True):
        if i in state.retained:
            return state.reject("snapshot-required")
        base = ordinal(base_revision[name] if distinct else base_revision, "base_revision")
        if base != state.revisions.get(i, 0) or rev <= base:
            return state.reject("stale-revision")
    changes = _PatchBatch()
    try:
        for i, change in mapping.items():
            changes.stage(owner, i, change, rev)
    except _IncompleteBlocks:
        return state.reject("incomplete-blocks")
    return state.apply(owner, changes, frame=identity, patch=True)
