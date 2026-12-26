# -*- coding: utf-8 -*-
"""可选的离线交接样本验收。外部样本和预期值均不随测试分发。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import argparse
import json

import numpy as np
from InstructionX_UIKit import medical as m

parser = argparse.ArgumentParser()
parser.add_argument("--fixtures", type=Path, required=True, help="外部目录，含 expected.json 和 samples")
root = parser.parse_args().fixtures
expected = json.loads((root / "expected.json").read_text(encoding="utf8"))
assert expected["schema"] == "instructionx.fixture/1" and expected["synthetic"] is True
fs = root / expected["root"]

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


token = m.SourceToken("fixture", 1)


def source(key):
    return m.SourceSet.local(fs / key)


def reject(fn, code):
    try:
        fn()
    except m.MedicalError as exc:
        assert exc.code == code, exc.code
    else:
        raise AssertionError(code)


def images():
    info = expected["images"]
    mark = expected["marks"]
    image = m.ImageViewport()
    annotation = m.AnnotationLayer(image)
    orientation = m.OrientationLayer(image)
    table = m.DicomElementView()
    strip = m.SeriesStrip()
    level = m.WindowLevelEditor()
    mpr = m.MprView()
    locator = m.CrosshairLayer(mpr)
    preview = m.VolumeView()
    entries = []
    for view in (strip, image, table, level, mpr, preview):
        expose(view, 640, 396)
    for modality in ("CT", "MR"):
        index = m.dicom_index(source(modality))
        assert not index.failures and len(index.series) == 1
        series = index.series[0]
        assert [d.name for d in series.datasets] == info["orderByPosition"]
        assert [d.number(0x00200013, integer=True) for d in series.datasets] == info["instanceNumbersInPositionOrder"]
        assert np.allclose(series.distances, info["zPositionsMm"])
        entries.append(m.SeriesEntry(modality, modality, len(series.datasets)))
        strip.set_entries(entries)
        table.set_document(series.datasets[0].field_tree([0x00200032]))
        table.find("0020,0032")
        frames = [m.read_dicom_frame(d, token) for d in series.datasets]
        image.set_document(frames)
        level.set_document(frames[0])
        volume = series.volume(token)
        mpr.set_document(volume)
        preview.set_document(volume)
        assert list(volume.voxels.shape[::-1]) == info["sizeXYZ"]
        assert np.allclose(np.linalg.norm(volume.geometry.affine[:3, :3], axis=0), info["spacingXYZmm"])
        x, y, z = info["indexXYZ"]
        mpr.set_position((x, y, z), space="index")
        assert np.allclose(mpr.position()["world"], info["worldLPSmm"], atol=1.e-4)
        image.set_view(zoom=1.5, pan=(3., 5.))
        image.set_window(31, 178)
        image.set_frame_index(len(frames)-1)
        image.set_frame_index(z)
        settle(140)
        assert len(table._results) == 1
        ref = info[modality]
        assert frames[z].pixels[y, x] == ref["raw"]
        assert int(volume.voxels.min()) == ref["minRaw"] and int(volume.voxels.max()) == ref["maxRaw"]
        assert frames[z].probe(x, y) == mpr.sample_at() == (ref["HU"] if ref["HU"] is not None else ref["raw"])
        assert bool(frames[z].unit == "HU") == (ref["HU"] is not None)
        data = (fs/"marks"/"line.json").read_bytes()
        if modality != "CT":
            reject(lambda: m.migrate_image_annotation(data, frames[z], asset_version=mark["assetVersion"]),
                   "annotation.source")
            continue
        item = m.migrate_image_annotation(data, frames[z], asset_version=mark["assetVersion"])
        assert item.ref.key == mark["target"]
        annotation.set_annotations([item])
        assert annotation.measurement(item.key)["value"] == mark["lineMm"]
        annotation.edit(item.key, points=((x, y), (x, y-20)))
        assert np.isclose(annotation.measurement(item.key)["value"], mark["vertical20StepsMm"])
        assert annotation.undo()
        saved = annotation.export_json()
        annotation.set_annotations([])
        annotation.import_json(saved)
        assert saved == annotation.export_json() and m.decode_annotations(saved)[0].revision == item.revision
        reject(lambda: m.migrate_image_annotation((fs/"negative"/"stale-line.json").read_bytes(), frames[z],
                                                  asset_version=mark["assetVersion"]), "annotation.source")
    reject(lambda: m.read_dicom_frame(m.read_dicom(source("negative/truncated.dcm")), token), "truncated")
    for view in (strip, image, table, level, mpr, preview):
        dispose(view)
    print("通过 CT、MR、层序、探针、空间坐标、标注迁移和失配拒绝")


def surfaces():
    info = expected["mesh"]
    view = m.MeshView()
    measure = m.SurfaceMeasureLayer(view)
    expose(view)
    for file in sorted((fs/"mesh").iterdir()):
        mesh = m.read_mesh(m.SourceSet.local(file), token)
        view.set_document(mesh)
        points = mesh.vertices[mesh.faces[0]]
        assert np.allclose(points, info["points"], atol=.0001)
        assert np.isclose(np.linalg.norm(np.cross(points[1]-points[0], points[2]-points[0]))/2, info["area"])
        edges = []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            anchors = [dict(partition=mesh.partition, face=0, barycentric=tuple(np.eye(3)[a])) for a in (i, j)]
            measure.add("distance", anchors)
            edges.append(measure.measurement()["value"])
            assert not measure.measurement()["unit"]
        assert np.allclose(sorted(edges), info["edgeLengthsSorted"], atol=.0001)
        saved = measure.export_json()
        measure.import_json(saved)
        assert measure.export_json() == saved
        settle()
    reject(lambda: m.read_mesh(source("negative/invalid-index.obj"), token), "mesh.index")
    dispose(view)
    print("通过四份模型、面积、锚点边长、单位、回读和坏面拒绝")


def signals():
    for name, key, cls in (("gap", "wave", m.WaveformView), ("twelve", "twelve", m.EcgView)):
        info = expected[key]
        keys = info.get("leads", ["I", "II"])
        def column(k):
            ch = m.Channel(k, "mV", info["mVperCount"])
            return m.SignalColumn(k+"_count", ch, valid="II_valid" if name == "gap" and k == "II" else "")
        mapping = m.SignalMapping(tuple(column(k) for k in keys), info["hz"], "time_us", 1000, "sample")
        doc = m.read_signal_csv(source("wave/"+name+".csv"), token, mapping)
        view = cls()
        view.set_document(doc)
        expose(view)
        assert set(view._series) == set(keys)
        for i, k in enumerate(keys):
            series = view._series[k]
            assert len(series.times) == info["samplesPerChannel"]
            if key == "twelve":
                assert series.raw.max() == info["peakCounts"][i]
                assert np.flatnonzero(series.raw)[0] == info["firstPulseStarts"][i]
        if key == "wave":
            tool = m.SignalCaliperLayer(view, channel="II")
            for test in ("good", "crossesGap"):
                case = info[test]
                for c in "AB":
                    tool.set_cursor(c, case["channel"], case[c])
                result = tool.interval()
                if test == "good":
                    assert result["delta_value"] == case["deltaMv"]
                    assert result["delta_ns"] == case["deltaMs"]*1_000_000
                    saved = tool.export_json()
                else:
                    assert result["delta_value"] is case["csvDeltaMv"] is None
                    assert result["delta_ns"] is case["csvDeltaMs"] is None
                    assert result["gap_ns"] == info["missingMs"]*1_000_000
            tool.import_json(saved)
            assert tool.export_json() == saved
            view.set_document(m.read_wfdb(source("wave/demo.hea"), token))
            assert [int(view._series[k].raw.sum()) & 0xffff for k in keys] == info["wfdbChecksums"]
            reject(lambda: m.read_wfdb(source("negative/demo.hea"), token), "truncated")
        dispose(view)
    print("通过十二导联峰值、波形、卡尺回读、缺口、校验和与截断拒绝")


images()
surfaces()
signals()
