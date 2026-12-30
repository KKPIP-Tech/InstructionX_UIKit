# -*- coding: utf-8 -*-
"""坐标和标注等十六项配套示例"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from InstructionX_UIKit.charts import templates as t
from demo.chart_lab.atlas import accessories as examples
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Examples(unittest.TestCase):
    def test_frames(self):
        ids = [k for k,f in vars(examples).items() if not k.startswith("_") and callable(f)
               and getattr(f,"__module__",None)==examples.__name__]
        self.assertEqual(len(ids),16)
        for key in ids:
            with self.subTest(key=key):
                self._exercise(key)

    def _exercise(self,key):
        build=getattr(examples,key)
        first,nxt=build(0),build(5)
        if key=="fieldSlice":
            w=t.field_slice(**first)
        elif isinstance(first,tuple):
            w=t.linked_charts(*first)
        else:
            w=ch.ChartWidget()
            w.set_option(first)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(760,460)
        try:
            w.show()
            APP.processEvents()
            from PySide6.QtTest import QTest
            views = [w] if isinstance(w,ch.ChartWidget) else w.findChildren(ch.ChartWidget)
            self.assertTrue(views)
            # 从首次显示的尺寸预览恢复到当前几何，再开始测量换帧。
            for _ in range(60):
                if not any(c._resize_preview.active for c in views):
                    break
                QTest.qWait(10)
            self.assertFalse(any(c._resize_preview.active for c in views))
            before=w.grab().toImage()
            if key=="fieldSlice":
                self.assertTrue(w.set_data(nxt["data"]))
            elif isinstance(first,tuple):
                self.assertTrue(w.set_data(*(o["series"][0]["data"] for o in nxt),revision=5))
            else:
                frame={s["name"]:s["data"] for s in nxt["series"] if "data" in s}
                self.assertEqual(len(frame),sum("data" in s for s in nxt["series"]))
                self.assertTrue(w.submit_frame(frame,sequence=5,timestamp_ns=5),w.data_status())
                self.assertEqual(len(w.data_status()["revisions"]),len(frame))
                self.assertFalse(w.submit_frame(frame,sequence=3,timestamp_ns=6))
            APP.processEvents()
            after=w.grab().toImage()
            self.assertFalse(before.isNull() or after.isNull())
            self.assertFalse(before==after,"固定视口换数后像素没有变化")
        finally:
            w.close()
            w.deleteLater()


if __name__ == "__main__":
    unittest.main(verbosity=2)
