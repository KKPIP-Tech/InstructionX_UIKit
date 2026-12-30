# -*- coding: utf-8 -*-
"""阻塞等值面计算，核对隐藏、销毁、重连、修改样式及生产者追尾的任务边界。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_workspace import dispose
import numpy as np
from PySide6.QtCore import Qt, QPointF
from InstructionX_UIKit.charts.three import Chart3DWidget
from InstructionX_UIKit.charts.three import templates as t

from threading import Event, get_ident
from time import monotonic
from unittest.mock import patch
from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, QTimer
from InstructionX_UIKit.charts.three import isosurfaces as iso
from shiboken6 import isValid

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Three(unittest.TestCase):
    def view(self, opt):
        w = Chart3DWidget()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(820, 540)
        self.addCleanup(lambda: dispose(w) if isValid(w) else None)
        w.set_option(opt)
        return w


    def wait(self,predicate):
        deadline = monotonic()+6
        loop = QEventLoop()
        tick = QTimer(loop)
        tick.setSingleShot(True)
        tick.timeout.connect(loop.quit)
        while not predicate() and monotonic()<deadline:
            tick.start(5)
            loop.exec()
        self.assertTrue(predicate())

    def sphere(self):
        z,y,x = np.ogrid[-5:6,-6:7,-7:8]
        data = dict(values=(x*x+y*y+z*z).astype(float))
        w = self.view(t.single("isosurface3D",data,"面",threshold=16.3))
        return w,data

    def block(self):
        started,finish = Event(), Event()
        threads = []
        gui = get_ident()
        original = iso._prepare

        def extract(*args):
            threads.append(get_ident())
            if get_ident()!=gui:
                started.set()
                if not finish.wait(timeout=6):
                    raise ValueError("测试未能释放计算任务")
            return original(*args)
        hook = patch.object(iso,"_prepare",extract)
        hook.start()
        self.addCleanup(hook.stop)
        self.addCleanup(finish.set)
        return started,finish,threads

    def test_while_rotating(self):
        w,data = self.sphere()
        started,finish,threads = self.block()
        q = w.data_channel(0)
        self.addCleanup(q.close)
        applied = []
        q.applied.connect(lambda _:applied.append(get_ident()))
        first = np.ones_like(data["values"])
        first.setflags(write=False)
        released = []
        self.assertTrue(q.post(dict(values=first),sequence=1,release=released.append))
        self.wait(started.is_set)
        self.assertEqual(released,[1])
        self.assertFalse(w.data_status()["revisions"])
        initial = w.camera.revision
        w.camera.align("+Z")
        self.assertGreater(w.camera.revision,initial)
        for i in range(2,40):
            self.assertTrue(q.post(dict(values=data["values"]+i*.1),sequence=i))
        self.assertEqual(q.status()["pending"],1)
        self.assertEqual(q.status()["merged"],37)
        self.assertTrue(q.status()["preparing"])
        finish.set()
        self.wait(lambda:q.status()["visible_sequence"]==39)
        self.assertEqual(q.status()["jobs_completed"],2)
        self.assertFalse(q.status()["preparing"])
        self.assertNotIn(get_ident(), threads)
        self.assertEqual(applied, [get_ident()]*2)
        truth = self.view(w.option())
        for key in ("ijk","indices","normals"):
            np.testing.assert_array_equal(w._objects[0].meta[key],truth._objects[0].meta[key])

    def test_late_result(self):
        w,data = self.sphere()
        started,finish,_ = self.block()
        q = w.data_channel()
        self.assertTrue(q.post({"面":data},sequence=105))
        self.wait(started.is_set)
        job = q._future
        w.reset_data_source()
        self.assertTrue(q.status()["closed"])
        self.assertEqual(q.status()["jobs_discarded"],1)
        self.assertTrue(w.submit_frame({"面":data},sequence=1,timestamp_ns=1))
        current = w._objects[0]
        finish.set()
        self.wait(job.done)
        self.assertIs(w._objects[0],current)
        self.assertEqual(w.data_status()["revisions"],{0:1})
        self.assertFalse(q.status()["commits"])

    def test_pause_and_resume(self):
        w,data = self.sphere()
        started,finish,_ = self.block()
        q = w.data_channel(0)
        self.addCleanup(q.close)
        self.assertTrue(q.post(data,sequence=1))
        self.wait(started.is_set)
        w.on_ui_deactivated()
        self.assertTrue(q.post(data,sequence=2))
        finish.set()
        self.wait(q._future.done)
        self.assertEqual(q.status()["commits"],0)
        w.on_ui_activated()
        self.wait(lambda:q.status()["visible_sequence"]==2)
        self.assertEqual(q.status()["commits"],1)
        self.assertEqual(q.status()["jobs_discarded"],1)
        q.set_paused(True)
        self.assertTrue(q.post(data,sequence=3))
        self.wait(lambda:q.status()["buffered_sequence"]==3)
        self.assertFalse(q.status()["preparing"])
        self.assertEqual(q.status()["visible_sequence"],2)
        q.set_paused(False)
        self.wait(lambda:q.status()["visible_sequence"]==3)

    def test_config_change(self):
        w,data = self.sphere()
        started,finish,_ = self.block()
        q = w.data_channel("面")
        self.addCleanup(q.close)
        self.assertTrue(q.post(data,sequence=1))
        self.wait(started.is_set)
        self.assertTrue(w.update_series(0,dict(threshold=10.2)))
        finish.set()
        self.wait(lambda:q.status()["commits"]==1)
        self.assertEqual(q.status()["jobs_discarded"],1)
        self.assertEqual(w._objects[0].meta["levels"].tolist(),[10.2])

    def test_bad_update(self):
        w,data = self.sphere()
        q = w.data_channel()
        self.addCleanup(q.close)
        faults = []
        q.resync_requested.connect(faults.append)
        self.assertTrue(q.post({"面":dict(values=np.zeros((2,2,1)))},sequence=1))
        self.wait(lambda:len(faults)>0)
        self.assertFalse(w.data_status()["revisions"])
        self.assertTrue(q.post({"面":data},sequence=2))
        self.wait(lambda:q.status()["visible_sequence"]==2)
        self.assertEqual(w.data_status()["lastFrame"][0],2)

    def test_failure_with_newer_queued(self):
        w,data = self.sphere()
        started,finish,_ = self.block()
        q = w.data_channel(0)
        self.addCleanup(q.close)
        self.assertTrue(q.post(dict(data,attribute=np.zeros((2,2,2))),sequence=1))
        self.wait(started.is_set)
        self.assertTrue(q.post(data,sequence=2))
        finish.set()
        self.wait(lambda:q.status()["visible_sequence"]==2)
        self.assertEqual(q.status()["jobs_discarded"],1)

    def test_destroy_window(self):
        w,data = self.sphere()
        started,finish,_ = self.block()
        q = w.data_channel(0)
        self.assertTrue(q.post(data,sequence=1))
        self.wait(started.is_set)
        job = q._future
        w.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.assertTrue(q.status()["closed"])
        self.assertFalse(q.status()["preparing"])
        finish.set()
        self.wait(job.done)
        self.assertEqual(q.status()["commits"],0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
