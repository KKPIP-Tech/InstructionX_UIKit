# -*- coding: utf-8 -*-
"""验证曲面分区交互、过期、冻结、配准和手册。"""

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
import numpy as np
from InstructionX_UIKit.medical import Mesh, MeshPatch, DocumentRef, SourceToken, MedicalError
from InstructionX_UIKit.medical._mesh_feed import MeshFeed

token = SourceToken("feed", 6)


def part(key="p", revision=0, *, source=token, scale=1.):
    return Mesh(DocumentRef(source, key, revision), [[0, 0, 0], [3, 0, 0], [0, 4, 0]], [[0, 1, 2]],
                partition=key, scale=scale)


def patch(key="p", revision=1):
    return MeshPatch(part(key, revision-1).ref, part(key, revision))
def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)



from InstructionX_UIKit.medical import MeshView
from demo.manual.examples import lessons
from tempfile import TemporaryDirectory

w = MeshView()
w.set_texts({"meshLayers":"分区名称"})
expose(w, 944, 516)
assert w._text("meshLayers") == "分区名称"
assert not w.partitions()
w.set_document([part(), part("q")], offsets={"q": (4., 0., 0.)})
settle()
assert w.backend == ("raster" if app.platformName() in ("offscreen", "minimal") else "rhi"), w.render_info()
data = w.render_info()["uploaded_bytes"]
local = (1., 1., 0.)
p = w.project("p", local)
hit = w.pick(p)
assert hit and hit["face"] == 0 and hit["vertex"] is None
assert np.allclose(hit["local"], local) and hit["world"] == hit["local"]
assert np.allclose(w.pick(w.project("q", local))["world"], local)
assert not w.can_measure_between("p","q")
picks, requests = [], []
w.surface_picked.connect(picks.append)
w.snapshot_requested.connect(requests.append)
QTest.mouseClick(w, Qt.LeftButton, pos=p.toPoint())
assert picks[-1]["partition"] == "p"
assert w.apply_patch(patch(), ready=False) == "pending" and not w.accept_pick(hit)
assert w.pick(p) is None and w.pick(w.project("q", local))
assert w.commit_patch("p", part(revision=1).ref) == "updated"
assert w.pick(p)["ref"].revision == 1
assert w.apply_patch(patch(revision=3)) == "snapshot" and requests[-1]["partition"] == "p"
assert not w.replace_partition(part(revision=2))
assert w.replace_partition(part(revision=3), ttl_ms=120)
settle(150)
assert w.partition_states()["p"]["reason"] == "timeout"
assert w.replace_partition(part(revision=4))
w.freeze()
assert w.apply_patch(patch(revision=5)) == "updated"
assert w.partitions()["p"].ref.revision == 4 and w.pick(p) is None
w.follow_latest()
assert w.partitions()["p"].ref.revision == 5 and w.pick(p)
w.set_clip((1,0,0,-1.5))
assert len(w.section("p")) == 1 and w.pick(p) is None
w.set_clip((1,0,0,-1.5), guide_only=True)
assert w.pick(p)
settle()
assert "guide" in w._buttons and "plane" in w._tracks
for key in ("wire", "points", "solid", "pan", "rotate", "cut", "axis"):
    QTest.mouseClick(w, Qt.LeftButton, pos=w._buttons[key][0].center().toPoint())
    settle()
    if key in ("wire", "points", "solid"):
        assert w.layer_state()["mode"] == key
w.set_clip(None)
w.set_opacity("q", 0.)
assert not w.pick(w.project("q", local))
w.set_visible("p", False)
assert w.project("p", local) is None
w.set_visible("p", True)
w.set_read_only(True)
w.set_camera(zoom=1.1)
w.set_camera(angles=(8, 15, 0))
settle()
uploads = w.render_info()["uploaded_bytes"]
w.reset_view()
settle()
assert w.render_info()["uploaded_bytes"] == uploads
w.set_document([replace(part(k), unit="mm", scale=.25, calibration="scale", space="registered")
                for k in ("p", "q")], registered=("p","q"))
assert w.can_measure_between("p","q") and not w.accept_pick(hit)
w.set_pose("p", np.eye(4))
assert not w.can_measure_between("p","q")
w.set_document(replace(part(), faces=None))
assert w.pick(w.project("p",(0,0,0)))["vertex"] == 0
assert w.pick(w.project("p",(0,0,0)))["face"] is None
w.resize(368, 268)
theme.set_mode("dark")
settle()
QTest.mouseClick(w, Qt.LeftButton, pos=w._buttons["panel"][0].center().toPoint())
settle()
assert w._side and "reset" in w._buttons
w.set_document(None)
assert w._layer() is None
dispose(w)
with TemporaryDirectory() as root:
    scope = dict(__name__="copied_example")
    exec(compile(lessons()["medical_mesh"].source(runnable=True), "<口扫手册>", "exec"), scope)
    preview = scope["medical_mesh"](root=root)
    expose(preview)
    assert "Sirona" in preview.status.text() and not preview.view.partitions()
    dispose(preview)
print("[通过] D02 实际命中和相机、失效旧拾取、几何与显示间距、冻结、标定、剖切与独立手册")
