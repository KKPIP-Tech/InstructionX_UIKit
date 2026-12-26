# -*- coding: utf-8 -*-
"""在组件窗口内注入 Qt 多触点序列，检查手势切换与最后一次释放的坐标。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import numpy as np

from InstructionX_UIKit.components import SpatialView

from PySide6.QtCore import QPoint, QEvent


def main():
    app = QApplication.instance() or QApplication([])
    view = SpatialView()
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.resize(680, 500)
    view.show()
    QTest.qWait(35)
    device = QTest.createTouchDevice()
    host = view.windowHandle()

    def send(*points):
        batch = QTest.touchEvent(host, device, False)
        for action, key, x, y in points:
            getattr(batch, action)(key, QPoint(x, y), host)
        batch.commit()
        QTest.qWait(5)

    def at_camera(expected):
        # 分数倍率经 Qt 设备坐标往返会有双精度舍入，仍严格检查三轴和锚点。
        actual = view.camera
        assert actual.camera == expected.camera and actual.pin == expected.pin
        for a, b in ((actual.target, expected.target), (actual.basis, expected.basis),
                     (actual.zoom, expected.zoom), (actual.robot_xy, expected.robot_xy)):
            np.testing.assert_allclose(a, b, rtol=0., atol=1.e-11)
        return True

    base = view.camera
    send(("press", 2, 180, 150), ("press", 7, 280, 150))
    assert view._drag.action == "pinch"
    send(("release", 7, 340, 170), ("release", 2, 140, 170))
    expected = base.zoom_at(2., 230, 150).pan(10, 20)
    assert view._drag is None and at_camera(expected), (view.camera, expected)
    clicks = []
    view.selection_changed.connect(clicks.append)
    view.set_camera(base)
    send(("press", 9, 180, 150))
    send(("move", 9, 180, 150), ("press", 3, 280, 150))
    send(("release", 9, 140, 170), ("move", 3, 340, 170))
    assert at_camera(expected), view.camera
    send(("release", 3, 360, 190))
    assert at_camera(expected.orbit(20, 20, 1))
    assert not clicks and not view._drag

    view.set_camera(base)
    send(("press", 8, 180, 150), ("press", 7, 280, 150))
    send(("move", 7, 280, 150), ("move", 8, 180, 150), ("press", 2, 400, 150))
    assert at_camera(base)
    send(("move", 7, 280, 150), ("release", 8, 180, 150), ("move", 2, 400, 150))
    assert at_camera(base)
    send(("move", 7, 220, 150), ("move", 2, 460, 150))
    assert at_camera(base.zoom_at(2., 340, 150))
    QTest.keyClick(view, Qt.Key_Escape)
    assert at_camera(base) and not view._drag
    send(("release", 7, 230, 150), ("release", 2, 450, 150))
    assert at_camera(base) and not clicks
    send(("press", 1, 200, 180))
    send(("release", 1, 200, 180))
    assert clicks == [None]
    send(("press", 1, 200, 180))
    QApplication.sendEvent(view, QEvent(QEvent.TouchCancel))
    send(("release", 1, 210, 190))
    assert at_camera(base) and clicks == [None] and not view._touch_ids
    view.close()
    view.deleteLater()
    QTest.qWait(20)
    print("[通过] 双指同时或分步抬起、第三指替换、取消、释放和点击互斥")


if __name__ == "__main__":
    main()
