# -*- coding: utf-8 -*-
"""按示例导出可独立运行的模拟输入。仅提取本仓库的函数源码，不执行代码文本。"""

from ast import Attribute, Compare, Constant, Eq, If, In, Name, Tuple, parse, walk
from inspect import getsource, isfunction
from textwrap import indent
from time import monotonic

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from InstructionX_UIKit.components import Button, SegmentedControl
from InstructionX_UIKit.theme import T

from . import motion, preview


class LiveExample(QWidget):
    """独立的演示时钟。接入设备时可将发布函数直接连接到自己的数据源。"""

    def __init__(self, view, build, interval, publish, *, animate_flow=False, history=False):
        super().__init__()
        self.history = history
        self.animate_flow = animate_flow
        self.view, self.build, self.publish = view, build, publish
        self.seconds = 0.
        self.playing = bool(T("duration.fast"))
        self.timer = QTimer(self, interval=interval, timerType=Qt.PreciseTimer)
        self.timer.timeout.connect(self.refresh)
        self.play = Button(parent=self)
        self.play.clicked.connect(self.toggle)
        replay = Button("重播", variant="text", parent=self)
        replay.clicked.connect(self.rewind)
        self.rate = SegmentedControl(("0.5×", "1×", "2×"), current=1, parent=self)
        self.rate.setAccessibleName("模拟速度")
        row = QHBoxLayout()
        for button in (self.play, replay, self.rate):
            row.addWidget(button)
        row.addStretch()
        body = QVBoxLayout(self)
        body.addLayout(row)
        self.resize(max(520, view.width()+32), view.height()+80)
        body.addWidget(view, 1)
        if history:
            self.rate.setAccessibleName("历史回放速度")
        self.sync()

    def toggle(self):
        self.playing = not self.playing
        self.sync()

    def rewind(self):
        self.seconds = 0.
        self.playing = True
        self.sync()
        self.refresh()

    def sync(self):
        if self.history:
            self.play.setText("暂停历史回放" if self.playing else "继续历史回放")
        else:
            self.play.setText("暂停模拟" if self.playing else "继续模拟")
        self.stamp = monotonic()
        active = self.playing and self.isVisible() and not self.isMinimized()
        if self.animate_flow:
            self.view.set_reduced_motion(not active)
        if active:
            self.timer.start()
        else:
            self.timer.stop()

    def refresh(self):
        now = monotonic()
        self.seconds += (now-self.stamp)*(.5, 1., 2.)[self.rate.current()]
        self.stamp = now
        packet = self.build(self.seconds)
        if packet is not None:
            self.publish(packet)

    def showEvent(self, event):
        super().showEvent(event)
        self.sync()

    def hideEvent(self, event):
        self.timer.stop()
        if self.animate_flow:
            self.view.set_reduced_motion(True)
        super().hideEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            self.sync()


def _matches(condition, code):
    """只展开顶层以编号分派的分支，保留其内部所有的数值与状态判断。"""
    if (isinstance(condition, Compare) and isinstance(condition.left, Name)
            and condition.left.id == "code" and len(condition.ops) == 1):
        choices = condition.comparators[0]
        if isinstance(condition.ops[0], Eq) and isinstance(choices, Constant):
            return code == choices.value
        if (isinstance(condition.ops[0], In) and isinstance(choices, Tuple)
                and all(isinstance(item, Constant) for item in choices.elts)):
            return code in {item.value for item in choices.elts}
    return None


def _branch(function, code):
    source = getsource(function).rstrip()
    if not code:
        return source
    lines = source.splitlines()
    for item in parse(source).body[0].body:
        if isinstance(item, If) and not item.orelse:
            selected = _matches(item.test, code)
            if selected:
                # 编号判断成立，直接使用对应函数体。删除之后的其他分支。
                return "\n".join(line for line in lines[:item.lineno-1] if line is not None) + "\n" + "\n".join(
                    line[4:] for line in lines[item.lineno:item.end_lineno])
            if selected is False:
                lines[item.lineno-1:item.end_lineno] = [None]*(item.end_lineno-item.lineno+1)
    return source


def _functions(function, code=None):
    """根据实际引用收集同包的纯输入函数，递归函数及共享辅助函数只写一次。"""
    added = set()
    sources = []

    def include(fn, key=None):
        if fn in added:
            return
        added.add(fn)
        source = _branch(fn, key)
        for node in walk(parse(source)):
            if isinstance(node, Name):
                value = fn.__globals__.get(node.id)
                if isfunction(value) and value.__module__.startswith("demo.instruments."):
                    include(value)
        sources.append(source)

    include(function, code)
    return sources


def _imports(body):
    symbols = {node.id for node in walk(parse(body)) if isinstance(node, Name)}
    imports = ["from time import monotonic"]
    if "np" in symbols:
        imports.append("import numpy as np")
    for module, names in (
        ("dataclasses", "replace"), ("datetime", "timedelta"),
        ("math", "atan2 cos degrees hypot pi radians sin"),
        ("PySide6.QtCore", "QEvent QPointF QRectF Qt QTimer"),
        ("PySide6.QtGui", "QColor QConicalGradient QPainter QPen QPolygonF"),
        ("PySide6.QtWidgets", "QHBoxLayout QVBoxLayout QWidget"),
        ("InstructionX_UIKit._draw", "arc_points"),
        ("InstructionX_UIKit._instruments.geo", "destination east_north"),
        ("InstructionX_UIKit.components", "Button DataMap EchoFrame Reading SegmentedControl"),
        ("InstructionX_UIKit.theme", "T"),
    ):
        if needed := [name for name in names.split() if name in symbols]:
            imports.append("from "+module+" import "+", ".join(needed))
    return "\n".join(imports)


def _input_port(factory):
    for node in walk(factory):
        if (isinstance(node, Attribute) and isinstance(node.value, Name) and node.value.id == "view"
                and node.attr in ("set_frame", "set_data", "set_targets", "set_view_state", "set_echo_frame")):
            return node.attr[4:]
    raise ValueError(factory.name)


def live_source(factory):
    """提取手册中的输入和对应端口，基础用法保持简洁。"""
    from . import live_layers, overlays, scans, sweep

    code = preview.codes()[factory.name]
    shared = []
    setup = []
    if code in overlays.MOUNTS:
        if not any(_matches(node.test, code) for node in parse(getsource(live_layers.instrument_driver)).body[0].body
                   if isinstance(node, If)):
            return ""
        shared += _functions(live_layers.instrument_driver, code)
        setup.append(f'build, interval, publish = instrument_driver("{code}", view, view.layers()[-1])')
    else:
        spec = motion.driver_for(code)
        if spec is None:
            return ""
        driver, interval, by_code = spec
        name = driver.__name__
        port = _input_port(factory)
        key = code if by_code and code not in ("B11", "B12") else None
        shared += _functions(driver, key)
        if code in ("R01", "R02"):
            radar = scans.weather if code == "R01" else scans.marine
            shared += [getsource(radar), getsource(sweep.Sweep)]
            setup.append(f"view.set_echo_frame({radar.__name__}())")
        if code == "R06":
            setup.append('base = view.targets()["TCAS"]')
        else:
            setup.append(f"base = view.{port}()")
        if interval is None:
            setup.append(f'build, interval = {name}("{code}", base)')
        else:
            setup.append(f"interval = {interval}")
            args = f'"{code}", base' if by_code else "base"
            if code in ("R01", "R02"):
                setup.append(f"build = {name}(base)")
            elif code in ("M04", "B13"):
                shared.append(f"def simulation(code, base):\n    return (lambda t: {name}({args}, t)), {interval}")
                adapter = preview._steering if code == "M04" else preview._vehicle_input
                shared.append(getsource(adapter).strip())
                setup.append(f'build = {adapter.__name__}(view, simulation("{code}", base)[0])')
            else:
                setup.append(f"\ndef build(t):\n    return {name}({args}, t)\n")
        if code in ("R01", "R02"):
            setup += ["sweep = Sweep(view)", "", "def publish(packet):"]
            if code == "R01":
                setup += ['    view.set_slice("horizontal", packet[0])', '    view.set_slice("vertical", packet[1])']
            else:
                setup.append("    view.set_echo_frame(packet)")
            setup += ["    sweep.advance(window.seconds)", ""]
        else:
            setup.append(f"publish = view.set_{port}")
        if code != "M30":
            setup += ['if hasattr(view, "set_reduced_motion"):', "    view.set_reduced_motion(True)"]
    shared.append(getsource(LiveExample).rstrip())
    extra = {"M30": ", animate_flow=True", "R10": ", history=True"}.get(code, "")
    setup.append(f"window = LiveExample(view, build, interval, publish{extra})")
    if code == "R10":
        setup += ["layer = view.layers()[-1]", "",
                  "def inspect_time():",
                  "    window.seconds = 2.*layer.product_times().index(layer.selected_time())",
                  "    window.playing = False",
                  "    window.sync()", "",
                  "layer.product_selected.connect(inspect_time)"]
    setup.append("return window")
    shared.append("def run_example(view):\n"+indent("\n".join(setup), "    "))
    body = "\n\n\n".join(shared)
    return "# 连续输入由本示例模拟，不能用于导航。\n"+_imports(body)+"\n\n\n"+body
