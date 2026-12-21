# -*- coding: utf-8 -*-
"""点阵多步骤示例。时间、日志及成功或失败均由本页面模拟。"""

from PySide6.QtCore import QElapsedTimer, QSignalBlocker, QTime, QTimer, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget
from shiboken6 import isValid

from InstructionX_UIKit._viewport_activity import ViewportActivity
from InstructionX_UIKit.components import (
    Button, CheckBox, DotFlow, DotFlowStep, SegmentedControl, Slider,
)
from InstructionX_UIKit.theme import T, set_property

from .common import Section, flow_row, hint_label, make_page


_STEPS = (
    DotFlowStep("准备工作区", "flash"),
    DotFlowStep("收集源文件", "folder", "success"),
    DotFlowStep("解析依赖", "git-branch"),
    DotFlowStep("生成预览", "cube", "warning"),
    DotFlowStep("核对资源", "search", "primary"),
    DotFlowStep("打包文件", "cube-scan"),
    DotFlowStep("验证清单", "clipboard-check", "success"),
    DotFlowStep("发布预览", "send", "success"),
)
_DURATIONS = (1.2, 2.2, 2.8, 4.5, 3.6, 3.2, 2.6, 1.8)
_LOGS = (
    ("创建临时目录", "准备配置文件"),
    ("扫描源文件", "找到 216 个文件"),
    ("读取依赖清单", "依赖关系已确认"),
    ("生成页面和索引", "整理静态资源"),
    ("检查链接和图片", "预览检查通过"),
    ("收集打包文件", "预览文件已打包"),
    ("读取文件清单", "清单核对通过"),
    ("准备只读预览", "更新预览地址"),
)


class _Preview(QWidget):
    """示例时钟与视图时钟独立，隐藏和最小化不累计时间。"""

    def __init__(self):
        super().__init__()
        set_property(self, "role", "plain")
        layout = QVBoxLayout(self)
        layout.setSpacing(T("layout.gutter"))
        layout.setContentsMargins(0, 0, 0, 0)
        self.mode = SegmentedControl(["等宽列表", "横向时间线"], parent=self)
        self.mode.setAccessibleName("步骤展示方式")
        layout.addWidget(self.mode, 0, Qt.AlignLeft)
        self.flow = DotFlow(_STEPS, done_text="预览已就绪", parent=self)
        layout.addWidget(self.flow)
        tools = Section("模拟任务", description="拖动进度条可暂停并调整当前步骤。勾选失败后重新运行，会在生成预览时中止。")
        layout.addWidget(tools)
        progress_row = QHBoxLayout()
        progress_row.setSpacing(T("layout.inline.gap"))
        progress_row.addWidget(QLabel("当前进度", tools))
        self.progress = Slider(parent=tools)
        self.progress.setAccessibleName("当前步骤进度")
        self.percent = QLabel(tools)
        self.percent.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.percent.setMinimumWidth(T("space.12"))
        progress_row.addWidget(self.progress, 1)
        progress_row.addWidget(self.percent)
        tools.layout().addLayout(progress_row)
        again = Button("重新运行", variant="primary", parent=tools)
        self.pause_button = Button("暂停", parent=tools)
        self.failed = CheckBox("下次模拟失败", parent=tools)
        reduced = CheckBox("减少动效", parent=tools)
        tools.layout().addWidget(flow_row(again, self.pause_button, self.failed, reduced))
        self.detail = hint_label("")
        self.detail.setAccessibleName("模拟任务阶段")
        tools.layout().addWidget(self.detail)

        self._activity = ViewportActivity(self)
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._tick)
        self._elapsed = QElapsedTimer()
        self._active = False
        self._paused = self._will_fail = False
        self._seconds = 0.0
        self._offset = 0.0
        self.mode.currentChanged.connect(self._switch_mode)
        self.progress.sliderPressed.connect(self._begin_seek)
        self.progress.valueChanged.connect(self._seek)
        self.flow.progress_changed.connect(self._display_progress)
        again.clicked.connect(self.restart)
        self.pause_button.clicked.connect(self._toggle)
        reduced.toggled.connect(self.flow.set_reduced_motion)
        # 首屏给出正在处理的样例，重播时从第一步开始。
        self.flow.set_step(0)
        completed = _DURATIONS[:4]
        for seconds in completed:
            self.flow.advance(elapsed=seconds)
        self._offset = sum(completed)
        self._seconds = 1.3
        self._present()

    def _switch_mode(self, index):
        self.flow.set_presentation("timeline" if index == 1 else "stack")

    def _display_progress(self, fraction):
        value = round(100 * fraction)
        with QSignalBlocker(self.progress):
            self.progress.setValue(value)
        self.percent.setText(f"{value}%")

    def _begin_seek(self):
        self.set_paused(True)

    def _seek(self, value):
        if self.flow.status() != "running":
            return
        if not self._paused:
            self.set_paused(True)
        self._seconds = value / 100 * _DURATIONS[self.flow.current_step()]
        self._present()

    def _stamp(self, seconds):
        return QTime(9, 12, 0).addMSecs(round(seconds * 1000)).toString("HH:mm:ss.zzz")

    def _present(self):
        i = self.flow.current_step()
        fraction = self._seconds / _DURATIONS[i]
        self.flow.set_progress(min(1.0, fraction), elapsed=self._seconds)
        line = _LOGS[i][int(fraction >= 0.5)]
        if self.flow.log()[1] != line:
            self.flow.set_log(line, self._stamp(self._offset + self._seconds))
            self.detail.setText(f"步骤 {i + 1} / {len(_STEPS)}  ·  {_STEPS[i].title}  ·  {line}")

    def _tick(self):
        self._seconds += self._elapsed.restart() / 1000
        while self.flow.status() == "running":
            i = self.flow.current_step()
            duration = _DURATIONS[i]
            if self._will_fail and i == 3 and self._seconds >= 3.1:
                self.flow.set_progress(3.1 / duration, elapsed=3.1)
                self.flow.fail("缺少封面图片，已停止生成预览", timestamp=self._stamp(self._offset + 3.1))
                self.detail.setText("模拟任务中止。取消勾选「下次模拟失败」后可以重试。")
                break
            if self._seconds < duration:
                self._present()
                return
            self._seconds -= duration
            self._offset += duration
            if i == len(_STEPS) - 1:
                self.flow.advance(elapsed=duration, message="全部步骤完成", timestamp=self._stamp(self._offset))
                self.detail.setText(f"模拟任务已完成，总用时 {self._offset:.1f} 秒。")
                break
            self.flow.advance(elapsed=duration)
        self._timer.stop()
        self.pause_button.setEnabled(False)
        self.progress.setEnabled(False)

    def restart(self):
        self._seconds = self._offset = 0.0
        self._will_fail = self.failed.isChecked()
        self.flow.reset()
        self.flow.set_step(0)
        self._present()
        self.pause_button.setEnabled(True)
        self.progress.setEnabled(True)
        self.set_paused(False)

    def _toggle(self):
        self.set_paused(not self._paused)

    def set_paused(self, paused):
        self._paused = bool(paused)
        self.flow.set_paused(paused)
        self.pause_button.setText("继续" if paused else "暂停")
        self._sync_timer()

    def _sync_timer(self):
        if self._active and not self._paused and self.flow.status() == "running":
            self._elapsed.start()
            self._timer.start()
        else:
            self._timer.stop()

    def _restore(self):
        self._active = True
        self._sync_timer()

    def _suspend(self):
        self._active = False
        self._timer.stop()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if self._activity.attach():
            self._restore()

    def hideEvent(self, event):  # noqa: N802
        activity = getattr(self, "_activity", None)
        if activity is not None and isValid(activity):
            if not self.isVisible():
                activity.detach()
            self._suspend()
        super().hideEvent(event)


def create_page():
    return make_page(
        "DotFlow 点阵任务流",
        "等宽列表保留最近 3 个已完成步骤，可展开回看。横向时间线可查看整个流程。进度和日志均由本页模拟。",
        [_Preview()],
    )
