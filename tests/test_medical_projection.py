# -*- coding: utf-8 -*-
"""CR、DX、口内和全景投照与探测器标尺隔离。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from struct import pack

import numpy as np

from InstructionX_UIKit.medical import (
    CancelToken, Limits, MedicalError, SourceSet, SourceToken, read_dicom, read_dicom_frame,
)


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

def element(tag, vr, data, *, implicit=False):
    if vr in ("US", "SS", "UL") and type(data) is int:
        data = pack({"US": "<H", "SS": "<h", "UL": "<I"}[vr], data)
    if isinstance(data, str):
        data = data.encode()
    if len(data) % 2:
        data += b"\x00" if vr in ("UI", "OB") else b" "
    prefix = pack("<HH", tag >> 16, tag & 65535)
    if implicit:
        return prefix+pack("<I", len(data))+data
    size = (b"\0\0"+pack("<I", len(data)) if vr in ("SQ", "OW", "OB", "OV", "UN", "UT")
            else pack("<H", len(data)))
    return prefix+vr.encode()+size+data


def item(data):
    return pack("<HHI", 0xfffe, 0xe000, len(data)) + data


def part10(body, syntax="1.2.840.10008.1.2.1"):
    return bytes(128)+b"DICM"+element(0x00020010, "UI", syntax)+body




token = SourceToken("seg", 1)


from InstructionX_UIKit.medical import read_projection, projection_info


def projection(suffix=".3", modality="IO", *, n=0, implicit=False, calibration="FIDUCIAL",
               detector=".14\\.14", patient=".2\\.1", intent="FOR PRESENTATION", lossy=False):
    def e(tag, vr, v):
        return element(tag, vr, v, implicit=implicit)
    uid = "1.2.840.10008.5.1.4.1.1.1"+suffix
    data = e(0x00080016, "UI", uid)+e(0x00080018, "UI", f"1.2.99.{n}")+e(0x00080060, "CS", modality)
    if intent:
        data += e(0x00080068, "CS", intent)
    if detector:
        data += e(0x00181164, "DS", detector)
    if patient:
        data += e(0x00280030, "DS", patient)
    if calibration:
        data += e(0x00280A02, "CS", calibration)
    if lossy:
        data += e(0x00282110, "CS", "01")
    data += e(0x00200020, "CS", "L\\F")+e(0x00200062, "CS", "R")
    data += e(0x00280002, "US", 1)+e(0x00280004, "CS", "MONOCHROME2")
    data += e(0x00280010, "US", 128)+e(0x00280011, "US", 152)
    for offset, value in enumerate((16, 12, 11, 0)):
        data += e(0x00280100+offset, "US", value)
    y, x = np.indices((128, 152))
    data += e(0x7FE00010, "OW", ((2*x+4*y+n*3)%700).astype("<u2").tobytes())
    syntax = "1.2.840.10008.1.2"+("" if implicit else ".1")
    return read_dicom(SourceSet({"file": part10(data, syntax)}))

for flag in (False, True):
    for suffix, modality, kind in (("", "CR", "cr"), (".1", "DX", "dx"),
                                  (".3", "IO", "intraoral"), (".1", "PX", "panoramic")):
        doc = projection(suffix, modality, implicit=flag)
        info = projection_info(doc)
        assert info.kind == kind and info.side == "R" and info.orientation == ("L", "F")
        assert info.detector == (.14, .14) and info.patient == (.2, .1) and info.displayable
        frame = read_projection(doc, token)
        assert frame.dimensions["projection"] == kind and frame.geometry.unit == "mm"
        assert np.allclose(frame.geometry.to_world((20, 20, 0)), (2., 4., 0.))
    for p in (None, ".14\\.14", ".2\\.1"):
        raw = projection(patient=p, implicit=flag, calibration=None)
        assert not read_dicom_frame(raw, token).geometry.calibrated
    for tag in (".1.1", ".3.1"):
        raw = projection(tag, intent="FOR PROCESSING", implicit=flag)
        assert not projection_info(raw).displayable and not projection_info(raw).patient
        rejects(lambda: read_projection(raw, token), "projection.processing")
        rejects(lambda: read_dicom_frame(raw, token), "projection.processing")
        rejects(lambda: read_projection(projection(tag), token), "projection.intent")
assert not read_projection(projection(lossy=True), token).geometry.calibrated
assert not read_projection(projection(calibration="UNKNOWN"), token).geometry.calibrated
rejects(lambda: read_projection(projection(patient="-1\\2"), token), "projection.spacing")
print("通过：投照几何、原始朝向、实体用途、探测器隔离及有损降级")
