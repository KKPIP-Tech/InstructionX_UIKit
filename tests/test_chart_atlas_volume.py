# -*- coding: utf-8 -*-
"""三维场和体示例在同一相机下更新原值。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt, QPointF
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.three import Chart3DWidget
from InstructionX_UIKit.charts.three.geometry import build_object
from InstructionX_UIKit.charts.three import templates as t
from demo.chart_lab.atlas import volume as examples
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Examples(unittest.TestCase):
    def test_frames(self):
        from InstructionX_UIKit.charts.three.geometry import REGISTRY
        names = [k for k in vars(examples) if k.endswith("3D")]
        self.assertEqual(len(set(names)),12)
        w=Chart3DWidget()
        self.addCleanup(w.close)
        for key in names:
            with self.subTest(key=key):
                build=getattr(examples,key)
                opt=build(0)
                self.assertTrue(all(s["type"] in REGISTRY for s in opt["series"]))
                w.set_option(opt)
                w.camera.switch_projection()
                before=w.camera.snapshot()
                def rendered():
                    layers=[a.tobytes() for obj in w._objects for b in obj.batches
                            for a in (b.vertices,b.colors,np.asarray(b.width))]
                    layers += [obj.meta["volume"].values.tobytes() for obj in w._objects if "volume" in obj.meta]
                    return layers
                base=rendered()
                self.assertTrue(base)
                frame={s["name"]:s["data"] for s in build(4)["series"]}
                self.assertTrue(w.submit_frame(frame,sequence=4,timestamp_ns=10))
                self.assertNotEqual(base,rendered())
                self.assertEqual(w.camera.snapshot(),before)
                self.assertEqual(len(w.data_status()["revisions"]),len(frame))
                self.assertFalse(w.submit_frame(frame,sequence=3,timestamp_ns=11))


if __name__ == "__main__":
    unittest.main(verbosity=2)
