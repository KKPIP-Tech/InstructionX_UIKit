# -*- coding: utf-8 -*-
"""公开六点字段、文件校验和练习稿。"""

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


from time import monotonic,sleep
from demo.manual.examples import lessons
from tempfile import TemporaryDirectory
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit.medical import CancelToken, SourceSet

script = lessons()["medical_periodontal"].source(runnable=True)
scope = {"__name__":"pd_test"}
exec(compile(script, "pd_demo","exec"),scope)
build = scope["medical_periodontal"]
with TemporaryDirectory() as folder:
    w=build(root=folder)
    expose(w)
    assert w.view.reference is None and not list(Path(folder).iterdir())
    f=Path(folder)/"sample.parquet"
    f.write_bytes(b"PAR1")
    try:
        scope["_periodontal_public"](SourceSet.local(f),CancelToken(2000))
    except ValueError:
        pass
    else:
        raise AssertionError("应拒绝未校验的文件")
    dispose(w)
print("通过 独立脚本、空目录与错误文件")
from tests.medical_inputs import complete, sample_root
from unittest.mock import patch

relative = Path("data/medical/nhanes/2013-2014/OHXPER_H.parquet")
base = sample_root()
local = complete(base/relative)
print("本机原件" if local else "测试生成", "牙周位点")


def generated(source, cancel):
    assert source.read(cancel=cancel) == b"test-sites"
    values = {}
    for code in (*range(2, 16), *range(18, 32)):
        for site in "DMSPLA":
            n = len(values)
            values[code, site] = {279: (99 if n < 3 else 0 if n == 3 else n % 7 + 1)}
    return values


with TemporaryDirectory() as tmp, patch.dict(scope, {} if local else {"_periodontal_public": generated}):
    if not local:
        base = Path(tmp).resolve()
        (base/relative).parent.mkdir(parents=True)
        (base/relative).write_bytes(b"test-sites")
    w = build(root=base)
    expose(w,1012,628)
    end = monotonic()+12
    while w.task and monotonic()<end:
        sleep(.01)
        settle(12)
    v = w.view
    expected = 3 if local else 2
    assert v.reference is not None, w.status.text()
    assert v.selection()["tooth"] == "16" and v.selection()["number"] == expected
    v.set_period("原记录")
    assert not v.submit_edit(missing=True) and v.selection()["number"] == expected
    v.set_period("练习稿")
    assert v.submit_edit(missing=True) and v.selection()["number"] is None
    v.set_period("原记录")
    assert v.selection()["number"] == expected
    values = [n for (period,_,_),(_,n) in v._data.items() if period=="原记录" and n is not None]
    total = 352 if local else sum(n % 7 + 1 for n in range(4, 168))
    assert len(values)==165 and sum(values)==total and values.count(0)==1
    dispose(w)
    print("通过 原位点、练习副本、165 个实值、未测保留与不改写原始记录")
