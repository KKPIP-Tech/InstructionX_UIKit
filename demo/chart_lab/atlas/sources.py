# -*- coding: utf-8 -*-
"""图鉴代码面板。展开当前示例所需的本地函数，复制结果不依赖 Demo 和外部数据。"""

from inspect import getclosurevars, getsource, isfunction
from math import isfinite
from types import CodeType, ModuleType

from .catalog import resolve
from .features import program


def _dependencies(function, *helpers):
    """保留辅助函数的实际引用名。三维示例之外的代码不会导入三维包。"""
    imports = set()
    definitions = []
    used = set()

    def visit(fn):
        if fn in used:
            return
        used.add(fn)
        refs = getclosurevars(fn).globals
        # 内部函数和生成器的全局引用也需要出现在可复制片段中。
        pending = list(fn.__code__.co_consts)
        while pending:
            part = pending.pop()
            if isinstance(part,CodeType):
                pending.extend(part.co_consts)
                for name in part.co_names:
                    if name in fn.__globals__:
                        refs.setdefault(name,fn.__globals__[name])
        for key, obj in refs.items():
            if isfunction(obj) and obj.__module__.startswith(__package__+"."):
                visit(obj)
                if key != obj.__name__:
                    definitions.append(f"{key} = {obj.__name__}")
            elif isinstance(obj, ModuleType):
                path = obj.__name__
                if path == "numpy":
                    imports.add(f"import numpy as {key}")
                else:
                    package, _, name = path.rpartition(".")
                    alias = "" if key==name else f" as {key}"
                    imports.add(f"from {package} import {name}{alias}")
            elif isinstance(obj,type):
                imports.add(f"from {obj.__module__} import {obj.__name__}")
            else:
                raise ValueError(f"示例 {fn.__name__} 缺少可导出定义 {key}")
        definitions.append(getsource(fn).rstrip())

    visit(function)
    for helper in helpers:
        visit(helper)
    return imports, definitions


def source(entry, *, runnable=False, frame=0, dark=False, preset=None, rate=60, camera=None, choice=0,
           show_navigation=None, display=None, edits=None, comparison=(), selected=(), period=0,
           brush=None, category_brush=False, view_range=None):
    """最小版生成示例输入和创建语句。独立版另带应用、主题、更新与生命周期。"""
    entry = resolve(entry)
    edits = edits or {}
    if type(frame) not in (int, float) or not isfinite(frame) or frame < 0:
        raise ValueError("演示时刻需要非负有限数值")
    if type(period) is not int or not 0 <= period < 4 or period and entry.key != "timeline":
        raise ValueError("季度需要在当前时间轴的范围内")
    if preset not in (None,"report","analysis","monitor"):
        raise ValueError("不支持的图表预设")
    if rate not in (30,60):
        raise ValueError("演示速度需要每秒 30 或 60 次")
    helpers = ()
    if comparison:
        from .details import DETAILS, _comparison, location
        build = DETAILS[entry.key][1]
        helpers = (build, _comparison, location)
    imports, definitions = _dependencies(entry.source, *helpers)
    if comparison:
        imports.add("from PySide6.QtWidgets import QWidget, QHBoxLayout")
        imports.add("from InstructionX_UIKit.charts import ChartWidget")
    if brush and category_brush:
        imports.add("from InstructionX_UIKit.charts.selection import select")
    if entry.mode=="3d":
        imports.add("from InstructionX_UIKit.charts.three import Chart3DWidget")
        create = "chart = Chart3DWidget()\nchart.set_option(option)"
    elif entry.mode=="linked":
        imports.add("from InstructionX_UIKit.charts import templates")
        ratio = program.ratio(entry, edits)
        create = f"chart = templates.linked_charts(*option, ratio={ratio!r})"
    elif entry.mode=="section":
        imports.add("from InstructionX_UIKit.charts import templates")
        create = "chart = templates.field_slice(**option)"
    else:
        imports.add("from InstructionX_UIKit.charts import ChartWidget")
        create = "chart = ChartWidget()\nchart.set_option(option)"
    if runnable:
        imports.update(("from PySide6.QtWidgets import QApplication",
                        "from PySide6.QtCore import QObject, Qt, QTimer, QEvent, Signal",
                        "from InstructionX_UIKit.theme import ThemeManager",
                        "from time import monotonic_ns"))
    parts = ["# -*- coding: utf-8 -*-\n"+f'"""{entry.title} · InstructionX UIKit"""',
             "\n".join(sorted(imports)), *definitions]
    if runnable:
        init = "app = QApplication.instance() or QApplication([])\nThemeManager.instance().apply(app)"
        if dark:
            init += '\nThemeManager.instance().set_mode("dark")'
        parts.append(init)
    initial = f"option = {program.call(entry, frame, edits)}\n" + program.assignments(edits)
    if entry.spatial and camera is not None:
        from InstructionX_UIKit.charts.three.camera import Pose
        from dataclasses import asdict
        state = asdict(Pose().changed(camera))
        if "sensitivity" in camera:
            state["sensitivity"] = float(camera["sensitivity"])
        initial += f'option.setdefault("camera", {{}}).update({state!r})\n'
    if entry.spatial and show_navigation is not None:
        initial += f'option.setdefault("viewNavigator", {{}})["show"] = {bool(show_navigation)!r}\n'
    if preset and entry.mode=="2d":
        initial += f'option["chartStyle"]["preset"] = {preset!r}\n'
    elif preset and entry.mode=="linked":
        initial += f'for config in option:\n    config["chartStyle"]["preset"] = {preset!r}\n'
    from .player import access
    settings = access(entry)
    if entry.mode=="2d":
        initial += f'option.update({settings[0]!r})\n'
    elif entry.mode=="linked":
        for i, opts in enumerate(settings):
            initial += f'option[{i}].update({opts!r})\n'
    elif entry.mode=="section":
        for name, opts in zip(("field_chart","profile_chart"),settings):
            create += f'\nchart.{name}.update_option({opts!r})'
    else:
        create += f'\nchart.setAccessibleName({entry.title!r})'
    if choice:
        from .variants import variant
        target,patch = variant(entry.key,choice)
        create += f"\nchart.update_series({target}, {patch!r})"
        if entry.key == "bar":
            create += f"\nchart.update_series(0, {patch!r})"
    if period:
        create += f'\nnext(c for c in chart.components if c.option_key == "timeline").goto({period})'
    if display:
        views = {"linked": ("chart.top", "chart.bottom"),
                 "section": ("chart.field_chart", "chart.profile_chart")}
        for view in views.get(entry.mode, ("chart",)):
            create += f"\n{view}.update_option({display!r})"
    for method, values in program.commands(edits):
        args = ", ".join(repr(v) for v in values)
        create += f"\nchart.{method}({args})"
    if view_range:
        create += f"\nchart.set_view_range({int(view_range[0])}, {int(view_range[1])})"
    if brush and "!brush" not in edits:
        spans = [tuple(float(v) for v in span) if span is not None else None for span in brush]
        if category_brush:
            create += ("\n# 拖动产生的类目区间保留列内位置。整列选择可用 chart.set_brush_range。"
                       f"\nselect(chart, {spans[0]!r}, {spans[1]!r}, origin=None, linked=True)")
        else:
            create += f"\nchart.set_brush_range({spans[0]!r}, {spans[1]!r})"
    for index in selected:
        create += f"\nchart.set_series_selected({int(index)})"
    parts.append(initial+create)
    window = "chart"
    if comparison:
        window = "pair"
        parts.append(f"""pair = QWidget()
layout = QHBoxLayout(pair)
layout.addWidget(chart, 3)
detail = ChartWidget(pair)
layout.addWidget(detail, 2)
selected = {comparison[0]!r}
phase = float({frame})


def select_item(hit):
    global selected
    if hit:
        selected = location({entry.key!r}, hit)
        _comparison(chart, detail, {build.__name__}, phase, selected, reset=True)


chart.item_clicked.connect(select_item)
_comparison(chart, detail, {build.__name__}, phase, selected, reset=True)""")
    if runnable:
        if entry.mode=="linked":
            commit = 'a, b = (cfg["series"][0]["data"] for cfg in next_option)\n    return chart.set_data(a, b, revision=number)'
        elif entry.mode=="section":
            commit = 'return chart.set_data(next_option["data"], revision=number)'
        else:
            result = "accepted = " if comparison else "return "
            commit = ('payload = {s["name"]: s["data"] for s in next_option["series"] if "data" in s}\n'
                      f'    {result}chart.submit_frame(payload, sequence=number, timestamp_ns=monotonic_ns())')
            if entry.key=="timeline":
                commit = ('period = next(c.current for c in chart.components if c.option_key == "timeline")\n'
                          '    next_option = next_option["options"][period]\n    '+commit)
        if comparison:
            commit += f"\n    return accepted and _comparison(chart, detail, {build.__name__}, phase, selected)"
        from ..cadence import PlaybackClock
        parts.append(getsource(PlaybackClock).rstrip())
        # 播放的相位可以是小数。输入流水号必须是整数，与演示时刻分别递增。
        clock = f"number = {int(frame)}"
        if not comparison:
            clock += f"\nphase = float({frame})"
        parts.extend([f"""{clock}


def advance(elapsed=1/{rate}):
    global number, phase
    if not chart.isVisible() or chart.window().isMinimized():
        return False
    number += 1
    phase += 4 * elapsed
    next_option = {program.call(entry, "phase", edits)}
    {commit}""",f"""if __name__ == "__main__":
    {window}.setWindowTitle({entry.title!r})
    {window}.resize(960, 600)
    class PreviewClock(PlaybackClock):
        def eventFilter(self, watched, event):
            if event.type() in (QEvent.Hide, QEvent.Close):
                self.stop()
            elif event.type() in (QEvent.Show, QEvent.WindowStateChange):
                if watched.isVisible() and not watched.isMinimized():
                    self.start()
                else:
                    self.stop()
            return False

    timer = PreviewClock({window}, rate={rate})
    timer.tick.connect(advance)
    {window}.installEventFilter(timer)
    {window}.show()
    app.exec()"""])
    return "\n\n\n".join(parts)+"\n"
