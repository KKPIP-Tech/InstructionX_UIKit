# -*- coding: utf-8 -*-
"""大体场局部修订的双缓冲。仅回收不再被任何视图引用的自有存储。"""

import weakref

import numpy as np


class _Slot:
    def __init__(self, source):
        self.storage = np.empty_like(source,order="C")
        self.lease = None
        self.version = None

    def free(self):
        return self.lease is None or self.lease() is None

    def begin(self, volume):
        version, self.version = self.version, None
        src = volume.values
        buf = self.storage
        # 未提交或更早的基准不能作为上一代，任何中途失败都让此槽失效。
        if version is not None and version is volume._base:
            for start, stop in volume._spans:
                region = tuple(slice(a,b) for a,b in zip(start,stop))
                buf[region] = src[region]
        else:
            np.copyto(buf,src)
        # 用独立的一维根视图承载借用期。切片、转置、ravel 与内存视图都延长该期。
        root = np.frombuffer(memoryview(buf),buf.dtype)
        target = root.reshape(buf.shape)
        root.setflags(write=False)
        self.lease = weakref.ref(root)
        return target


class Revisions:
    """按底层原值的代次校验。最多两槽，过大的体或长期持有旧帧时使用常规快照。"""

    def __init__(self):
        self.slots = []

    def acquire(self, volume):
        source = volume.values
        free = [slot for slot in self.slots if slot.free()]
        if free:
            slot = next((s for s in free if s.version is volume._base),free[0])
        elif len(self.slots)<2:
            slot = _Slot(source)
            self.slots.append(slot)
        else:
            return np.array(source,copy=True)
        return slot.begin(volume)

    def seal(self, volume):
        for slot in self.slots:
            if slot.lease is not None and slot.lease() is volume.values.base and volume.values.base is not None:
                slot.version = volume._version
                break


def stage(owner,index,data,blocks,*,seal=True):
    """只处理独立数值场。掩码、标定和混合字段修订继续使用完整副本。"""
    from collections.abc import Mapping
    from ..frames import _blocks

    touched = {}
    volume = owner._objects[index].meta.get("volume")
    if (volume is None or volume.source is not data or not (4<<20) <= volume.values.nbytes <= (64<<20)
            or not isinstance(blocks,(list,tuple)) or not blocks):
        return _blocks(data,blocks,touched,seal=seal),touched,None
    name = "V" if isinstance(data,dict) and "V" in data else "values"
    source = data.get(name) if isinstance(data,dict) else data
    if (source is not volume.values or source.flags.writeable
            or any(not isinstance(b,Mapping) or b.get("field","values")!=name for b in blocks)):
        return _blocks(data,blocks,touched,seal=seal),touched,None
    pool = getattr(volume,"_pool",None) or Revisions()
    value = _blocks(data,blocks,touched,storage=pool.acquire(volume),seal=seal)
    return value,touched,pool


def stage_sequence(owner, index, data, patches, revision):
    """同源连续块更新只分配一次备用体。每批独立检查重叠，后批可以修订前批。"""
    from collections.abc import Mapping
    from ..frames import _PatchBatch, _blocks, _complete_patch

    name = "V" if isinstance(data,dict) and "V" in data else "values"
    groups = []
    for patch in patches:
        patch = _complete_patch(patch)
        if not isinstance(patch,Mapping) or set(patch)!={"blocks"}:
            return None
        rows = patch["blocks"]
        if not isinstance(rows,(list,tuple)) or not rows or any(
                not isinstance(b,Mapping) or b.get("field","values")!=name for b in rows):
            return None
        groups.append(rows)
    changes = _PatchBatch()
    previous = owner._objects[index].meta.get("volume")
    if previous is None or previous.source is not data:
        return None
    value,touched,pool = stage(owner,index,data,groups[0],seal=len(groups)==1)
    spans = dict.fromkeys(touched[name])
    for i, rows in enumerate(groups[1:],2):
        target = value[name] if isinstance(value,dict) else value
        touched = {}
        value = _blocks(value,rows,touched,storage=target,seal=i==len(groups))
        spans.update(dict.fromkeys(touched[name]))
    changes[index] = value,revision
    changes.blocks[index] = {name:tuple(spans)}
    if pool is not None:
        changes.pools[index] = pool
    return changes
