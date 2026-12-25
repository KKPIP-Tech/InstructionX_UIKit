# -*- coding: utf-8 -*-
"""从本地校验的 PhysioNet 脑电记录回放和切换。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtCore import Qt, QEvent, QPointF, QRectF
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from shiboken6 import delete
from InstructionX_UIKit import ThemeManager
app = QApplication.instance() or QApplication([])
theme = ThemeManager.instance()
theme.apply(app)
theme.set_mode('light')


def settle(ms=40):
    QTest.qWait(ms)
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def expose(w, width=860, height=472):
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    w.setWindowFlag(Qt.WindowTransparentForInput)
    w.resize(width, height)
    w.show()
    settle(120)


def dispose(w):
    w.close()
    delete(w)
    settle()


from demo.manual.examples import lessons
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from InstructionX_UIKit.medical import WaveformView, SignalCaliperLayer

def ready(w):
    start=monotonic()
    while w.task and monotonic()-start<8:
        sleep(.012)
        settle(17)
    settle()
    assert w.task is None


for key in ("medical_waveform","medical_caliper"):
    cfg=lessons()[key]
    ns={"__name__":"example"}
    exec(compile(cfg.source(runnable=True),key,"exec"),ns)
    with TemporaryDirectory() as directory:
        w=ns[key](root=directory)
        expose(w,415,592)
        assert not w.view.document and w.findChild(WaveformView)
        assert w.events.isHidden() and w.samples[0]["url"].startswith("https://physionet.org/")
        assert not w.view.render_info()["failure"]
        dispose(w)
    w=cfg.build()
    if not w.samples[0]["path"].is_file():
        dispose(w)
        print("无本地论文数据，已核对空目录和独立脚本")
        continue
    expose(w,912,558)
    ready(w)
    doc=w.view.document
    assert doc and len(doc.blocks[0].channels)==64 and len(doc.events)==30
    assert doc.blocks[0].raw.shape==(20000,64) and doc.blocks[0].rate==160
    assert doc.events[2]==(8300000000,"T0")
    if key=="medical_waveform":
        before=w.view.visible_range
        settle(85)
        assert w.view.visible_range>before
    w.events.setCurrentIndex(10)
    w.channels.setCurrentIndex(w.channels.count()-1)
    settle()
    assert w.view.visible_range[0] <= doc.events[10][0] < w.view.visible_range[1]
    assert w.view._plots[-1].name==doc.blocks[0].channels[-1].key
    if key=="medical_caliper":
        assert w.findChild(SignalCaliperLayer).interval()["unit"]=="uV"
    assert not w.view.render_info()["failure"]
    if w.samples[1]["path"].is_file():
        w.picker.setCurrentIndex(1)
        ready(w)
        assert w.events.isHidden() and not w.events.count()
        assert len(w.view.document.blocks[0].channels)==12
    dispose(w)
    print("通过",key,"原速回放或卡尺、64 路、30 个事件、换源与独立脚本",app.platformName())
