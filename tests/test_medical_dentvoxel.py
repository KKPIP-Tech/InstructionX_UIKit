# -*- coding: utf-8 -*-
"""本地原始 CBCT、独立脚本及原空间反查。"""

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


from tempfile import TemporaryDirectory
from time import monotonic, sleep
from demo.manual.examples import lessons
import numpy as np

key = "medical_curved"
text = lessons()[key].source(runnable=True)
scope = {"__name__":"sample"}
exec(compile(text,key,"exec"),scope)
with TemporaryDirectory() as directory:
    w = scope[key](root=directory)
    expose(w)
    assert w.picker.currentText() == "牙科 CBCT" and "img0001.nii.gz" in w.status.text()
    assert w.view.volume is None and "caption" not in w.sample
    assert not list(Path(directory).iterdir())
    dispose(w)
assert "bfa4fa7620532fecfc613b4a5679f7acf2104b53e773f66f77a705277352db41" in (ROOT/"THIRD-PARTY.md").read_text(encoding="utf-8")
print("通过 无本地影像、独立脚本和原件摘要")

from tests.medical_inputs import complete, sample_root
from tests.medical_ct import _ct_frame
from InstructionX_UIKit.medical import CancelToken, SourceToken

base = sample_root()
native = app.platformName() not in ("offscreen", "minimal", "minimalegl")
local = complete(base/"data/medical/dentvoxel/v5/img0001.nii.gz")
print("本机原件" if local else "测试生成", "牙科体数据")


def original(volume, path):
    assert volume and volume.voxels.shape == (344, 440, 440) and volume.unit != "HU"
    assert (volume.voxels.min(), volume.voxels.max()) == (-1000, 15383)
    assert len(path.points) == 16


with TemporaryDirectory() as directory:
    # 离屏没有 GPU，保留 Demo 对大体数据的保护，单独运行其公开样例的输入解析。
    if local and not native:
        from unittest.mock import patch
        with patch.dict(scope, {"_file_example": lambda _, build, load, apply, **kw: (load, kw["sample"][0])}):
            load, item = scope[key](root=base)
        cancel = CancelToken(45000)
        volume, path, _ = load(item["load"](cancel), SourceToken(item["key"], 1), cancel)
        original(volume, path)
        del volume, path
        print("通过 原片 440 × 440 × 344 强度与路径，离屏界面继续使用小体数据")

    w = scope[key](root=base if local else directory)
    use_original = local and native
    if not use_original:
        folder = Path(directory)/"ct"
        folder.mkdir()
        for z in range(24):
            (folder/f"{z:03d}.dcm").write_bytes(_ct_frame(z, z+1))
        w.read(str(folder))
    expose(w, 962, 624)
    deadline = monotonic()+45.
    while w.task and monotonic() < deadline:
        sleep(.01)
        settle(25)
    v = w.view
    assert v.volume, w.status.text()
    if use_original:
        original(v.volume, v.path)
    else:
        assert v.volume.voxels.shape == (24, 12, 16) and len(v.path.points) == 6
        assert (v.volume.voxels.min(), v.volume.voxels.max()) == (0, 214)
    assert v.position()["section"] == 8
    state = v.request_location()
    settle(260)
    np.testing.assert_allclose(state["voxel"], v.source_view.position()["index"], atol=1.e-7)
    assert v.source_view.volume is v.volume
    assert v.source_view.backend == ("rhi" if native else "raster"), (v.render_info(), v.source_view.render_info())
    v.dialog.reject()
    settle()
    assert v.dialog is None
    dispose(w)
    print("通过 曲面路径、保留强度、反查原图、交叉定位和关闭")
