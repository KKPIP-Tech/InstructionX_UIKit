# -*- coding: utf-8 -*-
"""图表、蓝图和空间视图共窗。迁移停靠区后校核首幅提交、设备归属与客户区像素。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDockWidget, QMainWindow
from shiboken6 import isValid

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import Camera, CloudBlock, SpatialScene
from demo.main_window import _prepare_rhi_surface
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive


def main():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    desktop = "--desktop" in sys.argv
    if desktop:
        from PySide6.QtCanvasPainter import QCanvasPainterWidget
        from tests.perf.spatial_capture import read_window_client
    panels = [QMainWindow(), QMainWindow()]
    left, right = panels
    chart = ChartWidget(left)
    chart.set_option(dict(xAxis=dict(type="category", data=["A", "B", "C"]),
                          yAxis=dict(type="value"), series=[dict(type="line", data=[1, 4, 2])]))
    canvas = BlueprintCanvas(BlueprintGraph(), right)
    for root, other in zip(panels, (chart, canvas)):
        passive(root)
        root.setWindowFlag(Qt.WindowStaysOnBottomHint)
        root.resize(978, 476)
        root.setCentralWidget(other)
        _prepare_rhi_surface(root)

    dock = QDockWidget("空间", left)
    dock.setMinimumWidth(452)
    view = SpatialView(dock)
    dock.setWidget(view)
    rgb = (237, 51, 73)
    block = CloudBlock.from_xyz("p", [[0., 0., 1.]], rgb=[rgb])
    view.set_config(color_mode="rgb", point_size=9.)
    view.set_scene(SpatialScene(clouds=(block,)))
    view.set_camera(Camera(452, 396).view(1))
    records = []

    def collect(stamp):
        d = view.diagnostics()
        records.append((d["generation"], d["last_submission"], view._surface.rhi() is view._surface.state.key[0]))

    view.frame_submitted.connect(collect)
    older = None
    try:
        for i in range(6):
            host, sibling = panels[i % 2], panels[1-i % 2]
            if i:
                dock.hide()
                sibling.removeDockWidget(dock)
                dock.setParent(host)
                sibling.hide()
                if desktop:
                    assert not view._surface.state.blocks and view._surface.state.key is None
                    assert view.diagnostics()["last_submission"] is None
            records.clear()
            host.addDockWidget(Qt.RightDockWidgetArea, dock)
            cam = Camera(500, 400).view(1).pan(28*i, 21)
            view.set_camera(cam)
            dock.show()
            host.show()
            QTest.qWait(180)
            assert view.window() is host and view.isVisible() and host.centralWidget().isVisible()
            state = view.diagnostics()
            assert not state["failure"] and state["points"] == 1
            if desktop:
                assert view.backend == "rhi" and records
                gen, first, active = records[0]
                assert active and first["generation"] == gen and all(good for _, _, good in records)
                assert gen == state["generation"] and state["resident_blocks"] == 1
                assert state["last_submission"]["camera_revision"] == state["camera_revision"]
                neighbor = host.centralWidget()._viewport
                assert neighbor.isVisible() and isinstance(neighbor, QCanvasPainterWidget)
                assert first["camera_revision"] == state["camera_revision"]
                assert first["physical"] == (view.size()*view.devicePixelRatioF()).toTuple()
                if older is not None:
                    assert gen > older
                older = gen
                image = read_window_client(host)
            else:
                image = host.grab().toImage()
            p = view.mapTo(host, view.rect().topLeft())
            dx, dy = view.camera.project((0., 0., 1.))
            dpr = view.devicePixelRatioF()
            x, y = round((p.x()+dx)*dpr), round((p.y()+dy)*dpr)
            assert image.pixelColor(x, y).getRgb()[:3] == rgb
            if i:
                prior = Camera(500, 400).view(1).pan(28*(i-1), 21).resized(view.width(), view.height())
                old_x = round((p.x()+prior.project((0., 0., 1.))[0])*dpr)
                assert image.pixelColor(old_x, y).getRgb()[:3] != rgb
            assert not host.centralWidget().grab().isNull()
    finally:
        for root in panels:
            dispose(root)
    assert not isValid(view) and not isValid(chart) and not isValid(canvas)
    print("[通过] 图表蓝图共窗、六次停靠、设备重建和迁移后像素")


if __name__ == "__main__":
    with checked_callbacks():
        main()
    if "--desktop" not in sys.argv:
        print("[跳过] 使用实际图形设备核对空间视图需要 --desktop")
