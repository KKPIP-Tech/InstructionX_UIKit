# -*- coding: utf-8 -*-
"""逐条核对图鉴重连、局部修订、公开拾取和带版本的图像与数据导出。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from datetime import datetime
import os
import json
import numpy as np
from PySide6.QtCore import QEvent, QPointF
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from demo.chart_lab.atlas.catalog import BY_KEY
from tests._chart_selection import expected_views, selected_keys
from tests.perf.qt_workspace import passive, dispose
from demo.chart_lab.atlas.window import AtlasWindow
from InstructionX_UIKit.charts.anchors import point,slots
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def locations(view):
    """优先访问可见数据的标记区域，不把无内容的固定网格当作点选。"""
    if isinstance(view,ch.ChartWidget):
        view._layout_all()
        for layer in reversed(view.series_renderers):
            if not layer.visible:
                continue
            count = slots(layer)
            if count:
                for i in dict.fromkeys((count//2,0,count-1,count//4,count*3//4)):
                    record = point(layer,i)
                    if record:
                        yield record["pos"]
    else:
        for obj in view._visible():
            for batch in obj.batches:
                if not batch.meta.get("pickable",True) or not len(batch.vertices):
                    continue
                for i in (len(batch.vertices)//2,0,-1):
                    yield view.project(batch.vertices[i].mean(axis=0))
        yield view.projection().plot.center()
    for x in (5,4,6,3,7,2,8,1,9):
        for y in (5,6,4,7,3,8,2,9,1):
            yield QPointF(view.width()*x/10,view.height()*y/10)


def ready(window):
    if not window.isVisible() or not window.windowHandle().isExposed():
        return False
    for view in window.player.views:
        caps = view.capabilities()
        if not (caps.get("deviceActive") or caps.get("canvasActive")):
            return False
        if isinstance(view,ch.ChartWidget) and view._resize_preview.active:
            return False
    return True


class Recovery(unittest.TestCase):
    def test_views(self):
        native = APP.platformName() not in ("minimal","offscreen")
        keys = selected_keys(variable="IX_RECOVERY_KEYS")
        out = Path(os.environ.get("IX_CHART_EVIDENCE",ROOT/"temp"/"charts"/datetime.now().strftime("%m%d-%H%M%S-%f")))
        out.mkdir(parents=True,exist_ok=True)
        w = AtlasWindow()
        passive(w)
        w.resize(1180,752)
        w.show()
        self.addCleanup(dispose, w)
        with checked_callbacks(), (out/"recovery.jsonl").open("w",encoding="utf8") as log:
            for key in keys:
                entry = BY_KEY[key]
                with self.subTest(entry=entry.key):
                    w.select(entry)
                    self.assertEqual(w.entry.key, key)
                    self.assertEqual(len(w.player.views), expected_views(key))
                    APP.sendPostedEvents(None,QEvent.DeferredDelete)
                    if native:
                        wait_for_scene(lambda:ready(w),entry.key,timeout_ms=5000)
                    else:
                        APP.processEvents()
                    old = [v.data_status()["generation"] for v in w.player.views]
                    w.patch.click()
                    w.step.click()
                    self.assertEqual(w.player.sequence,2)
                    w.tab.set_current(1,False)
                    self.assertFalse(w.clock.isActive())
                    APP.processEvents()
                    w.tab.set_current(0,False)
                    w.rejoin.click()
                    w.patch.click()
                    self.assertEqual((w.player.generation,w.player.sequence),(2,2))
                    if native:
                        wait_for_scene(lambda:ready(w),entry.key,timeout_ms=5000)
                        QTest.qWait(70)
                    self.assertEqual(len(w.player.views), len(old))
                    for i,v in enumerate(w.player.views):
                        with self.subTest(panel=i):
                            row = dict(id=entry.key,number=entry.number,panel=i,platform=APP.platformName())
                            try:
                                self.check(v,old[i],row,native)
                                row["ok"] = True
                            finally:
                                log.write(json.dumps(row,ensure_ascii=False,default=str)+"\n")
                                log.flush()
                                print(entry.key,i,row.get("ok"),row.get("index"),flush=True)

    def check(self,v,old,row,native):
        status = v.data_status()
        row.update(generation=status["generation"],revisions=status["revisions"],device=v.capabilities().get("graphicsApi") or v.capabilities().get("backend"))
        self.assertGreater(row["generation"],old)
        self.assertEqual(set(row["revisions"].values()),{2})
        raw = v.export_data()
        self.assertEqual(raw["generation"],status["generation"])
        self.assertTrue(raw["series"])
        for series in raw["series"]:
            if series["sourceSeriesIndex"] in status["revisions"]:
                self.assertEqual(series["revision"],status["revisions"][series["sourceSeriesIndex"]])
        if isinstance(v,ch.ChartWidget):
            for scope in ("visible","summary"):
                self.assertTrue(v.export_data(scope)["series"])
        hit = None
        for pos in locations(v):
            if not v.rect().contains(pos.toPoint()):
                continue
            hit = v.item_at(pos)
            if hit is not None:
                break
        if hit:
            row.update(hit=hit.get("series"),index=hit.get("dataIndex"),revision=hit["revision"])
            if not isinstance(v,ch.ChartWidget):
                self.assertEqual(hit["cameraRevision"],raw["cameraRevision"])
            self.assertEqual(hit["revision"],2)
        self.assertIsNotNone(hit,"未命中示例内容")
        image = v.export_image()
        self.assertFalse(image.isNull())
        self.assertEqual(int(image.text("sourceGeneration")),status["generation"])
        revisions = {int(k):v for k,v in json.loads(image.text("dataRevisions")).items()}
        self.assertEqual(revisions,status["revisions"])
        rgb = image.convertToFormat(QImage.Format_RGBA8888)
        data = np.frombuffer(rgb.constBits(),np.uint8).reshape(rgb.height(),rgb.width(),4)
        row.update(size=image.size().toTuple(),backend=image.text("backend"),color=int(np.ptp(data[:,:,:3])))
        self.assertGreater(row["color"],16)
        self.assertEqual(v.data_status(),status)
        if not isinstance(v,ch.ChartWidget):
            self.assertEqual(int(image.text("cameraRevision")),v.camera.revision)
            if native:
                self.assertNotIn("software",image.text("backend"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
