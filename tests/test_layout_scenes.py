# -*- coding: utf-8 -*-
"""布局教程完整示例的实际操作、状态与响应式排版。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication, QScrollArea
from shiboken6 import delete

from demo.pages import layouts as pages
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene


def settle():
    for _ in range(5):
        QApplication.processEvents()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def resize(view, width, height=510):
    view.resize(width, height)
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.show()
    settle()
    # 等待窗口管理器确认前一次显示及本次调整，避免在较晚到达的旧尺寸上断言。
    wait_for_scene(
        lambda: view.width() == width and view.windowHandle().width() == width
        and view.windowHandle().isExposed(),
        f"{type(view).__name__} 窗口确认宽度 {width}",
    )
    settle()
    assert view.width() == width, (view, view.size(), view.minimumSizeHint())
    for area in view.findChildren(QScrollArea):
        if area.isVisible():
            assert area.horizontalScrollBar().maximum() == 0, (view, area, width)


def check_embedded_widths():
    # 使用普通父布局，让 Qt 实际结合子控件的 minimumSizeHint() 约束窗口。
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    for key, _, _, build, height in pages._LAYOUTS:
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
        scene = build()
        layout.addWidget(scene)
        try:
            for width in (1090, 390, 1080):
                resize(host, width, height)
                assert scene.width() == width, (key, width, scene.width())
                assert scene.minimumSizeHint().width() <= 390, (key, scene.minimumSizeHint())
        finally:
            host.close()
            delete(host)
            settle()


def check_library():
    view = pages._build_top_nav_bar()
    resize(view, 1080)
    doc = view.records[0]
    header = view._columns.layout()
    content = doc.layout().itemAt(0).layout()
    for i in range(header.count()):
        assert abs(header.itemAt(i).geometry().x() - content.itemAt(i).geometry().x()) <= 2
    view.menu_buttons[3].click()
    assert sum(d.isVisible() for d in view.records) == 2
    resize(view, 390)
    doc.open.click()
    settle()
    narrow = doc.details.height()
    resize(view, 1080)
    assert doc.details.height() < narrow
    resize(view, 390)
    assert doc.details.height() == narrow
    doc.save.click()
    assert not doc.isVisible()
    view.search_field.setText("没有结果")
    assert view.empty.isVisible()
    view.reset.click()
    assert not view.empty.isVisible()
    view.user_button.click()
    assert sum(d.isVisible() for d in view.records) == 2
    delete(view)


def check_drafts():
    view = pages._build_holy_grail()
    resize(view, 900, 560)
    first = view.editors[0]
    original = first.toPlainText()
    first.setPlainText("小路上的树")
    assert view.words.value() == 5 and view.action_buttons[1].isEnabled()
    view.checks[0][-1].click()
    assert view.progress.value() == 100
    resize(view, 390)
    view._compact.menu().actions()[1].trigger()
    assert view.editors[1].isVisible() and view.progress.value() < 100
    view._compact.menu().actions()[0].trigger()
    assert first.toPlainText() == "小路上的树" and view.progress.value() == 100
    view.action_buttons[0].click()
    assert first.toPlainText() == original
    first.setPlainText("新标题")
    view.action_buttons[1].click()
    first.clear()
    view.action_buttons[0].click()
    assert first.toPlainText() == "新标题"
    delete(view)


def check_reader():
    view = pages._build_split_panel()
    resize(view, 930)
    before = view.progress.value()
    view.done.click()
    assert view.progress.value() > before
    resize(view, 390)
    view.next.click()
    title = view.title.text()
    assert title == view._selector.currentText()
    view._menu.menu().actions()[1].trigger()
    assert view.title.text() != title
    view._menu.menu().actions()[0].trigger()
    assert view.title.text() == title
    view._selector.activated.emit(0)
    resize(view, 1000)
    assert view.list_widget.currentRow() == 0 and view.done.isChecked()
    delete(view)


def check_gallery():
    from InstructionX_UIKit.components import Dialog
    from shiboken6 import isValid

    view = pages._build_waterfall()
    resize(view, 1100)
    art = view.prints[0]
    art.save.click()
    for w, n in ((390, 2), (800, 3), (1100, 4)):
        resize(view, w)
        assert len(view.column_cards()) == n and art.save.isChecked()
        assert art.cover.width() > 100
    for _ in range(2):
        art.cover.click()
        settle()
        dialog = view.findChild(Dialog)
        assert dialog and dialog.isVisible()
        dialog.ok_button().click()
        settle()
        assert not isValid(dialog)
    delete(view)


def check_journal():
    view = pages._build_single_column()
    resize(view, 390)
    line = view.paragraphs[0]
    standard = line.height()
    view.font_size.set_current(1)
    settle()
    assert line.height() > standard and line.height() >= line.heightForWidth(line.width())
    view.font_size.set_current(0)
    settle()
    assert line.height() == standard
    bar = view.findChild(QScrollArea).verticalScrollBar()
    bar.setValue(bar.maximum())
    view.action_buttons[0].click()
    view.action_buttons[1].click()
    settle()
    assert bar.value() == 0 and view.action_buttons[0].isChecked()
    delete(view)


def check_studio():
    view = pages._build_media_left_right()
    resize(view, 1020)
    variant = view.cover.variant
    view.link_buttons[0].click()
    assert view.cover.variant != variant
    view.amount.setValue(3)
    assert view.ring.value() == 15
    resize(view, 390)
    view.link_buttons[1].click()
    assert view.ring.value() == 100 and view.ring.status() == "success"
    view.action.confirmed.emit()
    assert "20" in view.status.text()
    view.link_buttons[2].click()
    assert "20" not in view.status.text()
    delete(view)


def check_layers():
    view = pages._build_hero_section()
    resize(view, 1040)
    layers = view.layers
    view.secondary_button.click()
    assert layers.color == 1
    view.primary_button.click()
    layers.motion.setCurrentTime(layers.motion.duration() // 3)
    middle = layers.amount
    assert 0 < middle < 1
    view.primary_button.click()
    assert abs(middle - layers.amount) < .01 and layers.target == 1
    view.hide()
    assert layers.amount == 1 and layers.motion.state() == layers.motion.State.Stopped
    resize(view, 390)
    assert layers.isVisible() and layers.color == 1
    delete(view)


def check_templates():
    from demo.main_window import MainWindow
    from demo.manual.layout_preview import LayoutPreview

    window = MainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.resize(1420, 880)
    window.show()
    window.navigate("card_grid")
    settle()
    preview = window._page_cache["card_grid"].findChild(LayoutPreview)
    preview.control.set_current(2)
    for i, card in enumerate(preview.content.templates):
        card.pin.click()
        (card.cover if i % 2 == 0 else card.open).click()
        settle()
        assert window._current == card.key
        window.back()
        settle()
        assert window._current == "card_grid" and preview.content.width() == 390
        assert card.pin.isChecked()
    window.close()
    delete(window)


def check_preferences():
    view = pages._build_centered_container()
    resize(view, 1120)
    restore, save = view.action_buttons
    initial = view._values()
    assert not save.isEnabled()
    for item in view.options:
        item.click()
    assert save.isEnabled() and str(len(view.options)) in save.text()
    resize(view, 390)
    save.click()
    assert view._saved == view._values() and not save.isEnabled()
    restore.click()
    assert initial == view._values() and save.isEnabled()
    delete(view)


def check_inbox():
    view = pages._build_master_detail()
    resize(view, 1040)
    view.note.setPlainText("保留批注")
    view.action_buttons[0].click()
    assert view.progress.value() == 20
    view.action_buttons[1].click()
    assert not view.note.toPlainText()
    resize(view, 390)
    view.set_current_index(0)
    assert view.note.toPlainText() == "保留批注"
    assert view.action_buttons[0].text() == "重新打开"
    view.action_buttons[0].click()
    assert view.progress.value() == 0
    delete(view)


def check_study():
    view = pages._build_sidebar_layout()
    resize(view, 390, 560)
    destinations = []
    view.navigate_requested.connect(destinations.append)
    view.nav_buttons[1].click()
    view.lines[0][1].click()
    view.lines[0][2].click()
    assert destinations == ["hold_to_button"] and view.progress.value() == 25
    view.toggle_sidebar()
    resize(view, 390, 560)
    view.nav_buttons[-1].click()
    view.only_open.click()
    view.nav_buttons[1].click()
    assert view.lines[0][0].isHidden()
    view.nav_buttons[-1].click()
    view.clear.click()
    view.nav_buttons[1].click()
    assert view.lines[0][0].isVisible() and view.progress.value() == 0
    delete(view)


def check_dashboard():
    from PySide6.QtTest import QTest

    view = pages._build_dashboard_grid()
    resize(view, 1110, 640)
    assert len(view.metrics) == 4 and view.metrics[0].value.value() == sum(view.daily)
    current = view.metrics[0].value.value()
    view.period.set_current(1)
    assert view.metrics[0].value.value() == sum(view.daily) != current
    assert sum(m.value.value() for m in view.metrics[1:]) == sum(view.daily)
    view.target.setValue(300)
    assert view.ring.value() == 100
    view.target.setValue(900)
    assert view.ring.value() == round(sum(view.daily) * 100 / 900)
    for width in (768, 390, 1100):
        resize(view, width, 640)
        view.findChild(QScrollArea).ensureWidgetVisible(view.chart)
        QTest.qWait(220)
        assert view.chart._ui_active and not view.chart._resize_preview.active
        image = view.chart.grab().toImage()
        assert not image.isNull()
        colors = {image.pixel(x, y) for y in range(0, image.height(), 3)
                  for x in range(0, image.width(), 3)}
        assert len(colors) >= 15, (width, len(colors))
    view.hide()
    assert not view.chart._ui_active
    delete(view)


def check_conversation():
    from demo.pages import layout_samples as samples

    view = pages._build_chat_conversation()
    resize(view, 1080)
    view.input_edit.setPlainText("保留这段草稿")
    options = view.examples.menu().actions()
    assert len(options) == len(samples.CHAT_TOPICS) + 2
    options[1].trigger()
    resize(view, 390)
    answer = view.messages()[-1]["content"]
    assert "|" in answer and view.messages()[-1]["info"] == samples.CHAT_TOPICS[1]
    view._bubbles[0]._action_buttons["delete"].click()
    view._bubbles[-1]._action_buttons["regenerate"].click()
    assert view._reply_timer.isActive()
    for _ in range(len(answer) + 2):
        view._next_chunks()
    assert view.messages()[-1]["content"] == answer and not view._replies
    options[-1].trigger()
    view._next_chunks()
    assert view._reply_timer.isActive()
    part = view.messages()[-1]["content"]
    assert part and samples.CHAT_FORMAT_STREAM.startswith(part)
    view.reset.click()
    resize(view, 320)
    assert not view._reply_timer.isActive() and not view._example_text
    assert [m["content"] for m in view.messages()] == [m["content"] for m in samples.CHAT_MESSAGES]
    assert view.input_edit.toPlainText() == "保留这段草稿"
    view.send_button.click()
    assert not view.input_edit.toPlainText()
    view._next_chunks()
    assert view.messages()[-1]["content"] == samples.CHAT_STREAM_REPLY[:6]
    view.reset.click()
    delete(view)


def main():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    cases = [
        check_embedded_widths,
        check_library,
        check_drafts,
        check_reader,
        check_gallery,
        check_journal,
        check_studio,
        check_layers,
        check_templates,
        check_preferences,
        check_inbox,
        check_study,
        check_dashboard,
        check_conversation,
    ]
    with checked_callbacks():
        for check in cases:
            check()
            settle()
            print(f"[通过] {check.__name__}")


if __name__ == "__main__":
    main()
