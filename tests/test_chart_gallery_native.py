# -*- coding: utf-8 -*-
"""验证主窗口内嵌二维、三维、联动详情的真实客户区与换帧。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from datetime import datetime
import json
import os
import numpy as np
from PySide6.QtCore import Qt,QEvent,QPoint
from PySide6.QtTest import QTest
from tests._chart_selection import expected_views, selected_keys
from tests.perf.qt_window_check import checked_callbacks,wait_for_scene
from tests.perf.native_screen import read_window_client
from tests.perf.qt_workspace import passive, dispose
from demo.main_window import MainWindow
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def client(host, target):
    origin=target.mapTo(host,QPoint(0,0))
    frame=read_window_client(host)
    ratio=host.devicePixelRatioF()
    return frame.copy(round(origin.x()*ratio),round(origin.y()*ratio),
                      round(target.width()*ratio),round(target.height()*ratio))


def pixels(image):
    return np.frombuffer(image.constBits(),np.uint8).reshape(image.height(),image.width(),4)[:,:,:3]


def ready(view):
    cap=view.capabilities()
    if isinstance(view,ch.ChartWidget):
        return cap["canvasActive"] and not view._resize_preview.active
    return cap["deviceActive"]


class Gallery(unittest.TestCase):
    @unittest.skipIf(APP.platformName() in ("offscreen","minimal"),"需要真实窗口、主机图形设备与客户区读回")
    def test_main(self):
        keys = selected_keys("line rangeArea surface3D scalarField fieldSlice volume3D priceVolume gantt")
        out=Path(os.environ.get("IX_CHART_EVIDENCE",ROOT/"temp"/"charts"/datetime.now().strftime("%m%d-%H%M%S")))
        out.mkdir(parents=True,exist_ok=True)
        w=MainWindow()
        passive(w)
        w.resize(1360,864)
        w.show()
        self.addCleanup(dispose, w)
        with checked_callbacks(), (out / "gallery.jsonl").open("w", encoding="utf8") as log:
            w.navigate("charts")
            wait_for_scene(lambda:w.windowHandle().isExposed(),"手册首次显示")
            page=w._stack._current
            g=page.gallery.directory
            r=page.article.charts
            for mode in ("light","dark"):
                ThemeManager.instance().set_mode(mode)
                g.search.clear()
                w.navigate("charts#atlas/line")
                g.tree.verticalScrollBar().setValue(0)
                page.verticalScrollBar().setValue(0)
                QTest.qWait(270)
                self.assertTrue(read_window_client(w).save(str(out/("gallery-"+mode+".png"))))
                for key in keys:
                    with self.subTest(mode=mode,key=key):
                        g.search.setText(key)
                        target = g.items["atlas/"+key]
                        g.tree.scrollToItem(target)
                        APP.processEvents()
                        box = g.tree.visualItemRect(target)
                        self.assertTrue(g.tree.viewport().rect().contains(box.center()))
                        QTest.mouseClick(g.tree.viewport(), Qt.LeftButton, pos=box.center())
                        APP.sendPostedEvents(None,QEvent.DeferredDelete)
                        wait_for_scene(lambda:r.panel and all(ready(v) for v in r.panel.player.views),
                                       key+" 原生视口",timeout_ms=3600)
                        QTest.qWait(132)
                        p=r.panel
                        self.assertEqual(p.entry.key,key)
                        self.assertEqual(len(p.player.views), expected_views(key))
                        self.assertFalse(page.horizontalScrollBar().maximum())
                        before=[client(w,v) for v in p.player.views]
                        if key=="bode":
                            source=p.player.views[1].option()["series"][0]["data"]
                            phase=np.array([row["value"][1] for row in source])
                        QTest.mouseClick(p.patch,Qt.LeftButton)
                        QTest.qWait(129)
                        self.assertEqual(p.player.sequence,1)
                        self.assertEqual(len(p.player.views), len(before))
                        for n,view in enumerate(p.player.views):
                            current=client(w,view)
                            self.assertEqual(current.size(),before[n].size())
                            image=pixels(current).astype(np.int16)
                            ink=int(np.sum(np.max(np.abs(image-pixels(before[n])),axis=2)>6))
                            cap=view.capabilities()
                            print(mode,key,cap.get("graphicsApi") or cap["backend"],image.shape,ink,flush=True)
                            if key=="bode" and n==1:
                                # 低通示例仅改变正实增益。幅值和联动读数变化，相角必须保持不变。
                                rows=view.option()["series"][0]["data"]
                                np.testing.assert_allclose([row["value"][1] for row in rows],phase,atol=1e-12)
                                top=p.player.views[0].option()["series"][0]["data"]
                                self.assertNotEqual(rows[-1]["details"]["magnitude"],source[-1]["details"]["magnitude"])
                                self.assertEqual(rows[-1]["details"]["magnitude"],top[-1]["value"][1])
                                self.assertEqual(view.data_status()["revisions"][0],1)
                                self.assertLess(ink,5)
                            else:
                                self.assertGreater(ink,4)
                            self.assertGreater(image.std(),3)
                            print(json.dumps(dict(mode=mode, key=key, panel=n, ink=ink, size=current.size().toTuple(),
                                                  device=cap.get("graphicsApi") or cap["backend"])),
                                  file=log, flush=True)
                        if key in ("surface3D","priceVolume","volume3D","rangeArea"):
                            self.assertTrue(read_window_client(w).save(str(out/(key+"-"+mode+".png"))))
                        APP.sendPostedEvents(None,QEvent.DeferredDelete)
                        APP.processEvents()
                        self.assertTrue(g.isVisible())
                        self.assertEqual(len(page.findChildren(ch.ChartWidget)),
                                         sum(isinstance(v,ch.ChartWidget) for v in p.player.views))


if __name__ == "__main__":
    unittest.main(verbosity=2)
