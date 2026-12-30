# -*- coding: utf-8 -*-
"""坐标平面客户区像素与图鉴数据更新、绘制提交节拍。提交信号不等同于外部实显。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import os
import json
from time import monotonic_ns
import numpy as np
from PySide6.QtCore import QEvent, QEventLoop, Qt, QTimer
from demo.chart_lab.atlas.window import AtlasWindow
from tests._chart_selection import expected_views, selected_keys
from tests.perf.qt_workspace import dispose, passive
from tests.perf.qt_window_check import checked_callbacks,wait_for_scene
from test_chart_atlas_native import client, pixels, ready
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def run_for(ms):
    loop = QEventLoop()
    timer = QTimer(loop)
    timer.setTimerType(Qt.PreciseTimer)
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    timer.start(ms)
    loop.exec()


@unittest.skipUnless(APP.platformName()=="windows" and os.environ.get("IX_CHART_EVIDENCE"),
                     "显式启用 Windows 客户区证据采集时运行")
class ChartMotion(unittest.TestCase):
    def setUp(self):
        self.out = Path(os.environ["IX_CHART_EVIDENCE"])
        self.out.mkdir(parents=True,exist_ok=True)
        self.enterContext(checked_callbacks())
        w = self.w = AtlasWindow("scatter3D")
        passive(w)
        w.resize(1180,752)
        self.addCleanup(dispose, w)
        w.show()
        wait_for_scene(lambda:ready(w),"开始绘制",timeout_ms=4000)
        run_for(200)

    def test_axes(self):
        w = self.w
        view = w.player.widget
        for proj in ("orthographic","perspective"):
            view.camera.set_camera(dict(projection=proj))
            for face in ("-Y","+X","+Z","-Z","-X","+Y","orbit"):
                with self.subTest(face=face,projection=proj):
                    if face=="orbit":
                        view.camera.set_camera(dict(yaw=.68,tilt=.42))
                    else:
                        view.camera.align(face,flip=False)
                    run_for(120)
                    image = client(w)
                    self.assertTrue(image.save(str(self.out/(proj+"-"+face+".png"))))
                    if face=="orbit":
                        continue
                    self.check_grid(image,face)

    def check_grid(self,image,face):
        view = self.w.player.widget
        ratio = self.w.devicePixelRatioF()
        buf = pixels(image).astype(float)
        bg = np.median(buf[-6:],axis=(0,1))
        bounds = view._bounds
        axis = "XYZ".index(face[1])
        other = [i for i in range(3) if i!=axis]
        q = view.projection()
        for normal,parallel in (other,other[::-1]):
            # 沿两组线分别采集多个远离交点的内点，空网格或只画一组线必须失败。
            matched = 0
            for a in range(1,6):
                for b in range(6):
                    p = bounds[int(face[0]=="-")].copy()
                    for i,k in ((normal,a),(parallel,b+.5)):
                        p[i] = bounds[0,i]+(bounds[1,i]-bounds[0,i])*k/6
                    x,y = np.rint(q.project(p)[:2]*ratio).astype(int)
                    region = buf[y-2:y+3,x-2:x+3]
                    matched += int(bool(region.size) and np.max(abs(region-bg))>5)
            self.assertGreaterEqual(matched,26,(normal,parallel,matched))

    def test_motion(self):
        keys = selected_keys(
            "scatter3D surface3D line3D bar3D contour3D slice3D isosurface3D volume3D network3D line rangeArea",
            variable="IX_MOTION_KEYS",
        )
        w = self.w
        with (self.out/"motion.jsonl").open("w",encoding="utf8") as evidence:
            for key in keys:
                w.select(key)
                self.assertEqual(w.entry.key, key)
                self.assertEqual(len(w.player.views), expected_views(key))
                APP.sendPostedEvents(None,QEvent.DeferredDelete)
                wait_for_scene(lambda:ready(w),key,timeout_ms=4000)
                run_for(150)
                for rate in (60,30):
                    with self.subTest(entry=key,rate=rate):
                        self.measure(key,rate,evidence)

    def measure(self,key,rate,log):
        w = self.w
        view = w.player.views[0]
        w.rate.setCurrentIndex(int(rate==30))
        initial = client(w)
        count = w.player.sequence
        samples,updates = [],[]
        baseline = view.diagnostics()["geometryRevision"] if w.entry.spatial else count
        if w.entry.spatial:
            signal = view.frame_submitted
            conn = signal.connect(lambda s:samples.append((monotonic_ns(),s["dataRevision"])))
        else:
            signal = view._viewport.frameSwapped
            conn = signal.connect(lambda:samples.append((monotonic_ns(),w.player.sequence)))
        steps = w.clock.tick.connect(lambda dt:updates.append(dt))
        try:
            start = monotonic_ns()
            w.play.click()
            run_for(int(os.environ.get("IX_MOTION_MS","2200")))
            duration = (monotonic_ns()-start)*1.e-9
            self.assertTrue(w.clock.isActive())
            w.play.click()
        finally:
            signal.disconnect(conn)
            w.clock.tick.disconnect(steps)
        run_for(70)
        self.assertFalse(w.clock.isActive())
        final = client(w)
        changed = (np.max(np.abs(pixels(initial).astype(np.int16)-pixels(final)),axis=2)>8).sum()
        accepted = w.player.sequence-count
        distinct = len({v for t,v in samples if v>baseline})
        info = view.capabilities()
        row = dict(id=key,target=rate,seconds=duration,changed=int(changed),
                   api=info.get("graphicsApi") or info["backend"],size=[final.width(),final.height()],
                   updates=len(updates),accepted=accepted,submitted=len(samples),distinct=distinct,
                   updateHz=round(accepted/duration,2),submitHz=round(distinct/duration,2),
                   timestamps=samples,elapsed=updates)
        log.write(json.dumps(row,ensure_ascii=False)+"\n")
        log.flush()
        print(key,rate,row["updateHz"],row["submitHz"],row["changed"],flush=True)
        self.assertEqual(accepted,len(updates))
        self.assertGreater(changed,4)
        self.assertGreater(distinct,1)
        self.assertLessEqual(distinct,accepted)
        self.assertGreater(accepted,1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
