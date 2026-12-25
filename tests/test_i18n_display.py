# -*- coding: utf-8 -*-
"""自绘文案须实际改变像素，保留正文、输入、数据与选区。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, set_language, set_translations, translate
from tests.perf.qt_window_check import checked_callbacks


from PySide6.QtCore import QUrl
from PySide6.QtGui import QTextCursor, QTextDocument

from InstructionX_UIKit.anim import CardTilt, CoverFlow, CubeRotator, FlipCard, TextDecodeLabel
from InstructionX_UIKit.components import (
    CircleProgress, Descriptions, ImageView, MarkdownView, ProgressBar, QRCodeView, Statistic,
)


def check_animations():
    root = QWidget()
    flip = FlipCard(parent=root)
    fixed = FlipCard(front="正面", back="背面", parent=root)
    cube = CubeRotator(parent=root)
    tilt = CardTilt(parent=root)
    flow = CoverFlow(parent=root)
    label = TextDecodeLabel("text", parent=root)
    for view in (flip, fixed, cube, tilt, flow):
        view.resize(320, 240)
    images = [view.grab().toImage() for view in (flip, cube, tilt, flow)]
    flip._set_angle(35.0)
    set_language("en", root=root)
    assert flip._angle == 35.0
    flip._set_angle(0.0)
    for view, image in zip((flip, cube, tilt, flow), images):
        assert view.grab().toImage() != image
    assert flip._snap_cache[0][0][4] == "Front"
    fixed._face_pixmap(0)
    assert fixed._snap_cache[0][0][4] == "正面"
    set_translations({"anim.decode_pool": "X"}, root=label)
    label._elapsed = label._step * 4
    label._render()
    assert label.text() == "XXXX"
    set_translations({"anim.decode_pool": ""}, root=label)
    label._render()
    assert label.text() == "text"
    delete(root)
    print("[通过] 卡面快照失效、角度保持、自定义标题与解码字符池")


def main():
    check_animations()
    host = QWidget()
    widgets = [
        (ImageView(parent=host), "image_view.failed"),
        (QRCodeView(parent=host), "qrcode.empty"),
        (ProgressBar(25, parent=host), "progress.percent"),
        (CircleProgress(25, parent=host), "circle_progress.percent"),
        (MarkdownView(parent=host), "markdown.empty"),
    ]
    for view, key in widgets:
        view.resize(380, 170)
        before = view.grab().toImage()
        set_translations({key: "ALT"}, root=view)
        assert view.grab().toImage() != before, key
    bar = widgets[2][0]
    assert bar.text() == "ALT"
    before = bar.grab().toImage()
    bar.setFormat("Done %v / %m")
    assert bar.text() == "Done 25 / 100" and before != bar.grab().toImage()
    bar.setFormat("")
    assert bar.text() == ""
    bar.resetFormat()
    assert bar.text() == "ALT" and before == bar.grab().toImage()
    stats = Statistic("金额", 1234.5, precision=2, parent=host)
    stats.set_trend(-12.5)
    labels = Descriptions(parent=host)
    labels.add_item("字段", "原值")
    width = labels._grid._label_w
    set_language("de_DE", root=host)
    assert stats._value_label.text() == "1.234,50" and stats.value() == 1234.5
    set_translations({"descriptions.label": "[ {label} ] = ", "statistic.trend": "{value:g} pct"}, root=host)
    assert labels._grid._label_w != width and labels.items() == [("字段", "原值")]
    assert stats._trend_label.text() == "12.5 pct" and stats.title() == "金额"
    md = widgets[-1][0]
    md.set_markdown("正文 text")
    cursor = md.textCursor()
    cursor.setPosition(0)
    cursor.setPosition(2, QTextCursor.KeepAnchor)
    md.setTextCursor(cursor)
    url = md._mermaid_url("abc")
    md._diagram_placeholders[url] = True
    before = md._diagram_placeholder(True)
    set_translations({"markdown.diagram_error": "Error"}, root=md)
    after = md.document().resource(QTextDocument.ImageResource, QUrl(url))
    assert not after.isNull() and before != after
    assert md.textCursor().selectedText() == "正文" and md.markdown() == "正文 text"
    md.set_markdown("新文档")
    assert not md._diagram_placeholders
    delete(host)
    print("[通过] 自绘文字实际像素、数字格式、标签度量和 Markdown 占位资源")


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        main()
