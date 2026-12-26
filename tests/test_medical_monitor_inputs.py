# -*- coding: utf-8 -*-
"""电极坐标、监护数据和字段授权在完整原件和缺件时分别走对应的输入。"""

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


from tempfile import TemporaryDirectory
from time import monotonic, sleep
from math import cos, sin, tau

from demo.manual.examples import lessons
from tests.medical_inputs import complete, sample_root


def load(key):
    ns = dict(__name__="independent")
    exec(compile(lessons()[key].source(runnable=True), key, "exec"), ns)
    widget = ns[key](root=sample_root())
    widget.pending_example = False
    expose(widget, 980, 700)
    return widget


def ready(widget):
    end = monotonic()+12
    while widget.task and monotonic()<end:
        sleep(.01)
        settle(12)
    assert not widget.task and "失败" not in widget.status.text(), widget.status.text()
    settle()


with TemporaryDirectory() as directory:
    tmp = Path(directory)
    w = load("medical_electrodes")
    for index, count in enumerate((19, 128)):
        sample = w.samples[index]
        paths = [sample["path"]]
        if count == 128:
            paths.append(paths[0].with_name("sub-01_ses-body_coordsystem.json"))
        local = complete(*paths)
        if local:
            if w.picker.currentIndex() == index:
                w.example()
            else:
                w.picker.setCurrentIndex(index)
        else:
            path = tmp/f"e{count}.tsv"
            lines = ["key\tlabel\tx\ty"]
            for i in range(count):
                angle = tau*i/count
                lines.append(f"C{i}\t{i}\t{cos(angle)*.82}\t{sin(angle)*.82}")
            path.write_text("\n".join(lines), encoding="utf8")
            w.read(str(path))
        ready(w)
        token, points, values, *_ = w.view.data
        assert len(points) == count and len({p.key for p in points}) == count
        assert token.source_id == (sample["key"] if local else "manual")
        assert len(values) == (19 if count == 19 and local else 0)
        w.sim.click()
        assert w.view.simulation and w.view.timer.isActive()
        rev = w.view.rev
        w.view.advance()
        assert w.view.rev == rev+1
        w.sim.click()
        assert not w.view.timer.isActive()
        print("本机原件" if local else "测试生成", count, "点布局、模拟开关与发布更新")
    dispose(w)

    monitor = load("medical_metric")
    local = complete(monitor.sample["path"])
    records = 481 if local else 80
    if not local:
        path = tmp/"monitor.csv"
        rows = ["Time [s],HR,PULSE,RESP,SpO2"]
        for i in range(records):
            x = "NaN" if i == 20 else str(i+1)
            rows.append(f"{i},{i},{i+2},{x},{i+5}")
        path.write_text("\n".join(rows), encoding="ascii")
    for key in ("medical_metric", "medical_vendor"):
        w = monitor if key == "medical_metric" else load(key)
        if local:
            w.example()
        else:
            w.read(str(path))
        ready(w)
        v = w.view
        if key == "medical_metric":
            assert len(v.values) == records and v.timer.isActive()
            assert len(v.tiles) == 6 and v.missing is not None
            v.skip.click()
            assert None in v.values[v.i].values()
            assert v.lost
            v.gap.click()
            assert not v.lost
            v.gap.click()
            assert v.lost
            w.hide()
            settle()
            assert not v.timer.isActive()
        else:
            assert len(v._doc.rows) == records*5
            v.revoke()
            assert v._doc is None
        print("本机原件" if local else "测试生成", key, records, "条、逐项解析和撤销")
        dispose(w)
