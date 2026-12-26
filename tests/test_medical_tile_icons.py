# -*- coding: utf-8 -*-
"""大量状态单元共享主题安全的图标缓存。"""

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


from unittest.mock import patch
from PySide6.QtGui import QPixmapCache
from InstructionX_UIKit import medical as m
from InstructionX_UIKit.medical import _status_widget as status


def change(tile, rev):
    d = dict(icon="bell", text="X", tone="accent")
    data = (dict(room="R", label="B", device=str(rev), occupancy=d, link=dict(text="L", icon="link"))
            if isinstance(tile, m.BedTile) else
            dict(location="C", category="V", wait=str(rev), call=dict(text="A"),
                 talk=dict(text="B", active=False), actions=[dict(key="K", text="D")]))
    event = m.DisplayEvent(m.DocumentRef(token, type(tile).__name__, rev), data)
    if rev == 0:
        tile.set_document(event)
    else:
        assert tile.apply_event(event)


token = m.SourceToken("host", 1)
cards = (m.BedTile(), m.CallTile())
for card in cards:
    card.resize(382, 230)
    change(card, 0)
    card.ensurePolished()
QPixmapCache.clear()
with patch.object(status, "get_pixmap", wraps=status.get_pixmap) as render:
    initial = [tile.grab().toImage() for tile in cards]
    rendered = render.call_count
    assert rendered >= 4
    for version in range(1, 6):
        for tile, baseline in zip(cards, initial):
            change(tile, version)
            assert tile.grab().toImage() != baseline
        assert render.call_count == rendered
    QPixmapCache.clear()
    bright = [tile.grab().toImage() for tile in cards]
    assert render.call_count == rendered*2
    theme.set_mode("dark")
    assert all(t.grab().toImage() != b for t, b in zip(cards, bright))
    assert render.call_count > rendered*2
    theme.set_mode("light")
    assert [tile.grab().toImage() for tile in cards] == bright
    for tile in cards:
        tile.set_document(None)
        assert tile.source_status()["ref"] is None
        dispose(tile)
print("通过 床位和呼叫复用有界图标缓存，切源、主题和逐次文字更新保持独立")
