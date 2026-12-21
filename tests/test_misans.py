# -*- coding: utf-8 -*-
"""MiSans 实际排版、应用级注册、声明与资源缺失时的回退。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import warnings
from unittest.mock import patch

from PySide6.QtCore import QResource, Qt
from PySide6.QtGui import QFont, QFontDatabase, QFontInfo, QTextLayout
from PySide6.QtWidgets import QApplication, QLabel
from shiboken6 import delete

from InstructionX_UIKit import MISANS_NOTICE, MONO_FAMILY, ThemeManager, TokenState
from InstructionX_UIKit import _misans
from demo.main_window import MainWindow
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene


def runs(text, font):
    layout = QTextLayout(text, font)
    layout.beginLayout()
    layout.createLine()
    layout.endLayout()
    parts = layout.glyphRuns()
    assert parts and all(part.glyphIndexes() and 0 not in part.glyphIndexes() for part in parts), text
    return {part.rawFont().familyName().casefold() for part in parts}


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    manager = ThemeManager.instance()
    # 在注册内嵌字体前模拟一次宿主打包缺失，不能影响后续正常场景。
    with warnings.catch_warnings(record=True) as messages, patch.object(
            _misans, "_RESOURCE", Path(__file__).with_suffix(".missing.rcc")):
        warnings.simplefilter("always")
        manager.apply(app)
        manager.apply(app)
        assert not app._instructionx_misans_ids
        assert len([m for m in messages if "MiSans" in str(m.message)]) == 1
        assert "Segoe UI" in app.font().families()
    del app._instructionx_misans_ids
    manager.apply(app)
    families = _misans.FAMILIES
    ids = app._instructionx_misans_ids.copy()
    assert len(families) == len(set(ids.values())) == 13
    assert tuple(app.font().families()[:13]) == families and "MiSans" not in MONO_FAMILY
    assert not QResource(":/InstructionX_UIKit/fonts/misansvf.ttf").isValid()
    assert QFontInfo(app.font()).family().casefold() == "misans vf"
    samples = ("中文 Aa 123", "MiSans Latin", "繁體漢字", "𠮷𰻞𠀀", "བོད་", "العربية",
               "हिन्दी", "ਪੰਜਾਬੀ", "ગુજરાત", "ไทย", "ລາວ", "မြန်မာ", "ខ្មែរ")
    for index, (family, sample) in enumerate(zip(families, samples, strict=True)):
        assert family.casefold() in {name.casefold() for name in QFontDatabase.applicationFontFamilies(ids[family])}
        font = QFont(family)
        font.setPixelSize(20)
        assert runs(sample, font) == {family.casefold()}, family
        used = runs(sample, app.font())
        assert all(name.startswith("misans") for name in used), (sample, used)
        if index >= 3:
            assert family.casefold() in used, (family, used)
    weights = []
    for key in ("regular", "medium", "semibold", "bold"):
        font = TokenState.instance().font("md", key)
        assert runs("确定", font) == {"misans vf"}
        weights.append(int(QFontInfo(font).weight()))
    assert weights == sorted(set(weights))
    print("[通过] 13 个完整字库实际排版、字重、自动补字和资源缺失提醒")

    window = MainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.resize(1240, 780)
    window.show()
    window.navigate("tokens")
    notice = next(label for label in window._sidebar.findChildren(QLabel) if label.text() == MISANS_NOTICE)
    assert "使用了 MiSans 字体" in notice.text()
    wait_for_scene(notice.isVisible, "侧栏声明显示")
    assert notice.contentsRect().width() >= notice.fontMetrics().horizontalAdvance(notice.text())
    assert any(MISANS_NOTICE in label.text() for label in window._page_cache["tokens"].findChildren(QLabel))
    for _ in range(2):
        manager.toggle()
        app.processEvents()
        assert notice.isVisible()
        assert app._instructionx_misans_ids == ids
        assert runs("本软件使用了 MiSans 字体。", notice.font()) == {"misans vf"}
    delete(window)
    app.processEvents()
    print("[通过] Demo 常驻署名、字体说明与热切换不重复注册")


if __name__ == "__main__":
    with checked_callbacks():
        main()
