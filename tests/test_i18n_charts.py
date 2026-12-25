# -*- coding: utf-8 -*-
"""图表的日历标签与统计标线可按实例定制，不影响 option 和宿主数据。"""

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


from PySide6.QtCore import QPointF
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.charts.canvas_blocks import CanvasFunnelView
from InstructionX_UIKit.charts.canvas_hierarchy import CanvasPieView
from InstructionX_UIKit.charts.canvas_components import build_tooltip_scene
from InstructionX_UIKit.charts.canvas_static import build_static_scene
from InstructionX_UIKit.charts.canvas_visuals import build_component_scene


def words(scene):
    return {command[1] for command in scene.commands if command[0] == "text"}


def check_composed_labels(chart):
    chart.set_option({
        "dataZoom": {"type": "slider", "start": 10, "end": 80}, "tooltip": {"show": True},
        "animation": False, "series": [{"type": "line", "data": [1, 2, 3]}],
    })
    chart._layout_all()
    chart.tooltip.show_at(QPointF(30, 30), [(None, "数值", "5")])
    initial = build_tooltip_scene(chart)
    assert words(initial) == {"数值: 5"}
    set_translations({"chart.tooltip_item": "{value} ({name})",
                      "chart.zoom_start": "From {value:.0f}", "chart.zoom_end": "To {value:.0f}",
                      "chart.percent": "{value} pct", "chart.pie_label": "{percent}: {name}",
                      "chart.funnel_share": "{value}/{percent}"}, root=chart)
    updated = build_tooltip_scene(chart)
    assert initial.key != updated.key and words(updated) == {"5 (数值)"}
    chart._layout_all()
    assert words(build_component_scene(chart)) == {"From 10", "To 80"}
    for kind, view, expected in (
        ("pie", CanvasPieView, {"25 pct: A", "75 pct: B"}),
        ("funnel", CanvasFunnelView, {"1/25 pct", "3/75 pct"}),
    ):
        chart.set_option({"animation": False, "series": [{
            "type": kind, "data": [{"name": "A", "value": 1}, {"name": "B", "value": 3}],
            "label": {"show": True, "position": "outside"},
        }]})
        chart._layout_all()
        renderer = chart.series_renderers[0]
        model = view(renderer, chart.coord_for(renderer))
        model.set_geometry(renderer, 1.0)
        assert expected <= words(model._scene)
        assert not chart.grab().isNull()


def main():
    from InstructionX_UIKit.charts.line_primitive import LinePrimitiveView
    primitive = LinePrimitiveView(software=True)
    set_translations({"chart.software": "CPU"}, root=primitive)
    assert primitive.render_stats()["fallback_reason"] == "CPU"
    delete(primitive)
    chart = ChartWidget()
    chart.resize(920, 340)
    chart.set_option({
        "calendar": {"year": 2026, "cellSize": "auto"}, "animation": False,
        "series": [{"name": "宿主", "type": "heatmap", "coordinateSystem": "calendar",
                    "data": [["2026-01-10", 5]]}],
    })
    initial = build_static_scene(chart)
    assert {"周一", "周三", "周五", "1月", "12月", "宿主"} <= words(initial)
    version = chart._opt_version
    renderer = chart.series_renderers[0]
    set_translations({"chart.monday": "Lundi", "chart.friday": "", "chart.month_1": "Janvier"},
                     root=chart)
    updated = build_static_scene(chart)
    assert updated.key != initial.key
    assert {"Lundi", "周三", "Janvier", "宿主"} <= words(updated)
    assert not {"周一", "周五", "1月"} & words(updated)
    assert chart._opt_version == version and chart.series_renderers[0] is renderer
    set_language("en", root=chart)
    assert {"Lundi", "Wed", "Janvier", "Dec"} <= words(build_static_scene(chart))
    assert not chart.grab().isNull()

    chart.set_option({"animation": False, "series": [{
        "name": "外部", "type": "line", "data": [1, 3, 2],
        "markLine": {"data": [{"type": "average"}, {"type": "max", "name": "指定"},
                              {"type": "min", "name": ""}]},
    }]})
    chart._layout_all()
    assert {"Average 2", "指定 3", "1"} <= words(build_component_scene(chart))
    set_translations({"chart.average": "Mean", "chart.mark_label": "{value}/{name}"}, root=chart)
    chart._layout_all()
    assert {"2/Mean", "3/指定", "1"} <= words(build_component_scene(chart))
    assert chart.series_renderers[0].name == "外部"
    check_composed_labels(chart)
    delete(chart)
    print("通过：日历、标线与图表缓存更新")


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        main()
