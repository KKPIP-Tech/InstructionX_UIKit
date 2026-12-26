# -*- coding: utf-8 -*-
"""未提供成组源文件时现场编码报告、分割和图像，验证跨对象定位。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtCore import Qt, QEvent, QPointF, QRectF
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from shiboken6 import delete
from InstructionX_UIKit import ThemeManager
app = QApplication.instance() or QApplication([])
theme = ThemeManager.instance()
theme.apply(app)
theme.set_mode('light')


def settle(ms=40):
    QTest.qWait(ms)
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def expose(w, width=860, height=472):
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    w.setWindowFlag(Qt.WindowTransparentForInput)
    w.resize(width, height)
    w.show()
    settle(120)


def dispose(w):
    w.close()
    delete(w)
    settle()


from dataclasses import replace
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import numpy as np

from demo.manual.examples import lessons
from tests.medical_ct import _ct_frame, _element
from tests.medical_inputs import complete, sample_root
from InstructionX_UIKit.medical import (
    SourceSet, SourceToken, DocumentRef, DicomOutput, read_dicom, read_dicom_frame, read_seg,
    Segment, Segmentation, SegmentProperty, Volume, ReportCode, LineMeasurement,
    encode_seg, encode_sr, image_annotation,
)


def generated(folder):
    """构造五个不同实例的 MR、二值分割和带指向关系的 SR，再从实际文件读取。"""
    token = SourceToken("fixture", 1)
    files = {}
    for i in range(5):
        data = _ct_frame(i, i+1)
        for tag, vr, before, after in ((0x00080016, "UI", "1.2.840.10008.5.1.4.1.1.2", "1.2.840.10008.5.1.4.1.1.4"),
                                       (0x00080060, "CS", "CT", "MR"),
                                       (0x00280030, "DS", "0.39\\0.39", "1\\1")):
            data = data.replace(_element(tag, vr, before), _element(tag, vr, after))
        files[f"mr-{i:02}.dcm"] = data
    scan = SourceSet(files)
    frames = [read_dicom_frame(read_dicom(scan, name=n), token) for n in scan.names]
    context = DicomOutput(study="2.25.1", series="2.25.20", instance="2.25.21",
                          implementation="2.25.22", series_number=3, instance_number=2,
                          date="20000101", time="090000", manufacturer="Test",
                          model="A", serial="generated", software="1")
    grid = frames[0].geometry.affine.copy()
    grid[:3, 2] = (0, 0, .5)
    coverage = np.zeros((5, 12, 16), dtype=np.uint8)
    coverage[:, 2:4, 2:4] = 1
    coverage[1, 6, 8] = 1
    volume = Volume(DocumentRef(token, "draft"), coverage, replace(frames[0].geometry, affine=grid),
                    dimensions=dict(reference="2.25.3"))
    region = Segmentation(volume, (Segment(1, "ROI", "MANUAL"),), "binary")
    concept = ReportCode("T-D0050", "SRT", "Tissue")
    compiled = encode_seg((region,), properties={1: SegmentProperty(concept, concept)},
                          organization_uid="2.25.23", label="TEST", authorized=True,
                          source_frames=frames, context=context)
    files["seg-00.dcm"] = compiled.payload
    seg = read_seg(read_dicom(SourceSet({"seg": compiled.payload})), token)
    line = image_annotation(frames[1], "rule", "line", [(0, 2), (10, 2)])
    length = LineMeasurement(line=line, concept=ReportCode("410668003", "SCT", "Length"), value="10.00",
                             unit=ReportCode("mm", "UCUM", "mm"), tracking_id="line", tracking_uid="2.25.24",
                             segmentation=seg.ref, segment=1)
    files["sr-00.dcm"] = encode_sr(length, context=replace(context, series="2.25.25", instance="2.25.26"),
                                    observer="Tester", frames=frames, segments=(seg,), authorized=True).payload
    for name, data in files.items():
        (folder/name).write_bytes(data)


with TemporaryDirectory() as directory:
    base = sample_root()
    folder = base/"data/medical/qin/mr-t2"
    local = complete(folder/"seg-00.dcm", folder/"sr-00.dcm",
                     *(folder/f"mr-{i:02}.dcm" for i in range(34)))
    if not local:
        folder = Path(directory).resolve()
        generated(folder)
    print("本机原件" if local else "测试生成", "配套 MR、SEG 与 SR")
    for key in ("medical_report", "medical_web_parts"):
        ns = dict(__name__="independent")
        exec(compile(lessons()[key].source(runnable=True), key, "exec"), ns)
        w = ns[key](root=base if local else directory)
        if not local:
            if key == "medical_report":
                w.read(str(folder))
            else:
                w.sample.update(path=folder/"sr-00.dcm", load=lambda cancel: SourceSet.local(folder))
        expose(w, 984, 648)
        until = monotonic()+25
        while w.task and monotonic() < until:
            sleep(.01)
            settle(12)
        assert not w.task and "失败" not in w.status.text(), w.status.text()
        panel = w.view
        if key == "medical_report":
            report, _, _, positions = panel.data
            assert report.groups
            if local:
                assert len(report.groups) == len(positions)
            else:
                assert not positions and report.ref.token.source_id == "manual"
            assert panel.report.location and panel.report.activate_reference()
            assert panel.stack.currentIndex() == 1 and panel.image.frame
            assert panel.image.frame.ref == panel.report.location.frame.ref
            panel.back.click()
            assert panel.stack.currentIndex() == 0 and not panel.image.frame
        else:
            assert panel.current_part.reason == 0xC122
            assert len(panel.related_parts(panel.current_part.instance)) == 3
            assert "0xC122" in panel._detail.toPlainText()
        dispose(w)
        print("通过", key, "引用定位与同源回执")
