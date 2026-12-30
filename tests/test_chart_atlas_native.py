# -*- coding: utf-8 -*-
"""逐图检查同一真实客户区内的双主题、局部修订和换帧。仅验证内容，不推断外部实显速度。"""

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
from PySide6.QtCore import QEvent,QPoint
from tests.perf.qt_workspace import dispose, passive
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from InstructionX_UIKit.theme import T
from demo.chart_lab.atlas.catalog import BY_KEY
from tests._chart_selection import expected_views, selected_keys
from tests._chart_evidence import image_record
from demo.chart_lab.atlas.window import AtlasWindow
from tests.perf.qt_window_check import checked_callbacks,wait_for_scene
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def pixels(image):
    return np.frombuffer(image.constBits(),np.uint8).reshape(image.height(),image.width(),4)[:,:,:3]


def client(window):
    from tests.perf.native_screen import read_window_client
    rect=window.player.widget
    origin=rect.mapTo(window,QPoint(0,0))
    frame=read_window_client(window)
    d=window.devicePixelRatioF()
    return frame.copy(round(origin.x()*d),round(origin.y()*d),round(rect.width()*d),round(rect.height()*d))


def ready(window):
    if not window.isVisible() or not window.windowHandle().isExposed():
        return False
    for view in window.player.views:
        caps=view.capabilities()
        if not (caps.get("deviceActive") or caps.get("canvasActive")):
            return False
        if isinstance(view,ch.ChartWidget) and view._resize_preview.active:
            return False
    return True


class NativeAtlas(unittest.TestCase):
    @unittest.skipIf(APP.platformName() in ("minimal","offscreen"),"需要实际图形设备")
    def test_sweep(self):
        keys = selected_keys()
        out=Path(os.environ.get("IX_CHART_EVIDENCE",ROOT/"temp"/"charts"/datetime.now().strftime("%m%d-%H%M%S")))
        out.mkdir(parents=True,exist_ok=True)
        print(out,flush=True)
        w=AtlasWindow()
        passive(w)
        w.resize(1180,752)
        w.show()
        self.addCleanup(dispose, w)
        with checked_callbacks(), (out/"atlas.jsonl").open("w",encoding="utf8") as evidence:
            for mode in ("light","dark"):
                ThemeManager.instance().set_mode(mode)
                for key in keys:
                    entry = BY_KEY[key]
                    with self.subTest(entry=entry.key,theme=mode):
                        self.exercise(w,entry,mode,out,evidence)
                APP.sendPostedEvents(None,QEvent.DeferredDelete)

    def exercise(self,w,e,mode,out,log):
        w.select(e)
        self.assertEqual(w.entry.key, e.key)
        self.assertEqual(len(w.player.views), expected_views(e.key))
        APP.sendPostedEvents(None,QEvent.DeferredDelete)
        wait_for_scene(lambda:ready(w),e.key,timeout_ms=3600)
        QTest.qWait(100)
        initial=client(w)
        self.assertFalse(initial.isNull())
        raw=pixels(initial)
        w.patch.click()
        QTest.qWait(80)
        corrected=client(w)
        self.assertTrue(w.player.advance(steps=5))
        QTest.qWait(90)
        new=client(w)
        self.assertEqual(initial.size(),new.size())
        final=pixels(new)
        def difference(buf):
            return int((np.max(np.abs(raw.astype(np.int16)-buf),axis=2)>8).sum())
        rgb=np.array(QColor(T("color.bg.base")).getRgb()[:3])
        ink=int((np.max(np.abs(final.astype(np.int16)-rgb),axis=2)>32).sum())
        checksum=int((np.ptp(final,axis=2)>30).sum())
        info=w.player.views[0].capabilities()
        active=info.get("graphicsApi") or info["backend"]
        record=dict(id=e.key,number=e.number,theme=mode,device=active,
                    dpr=w.devicePixelRatioF(),ink=ink,color=checksum,
                    patch=difference(pixels(corrected)),frame=difference(final),accepted=w.player.sequence,
                    views=[v.data_status() for v in w.player.views],**image_record(new))
        log.write(json.dumps(record,ensure_ascii=False)+"\n")
        log.flush()
        print(mode,e.key,active,ink,checksum,record["patch"],record["frame"],flush=True)
        stem=f"{e.number:03d}-{e.key}-{mode}"
        self.assertTrue(new.save(str(out/(stem+".png"))))
        if record["patch"]<5 or record["frame"]<5 or ink<100:
            initial.save(str(out/(stem+"-initial.png")))
            corrected.save(str(out/(stem+"-patch.png")))
        self.assertEqual(record["accepted"],2)
        self.assertGreater(ink,100)
        self.assertGreater(record["patch"],4,"修订没有改变可见画面")
        self.assertGreater(record["frame"],4,"更新没有改变可见画面")
        # 矩形树图的大色块可使暗色主题全图均值更亮。检查客户区边缘是否出现当前主题的底色。
        border=np.concatenate([part.reshape(-1,3) for part in
                               (final[:6],final[-6:],final[:,:6],final[:,-6:])])
        matched=np.max(np.abs(border-rgb),axis=1)<10
        self.assertGreater(int(matched.sum()),max(12,len(border)//100),"缺少当前主题底色")
        self.assertEqual(float(border[matched].mean())<127,mode=="dark")


if __name__ == "__main__":
    unittest.main(verbosity=2)
