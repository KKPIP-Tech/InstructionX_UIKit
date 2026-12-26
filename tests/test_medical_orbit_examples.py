# -*- coding: utf-8 -*-
"""五个手册入口的三维方向、折返与末帧回放，兼容没有本地数据的环境。"""

import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete
from InstructionX_UIKit import ThemeManager
from tests.perf.medical_orbit import TARGETS, _example, check

app = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(app)
for key in TARGETS:
    window = QWidget()
    try:
        host, view, source = _example(key, window)
        host.resize(1126, 540)
        if host.layout() is not None:
            host.layout().activate()
        check(view)
        print("通过", key, source)
    finally:
        delete(window)
