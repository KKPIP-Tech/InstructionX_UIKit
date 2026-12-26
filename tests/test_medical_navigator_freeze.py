# -*- coding: utf-8 -*-
"""冻结状态下的窗口保留、游标和新来源。"""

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


from PySide6.QtGui import QImage
from InstructionX_UIKit import medical as m


def point(n, timing=True, epoch=1):
    return m.FramePoint(m.DocumentRef(m.SourceToken("test", epoch), str(n)), n,
                        40_000_000*n if timing else None, 40_000_000 if timing else None)


bar = m.FrameNavigator(thumbnail_limit=2)
requests = []
bar.frame_requested.connect(requests.append)
expose(bar, 928, 238)


def confirm():
    req = requests[-1]
    assert bar.present_frame(req["ticket"], req["ref"])
    return bar.state()["displayed"].number


def stable():
    info = bar.state()
    return tuple(info[k] for k in ("cursor", "displayed", "offset", "interval", "timed"))


thumb = QImage(10, 10, QImage.Format_ARGB32)
thumb.fill(Qt.transparent)
for timed in (True, False):
    points = tuple(point(i, timed) for i in range(1, 201))
    requests.clear()
    bar.set_document(points[:5], live=True, capacity=5, current=5)
    assert bar.set_thumbnail(points[4].ref, thumb)
    bar.freeze()
    original = stable()
    for i in range(5, 194, 3):
        assert bar.append_frames(points[i:i+3])
        assert stable() == original and len(bar._track.points) == 5
        assert len(bar._view_track.points) == 5 and points[4].ref in bar._images
    assert not requests and bar.state()["newest"].number == 194
    assert not bar.append_frames([point(201, timed, 2)])
    assert bar.state()["newest"].number == 194 and not bar.grab().isNull()
    bar.step(-1)
    assert confirm() == 4
    bar.step()
    assert confirm() == 5
    bar.step()
    assert confirm() == 190
    assert bar.state()["mode"] == "frozen"
    bar.follow_latest()
    assert confirm() == 194 and bar.state()["mode"] == "live"
    assert not bar._images and not bar._retained
    assert not bar.set_thumbnail(points[4].ref, thumb)
    assert bar.append_frames(points[194:])
    late = requests[-1]
    assert late["number"] == 200 and bar.state()["pending"]
    bar.freeze()
    assert bar.state()["cursor"] == bar.state()["displayed"].number == 194
    assert not bar.present_frame(late["ticket"], late["ref"])
    assert bar.state()["newest"].number == 200
    bar.follow_latest()
    assert confirm() == 200 and not bar.state()["pending"]
    bar.clear()
    assert bar._shown_track is None and bar._view_track is None and not bar.state()["displayed"]

# 选择新窗口中缺失的帧，游标指明空位。确认的源帧与缺口不相互冒用。
bar.set_document([point(1)], live=True, current=1, capacity=8)
bar.freeze()
bar.append_frames([point(2), point(4)])
bar.seek(3)
assert bar.state()["cursor"] == 3 and bar.state()["displayed"].number == 1
bar.append_frames([point(i) for i in range(5, 18)])
assert bar.state()["cursor"] == 3 and bar.state()["newest"].number == 17
bar.step(1)
assert confirm() == 4
bar.seek(16)
assert confirm() == 16
bar.follow_latest()
assert confirm() == 17
# 最新帧已请求但尚未确认。鼠标应按当前索引命中，不能按前一幅已淘汰的时间轴解释。
bar.set_document([point(i) for i in range(1, 6)], current=5, live=True, capacity=5)
bar.append_frames([point(i) for i in range(6, 11)])
late = requests[-1]
settle()
QTest.mouseClick(bar, Qt.LeftButton, pos=bar._lane.center().toPoint())
assert bar.state()["cursor"] == 8 and confirm() == 8
assert not bar.present_frame(late["ticket"], late["ref"])
bar.append_frames([point(i) for i in range(11, 16)])
bar.seek_time(40_000_000)
assert confirm() == 7 and bar.state()["newest"].number == 15
bar.clear()
dispose(bar)
print("通过 实时帧冻结跨越缓存淘汰、时间基、游标与缺口、过期回执及直接返回最新")
