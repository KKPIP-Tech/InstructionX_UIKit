# -*- coding: utf-8 -*-
"""核对全局接口检索、原位阅读和历史导航。"""

import os
from pathlib import Path
import sys
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit.theme import ThemeManager
from demo.main_window import MainWindow
from demo.manual.code import CodeSample
from tests.perf.qt_window_check import checked_callbacks


def settle():
    QApplication.processEvents()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()


def check_locations(w):
    edit = w._sidebar._search
    w.navigate("attachment_composer")
    area = w._stack._current
    panel = area.article.api
    panel.search.setText("model")
    settle()
    area.verticalScrollBar().setValue(284)
    state = panel.state()
    cases = {
        "set_tool_widget": "AttachmentComposer.set_tool_widget",
        "DotFlow.set_progress()": "DotFlow.set_progress",
        "TraceWaterfall.appendSpans": "TraceWaterfall.append_spans",
        "BlueprintGraph.add_edge": "BlueprintGraph.add_edge",
        "ChartWidget.set_stream_data": "ChartWidget.set_stream_data",
        "progress_changed": "HoldToButton.progress_changed",
        "ChatConversation.input_edit": "ChatConversation.input_edit",
        "Icon.set_size": "Icon.set_size",
        "PaintContributionHost.paint_error": "PaintContributionHost.paint_error",
        "ShortcutManager.conflict_detected": "ShortcutManager.conflict_detected",
        "TopNavBar.menu_buttons": "TopNavBar.menu_buttons",
        "TraceSpan.parent_id": "TraceSpan.parent_id",
        "Attachment.thumbnail": "Attachment.thumbnail",
        "Pin.multi": "Pin.multi",
        "SpatialView.submit_gaussian_blocks": "SpatialView.submit_gaussian_blocks",
        "PagingPolicy.error_px": "PagingPolicy.error_px",
        "SpatialFrame.scan_stamp_ns": "SpatialFrame.scan_stamp_ns",
    }
    for query, anchor in cases.items():
        edit.setText(query)
        QTest.keyClick(edit, Qt.Key_Return)
        QTest.qWait(80)
        article = w._stack._current.article
        button = article.api._selected
        assert w._location == "api/" + anchor and button.member.anchor == anchor
        view = article.page.viewport()
        assert 0 <= button.mapTo(view, QPoint()).y() <= view.height() - button.height()
        assert article.api._detail.isVisible()
        outline = w._outline
        assert outline._anchors[outline._line][0] == "接口参考", (query, outline._line)
    for _ in cases:
        w.back()
        settle()
    assert w._stack._current is area and panel.state() == state
    assert area.verticalScrollBar().value() == 284
    w.forward()
    settle()
    assert panel._selected.member.name == "set_tool_widget"
    for caption in ("相关条目", "接口参考", "相关条目", "接口参考"):
        outline.jump(caption)
        settle()
        assert outline._anchors[outline._line][0] == caption
    bar = area.verticalScrollBar()
    bar.setValue(0)
    settle()
    assert outline._line == 0
    bar.setValue(bar.maximum())
    settle()
    assert outline._anchors[outline._line][0] == "相关条目"
    w.navigate("home")
    assert not edit.text()
    print("[通过] 类名、方法、信号与跨页回退恢复原滚动和筛选")


def check_owners(w):
    w.resize(1080, 720)
    w.navigate("desktop_contributions")
    settle()
    article = w._stack._current.article
    panel = article.api
    assert article.jump("接口参考")
    panel.owner.setCurrentText("PropertyEditorContributionRegistry")
    panel.kind.setCurrentText("信号")
    settle()
    assert [row.member.name for row in panel._drawn] == ["registered", "unregistered"]
    assert all(row.member.owner == panel.owner.currentText() for row in panel._drawn)
    assert not article.page.horizontalScrollBar().maximum()
    panel.search.setText("unregistered")
    panel._drawn[0].click()
    settle()
    state = panel.state()
    w.locate("desktop_contributions", "api/ContextMenuContributionHost.shown")
    settle()
    assert panel.owner.currentText() == "ContextMenuContributionHost"
    assert panel._selected.member.signature == "shown(str, QWidget)"
    code = panel._detail.findChild(CodeSample)
    assert code.text.toPlainText() == panel._selected.member.signature
    with patch.object(QApplication, "clipboard") as clipboard:
        code.imports.click()
        expected = "from InstructionX_UIKit import ContextMenuContributionHost"
        assert code.text.toPlainText() == expected
        code.copy.click()
        clipboard.return_value.setText.assert_called_once_with(expected)
        code.imports.click()
        assert code.text.toPlainText() == panel._selected.member.signature
        assert code.copy.text() == "复制"
    w.back()
    settle()
    assert panel.state() == state and panel._selected.member.name == "unregistered"
    w.navigate("trace_waterfall")
    settle()
    fields = w._stack._current.article.api
    fields.owner.setCurrentText("TraceSpan")
    fields.kind.setCurrentText("属性")
    fields.search.setText("父调用")
    settle()
    assert [row.member.anchor for row in fields._drawn] == ["TraceSpan.parent_id"]
    fields._drawn[0].click()
    assert fields._detail.findChild(CodeSample).text.toPlainText() == "parent_id: str = ''"
    w.navigate("button")
    settle()
    assert not w._stack._current.article.api.owner.isVisible()
    print("[通过] 按类型、名称、接口分类联合筛选，独立类型自动精简筛选行")


def main():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        w = MainWindow()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(1280, 800)
        w.show()
        try:
            settle()
            check_locations(w)
            check_owners(w)
        finally:
            w.close()
            delete(w)
            settle()


if __name__ == "__main__":
    main()
