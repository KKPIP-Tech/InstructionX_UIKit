# -*- coding: utf-8 -*-
"""附件数据隔离、卡片切换、滚动和退场资源边界。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget
from shiboken6 import delete

from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from InstructionX_UIKit.components._attachment_row import Attachment, AttachmentRow


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    w = QWidget()
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    row = AttachmentRow("chips", False, w)
    QVBoxLayout(w).addWidget(row)
    w.resize(400, 200)
    w.show()
    app.processEvents()
    assert not row.items() and row.isHidden()
    image = QImage(100, 80, QImage.Format_ARGB32)
    image.fill(Qt.green)
    item = Attachment("pic", "图.png", thumbnail=image)
    data = [item] + [Attachment(str(i), f"第 {i} 份资料", detail="10 行", tag="文档")
                     for i in range(8)]
    row.set_items(data)
    image.fill(Qt.red)
    item.thumbnail.fill(Qt.red)
    row.items()[0].thumbnail.fill(Qt.blue)
    assert row.items()[0].thumbnail.pixelColor(0, 0) == QColor(Qt.green)
    for wrong in ([item, item], [None], [{"attachment_id": "", "name": "空标识"}]):
        try:
            row.set_items(wrong)
        except (TypeError, ValueError):
            pass
        else:
            raise AssertionError("错误输入未拒绝")
    assert len(row.items()) == 9
    wait_for_scene(lambda: not row._frame_timer.isActive(), "附件进场")
    assert not row.isHidden() and row._rail
    small = row.height()
    row.set_presentation("cards")
    assert row.height() > small and row.items()[0].name == "图.png"
    app.processEvents()
    box = row._rect(row._tiles[0])
    shot = w.grab().toImage()
    center = row.mapTo(w, box.center().toPoint())
    assert shot.pixelColor(round(center.x() * shot.devicePixelRatio()),
                           round(center.y() * shot.devicePixelRatio())) == QColor(Qt.green)
    opened, dropped = [], []
    row.activated.connect(opened.append)
    row.removed.connect(dropped.append)
    QTest.mouseClick(row, Qt.LeftButton, pos=box.center().toPoint())
    assert opened == ["pic"]
    QTest.mouseClick(row, Qt.LeftButton, pos=row._close_rect(box).center().toPoint())
    assert dropped == ["pic"] and len(row.items()) == 8 and len(row._tiles) == 9
    assert not row.remove("pic")
    QTest.keyClick(row, Qt.Key_End)
    wait_for_scene(lambda: row._offset.value == row._maximum, "滚到末端")
    QTest.keyClick(row, Qt.Key_Return)
    QTest.keyClick(row, Qt.Key_Delete)
    assert opened[-1] == dropped[-1] == "7"
    assert len(row.items()) == 7
    row.set_items(data, follow=True)
    wait_for_scene(lambda: row._offset.value == row._maximum, "添加后跟随")
    row.set_presentation("chips")
    QTest.keyClick(row, Qt.Key_Home)
    wait_for_scene(lambda: row._offset.value == 0, "回到起点")
    theme.toggle()
    w.grab()
    assert row.height() == small
    print("[通过] 缩略图隔离、实际像素、数据校验、键鼠操作与横向滚动")
    for i in range(60):
        row.set_items([Attachment(str(i), str(i))])
        assert len(row._tiles) <= 17
    row.set_items([])
    wait_for_scene(lambda: row.isHidden() and not row._tiles, "最后一项退场")
    assert not row._frame_timer.isActive() and not row._offset.value
    row.set_reduced_motion(True)
    row.set_items(data)
    assert len(row._tiles) == len(data) and all(t.alpha.value == 1 for t in row._tiles)
    row.set_items([])
    assert row.height() == 0 and not row._tiles
    delete(w)
    app.processEvents()
    print("[通过] 快速替换、清空、减少动效和销毁")


if __name__ == "__main__":
    with checked_callbacks():
        main()
