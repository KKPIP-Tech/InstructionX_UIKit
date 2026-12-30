# -*- coding: utf-8 -*-
"""平面切换、固定相机回放和缩放后复制。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from demo.chart_lab.atlas.window import AtlasWindow
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Plane(unittest.TestCase):
    def view(self):
        w = AtlasWindow("scatter3D")
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        self.addCleanup(w.close)
        w.resize(712,658)
        w.show()
        APP.processEvents()
        return w

    def test_switch_and_replay(self):
        w = self.view()
        v = w.player.widget
        initial = v.camera.snapshot()
        for i,face in enumerate(("+Z","-Z","-Y","+Y","+X","-X"),1):
            w.plane.setCurrentIndex(i)
            self.assertEqual(v.camera.pose.face(),face)
            self.assertEqual(w.plane.currentIndex(),i)
            self.assertEqual(list(v._grid.active(v.projection())),[("XYZ".index(face[1]),int(face[0]=="-"))])
            before = v.camera.snapshot()
            w.player.play(1/60)
            w._patch()
            self.assertEqual(v.camera.snapshot(),before)
        v.camera.align("+Z",flip=False)
        self.assertEqual(w.plane.currentIndex(),1)
        v.camera.set_camera(dict(yaw=.8))
        self.assertEqual(w.plane.currentIndex(),0)
        w.plane.setCurrentIndex(2)
        w._project()
        v.camera.wheel(1)
        scale = v.camera.pose.zoom
        w.plane.setCurrentIndex(0)
        self.assertEqual(v.camera.pose.projection,"perspective")
        self.assertEqual(v.camera.pose.zoom,scale)
        self.assertEqual(v.camera.pose.yaw,initial["yaw"])
        self.assertEqual(v.camera.pose.tilt,initial["tilt"])

    def test_copy_and_resize(self):
        w = self.view()
        w.plane.setCurrentIndex(5)
        w._project()
        w.tab.set_current(1,animate=False)
        namespace = dict(__name__="usage")
        exec(w._code,namespace)
        self.addCleanup(namespace["chart"].close)
        self.assertEqual(w.player.widget.camera.snapshot(),namespace["chart"].camera.snapshot())
        w.tab.set_current(0,animate=False)
        for width in (600,826,1100,1260):
            w.resize(width,668)
            APP.processEvents()
            self.assertTrue(w.plane.isVisible())
            items = [w.play,w.rate,w.step,w.patch,w.rejoin,w.plane,w.nav,w.projection,w.reset,w.export]
            for j,b in enumerate(items):
                self.assertTrue(w.preview.rect().contains(b.geometry()))
                self.assertFalse(any(b.geometry().intersects(other.geometry()) for other in items[j+1:]))
        w.select("line")
        self.assertTrue(w.plane.isHidden())
        w.select("mesh3D")
        self.assertEqual(w.plane.currentIndex(),0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
