# -*- coding: utf-8 -*-
"""独立预设窗口的断点行为、交互和子控件所有权。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea, QWidget
from shiboken6 import delete

from InstructionX_UIKit import layouts
from InstructionX_UIKit.components import LineEdit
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


def check_top_nav():
    view = layouts.create_top_nav_bar(
        brand="工作区", menu_items=["所有", "最近", "收藏"],
        search_placeholder="搜索", user_text="林",
        cards=[(f"文档 {i}", "一行说明") for i in range(6)],
    )
    resize(view, 1050)
    assert isinstance(view.search_field, LineEdit)
    mark = QLabel("图标")
    assert view.set_brand_widget(mark) is None
    assert view.set_brand_widget(mark) is None and mark.isVisible()
    view.search_field.setText("文字")
    events = []
    button = view.menu_buttons[2]
    button.setCheckable(True)
    button.clicked.connect(lambda checked: events.append(checked))
    view.menu_buttons[1].setEnabled(False)
    button.setText("我的收藏")
    resize(view, 390)
    assert view._menu_more.isVisible() and not view.search_field.isVisible()
    assert view.findChild(QScrollArea).verticalScrollBar().maximum() > 0
    menu = view._menu_more.menu()
    menu.aboutToShow.emit()
    actions = menu.actions()
    assert actions[2].text() == "我的收藏"
    assert not actions[1].isEnabled()
    actions[2].trigger()
    assert events == [True] and button.isChecked()
    menu.aboutToShow.emit()
    assert actions[2].isChecked()
    resize(view, 640)
    assert button.isVisible() and not view.search_field.isVisible()
    resize(view, 768)
    assert view.search_field.isVisible() and view.search_field.text() == "文字"
    assert view.set_brand_widget(None) is mark and mark.isHidden() and not mark.parent()
    delete(mark)
    delete(view)
    view = layouts.TopNavBar(menu_items=["一条非常长的导航项"] * 15)
    resize(view, 1024)
    assert view._menu_more.isVisible() and not view.user_button and not view.search_field
    delete(view)


def check_holy_grail():
    center = QLabel("正文")
    view = layouts.HolyGrail(nav_items=["正文", "批注"], center=center, side=QLabel("统计"))
    resize(view, 1100)
    assert not view._footer.isVisible()
    view.set_status("已保存")
    assert view._footer.isVisible()
    view.set_status("")
    view._splitter.moveSplitter(280, 1)
    wide = view._splitter.sizes()
    resize(view, 670)
    view._splitter.moveSplitter(142, 1)
    mid = view._splitter.sizes()
    resize(view, 390)
    assert view._compact.isVisible()
    view._compact.menu().actions()[1].trigger()
    assert view.nav_buttons[1].isChecked() and center.isVisible()
    assert view._splitter.sizes() == [0, view.width(), 0]
    for width, expected in [(1100, wide), (670, mid)]:
        resize(view, width)
        assert all(abs(a - b) <= 2 for a, b in zip(view._splitter.sizes(), expected))
    view.set_center(center)
    assert center.isVisible()
    view.set_center(None)
    assert not center.isVisible() and center.parent() is None
    delete(center)
    delete(view)


def check_split_panel():
    view = layouts.SplitPanel(nav_items=["一", "二"], list_items=["甲", "乙", "丙"])
    resize(view, 1080)
    view._splitter.moveSplitter(252, 1)
    wide = view._splitter.sizes()
    resize(view, 680)
    view._splitter.moveSplitter(173, 2)
    mid = view._splitter.sizes()
    resize(view, 390)
    assert view._menu.isVisible() and view._selector.isVisible()
    assert view._selector.model() is view.list_widget.model()
    view._selector.activated.emit(2)
    assert view.list_widget.currentRow() == 2
    view._menu.menu().actions()[1].trigger()
    assert view.nav_buttons[1].isChecked()
    view.list_widget.clear()
    assert view._selector.isHidden()
    view.list_widget.addItems(["新条目", "最后一项"])
    view.list_widget.setCurrentRow(1)
    assert view._selector.currentText() == "最后一项"
    for width, expected in [(1080, wide), (680, mid)]:
        resize(view, width)
        assert all(abs(a - b) <= 2 for a, b in zip(view._splitter.sizes(), expected))
        assert view.list_widget.currentItem().text() == "最后一项"
    delete(view)


def check_waterfall():
    view = layouts.Waterfall()
    resize(view, 390)
    items = [QWidget() for _ in range(5)]
    for item, height in zip(items, (280, 90, 110, 75, 110)):
        item.setFixedHeight(height)
    view.set_items(items)
    settle()
    assert view.column_cards() == [[items[0], items[-1]], items[1:4]]
    resize(view, 815)
    view.set_items([(str(i), "color.primary.subtle", i % 4 + 2) for i in range(8)])
    settle()
    assert len(view.column_cards()) == 3
    view.set_items([])
    settle()
    assert view._placeholder.width() > view.width() / 2
    delete(view)


def check_editorial():
    cover, note = QLabel("封面"), QLabel("内嵌内容")
    view = layouts.create_single_column(title="文章", cover_key=cover, paragraphs=["正文", note])
    resize(view, 1190)
    assert note.isVisible() and cover.width() == 760
    resize(view, 390)
    assert cover.width() < 390 and note.isVisible()
    delete(view)
    media = [QLabel("一"), QLabel("二")]
    view = layouts.MediaLeftRight(
        sections=[(title, "一段介绍", widget) for title, widget in zip("甲乙", media)],
        link_text="操作",
    )
    resize(view, 1120)
    assert len(view.link_buttons) == 2
    view.link_buttons[1].clicked.connect(lambda: media[1].setText("已点击"))
    view.link_buttons[1].click()
    assert abs(media[0].width() - media[1].width()) <= 1
    assert media[0].x() < media[1].x()
    resize(view, 390)
    assert media[1].text() == "已点击"
    assert media[0].x() == media[1].x() and media[1].width() <= 390
    delete(view)


def check_hero():
    custom = QLabel("自定义内容")
    view = layouts.HeroSection(
        title="换一组来自设计令牌的颜色", subtitle="查看层次",
        illustration=custom, primary_text="继续", secondary_text="返回",
    )
    resize(view, 1060)
    assert custom.x() > view.primary_button.x()
    resize(view, 390)
    assert custom.y() >= view.secondary_button.geometry().bottom()
    resize(view, 768)
    assert custom.x() > view.primary_button.x() and custom.isVisible()
    delete(view)


def check_grids():
    for factory in (layouts.CenteredContainer, layouts.CardGrid, layouts.DashboardGrid):
        items = [QLabel(f"项目 {i}") for i in range(8)]
        for i, item in enumerate(items):
            item.setMinimumHeight(160)
        if factory is layouts.CenteredContainer:
            view = factory(title="应用设置", actions=[("重置", "default")], cards=items)
        else:
            view = factory(items)
        resize(view, 1220)
        assert all(item.isVisible() for item in items)
        resize(view, 390)
        bar = view.findChild(QScrollArea).verticalScrollBar()
        assert bar.maximum() > 500, factory
        assert len({item.x() for item in items}) == 1
        if factory is layouts.CenteredContainer:
            assert view.action_buttons[0].y() > 0
        resize(view, 1280)
        assert len({item.x() for item in items}) >= 3
        if factory is layouts.CenteredContainer:
            assert items[0].parent().width() == 960
        delete(view)


def check_master_detail():
    view = layouts.MasterDetail(actions=[("查看", "primary")])
    resize(view, 900)
    seen = []
    view.currentChanged.connect(seen.append)
    slot = QLabel("附加信息")
    view.set_detail_widget(slot)
    assert not slot.isVisible() and not view.action_buttons[0].isVisible()
    items = [("标题", "摘要", "内容"), ("条目二", "第二条", "长段落" * 2500)]
    view.set_items(items)
    view.set_current_index(1)
    resize(view, 390)
    assert view._scroll.verticalScrollBar().maximum() > 500
    assert view.current_index() == 1 and slot.isVisible()
    assert view.action_buttons[0].isVisible()
    for invalid in (-1, 2):
        try:
            view.set_current_index(invalid)
        except IndexError:
            pass
        else:
            raise AssertionError("越界索引没有报错")
    view.set_items(items[:1])
    view.set_items(items[:1])
    view.set_items([])
    assert not slot.isVisible() and view.current_index() == -1
    assert seen == [0, 1, 0, -1], seen
    assert view.set_detail_widget(None) is slot and not slot.parent()
    delete(slot)
    delete(view)


def check_sidebar():
    view = layouts.SidebarLayout(brand="文章", nav_items=[("home", f"首页 {i}") for i in range(24)])
    resize(view, 390, 430)
    assert view._collapsed and view._nav.verticalScrollBar().maximum() > 0
    mark = QWidget()
    mark.setFixedSize(32, 32)
    view.set_brand_widget(mark)
    settle()
    assert abs(mark.x() + mark.width() / 2 - 28) <= 1
    view.toggle_sidebar()
    resize(view, 650, 430)
    assert not view._collapsed
    resize(view, 900, 430)
    view.toggle_sidebar()
    resize(view, 1120, 430)
    assert view._collapsed and view.nav_buttons[0].accessibleName()
    assert view.set_brand_widget(None) is mark and mark.isHidden()
    delete(mark)
    delete(view)


def check_chat_column():
    rows = [
        dict(role="user", content="如何接收流式数据？"),
        dict(role="assistant", content="使用 `append_to_message()` 实时追加。" * 3,
             info="本地数据 " * 20),
    ]
    view = layouts.create_chat_conversation(messages=rows)
    view.set_actions_always_visible(True)
    for messages in (rows, rows * 4, rows):
        view.set_messages(messages)
        for width in (1140, 390, 320, 1140):
            resize(view, width)
            column, bar = view._column, view._input_bar
            assert bar.width() == column.width() <= 760
            assert abs(column.mapTo(view, column.rect().topLeft()).x() - bar.x()) <= 1
            for bubble in view._bubbles:
                footer = bubble._footer
                assert bubble.view.geometry().bottom() < footer.y()
                assert footer.geometry().bottom() < bubble.height()
                for button in bubble._action_buttons.values():
                    assert footer.rect().contains(button.geometry())
                    assert button.accessibleName()
            label = view._bubbles[1]._stats_label
            assert label.accessibleName() == label.toolTip() == label.text()
            assert label.text().startswith(rows[1]["info"].strip())

    user = view._bubbles[0]
    user.start_edit("改写一段文字" * 16)
    heights = []
    for width in (1140, 390, 320, 1140, 320, 1140):
        resize(view, width)
        assert user._editor.geometry().bottom() < user._edit_bar.y()
        assert user._edit_bar.geometry().bottom() < user.height()
        if width == 1140:
            heights.append(user.height())
    assert len(set(heights)) == 1, heights
    user.cancel_edit()
    settle()
    assert user._footer.isVisible() and not user._edit_bar.isVisible()
    delete(view)
    view = layouts.create_chat_conversation(messages=rows, show_input=False)
    resize(view, 320)
    assert view.input_edit is None and view.send_button is None
    delete(view)


def main():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    cases = [
        check_top_nav,
        check_holy_grail,
        check_split_panel,
        check_waterfall,
        check_editorial,
        check_hero,
        check_grids,
        check_master_detail,
        check_sidebar,
        check_chat_column,
    ]
    with checked_callbacks():
        for check in cases:
            check()
            settle()
            print(f"[通过] {check.__name__}")


if __name__ == "__main__":
    main()
