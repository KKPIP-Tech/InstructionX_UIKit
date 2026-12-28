# -*- coding: utf-8 -*-
"""逐一检查公开组件在输入、选中、更新或中断后的真实画面与状态。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QAbstractAnimation, QDate, QEvent, QPoint, Qt, QTime
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QTableView, QWidget

from InstructionX_UIKit import components as C
from InstructionX_UIKit.theme import ThemeManager, T
from tests.perf.qt_window_check import checked_callbacks
from tests._media_interactions import check_media


def flush():
    for _ in range(3):
        QApplication.processEvents()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def complete(widget):
    for anim in widget.findChildren(QAbstractAnimation):
        if anim.state() == QAbstractAnimation.Running and anim.totalDuration() > 0:
            anim.setCurrentTime(anim.totalDuration())
    flush()


class Audit:
    """在同一主题、同一尺寸下比较操作前后完整像素，另以各项断言核对语义。"""

    def __init__(self, host):
        self.host = host
        self.seen = set()

    def open(self, widget, width=310, height=None):
        widget.move(14, 14)
        widget.resize(width, height or max(34, widget.sizeHint().height()))
        widget.show()
        flush()
        complete(widget)
        self.before = widget.grab().toImage()
        assert not self.before.isNull()
        return widget

    def changed(self, widget):
        complete(widget)
        after = widget.grab().toImage()
        name = type(widget).__name__
        assert not after.isNull() and self.before != after, f"{name} 更新后画面未变化"
        self.seen.add(name)
        widget.hide()
        widget.deleteLater()
        flush()


def check_inputs(a):
    h = a.host
    button = a.open(C.Button("执行", parent=h))
    button.set_loading(True)
    assert button.is_loading() and not button.isEnabled()
    a.changed(button)

    icon = a.open(C.IconButton(text="+", accessible_name="增加", parent=h))
    called = []
    icon.clicked.connect(lambda: called.append(True))
    QTest.mouseClick(icon, Qt.LeftButton)
    icon.set_symbol("×")
    assert called == [True] and icon.text() == "×"
    a.changed(icon)

    hold = a.open(C.HoldToButton("按住发布", color="success", duration=1500, parent=h))
    confirmed = []
    hold.confirmed.connect(lambda: confirmed.append(True))
    QTest.keyPress(hold.button(), Qt.Key_Space)
    assert hold.phase() == "holding"
    QTest.keyClick(hold.button(), Qt.Key_Escape)
    QTest.keyRelease(hold.button(), Qt.Key_Space)
    hold.set_color(QColor(T("color.warning")))
    hold.set_text("按住同步", "确认同步", holding_text="准备同步 · {percent}%")
    assert not confirmed and hold.phase() == "idle" and hold.text() == "按住同步"
    assert hold.color() == QColor(T("color.warning"))
    a.changed(hold)

    editor = a.open(C.AttachmentComposer([C.Attachment("doc", "草稿.txt")], parent=h), 420)
    drafts = []
    editor.submitted.connect(drafts.append)
    QTest.keyClicks(editor.editor(), "abc")
    QTest.keyClick(editor.editor(), Qt.Key_Return, Qt.ControlModifier)
    assert drafts == [editor.draft()] and drafts[0].text == "abc"
    assert drafts[0].attachments[0].attachment_id == "doc"
    a.changed(editor)

    for cls in (C.CheckBox, C.RadioButton, C.Switch):
        control = a.open(cls(parent=h))
        QTest.keyClick(control, Qt.Key_Space)
        assert control.isChecked()
        a.changed(control)

    line = a.open(C.LineEdit(clearable=True, parent=h))
    QTest.keyClicks(line, "uikit")
    line.set_password_mode(True)
    assert line.text() == "uikit" and line.echoMode() == QLineEdit.Password
    a.changed(line)

    area = a.open(C.TextArea(max_length=5, show_count=True, parent=h))
    QTest.keyClicks(area, "abcdef")
    assert area.count() == 5 and area.toPlainText() == "abcde"
    a.changed(area)

    for cls, step in ((C.SpinBox, 3), (C.DoubleSpinBox, 0.25)):
        spin = a.open(cls(value=2, step=step, parent=h))
        QTest.keyClick(spin, Qt.Key_Up)
        assert spin.value() == 2 + step
        a.changed(spin)

    slider = a.open(C.Slider(parent=h))
    QTest.keyClick(slider, Qt.Key_End)
    assert slider.value() == 100
    a.changed(slider)

    segment = a.open(C.SegmentedControl(["甲", "乙", "丙"], parent=h))
    segment.set_item_enabled(1, False)
    segment.set_current(1)
    assert segment.current() == 0
    segment.set_current(2)
    assert segment.current_text() == "丙"
    a.changed(segment)

    rating = a.open(C.Rating(allow_half=True, parent=h))
    QTest.keyClick(rating, Qt.Key_Right)
    assert rating.value() == 0.5
    a.changed(rating)

    # 缺少中文字体时等长汉字可能都画成方框，用不同编号保留逐像素变化检查。
    combo = a.open(C.ComboBox(["1 红", "2 蓝"], parent=h))
    assert combo.currentIndex() == 0 and combo.currentText() == "1 红"
    QTest.keyClick(combo, Qt.Key_End)
    assert combo.currentIndex() == 1 and combo.currentText() == "2 蓝"
    a.changed(combo)

    completion = a.open(C.AutoComplete(["甲乙", "乙丙", "丁"], parent=h))
    h.setFocus()
    completion.setText("乙")
    completion.refresh()
    assert completion.completer().completionCount() == 2
    completion.completer().popup().hide()
    a.changed(completion)

    options = [dict(value=1, label="甲", children=[dict(value=2, label="乙")])]
    cascade = a.open(C.Cascader(options, parent=h))
    assert cascade.set_path([1, 2]) and cascade.labels() == ["甲", "乙"]
    a.changed(cascade)

    picker = a.open(C.DatePicker(date=QDate(2024, 2, 28), parent=h))
    assert picker.set_date_str("2024-02-29") and not picker.set_date_str("2025-02-29")
    assert picker.date_str() == "2024-02-29"
    a.changed(picker)
    time = a.open(C.TimePicker(time=QTime(12, 0), parent=h))
    assert time.set_time_str("23:59:59") and not time.set_time_str("25:00:00")
    assert time.time_str() == "23:59:59"
    a.changed(time)

    calendar = C.Calendar(parent=h)
    calendar.setSelectedDate(QDate(2026, 1, 31))
    a.open(calendar, 390, 300)
    QTest.keyClick(calendar.findChild(QTableView), Qt.Key_Right)
    assert calendar.selectedDate() == QDate(2026, 2, 1)
    a.changed(calendar)

    color = a.open(C.ColorPicker(color=T("color.primary"), parent=h))
    color.set_color(T("color.success"))
    assert color.color() == QColor(T("color.success"))
    a.changed(color)

    group = a.open(C.BudgetSliderGroup(specs=[C.BudgetSpec("甲"), C.BudgetSpec("乙")],
                                       cap=40, parent=h), 480, 185)
    group.set_value(0, 25)
    group.set_value(1, 30)
    assert group.total == 40 and group.remaining == 0
    a.changed(group)


def check_display(a):
    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import QLabel

    h = a.host
    avatar = a.open(C.Avatar("A 组", parent=h))
    avatar.set_text("B 组")
    assert avatar.text() == "B 组"
    a.changed(avatar)

    badge = a.open(C.Badge(QLabel("收件", h), count=0, parent=h), 126, 52)
    badge.set_count(108)
    assert badge.count() == 108
    a.changed(badge)

    card = a.open(C.Card(parent=h), 320, 112)
    card.set_title("更新卡片")
    assert card.title() == "更新卡片"
    a.changed(card)

    for cls, size in ((C.ProgressBar, (291, 34)), (C.CircleProgress, (110, 110))):
        meter = a.open(cls(value=10, parent=h), *size)
        if cls is C.ProgressBar:
            meter.setValue(73)
        else:
            meter.set_value(73)
        assert meter.value() == 73
        a.changed(meter)

    comment = a.open(C.CommentView(author="作者", content="原文", parent=h), 382, 158)
    comment.set_content("修订后的内容")
    assert comment.content() == "修订后的内容"
    a.changed(comment)

    details = a.open(C.Descriptions(column=2, parent=h), 394, 120)
    details.add_item("状态", "完成")
    assert len(details.items()) == 1
    a.changed(details)

    empty = a.open(C.Empty(parent=h), 360, 204)
    empty.set_description("清空筛选后重试")
    assert empty.description() == "清空筛选后重试"
    a.changed(empty)

    image = a.open(C.ImageView(parent=h), 224, 126)
    source = QPixmap(88, 66)
    source.fill(QColor(T("color.primary")))
    image.set_source(source)
    assert not image.is_failed() and not image.pixmap().isNull()
    a.changed(image)

    header = a.open(C.PageHeader("原页", parent=h), 380, 88)
    header.set_title("下一页")
    assert header.title() == "下一页"
    a.changed(header)

    qr = a.open(C.QRCodeView(parent=h), 164, 164)
    qr.set_text("UIKit")
    assert qr.text() == "UIKit" and not qr.to_pixmap().isNull()
    a.changed(qr)

    result = a.open(C.ResultView(title="完成", parent=h), 396, 226)
    result.set_status("warning")
    result.set_title("请检查")
    assert result.icon().isVisible()
    a.changed(result)

    skeleton = a.open(C.Skeleton(active=False, parent=h), 326, 126)
    skeleton.start()
    skeleton._phase = 0.26
    assert skeleton.is_active() and skeleton._timer.isActive()
    a.changed(skeleton)

    spinner = a.open(C.Spinner(parent=h), 118, 64)
    for _ in range(4):
        spinner._advance()
    assert spinner.is_spinning()
    a.changed(spinner)

    stat = a.open(C.Statistic("计数", value=0, parent=h), 338, 110)
    stat.set_value(125)
    assert stat.value() == 125
    a.changed(stat)

    timeline = a.open(C.Timeline(parent=h), 380, 180)
    timeline.add_item("到达", time="12:00")
    timeline.set_pending("处理中")
    assert len(timeline.items()) == 1 and timeline.pending() == "处理中"
    a.changed(timeline)


def check_navigation(a):
    from PySide6.QtWidgets import QLabel, QScrollArea

    h = a.host
    area = QScrollArea(h)
    area.setGeometry(370, 5, 280, 224)
    content = QWidget(area)
    content.resize(200, 720)
    area.setWidget(content)
    area.show()
    labels = []
    for y in (0, 250, 580, 660):
        label = QLabel(str(y), content)
        label.move(0, y)
        label.show()
        labels.append(label)
    anchor = C.Anchor(parent=h)
    anchor.set_items([(str(i), f"段落 {i}", label) for i, label in enumerate(labels)])
    area.verticalScrollBar().setValue(300)
    anchor.bind_scroll_area(area)
    a.open(anchor, 170, 175)
    assert anchor.current() == "1"
    selections = []
    anchor.currentChanged.connect(selections.append)
    QTest.mouseClick(anchor._buttons["3"], Qt.LeftButton)
    assert selections == ["3"] and anchor.current() == "3"
    bar = area.verticalScrollBar()
    assert bar.value() == bar.maximum()
    anchor.scroll_to("2")
    assert anchor.current() == "2"
    bar.setValue(0)
    bar.setValue(bar.maximum())
    assert anchor.current() == "3"
    labels[3].deleteLater()
    flush()
    bar.setValue(0)
    bar.setValue(bar.maximum())
    assert anchor.current() == "2"
    area.deleteLater()
    flush()
    anchor.scroll_to("1")
    assert anchor.current() == "2"
    a.changed(anchor)


def check_paths(a):
    from PySide6.QtWidgets import QLabel

    h = a.host
    crumbs = a.open(C.Breadcrumb(["首页", "列表", "详情"], parent=h), 328, 44)
    crumbs.set_item_enabled(1, False)
    crumbs.set_separator(">")
    assert not crumbs.item_enabled(1) and crumbs.item_enabled(2)
    a.changed(crumbs)

    carousel = C.Carousel(parent=h)
    for title in ("第一页", "第二页"):
        carousel.add_page(QLabel(title, carousel))
    a.open(carousel, 382, 142)
    carousel.prev()
    complete(carousel)
    assert carousel.current_index() == 1
    a.changed(carousel)

    collapse = C.Collapse(accordion=True, parent=h)
    collapse.add_panel("第一节", "内容一", expanded=True)
    collapse.add_panel("第二节", "内容二")
    a.open(collapse, 320, 240)
    collapse.set_expanded(1, True)
    assert collapse.is_expanded(1) and not collapse.is_expanded(0)
    a.changed(collapse)

    drop = a.open(C.DropdownButton("操作", parent=h), 180)
    fired = []
    drop.triggered.connect(fired.append)
    action = drop.add_item("已选 1 项", "选择", callback=drop.setText)
    action.trigger()
    assert fired == ["已选 1 项"] and drop.text() == "已选 1 项"
    a.changed(drop)

    nav = C.NavMenu(parent=h)
    nav.add_item("one", "第一项")
    nav.add_item("two", "第二项")
    nav.set_current("one")
    a.open(nav, 228, 188)
    nav.set_item_enabled("two", False)
    nav.set_current("two")
    assert nav.current() == "one"
    nav.set_item_enabled("two", True)
    QTest.mouseClick(nav._items["two"], Qt.LeftButton)
    assert nav.current() == "two"
    a.changed(nav)

    pages = a.open(C.Pagination(total=124, page_size=10, current=12, parent=h), 436, 50)
    QTest.mouseClick(pages._next_btn, Qt.LeftButton)
    assert pages.current() == 13 and not pages._next_btn.isEnabled()
    pages.set_total(24)
    assert pages.current() == 3 and pages.page_count() == 3
    a.changed(pages)

    steps = C.Steps(parent=h)
    steps.set_steps(["第一步", "第二步", "第三步"])
    a.open(steps, 448, 92)
    steps.set_current(1)
    assert [steps.status_of(i) for i in range(3)] == ["finish", "process", "wait"]
    a.changed(steps)

    tabs = C.Tabs(parent=h)
    for title in ("甲", "乙"):
        tabs.addTab(QLabel(title, tabs), title)
    a.open(tabs, 368, 174)
    bar = tabs.tabBar()
    QTest.mouseClick(bar, Qt.LeftButton, pos=bar.tabRect(1).center())
    assert tabs.currentIndex() == 1 and tabs.currentWidget().isVisible()
    a.changed(tabs)


def check_directions(a):
    def ink(button):
        # 只比较图标墨迹，忽略鼠标落点引起的悬停颜色变化。
        image = button.icon().pixmap(20, 20).toImage()
        return [image.pixelColor(x, y).alpha() for y in range(image.height())
                for x in range(image.width())]

    pages = a.open(C.Pagination(total=100, current=3, parent=a.host), 450, 48)
    transfer = C.Transfer(["甲", "乙"], parent=a.host)
    for panel, forward, back in (
        (pages, pages._next_btn, pages._prev_btn),
        (transfer, transfer._btn_right, transfer._btn_left),
    ):
        if panel is transfer:
            a.open(panel, 458, 180)
        panel.setLayoutDirection(Qt.LeftToRight)
        flush()
        right, left = ink(forward), ink(back)
        assert right != left
        panel.setLayoutDirection(Qt.RightToLeft)
        flush()
        assert ink(forward) == left and ink(back) == right
        if panel is transfer:
            assert (
                transfer._source.mapTo(transfer, QPoint()).x()
                > transfer._target.mapTo(transfer, QPoint()).x())
            transfer._source.setCurrentRow(1)
        QTest.mouseClick(forward, Qt.LeftButton)
        if panel is pages:
            assert pages.current() == 4
        else:
            assert transfer.source_items() == ["甲"] and transfer.target_items() == ["乙"]
        if panel is pages:
            QTest.mouseClick(back, Qt.LeftButton)
        panel.setLayoutDirection(Qt.LeftToRight)
        flush()
        assert ink(forward) == right and ink(back) == left
        if panel is pages:
            assert pages.current() == 3
            pages.set_current(1)
        a.changed(panel)


def check_step_hits(a):
    from demo.pages.feedback import StepsEx

    for orientation in (Qt.Horizontal, Qt.Vertical):
        widget = StepsEx(orientation=orientation, parent=a.host)
        widget.clickable = True
        widget.set_steps(["甲", "乙", "丙", "丁", "戊"])
        widget.set_size("sm")
        widget.resize(505 if orientation == Qt.Horizontal else 235, widget.minimumHeight())
        widget.show()
        for direction in (Qt.LeftToRight, Qt.RightToLeft):
            widget.setLayoutDirection(direction)
            flush()
            for index in (0, 2, 4, 1, 3):
                if orientation == Qt.Horizontal:
                    x = round(index * widget.width() / 5 + widget.node_radius)
                    y = widget.height() // 2
                else:
                    x = widget.node_radius + 12
                    y = round((index + 0.5) * widget.height() / 5)
                if direction == Qt.RightToLeft:
                    x = widget.width() - x
                QTest.mouseClick(widget, Qt.LeftButton, pos=QPoint(x, y))
                assert widget.current() == index, (orientation, direction, index)
                frame = widget.grab().toImage()
                radius = round(widget.node_radius * frame.devicePixelRatio())
                cx = round(x * frame.devicePixelRatio())
                cy = round(y * frame.devicePixelRatio())
                active = QColor(T("color.primary"))
                pixels = sum(frame.pixelColor(xx, yy) == active
                             for xx in range(max(0, cx - radius), min(cx + radius, frame.width()))
                             for yy in range(max(0, cy - radius), min(cy + radius, frame.height())))
                assert pixels > radius * radius, (orientation, direction, index, pixels)
            QTest.mouseClick(widget, Qt.RightButton, pos=QPoint(2, 2))
            assert widget.current() == 3
        widget.set_steps([])
        assert widget.current() == 0 and not widget.steps()
        widget.hide()
        widget.deleteLater()
        flush()


def check_data(a):
    from PySide6.QtGui import QStandardItem, QStandardItemModel
    from InstructionX_UIKit.data.filter import DataFilterProxyModel

    h = a.host
    model = QStandardItemModel(h)
    model.setHorizontalHeaderLabels(["项目"])
    for text in ["一月", "二月", "三月"]:
        model.appendRow(QStandardItem(text))
    grid = a.open(C.DataGrid(model, parent=h), 368, 186)
    index = model.index(1, 0)
    QTest.mouseClick(grid.viewport(), Qt.LeftButton, pos=grid.visualRect(index).center())
    assert grid.currentIndex().data() == "二月" and grid.selectionModel().isSelected(index)
    a.changed(grid)

    proxy = DataFilterProxyModel(h)
    proxy.setSourceModel(model)
    panel = a.open(C.FilterPanel(proxy, parent=h), 326, 60)
    panel.set_filter_text("三")
    assert proxy.rowCount() == 1 and proxy.index(0, 0).data() == "三月"
    a.changed(panel)
    proxy.deleteLater()

    model.item(0).appendRow(QStandardItem("子项"))
    hierarchy = a.open(C.TreeTable(model, parent=h), 360, 185)
    first = model.index(0, 0)
    hierarchy.expand(first)
    assert hierarchy.isExpanded(first)
    a.changed(hierarchy)
    model.deleteLater()

    inspector = a.open(C.DataInspector(parent=h), 400, 218)
    inspector.set_entries({"名称": "窗口"})
    assert len(inspector.entries()) == 1
    a.changed(inspector)

    props = a.open(C.PropertyGrid([C.PropertyEntry("w", "宽度", 42)], parent=h), 388, 167)
    assert props.set_value("w", 72) and props.value("w") == 72
    a.changed(props)

    items = C.ListWidget(parent=h)
    items.add_items(["甲", "乙", "丙"])
    a.open(items, 318, 152)
    QTest.mouseClick(items.viewport(), Qt.LeftButton, pos=items.visualItemRect(items.item(1)).center())
    assert items.currentRow() == 1 and items.currentItem().text() == "乙"
    a.changed(items)

    logs = a.open(C.LogViewer(max_lines=3, parent=h), 360, 186)
    logs.append_lines(["一", "二", "三", "四"])
    assert logs.line_count() == 3 and logs.toPlainText() == "二\n三\n四"
    logs.set_filter_text("三")
    assert not logs.document().firstBlock().isVisible()
    assert logs.document().findBlockByNumber(1).isVisible()
    a.changed(logs)

    markdown = a.open(C.MarkdownView(parent=h), 386, 188)
    markdown.set_markdown("## 标题\n\n**内容**")
    assert "**内容**" in markdown.markdown()
    a.changed(markdown)

    table = a.open(C.Table(parent=h), 375, 188)
    table.set_data(["列"], [["第一行"], ["第二行"]])
    table.setCurrentCell(1, 0)
    assert table.currentRow() == 1 and table.rowCount() == 2
    a.changed(table)

    tasks = a.open(C.TaskPanel([C.TaskItem("a", "处理")], parent=h), 406, 188)
    assert tasks.update_task("a", status="running", progress=55)
    assert tasks.task("a").progress == 55
    a.changed(tasks)

    trace = a.open(C.TraceWaterfall([
        C.TraceSpan("main", "处理", 0, 2),
        C.TraceSpan("child", "校验", 0.5, 1.5, parent_id="main", status="failed"),
    ], parent=h), 540, 320)
    assert trace.stats().errors == 1
    trace.seek(1)
    assert trace.stats().errors == 0 and trace.position() == 1
    a.changed(trace)

    flow = a.open(C.DotFlow(["同步", "校验"], reduced_motion=True, parent=h), 480)
    flow.set_step(0)
    flow.advance(elapsed=1.5, message="正在校验")
    flow.set_progress(0.4, elapsed=0.5)
    assert flow.current_step() == 1 and flow.step_durations() == (1.5, None)
    assert flow.log()[1] == "正在校验" and flow.progress() == 0.4
    a.changed(flow)

    tree = C.Tree(parent=h)
    parent = tree.add_item("父项", children=[("子项", [])])
    a.open(tree, 360, 180)
    tree.setCurrentItem(parent)
    QTest.keyClick(tree, Qt.Key_Right)
    assert parent.isExpanded() and parent.childCount() == 1
    a.changed(tree)

    files = a.open(C.UploadWidget(parent=h), 420, 236)
    files.add_files(["甲.txt", "乙.txt", "甲.txt"])
    files.remove_file("甲.txt")
    assert files.files() == ["乙.txt"]
    a.changed(files)


def check_tour(a):
    from PySide6.QtWidgets import QPushButton, QScrollArea

    h = a.host
    scroll = QScrollArea(h)
    scroll.setGeometry(54, 30, 460, 350)
    content = QWidget(scroll)
    content.resize(380, 780)
    scroll.setWidget(content)
    scroll.show()
    first = QPushButton("甲", content)
    first.setGeometry(100, 124, 96, 32)
    second = QPushButton("乙", content)
    second.setGeometry(250, 229, 96, 32)
    first.show()
    second.show()
    flush()
    tour = C.Tour(h)
    tour.add_step(first, "第一步", "请查看第一个按钮")
    tour.add_step(second, "第二步", "请查看第二个按钮")
    tour.start()
    flush()
    a.before = tour.grab().toImage()

    def check_center(target):
        flush()
        center = target.mapTo(h, target.rect().center())
        assert tour._target_rect().center() == center
        assert tour.bubble().mapTo(tour, tour.bubble()._anchor) == center

    check_center(first)
    first.move(161, 136)
    check_center(first)
    scroll.move(10, 70)
    check_center(first)
    scroll.verticalScrollBar().setValue(90)
    check_center(first)
    scroll.verticalScrollBar().setValue(240)
    flush()
    assert not tour._target_rect().isValid() and tour.bubble()._anchor is None
    scroll.verticalScrollBar().setValue(45)
    tour.next()
    check_center(second)
    second.hide()
    flush()
    assert tour.bubble()._anchor is None
    second.show()
    check_center(second)
    second.deleteLater()
    flush()
    flush()
    assert not tour._target_rect().isValid() and tour.bubble()._anchor is None
    tour.prev()
    check_center(first)
    tour.stop()
    tour.next()
    assert not tour.is_running() and not tour.isVisible()
    tour.start(1)
    assert tour.is_running()
    a.changed(tour)
    scroll.deleteLater()
    flush()


def check_feedback(a):
    from PySide6.QtWidgets import QDialog, QPushButton

    h = a.host
    alert = a.open(C.Alert(title="提示", description="等待操作", parent=h), 382, 96)
    alert.set_type("warning")
    alert.set_description("需要处理")
    assert alert.type() == "warning"
    a.changed(alert)

    dialog = C.Dialog(parent=h, title="确认")
    dialog.set_text("是否继续")
    dialog.show()
    flush()
    a.before = dialog.grab().toImage()
    dialog.set_title("再次确认")
    dialog.set_text("请检查选择的内容")
    QTest.mouseClick(dialog.cancel_button(), Qt.LeftButton)
    assert dialog.result() == QDialog.Rejected and not dialog.isVisible()
    dialog.show()
    flush()
    a.changed(dialog)

    drawer = C.Drawer(parent=h, title="面板", position="left", size=255)
    drawer.open()
    complete(drawer)
    assert drawer.panel().isVisible()
    a.before = drawer.grab().toImage()
    drawer.close()
    drawer._anim.setCurrentTime(drawer._anim.duration() // 2)
    mid = drawer.panel().pos()
    drawer.open()
    assert drawer.panel().pos() == mid
    complete(drawer)
    drawer.set_title("重新打开")
    a.changed(drawer)

    anchor = QPushButton("操作", h)
    anchor.setGeometry(245, 142, 84, 32)
    anchor.show()
    flush()
    popup = C.Popconfirm(anchor, "确认操作", parent=h)
    accepted = []
    popup.confirmed.connect(lambda: accepted.append(True))
    popup.show_popup()
    flush()
    a.before = popup.grab().toImage()
    QTest.mouseClick(popup.ok_button(), Qt.LeftButton)
    assert accepted == [True] and not popup.isVisible()
    popup.ok_button().setText("继续处理")
    popup.show_popup()
    flush()
    a.changed(popup)

    card = C.Popover("标题", "内容", parent=h)
    card.show_for(anchor, "bottom")
    complete(card)
    a.before = card.grab().toImage()
    card.hide()
    card.set_title("另一个标题")
    card.show_for(anchor, "top")
    complete(card)
    assert card.isVisible() and card.windowOpacity() == 1
    a.changed(card)
    anchor.deleteLater()
    flush()

    for cls in (C.Message, C.Notification):
        widget = (cls.info(h, "消息", duration=0) if cls is C.Message
                  else cls.info(h, "通知", "待办", duration=0))
        start = widget.pos()
        widget._slide.setCurrentTime(widget._slide.duration() // 2)
        assert widget.pos() != start
        complete(widget)
        assert widget.pos() == widget._target_pos() and widget.windowOpacity() == 1
        assert not widget.grab().isNull()
        widget.dismiss()
        widget._fade.setCurrentTime(widget._fade.duration() // 2)
        assert 0 < widget.windowOpacity() < 1
        widget._fade.setCurrentTime(widget._fade.duration())
        assert not widget.isVisible() and widget not in cls._active
        a.seen.add(type(widget).__name__)
        widget.deleteLater()
        flush()


def check_instruments(a):
    """逐个从公开入口构造，真实示例与清空后对照。独立测试另检验各项手势和读数。"""
    from demo.instruments.catalog import _ENTRIES
    from demo.manual.examples import lessons
    for code, (page, name, _, _) in sorted(_ENTRIES.items()):
        view = lessons()[page].build()
        assert type(view) is getattr(C, name), code
        view.setParent(a.host)
        a.open(view, 692, 464)
        config = view.config()
        assert view.accessibleName() and view.accessibleDescription(), code
        if code == "R06":
            assert view.targets()
        else:
            assert view._channels.packet is not None, code
        view.reset_stream()
        assert view.config() == config
        if code == "R06":
            assert not view.targets()
        else:
            assert view._channels.packet is None
        a.changed(view)


def check_spatial_view(a):
    """用单点场景验证公开组件入口、图层开关与视口实际像素。"""
    from InstructionX_UIKit.spatial import Camera, CloudBlock, FrameMeta, SpatialScene

    view = C.SpatialView(parent=a.host, backend="raster")
    view.activate_session("samples", "audit")
    cloud = CloudBlock.from_xyz("point", [[0, 0, 1]], rgb=[[1., 0., 0.]])
    scene = SpatialScene(FrameMeta(source="samples", session="audit"), 10, 1, clouds=(cloud,))
    view.set_scene(scene)
    view.set_config(color_mode="rgb", point_size=8)
    view.set_camera(Camera(420, 300).view(1))
    a.open(view, 420, 300)
    x, y = a.before.width() // 2, a.before.height() // 2
    assert a.before.pixelColor(x, y).getRgb()[:3] == (255, 0, 0)
    view.set_layer_visible("cloud", False)
    flush()
    assert view.scene is scene
    assert view.grab().toImage().pixelColor(x, y).getRgb()[:3] != (255, 0, 0)
    a.changed(view)


def main():
    app = QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    host = QWidget()
    host.setGeometry(80, 60, 740, 570)
    host.show()
    exported = {name for name, cls in vars(C).items()
                if not name.startswith("_") and isinstance(cls, type) and issubclass(cls, QWidget)}
    for mode in ("light", "dark"):
        theme.set_mode(mode)
        flush()
        a = Audit(host)
        check_inputs(a)
        check_display(a)
        check_navigation(a)
        check_paths(a)
        check_directions(a)
        check_step_hits(a)
        check_data(a)
        check_tour(a)
        check_feedback(a)
        check_instruments(a)
        check_spatial_view(a)
        check_media(a)
        assert a.seen == exported, f"控件清单与逐项验证不一致：{sorted(a.seen ^ exported)}"
        print(f"[通过] {mode} 主题逐项核对 {len(a.seen)} 种组件的行为与画面")
    host.close()


if __name__ == "__main__":
    with checked_callbacks():
        main()
