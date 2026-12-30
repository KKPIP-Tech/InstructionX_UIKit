# -*- coding: utf-8 -*-
"""验证全部图鉴脚本的最小片段和独立运行"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import json
import os
import subprocess
from PySide6.QtCore import QCoreApplication, QEvent
from demo.chart_lab.atlas.catalog import ENTRIES
from demo.chart_lab.atlas.sources import source
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Scripts(unittest.TestCase):
    def test_minimal(self):
        for e in ENTRIES:
            with self.subTest(key=e.key):
                code=source(e,frame=7)
                self.assertNotIn("demo.",code)
                self.assertNotIn("app.exec",code)
                if not e.spatial:
                    self.assertNotIn("charts.three",code)
                namespace={}
                exec(compile(code,e.key,"exec"),namespace)
                view=namespace["chart"]
                self.assertIsNotNone(view)
                view.close()
                view.deleteLater()
                QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)

    def test_standalone(self):
        # 每批脚本在未导入任何 Demo 模块的新进程中运行。每张图都有独立全局命名空间。
        for first in range(0,len(ENTRIES),12):
            batch=ENTRIES[first:first+12]
            payload=[(e.key,source(e,runnable=True,dark=(e.number%2==0))) for e in batch]
            p=subprocess.run([sys.executable,"-X","utf8","-c",CHILD],input=json.dumps(payload),
                             env=dict(os.environ,QT_QPA_PLATFORM="offscreen"),text=True,
                             capture_output=True,encoding="utf8",timeout=150)
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            self.assertEqual(p.stdout.strip().splitlines(),[e.key for e in batch])


CHILD = r"""
import json,sys
import numpy as np
from PySide6.QtCore import QCoreApplication,QEvent
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication
app=QApplication([])
for name,src in json.load(sys.stdin):
    g={"__name__":"example"}
    exec(compile(src,name,"exec"),g)
    assert not any(k=="demo" or k.startswith("demo.") for k in sys.modules)
    w=g["chart"]
    w.resize(640,400)
    w.show()
    app.processEvents()
    assert g["advance"](),name
    app.processEvents()
    im=w.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
    assert im.width()>=640 and im.height()>=400,name
    pixels=np.frombuffer(im.constBits(),np.uint8).reshape(im.height(),-1,4)
    assert np.max(np.ptp(pixels[:,:,:3],axis=(0,1)))>20,name
    w.hide()
    assert not g["advance"]()
    w.close()
    w.deleteLater()
    QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
    print(name,flush=True)
"""


if __name__ == "__main__":
    unittest.main(verbosity=2)
