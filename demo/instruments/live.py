# -*- coding: utf-8 -*-
"""手册可见期间的模拟时钟和交互栏。每次只投递当前时刻，不补发积压帧。"""

from time import monotonic

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QScrollArea, QWidget
from shiboken6 import isValid

from InstructionX_UIKit import get_icon
from InstructionX_UIKit._viewport_activity import ViewportActivity
from InstructionX_UIKit.components import Button, SegmentedControl
from InstructionX_UIKit.theme import T, ThemeManager, set_font, set_property

from ..pages.common import flow_row
from .motion import simulation


class LiveBar(QWidget):
    """控制单个示例。明确区分用户暂停、临时不可见与手动接管。"""

    started = Signal()
    stopped = Signal()
    sampled = Signal()

    @classmethod
    def create(cls, parent, view, code, base, publish):
        model = simulation(code, base)
        if model is None:
            return None
        build, interval = model
        bar = cls(parent, view, build, interval, publish)
        if code == "M30":
            bar._flow = True
        return bar

    def __init__(self, parent, view, build, interval, publish, *, history=False):
        super().__init__(parent)
        self._history = history
        self.view = view
        self._build, self._publish = build, publish
        self._timer = QTimer(self, interval=interval, timerType=Qt.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self._activity = ViewportActivity(self)
        self._area = None
        self._editor = None
        self._stamp = 0.
        self._last_second = -1
        self._flow = False
        self._sample_at = 0.
        self.seconds = 0.
        self.running = bool(T("duration.fast"))
        self.manual = False
        self._first = True
        self._measure = hasattr(view, "is_frozen")
        set_property(self, "role", "plain")
        self.toggle = Button(parent=self)
        self.toggle.clicked.connect(self._toggle)
        self.restart = Button("重播", variant="text", parent=self)
        self.restart.clicked.connect(self.rewind)
        self.restart.setToolTip("从头运行模拟")
        self.rate = SegmentedControl(("0.5×", "1×", "2×"), current=1, parent=self)
        self.rate.setAccessibleName("实时模拟速度")
        self.status = QLabel(self)
        set_font(self.status, "sm", "medium")
        set_property(self.status, "role", "secondary")
        self.status.setMinimumWidth(self.status.fontMetrics().horizontalAdvance("实时模拟   00:00:00"))
        for button in (self.toggle, self.restart):
            button.setIconSize(QSize(16, 16))
        self.status.setFixedHeight(self.rate.height())
        self.toggle.setMinimumWidth(self.toggle.fontMetrics().horizontalAdvance("启动模拟")+T("space.12"))
        body = QHBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.addWidget(flow_row(self.toggle, self.restart, self.rate, self.status))
        ThemeManager.instance().theme_changed.connect(self._icons)
        if history:
            self.rate.setAccessibleName("历史回放速度")
            self.restart.setToolTip("回到首个历史时次")
            view.layers()[-1].product_selected.connect(self._selected_product)
        self._sync()

    def _selected_product(self):
        layer = self.view.layers()[-1]
        self.seconds = 2.*layer.product_times().index(layer.selected_time())
        self.pause()
        self._time()

    def _icons(self):
        color = T("color.primary")
        self.toggle.setIcon(get_icon("pause" if self.running else "play", size=16, color=color))
        self.restart.setIcon(get_icon("restart", size=16, color=color))

    def _sync(self):
        self._icons()
        if self._history:
            self.toggle.setText("暂停回放" if self.running else "继续回放")
        else:
            self.toggle.setText("暂停模拟" if self.running else ("启动模拟" if self.manual else "继续模拟"))
        self._last_second = -1
        self._time()
        if not self.manual:
            self._sample_at = self.seconds
            self.sampled.emit()

    def _time(self):
        whole = int(self.seconds)
        if whole == self._last_second:
            return
        self._last_second = whole
        if self.manual:
            self.status.setText("模拟已停止")
            return
        state = ("历史回放" if self._history else "实时模拟") if self.running else "已暂停"
        self.status.setText(f"{state}   {whole//60:02d}:{whole%60:02d}")

    def _toggle(self):
        if self.running:
            self.pause()
        elif self.manual:
            self.rewind()
        else:
            self.running = True
            self._sync()
            self._restore()

    def rewind(self):
        self._suspend()
        self.running, self.manual = True, False
        self.seconds = 0.
        self._first = True
        self._send()
        self._sync()
        self._restore()

    def pause(self, manual=False):
        if not self.running and self.manual == manual:
            return
        self._suspend()
        self.running, self.manual = False, manual
        self._sync()
        self.stopped.emit()

    def release(self):
        """样本回放或输入控件接管，恢复时须从一条新的模拟流开始。"""
        self.pause(manual=True)
        self._restore()

    def replace_sample(self, code, base, *, run):
        """等待异步示例载具切换完成后再更新输入源，保留用户暂停选择。"""
        self._suspend()
        self._build, interval = simulation(code, base)
        self._timer.setInterval(interval)
        self._first = True
        self.manual = False
        self.seconds = 0.
        self.running = run
        self.setEnabled(True)
        self._sync()
        self._restore()

    def watch_editor(self, editor):
        self._editor = editor
        editor.installEventFilter(self)

    def _send(self):
        if self._first:
            self._first = False
            self.started.emit()
        packet = self._build(self.seconds)
        if packet is not None:
            self._publish(packet)

    def _tick(self):
        if not self.running or not self._visible():
            self._suspend()
            return
        now = monotonic()
        self.seconds += (now-self._stamp)*(.5, 1., 2.)[self.rate.current()]
        self._stamp = now
        self._send()
        self._time()
        if self.seconds-self._sample_at >= .2:
            self._sample_at = self.seconds
            self.sampled.emit()

    def _visible(self):
        if not self.isVisible() or self.window().isMinimized() or not self.view.isVisible():
            return False
        if self._area is None:
            return True
        port = self._area.viewport()
        return port.rect().intersects(QRect(self.view.mapTo(port, QPoint()), self.view.size()))

    def _restore(self):
        visible = self._visible()
        if self._flow and visible:
            # 场景接管后，仍需以手动给出的真实流向展示箭头。只有暂停模拟才冻结箭头。
            self.view.set_reduced_motion(not (self.running or self.manual))
        if self.running and visible:
            if not self._timer.isActive():
                self._stamp = monotonic()
                self._timer.start()
        elif visible:
            self._timer.stop()
        else:
            self._suspend()

    def _suspend(self):
        self._timer.stop()
        if self._flow and isValid(self.view):
            self.view.set_reduced_motion(True)

    def showEvent(self, event):
        super().showEvent(event)
        self.view.installEventFilter(self)
        parent = self.parentWidget()
        while parent is not None and not isinstance(parent, QScrollArea):
            parent = parent.parentWidget()
        self._area = parent
        if parent is not None:
            # 滚动时内容移动，仪表本身仍然是 visible。
            parent.widget().installEventFilter(self)
            parent.viewport().installEventFilter(self)
        if self._activity.attach():
            self._restore()

    def hideEvent(self, event):
        if (timer := getattr(self, "_timer", None)) is not None and isValid(timer):
            self._suspend()
            self._activity.detach()
            if isValid(self.view):
                self.view.removeEventFilter(self)
            if self._area is not None and isValid(self._area):
                for obj in (self._area.widget(), self._area.viewport()):
                    if obj is not None:
                        obj.removeEventFilter(self)
            self._area = None
        super().hideEvent(event)

    def eventFilter(self, obj, event):
        if obj is getattr(self, "view", None) and self._measure and self.running:
            if (event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton
                    or event.type() == QEvent.KeyPress and event.key() in
                    (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down, Qt.Key_Return, Qt.Key_Enter)):
                # 选取采样点后保留对应时间窗。空格仍演示控件冻结与最新帧分离。
                if not obj.is_frozen():
                    self.pause()
        if obj is getattr(self, "_editor", None) and event.type() == QEvent.FocusIn:
            if self.running and event.reason() in (Qt.MouseFocusReason, Qt.TabFocusReason, Qt.BacktabFocusReason):
                self.pause()
        if event.type() in (QEvent.Show, QEvent.Hide, QEvent.Move, QEvent.Resize):
            if getattr(self, "_timer", None) is not None and isValid(self._timer) and isValid(self.view):
                self._restore()
        return False
