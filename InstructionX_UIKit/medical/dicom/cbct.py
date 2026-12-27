# -*- coding: utf-8 -*-
"""颅颌面体读入。只解释已经存在的空间定义和明确的强度单位。"""

from dataclasses import replace

from ..source import MedicalError
from .dataset import Dataset
from .enhanced import enhanced_series
from .images import DicomSeries, _functional

_BASE = "1.2.840.10008.5.1.4.1.1."
_CLASSIC = _BASE+"2"
_ENHANCED = {_BASE+"2.1", _BASE+"2.2", _BASE+"13.1.2"}


def read_cbct(document, token, *, fixed=None, cancel=None):
    """读取宿主指定的经典 CT 序列、增强 CT 或 X-Ray 3D Craniofacial 数据集。"""
    if isinstance(document, DicomSeries):
        if fixed or not document.datasets or any(
                d.value(0x00080016) != _CLASSIC for d in document.datasets):
            raise MedicalError("cbct.storage")
        volume = document.volume(token, cancel=cancel)
        units = [d.value(0x00281054, "") for d in document.datasets]
    elif isinstance(document, Dataset) and document.value(0x00080016) in _ENHANCED:
        study = enhanced_series(document, token, cancel=cancel)
        keys = [axis for axis in study.index.axes if not axis.spatial]
        given = dict(fixed or {})
        for axis in keys:
            if len(axis.labels) == 1:
                given.setdefault(axis.key, 0)
        volume = study.volume(given, cancel=cancel)
        units = [_functional(document, ref.fields[0]-1, 0x00289145).value(0x00281054, "")
                 for ref in volume.frame_keys]
    else:
        raise MedicalError("cbct.storage")
    if not volume.geometry.calibrated or not volume.dimensions.get("reference"):
        raise MedicalError("cbct.geometry")
    if len(set(units)) != 1:
        raise MedicalError("cbct.unit")
    unit = volume.unit if units[0] and units[0] != "US" else ""
    return replace(volume, unit=unit, dimensions=dict(volume.dimensions, cbct=True,
                                                      explicit_unit=bool(unit)))
