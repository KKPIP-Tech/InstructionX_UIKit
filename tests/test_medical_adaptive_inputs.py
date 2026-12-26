# -*- coding: utf-8 -*-
"""检查输入自动选择边界，禁止在原件损坏、不可访问时静默通过。"""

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
from unittest.mock import patch
from unittest import TestCase

from PySide6.QtGui import QDesktopServices
from demo.manual.examples import lessons
from tests.medical_inputs import complete, ecg_files, sample_root
from tests.medical_mri import _paths, preview
from tests.test_medical_demo import check_local_record

case = TestCase()


def wait(widget):
    deadline = monotonic()+15
    while widget.task and monotonic() < deadline:
        sleep(.012)
        settle(12)
    assert not widget.task


with TemporaryDirectory() as tmp, patch.dict(os.environ, {"UIKIT_MEDICAL_SAMPLE_ROOT": tmp}), \
        patch.object(QDesktopServices, "openUrl") as external, \
        patch("socket.socket.connect", side_effect=AssertionError("不应联网")) as connect:
    # 在开发机有大量外部数据时也必须覆盖真正空缺的配置目录。
    root = Path(tmp).resolve()
    assert sample_root() == root
    head, raw = ecg_files(root)
    assert not complete(head, raw)
    check_local_record()
    assert not list(root.iterdir())
    head.parent.mkdir(parents=True)
    head.write_bytes(bytes(605))
    before = head.stat()
    check_local_record()
    assert not raw.exists() and head.stat().st_mtime_ns == before.st_mtime_ns
    assert head.read_bytes() == bytes(605)
    raw.write_bytes(bytes(120000))
    assert complete(head, raw)
    with patch("tests.test_medical_demo.make_ecg", side_effect=RuntimeError("不应覆盖坏原件")) as generated:
        with case.assertRaises(AssertionError):
            check_local_record()
        generated.assert_not_called()
    assert head.read_bytes() == bytes(605) and raw.read_bytes() == bytes(120000)
    with case.assertRaises(ValueError):
        complete(head.parent)
    with patch.object(Path, "stat", side_effect=PermissionError("目录不可读")):
        with case.assertRaises(PermissionError):
            complete(head)
    print("通过 不存在、缺少配套文件、同大小错误摘要、类型错误和无权限的区分")

    key = "medical_dimension_selector"
    ns = dict(__name__="independent")
    exec(compile(lessons()[key].source(runnable=True), key, "exec"), ns)
    group = _paths(ns["_openneuro"](root))
    group[0].parent.mkdir(parents=True)
    for path in group[:-1]:
        path.write_bytes(b"test")
    assert len(group) == 6 and not complete(*group)
    with preview(ns, key, "ds006926") as w:
        expose(w)
        wait(w)
        assert len(w.view.study) == 3 and len(w.view.selector._doc.records) == 24000
        dispose(w)
    assert not group[-1].exists()
    group[-1].write_bytes(b"test")
    with preview(ns, key, "ds006926") as w:
        expose(w)
        wait(w)
        assert not w.view.study and "失败" in w.status.text()
        dispose(w)
    assert all(p.read_bytes() == b"test" for p in group)
    external.assert_not_called()
    connect.assert_not_called()
    print("通过 三回波缺件时走替代输入，齐全但损坏时原件报错，未联网和写回")
