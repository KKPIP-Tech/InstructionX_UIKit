# -*- coding: utf-8 -*-
"""仪表主入口和挂载示例的主题、缩放、空态、键盘和可访问接口检查。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest import TestCase

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, accessibility_state, set_language
from InstructionX_UIKit._instruments.drawing import ink
from InstructionX_UIKit.components import Reading
from demo.instruments.catalog import _create
from demo.instruments.page import Playback
from tests.perf.qt_window_check import checked_callbacks


def grab(widget):
    QApplication.processEvents()
    return widget.grab().toImage()


def color(img, x, y):
    dpr = img.devicePixelRatio()
    return img.pixelColor(round(x*dpr), round(y*dpr))


from PySide6.QtCore import QEvent
import numpy as np

from demo.instruments.catalog import _ENTRIES
from demo.instruments.overlays import attached
from demo.manual.examples import lessons


def _build():
    for code, (key, *_) in sorted(_ENTRIES.items()):
        yield code, lessons()[key].build()
        for extra, _, _, lesson in attached(key):
            yield extra, lesson.build()


def _image(view):
    img = grab(view)
    assert img.width() == int(view.width() * view.devicePixelRatioF() + .5)
    assert img.height() == int(view.height() * view.devicePixelRatioF() + .5)
    return img


def _ink(img):
    return np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), -1, 4)[:, :img.width(), :3]


def main():
    widgets = list(_build())
    assert len({code for code, _ in widgets}) == len(widgets)
    modes = ("light", "dark", "system")
    snapshots = {}
    for mode, density in zip(modes, ("compact", "standard", "touch")):
        ThemeManager.instance().set_mode(mode)
        for code, view in widgets:
            view.setProperty("density", density)
            view.resize(view.minimumSizeHint())
            view.show()
            view.setFocus()
            image = _image(view)
            state = accessibility_state(view)
            assert state["name"] and state["description"] and state["focusable"], code
            assert state["visible"] and state["enabled"]
            pixels = _ink(image)
            assert pixels.max() - pixels.min() > 40, code
            if mode == "light":
                snapshots[code] = pixels.mean()
            if mode == "dark":
                assert snapshots[code] - pixels.mean() > 8, code
                view.resize(view.sizeHint())
                assert not grab(view).isNull()
            view.hide()
            assert not view._expiry.isActive()
    for code, view in widgets:
        set_language("en", root=view)
        view.set_texts(title=code + " example")
        view.show()
        assert view.accessibleName() == code + " example"
        QTest.keyClick(view, Qt.Key_Return)
        assert not grab(view).isNull()
        QTest.keyClick(view, Qt.Key_Escape)
        view.reset_stream()
        assert not grab(view).isNull()
        assert "nan" not in view.accessibleDescription().lower().split()
        delete(view)
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    print("[通过]", len(widgets), "项在三种主题、密度、最小尺寸、英文、键盘和空态下的绘制与接口",
          "DPR", QApplication.primaryScreen().devicePixelRatio())


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
