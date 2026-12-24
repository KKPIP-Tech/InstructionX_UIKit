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


from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.charts.canvas_static import build_static_scene
from InstructionX_UIKit.charts.canvas_visuals import build_component_scene


def words(scene):
    return {command[1] for command in scene.commands if command[0] == "text"}


def main():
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
    delete(chart)
    print("通过：日历、标线与图表缓存更新")


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        main()
