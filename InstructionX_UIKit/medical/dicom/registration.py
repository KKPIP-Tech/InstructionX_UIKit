# -*- coding: utf-8 -*-
"""空间配准的刚性子集。仅连接显式引用的源空间与已登记的目标空间。"""

from dataclasses import dataclass

import numpy as np

from .manufacturing import _BASE, _identity, _uid
from ..documents import FrameRef, Mesh, Volume
from ..models import DocumentRef, readonly
from ..registration import SpatialMapping, _valid
from ..source import CancelToken, MedicalError


_REG = _BASE+"66.1"


def _matrix(item):
    if item.value(0x0070030C)!="RIGID":
        raise MedicalError("reg.unsupported")
    fields = item.value(0x300600C6)
    if not isinstance(fields,tuple) or len(fields)!=16:
        raise MedicalError("reg.matrix")
    try:
        m = np.asarray(fields,dtype=float).reshape((4,4))
    except (TypeError,ValueError,OverflowError):
        raise MedicalError("reg.matrix") from None
    r = m[:3,:3]
    if (not np.isfinite(m).all() or np.max(np.abs(r))>1.000001
            or not np.allclose(m[3],(0,0,0,1),atol=1.e-9,rtol=0.)
            or not np.allclose(r.T@r,np.eye(3),atol=1.e-6,rtol=0.)
            or not np.isclose(np.linalg.det(r),1.,atol=1.e-6,rtol=0.)):
        raise MedicalError("reg.rigid")
    return m


def _space(obj):
    if not _valid(obj):
        raise MedicalError("reg.units")
    if isinstance(obj,Mesh):
        uid = obj.space
        instances = ((obj.ref.key,obj.ref.fields[0]),) if (obj.ref.parser in ("DICOM/STL","DICOM/OBJ")
                     and len(obj.ref.fields)>=2 and uid==obj.ref.fields[1]) else ()
    else:
        if not isinstance(obj,(FrameRef,Volume)) or obj.geometry.space!="LPS":
            raise MedicalError("reg.space")
        uid = obj.dimensions.get("reference")
        storage = obj.dimensions.get("storage")
        ids = obj.frame_keys if isinstance(obj,Volume) and obj.frame_keys else (obj.ref,)
        instances = tuple((r.key if isinstance(r,DocumentRef) else r,storage) for r in ids)
    if not _uid(uid):
        raise MedicalError("reg.space")
    return uid,instances


@dataclass(frozen=True, slots=True, eq=False)
class _BoundMapping(SpatialMapping):
    _from_space: tuple = ()
    _to_space: tuple = ()

    def accepts(self, source, target):
        if not super().accepts(source,target):
            return False
        try:
            return self._from_space==_space(source) and self._to_space==_space(target)
        except MedicalError:
            return False

    def inverse(self):
        return _BoundMapping(self.target,self.source,np.linalg.inv(self.matrix),self.revision,
                             self.confirmed,self._to_space,self._from_space)


@dataclass(frozen=True, slots=True, eq=False)
class _Transform:
    frame_uid: str
    references: tuple
    matrix: np.ndarray

    def matches(self, uid, instances):
        if self.frame_uid and uid!=self.frame_uid:
            return False
        if self.references:
            refs = set(self.references)
            return bool(instances) and all((i,c) in refs for i,c in instances)
        return bool(self.frame_uid)


@dataclass(frozen=True, slots=True, eq=False)
class RigidRegistration:
    """保留已登记目标、各来源引用与有序矩阵。只在宿主确认后允许联合量测。"""

    ref: DocumentRef
    target_uid: str
    transforms: tuple

    def bind(self, source, target, *, confirmed=False):
        """从来源到目标绑定一次，不自动反转、猜测方向或拼接其他登记对象。"""
        src,src_instances = _space(source)
        dst,dst_instances = _space(target)
        if dst!=self.target_uid or src==dst or source.ref==target.ref:
            raise MedicalError("reg.direction")
        options = [t for t in self.transforms if t.matches(src,src_instances)]
        if len(options)!=1:
            raise MedicalError("reg.ambiguous" if options else "reg.reference")
        for rule in self.transforms:
            if rule.frame_uid==dst or not rule.frame_uid and rule.matches(dst,dst_instances):
                if not rule.matches(dst,dst_instances) or not np.allclose(rule.matrix,np.eye(4),rtol=0.,atol=1.e-7):
                    raise MedicalError("reg.target")
        return _BoundMapping(source.ref,target.ref,options[0].matrix,self.ref.revision,
                             confirmed,(src,src_instances),(dst,dst_instances))


def read_rigid_registration(document, token, *, revision=0, cancel=None):
    """解析 REG，拒绝未验证的类型、反射、缩放、变形及不能核对的来源。"""
    _storage, instance = _identity(document,(_REG,),"REG")
    target = document.value(0x00200052)
    items = document.items(0x00700308)
    if not _uid(target) or not items or len(items)>4096:
        raise MedicalError("reg.target")
    cancel = cancel or CancelToken(document.source.limits.timeout_ms)
    rules = []
    for reg in items:
        cancel.check()
        frame = reg.value(0x00200052,"")
        refs = []
        for image in reg.items(0x00081140):
            code, uid = image.value(0x00081150),image.value(0x00081155)
            if not _uid(code) or not _uid(uid) or 0x00081160 in image.elements:
                raise MedicalError("reg.reference")
            refs.append((uid,code))
        if not (frame or refs) or frame and not _uid(frame) or len(set(refs))!=len(refs):
            raise MedicalError("reg.reference")
        matrix_items = reg.items(0x00700309)
        if len(matrix_items)!=1:
            raise MedicalError("reg.matrix")
        chain = matrix_items[0].items(0x0070030A)
        if not 1<=len(chain)<=256:
            raise MedicalError("reg.matrix")
        product = np.eye(4)
        for part in chain:
            cancel.check()
            product = _matrix(part) @ product
        if not np.isfinite(product).all():
            raise MedicalError("reg.matrix")
        rules.append(_Transform(frame,tuple(refs),readonly(product)))
    return RigidRegistration(DocumentRef(token,instance,revision,"DICOM/REG"),target,tuple(rules))
