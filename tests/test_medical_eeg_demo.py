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
from tests.medical_inputs import complete, ecg_files, make_ecg, make_edf, sample_root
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
    with TemporaryDirectory() as directory:
        folder = Path(directory).resolve()
        root = sample_root()
        w = cfg.build(root=root)
        eeg, heart = w.samples
        original = complete(eeg["path"])
        paired = complete(*ecg_files(root))
        if original:
            expose(w, 912, 558)
            ready(w)
        else:
            # 自选文件与示例共用读者和视图，走真实 EDF+ 入口，不改动原件的摘要校验。
            w.pending_example = False
            expose(w, 912, 558)
            w.read(str(make_edf(folder)))
            ready(w)
            if key == "medical_waveform":
                w.view.play()
        doc = w.view.document
        assert doc and len(doc.blocks[0].channels) == 64 and len(doc.events) == 30, w.status.text()
        assert doc.blocks[0].raw.shape == ((20000 if original else 4800), 64)
        assert doc.blocks[0].rate == 160
        assert doc.events[2] == ((8300000000, "T0") if original else (2300000000, "M2"))
        if key == "medical_waveform":
            before = w.view.visible_range
            settle(85)
            assert w.view.visible_range > before
        w.events.setCurrentIndex(10)
        w.channels.setCurrentIndex(w.channels.count()-1)
        settle()
        assert w.view.visible_range[0] <= doc.events[10][0] < w.view.visible_range[1]
        assert w.view._plots[-1].name == doc.blocks[0].channels[-1].key
        if key == "medical_caliper":
            assert w.findChild(SignalCaliperLayer).interval()["unit"] == "uV"
        assert not w.view.render_info()["failure"]
        if paired:
            if w.picker.currentIndex() == 1:
                w.example()
            else:
                w.picker.setCurrentIndex(1)
        else:
            w.read(str(make_ecg(folder)[0]))
        ready(w)
        assert w.events.isHidden() and not w.events.count()
        assert len(w.view.document.blocks[0].channels) == 12
        dispose(w)
        print("通过", key, "64 路脑电、30 个事件、十二导联换源",
              "脑电原件" if original else "生成脑电", "心电原件" if paired else "生成心电")
