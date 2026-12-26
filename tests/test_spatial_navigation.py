# -*- coding: utf-8 -*-
"""真实 Qt 事件适配、总位移转台、触控切换、选择与三维量测。"""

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
from dataclasses import replace
from PySide6.QtCore import QEvent, QPoint, QPointF
from PySide6.QtGui import QMouseEvent, QWheelEvent

from InstructionX_UIKit.spatial import Camera, SpatialScene, CloudBlock, upright


def main():
    app = QApplication.instance() or QApplication([])
    view = SpatialView()
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.resize(800, 600)
    view.show()
    QTest.qWait(20)
    data = CloudBlock.from_xyz("m", [[0., 0., 1.], [0., 0., -1.], [3., 4., 13.]],
                               source_ids=[2, 1, 74], label=[6, 7, 8])
    view.set_scene(SpatialScene(clouds=(data,)))
    home = Camera(800, 600).view(1)
    view.set_camera(home)
    p = QPoint(400, 300)
    mid = Qt.MiddleButton
    dst = p + QPoint(105, 50)

    def move(dest, button=mid):
        event = QMouseEvent(QEvent.MouseMove, QPointF(dest), QPointF(view.mapToGlobal(dest)),
                            Qt.NoButton, button, Qt.NoModifier)
        app.sendEvent(view, event)

    for steps in (0, 1, 100):
        view.set_camera(home)
        QTest.mousePress(view, mid, pos=p)
        for i in range(steps):
            move(p + QPoint(i, 2*i))
        QTest.mouseRelease(view, mid, pos=dst)
        assert view.camera == home.orbit(105, 50), (steps, view.camera)
    view.set_camera(home)
    QTest.mousePress(view, mid, pos=p)
    move(QPoint(1200, 1300))
    assert view.camera == home.orbit(800, 1000)
    QTest.keyClick(view, Qt.Key_Escape)
    QTest.mouseRelease(view, mid, pos=dst)
    assert view.camera == home
    QTest.mousePress(view, mid, Qt.ShiftModifier, pos=p)
    QTest.mouseRelease(view, mid, pos=dst)
    assert view.camera == home.pan(105, 50)
    QTest.mousePress(view, mid, Qt.ControlModifier, pos=p)
    QTest.mouseRelease(view, mid, pos=dst)
    assert view.camera == home.pan(105, 50).drag_zoom(50, 400, 300)
    view.set_camera(home)
    QTest.mouseClick(view, mid, pos=p)
    assert view.camera.pin == (0., 0., 1.)
    QTest.keyClick(view, Qt.Key_C)
    assert view.camera == home
    app.sendEvent(view, QWheelEvent(QPointF(dst), QPointF(view.mapToGlobal(dst)),
                  QPoint(), QPoint(0, 120), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False))
    assert view.camera == home.wheel(-100, dst.x(), dst.y())
    assert np.allclose(view.camera.ground(dst.x(), dst.y()), home.ground(dst.x(), dst.y()))
    view.set_camera(home)
    view._touch([(100., 100.)])
    view._touch([(110., 100.), (160., 100.)])
    view._touch([(90., 110.), (190., 110.)])
    assert view.camera == home.zoom_at(2., 135., 100.).pan(5., 10.)
    view._touch([(190., 110.)])
    view._touch([(190., 110.)], True)
    assert view.selection is None
    view.set_camera(home)
    QTest.mouseClick(view, Qt.LeftButton, pos=p)
    assert view.selection.source_id == 2 and dict(view.selection.attributes)["label"] == 6
    view.set_tool("measure")
    QTest.mouseClick(view, Qt.LeftButton, pos=p)
    x, y = home.project((3., 4., 13.))
    QTest.mouseClick(view, Qt.LeftButton, pos=QPoint(round(x), round(y)))
    m = view.measurement
    assert m and (m.distance, m.horizontal, m.delta_z) == (13., 5., 12.)
    assert m.start.source_id == 2 and m.end.source_id == 74
    view.grab()
    view.set_tool("ground")
    QTest.mouseClick(view, Qt.LeftButton, pos=p)
    for x in range(20):
        move(p+QPoint(40+x, 27), Qt.NoButton)
    QTest.qWait(45)
    assert np.allclose(view._hover_hit, home.ground(459., 327.))
    assert not view.measurement
    view.grab()
    QTest.mouseClick(view, Qt.LeftButton, pos=p+QPoint(75, 20))
    assert view.measurement and view._hover_hit is None and not view._hover_timer.isActive()
    view.set_tool("ground")
    view.set_camera(replace(home, basis=upright(0., 0.)))
    QTest.mouseClick(view, Qt.LeftButton, pos=p)
    assert view._anchor is None and view._hint == "parallel"
    view.set_scene(SpatialScene(revision=1))
    assert view.selection is None
    view.hide()
    view.deleteLater()
    QTest.qWait(20)
    print("[通过] 手势释放、缩放锚点、触控基准、拾取、测量与近水平保护")


if __name__ == "__main__":
    main()
