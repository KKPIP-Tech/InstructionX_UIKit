# -*- coding: utf-8 -*-
"""三维鼠标移动从顶层窗口下发，不直接调用组件事件。"""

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


from time import monotonic, sleep
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QWidget
from InstructionX_UIKit import medical as m
from tests.perf.medical_orbit import PointerSource, send, center, basis
import numpy as np

window = QWidget()
view = m.MeshView(window)
view.setGeometry(27, 36, 723, 410)
ref = m.DocumentRef(m.SourceToken("source", 1), "a")
view.set_document(m.Mesh(ref, [[-1., -1., 0.], [1., -1., 0.], [0., 1., 0.]], [[0, 1, 2]]))
expose(window)
p = center(view)
old = basis(view)
send(view, QEvent.MouseButtonPress, p, via_window=True)
assert view._drag is not None
delivered = []
loop = QEventLoop(window)


def move(t):
    delivered.append(t)
    step = QPointF(9*len(delivered), 0.)
    send(view, QEvent.MouseMove, p+step, via_window=True)
    if len(delivered) == 4:
        driver.stop()
        send(view, QEvent.MouseButtonRelease, p, via_window=True)
        loop.quit()


driver = PointerSource(window, move)
driver.start()
try:
    until = monotonic()+3
    while len(driver.samples) < 3 and monotonic() < until:
        sleep(.01)
    assert len(driver.samples) >= 3
    limit = QTimer(window)
    limit.setSingleShot(True)
    limit.timeout.connect(loop.quit)
    limit.start(6000)
    loop.exec()
    limit.stop()
finally:
    driver.finish()
assert len(delivered) == 4 and delivered == sorted(set(delivered))
assert delivered[0] >= driver.samples[2]
assert view._drag is None
np.testing.assert_allclose(old, basis(view), atol=1.e-8)
assert not driver._thread.is_alive()
settle(40)
assert len(delivered) == 4
dispose(window)
print("通过 从顶层窗口分发到偏移子视口，输入合并、末帧和线程释放正确")
