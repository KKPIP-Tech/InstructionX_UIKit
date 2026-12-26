# -*- coding: utf-8 -*-
"""检查论文体模来源、手册脚本、无下载运行及可选本地完整性。"""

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
from unittest.mock import patch
from time import monotonic, sleep
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
import subprocess
from demo.manual.examples import lessons
from demo.manual.examples.medical import _ct_samples, _imsure, _dicom_volume
from InstructionX_UIKit.medical import CancelToken, SourceToken, dicom_index, read_dicom, read_dicom_frame

sample = _imsure(ROOT)
names = "elements series image window_level orientation annotations mpr crosshair volume".split()
for path in ("THIRD-PARTY.md", "docs/USAGE.md"):
    assert sample["url"] in (ROOT / path).read_text(encoding="utf-8")
assert "10.6084/m9.figshare.16669222.v1" in (ROOT / "THIRD-PARTY.md").read_text(encoding="utf-8")
if (ROOT / ".git").exists():
    subprocess.run(["git", "check-ignore", "-q", "--", str(sample["path"].relative_to(ROOT))], check=True)
    assert not subprocess.check_output(["git", "ls-files", "--", "data/", "*.dcm", "*Phantom.zip"])


def finish(view):
    deadline = monotonic()+12
    while view.task and monotonic() < deadline:
        sleep(.015)
        settle(15)
    assert not view.task


with TemporaryDirectory() as root, patch.object(QDesktopServices, "openUrl", return_value=True) as opened:
    for key in names:
        entry = lessons()["medical_"+key]
        space = dict(__name__="copied_example")
        exec(compile(entry.source(runnable=True), "<预览示例>", "exec"), space)
        view = space["medical_"+key](root=root)
        expose(view)
        assert "Halaelurus" in view.status.text() and view.picker.count() == (3 if key == 'image' else 2)
        view.picker.setCurrentIndex(1)
        assert sample["name"] in view.status.text() and view.sample["url"] == sample["url"]
        assert not hasattr(view, "caption") and "caption" not in view.sample
        assert not (Path(root) / "data").exists()
        assert not opened.called
        dispose(view)
    path = _imsure(root)["path"]
    path.parent.mkdir(parents=True)
    path.write_bytes(b"zip")
    view = lessons()["medical_image"].build(root=root)
    expose(view)
    finish(view)
    assert "校验" in view.status.text() and "失败" in view.status.text()
    assert view.view.frame is None and view.view.frame_count == 0
    view.example()
    view.read(path)
    finish(view)
    assert "示例" not in view.status.text() and view.view.frame is None
    assert not opened.called
    view.visit()
    opened.assert_called_once_with(QUrl(sample["url"]))
    dispose(view)
print("[通过] 九个独立影像脚本、空目录、错误包、来源切换、显式打开和目录排除")

from tests.medical_ct import ct_sample


def check_phantom(sample, shape, build):
    token = SourceToken("imsure", 1)
    src = sample["load"](CancelToken())
    assert len(src.names) == 291
    mid = read_dicom_frame(read_dicom(src), token)
    assert mid.pixels.shape == shape and mid.pixels.max() > mid.pixels.min()
    idx = dicom_index(src)
    assert not idx.failures and len(idx.series) == 1 and not idx.series[0].reasons
    volume = _dicom_volume(src, token, CancelToken())
    assert volume.voxels.shape == (291, *shape)
    assert (volume.voxels[145] == mid.pixels).all()
    del volume
    view = build()
    expose(view)
    view.picker.setCurrentIndex(1)
    finish(view)
    for _ in range(100):
        if view.view.frame is not None:
            break
        sleep(.01)
        settle(10)
    assert view.view.frame_count == 291 and view.view.frame_index == 145
    assert (view.view.frame.pixels == mid.pixels).all() and "已校验" in view.status.text()
    view.read(ROOT/"temp"/"missing-image-file")
    assert not view.view.frame_count and view.view.frame is None
    finish(view)
    assert "已校验" not in view.status.text()
    dispose(view)
    print("[通过] 体模压缩包、完整序列和第 146 层视口一致")


with ct_sample(1) as fixture:
    check_phantom(*fixture)


shark, phantom = _ct_samples(ROOT)
if (ROOT / ".git").exists():
    subprocess.run(["git", "check-ignore", "-q", "--", str(shark["path"].relative_to(ROOT))], check=True)
for file in ("THIRD-PARTY.md", "docs/USAGE.md"):
    doc = (ROOT/file).read_text(encoding="utf-8")
    for phrase in ("529", "531", "CC0", shark["url"]):
        assert phrase in doc


def check_shark(shark, shape, build):
    import numpy as np
    token = SourceToken("shark", 1)
    source = shark["load"](CancelToken())
    assert len(source.names) == 529
    index = dicom_index(source)
    assert len(index.series) == 1 and not index.failures
    group = index.series[0]
    assert not group.reasons and len(group.datasets) == 529
    assert len({d.value(0x00080018) for d in group.datasets}) == 529
    assert np.allclose(np.diff(group.distances), .5, atol=1.e-6, rtol=0)
    assert group.datasets[49].name == source.primary
    volume = group.volume(token)
    assert volume.voxels.shape == (529, *shape)
    assert np.allclose(np.linalg.norm(volume.geometry.affine[:3,:3], axis=0), [.39,.39,.5])
    for i in (0, 49, 264, 500, 528):
        frame = read_dicom_frame(group.datasets[i], token)
        assert np.array_equal(frame.pixels, volume.voxels[i])
    assert (volume.voxels[49] > 120).any() and (volume.voxels[500] > 120).any()
    del volume
    view = build()
    expose(view)
    finish(view)
    for _ in range(100):
        if view.view.frame is not None:
            break
        sleep(.01)
        settle(10)
    assert view.view.frame_count == 529 and view.view.frame_index == 49
    assert view.view.frame.ref.token.source_id == "shark"
    assert view.picker.currentText() == shark["title"] and not hasattr(view, "caption")
    with patch.object(QDesktopServices, "openUrl", return_value=True) as opened:
        view.visit()
        opened.assert_called_once_with(QUrl(shark["url"]))
    view.picker.setCurrentIndex(1)
    assert view.view.frame is None and view.sample["key"] == "imsure"
    view.picker.setCurrentIndex(0)
    finish(view)
    assert view.view.frame_count == 529
    dispose(view)
    print("[通过] CT 压缩包、529 层、独立实例、空间连续、头尾切片、切源取消及样本选择")


with ct_sample(0) as fixture:
    check_shark(*fixture)


from demo.manual.examples.medical import _denpar
if _denpar(ROOT)["path"].is_file():
    key = "medical_image"
    space = dict(__name__="independent")
    exec(compile(lessons()[key].source(runnable=True), key, "exec"), space)
    view = space[key](root=ROOT)
    view.picker.setCurrentIndex(2)
    expose(view)
    finish(view)
    assert view.view.frame_count == 4, view.status.text()
    for i, (number, shape) in enumerate((("503", (1370, 1542)), ("504", (1370, 1542)),
                                        ("500", (1533, 1366)), ("501", (1537, 1362)))):
        view.view.set_frame_index(i)
        f = view.view.frame
        assert f.pixels.shape == (*shape, 3) and f.ref.key == number
        assert not f.geometry.calibrated and f.dimensions["lossy"] and not f.allows("probe")
    view.picker.setCurrentIndex(0)
    assert not view.view.frame and not view.view.frame_count
    dispose(view)
    print("通过 高清牙片横纵向原尺寸、换片与重回 CT")
