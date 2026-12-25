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
from demo.manual.examples.medical import _imsure, _dicom_volume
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
        assert sample["name"] in view.status.text()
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
if sample["path"].is_file():
    token = SourceToken("imsure", 1)
    src = sample["load"](CancelToken())
    assert len(src.names) == 291
    mid = read_dicom_frame(read_dicom(src), token)
    assert mid.pixels.shape == (512, 512) and mid.pixels.max() > mid.pixels.min()
    idx = dicom_index(src)
    assert not idx.failures and len(idx.series) == 1 and not idx.series[0].reasons
    volume = _dicom_volume(src, token, CancelToken())
    assert volume.voxels.shape == (291, 512, 512)
    assert (volume.voxels[145] == mid.pixels).all()
    del volume
    view = lessons()["medical_image"].build(root=ROOT)
    expose(view)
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
    print("[通过] 本地原始包、完整序列和第 146 层视口一致")
else:
    print("[跳过] 未下载影像体模，不自动请求网络")
