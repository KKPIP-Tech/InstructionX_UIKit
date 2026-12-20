# -*- coding: utf-8 -*-
"""单窗口读屏复核。默认只检查离屏键盘路径，不启动读屏软件或录音。"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from PySide6.QtCore import QEvent, QEventLoop, Qt, QTimer, qVersion
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from demo.pages.inputs import create_rating_page, create_segmented_page
from InstructionX_UIKit import DataColumn, DataModel, TabWorkspace, ThemeManager
from InstructionX_UIKit.components import Button, DataGrid, Rating, SegmentedControl
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose


class ReaderWindow(QWidget):
    """仅使用测试数据。界面内的移除、焦点和事件记录由本测试宿主负责。"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("UIKit 读屏检查")
        self.resize(720, 620)
        self.log = []
        self.begin = Button("开始检查", parent=self)
        # 复用 Demo 内的实例与原有无障碍标签，避免把整页滚动区加入焦点链。
        rating_page = create_rating_page()
        self.score, self.readonly, self.disabled = rating_page.findChildren(Rating)
        choices_page = create_segmented_page()
        self.period, self.mode, self.unavailable = choices_page.findChildren(SegmentedControl)
        layout = QVBoxLayout(self)
        layout.addWidget(self.begin)
        for control in (self.score, self.readonly, self.disabled, self.period, self.mode, self.unavailable):
            layout.addWidget(control)
        rating_page.deleteLater()
        choices_page.deleteLater()
        model = DataModel([DataColumn("name", "名称"), DataColumn("unit", "单位")],
                          [["电压", "伏特"], ["电流", "安培"]], parent=self)
        self.grid = DataGrid(model=model, parent=self)
        layout.addWidget(self.grid, 2)
        self.tabs = TabWorkspace(parent=self)
        self.tabs.add_tab("home", QLabel("常驻页", self.tabs), "首页", closable=False)
        self.tabs.setTabToolTip(0, "首页固定，不能关闭")
        self.tabs.add_tab("note", QLabel("测试文字", self.tabs), "记录")
        self.tabs.setTabToolTip(1, "聚焦标题后按 Delete 请求关闭")
        layout.addWidget(self.tabs, 1)
        self.finish = Button("结束检查", parent=self)
        layout.addWidget(self.finish)
        self.finish.clicked.connect(self.close)
        self.started = False
        self.interrupted = False
        self.begin.clicked.connect(self._start)
        self.score.valueChanged.connect(self._score_changed)
        self.readonly.valueChanged.connect(self._score_changed)
        self.period.currentChanged.connect(self._period_changed)
        self.mode.currentChanged.connect(self._mode_changed)
        self.grid.selectionModel().currentChanged.connect(self._cell_changed)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.tabs.tab_close_requested.connect(self._close_tab)
        self.begin.setFocus()
        QApplication.instance().focusChanged.connect(self._focus_changed)

    def _start(self):
        self.started = True

    def event(self, event):
        if (event.type() in (QEvent.WindowDeactivate, QEvent.Hide)
                and getattr(self, "started", False)):
            self.interrupted = True
        return super().event(event)

    def _record(self, control, value):
        self.log.append((control, value))
        print(f"第 {len(self.log)} 步  {control}  {value}", flush=True)

    def _focus_changed(self, old, now):
        if now is not None and self.isAncestorOf(now):
            api = QAccessible.queryAccessibleInterface(now)
            self._record("焦点", (api.role().name, api.text(QAccessible.Name)))

    def _score_changed(self, value):
        self._record("评分", value)

    def _period_changed(self, index):
        self._record("时间范围", index)

    def _mode_changed(self, index):
        self._record("展示方式", index)

    def _cell_changed(self, index, old):
        if index.isValid():
            self._record("表格", (index.row(), index.column(), index.data()))

    def _tab_changed(self, index):
        self._record("标签", self.tabs.tab_id(index))

    def _close_tab(self, key):
        self._record("请求关闭", key)
        if key == "note":
            self.tabs.remove_tab(key).deleteLater()


def wait_for_reader(ms):
    """在等待语音期间保持事件循环运行，让系统读屏服务随时查询焦点。"""
    loop = QEventLoop()
    timer = QTimer(loop)
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    timer.start(ms)
    loop.exec()
    timer.stop()


def exercise(window, interactive, delay):
    """只把 Qt 按键事件交给测试窗口当前拥有焦点的子控件。"""
    if interactive:
        print("请在读屏软件就绪后按开始检查。运行期间切换窗口将中止检查。", flush=True)
        deadline = time.monotonic() + 120
        while window.isVisible() and not window.started and time.monotonic() < deadline:
            wait_for_reader(50)
        if not window.started:
            raise SystemExit("已关闭或等待开始超时，未执行读屏复核")
        window.begin.setFocus()
        wait_for_reader(delay)
    else:
        QTest.keyClick(window.begin, Qt.Key_Space)
        assert window.started
    assert window.begin.hasFocus(), "开始按钮没有焦点"

    def active_target():
        target = QApplication.focusWidget()
        if (window.interrupted or not window.isActiveWindow() or not window.isVisible()
                or not target or not window.isAncestorOf(target)):
            raise RuntimeError("焦点不在测试窗口内，停止发送事件")
        return target

    def press(key=Qt.Key_Tab, modifier=Qt.NoModifier):
        QTest.keyClick(active_target(), key, modifier)
        wait_for_reader(delay)
        active_target()

    def changes(name):
        return [value for source, value in window.log if source == name]

    def focus(widget, name):
        assert widget.hasFocus(), (name, QApplication.focusWidget())
        api = QAccessible.queryAccessibleInterface(QApplication.focusWidget())
        assert api.state().focused and api.text(QAccessible.Name) == name, name

    press()
    focus(window.score, "满意度")
    assert window.score.value() == 3.5
    assert "零到五星" in window.score.accessibleDescription()
    assert "半星" in window.score.accessibleDescription()
    for key in (Qt.Key_Right, Qt.Key_Home, Qt.Key_Home, Qt.Key_End, Qt.Key_End):
        press(key)
    assert changes("评分") == [4, 0, 5]
    press()
    focus(window.readonly, "只读评分")
    assert "只读" in window.readonly.accessibleDescription()
    press(Qt.Key_Left)
    assert window.readonly.value() == 4 and changes("评分") == [4, 0, 5]
    press(Qt.Key_Backtab, Qt.ShiftModifier)
    focus(window.score, "满意度")
    press()
    press()
    focus(window.period, "周")
    for key, label in ((Qt.Key_Right, "月"), (Qt.Key_End, "年"), (Qt.Key_Home, "日")):
        press(key)
        focus(window.period, label)
    assert changes("时间范围") == [2, 3, 0]
    press()
    focus(window.mode, "列表")
    press(Qt.Key_End)
    press(Qt.Key_Right)
    focus(window.mode, "卡片")
    assert changes("展示方式") == [1]
    assert not window.disabled.isEnabled() and not window.unavailable.isEnabled()
    disabled = QAccessible.queryAccessibleInterface(window.disabled.focusProxy())
    assert disabled.state().disabled and "不可用" in disabled.text(QAccessible.Description)
    assert QAccessible.queryAccessibleInterface(window.mode).child(2).state().disabled
    for _ in range(4):
        press()
        assert window.grid.hasFocus()
    assert changes("表格") == [
        (0, 0, "电压"), (0, 1, "伏特"), (1, 0, "电流"), (1, 1, "安培"),
    ]
    press()
    bar = window.tabs.tabBar()
    focus(bar, "首页")
    press(Qt.Key_Delete)
    assert not changes("请求关闭")
    press(Qt.Key_Right)
    focus(bar, "记录")
    press(Qt.Key_Delete)
    focus(bar, "首页")
    assert changes("请求关闭") == ["note"] and changes("标签") == ["note", "home"]
    press()
    focus(window.finish, "结束检查")
    assert window.tabs.tab_ids == ("home",)
    print("[通过] 键盘、回调与 Qt 无障碍接口。读屏软件的实际播报须另行核验。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interactive", action="store_true", help="在真实桌面显示测试窗口")
    parser.add_argument("--delay-ms", type=int, default=1200, help="真实窗口每次按键后等待读屏的时间")
    args = parser.parse_args()
    if not 100 <= args.delay_ms <= 5000:
        parser.error("每步等待时间须为 100 至 5000 毫秒")
    if not args.interactive:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    if args.interactive and app.platformName() in ("offscreen", "minimal", "minimalegl"):
        parser.error("真实检查需要交互式桌面")
    with checked_callbacks():
        window = ReaderWindow()
        try:
            window.show()
            QTest.qWait(60)
            print("平台", app.platformName(), "Qt", qVersion(), "DPR", window.devicePixelRatioF())
            exercise(window, args.interactive, args.delay_ms if args.interactive else 5)
            if args.interactive:
                # 留出查看语音回顾和退出读屏软件的时间，窗口关闭或超时即结束。
                app.setQuitOnLastWindowClosed(True)
                QTimer.singleShot(30000, window, window.close)
                if window.isVisible():
                    app.exec()
        finally:
            dispose(window)


if __name__ == "__main__":
    main()
