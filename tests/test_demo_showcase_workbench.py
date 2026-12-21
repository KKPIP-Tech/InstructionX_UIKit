# -*- coding: utf-8 -*-
"""UIKit Showcase Workbench Demo 集成回归。"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QApplication, QComboBox

from InstructionX_UIKit.blueprint import BlueprintCanvas
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.code_editor import CodeEditor, DiffEditor
from InstructionX_UIKit.components import DataGrid, PropertyGrid
from InstructionX_UIKit.theme import ThemeManager
from demo.pages.showcase_workbench import ShowcaseWorkbench, create_page


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    print(f"  [通过] {name}")


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    manager = ThemeManager.instance()
    manager.set_mode("dark")
    page = create_page()
    app.processEvents()
    workbench = page.findChild(ShowcaseWorkbench)
    check("Demo 页面创建 ShowcaseWorkbench", workbench is not None)
    density = page.findChild(QComboBox, "showcase-density")
    check("Showcase 提供 Compact、Standard、Touch 密度切换", density is not None
          and [density.itemData(i) for i in range(density.count())]
          == ["compact", "standard", "touch"])
    if density is not None and workbench is not None:
        density.setCurrentIndex(0)
        app.processEvents()
        check("Showcase 可以切换 Compact 密度",
              workbench._density_manager.density == "compact")
        density.setCurrentIndex(2)
        app.processEvents()
        check("Showcase 可以切换 Touch 密度",
              workbench._density_manager.density == "touch")
        density.setCurrentIndex(1)
        app.processEvents()
    theme = page.findChild(QComboBox, "showcase-theme")
    check("Showcase 提供亮色、暗色和系统主题切换", theme is not None
          and [theme.itemData(i) for i in range(theme.count())]
          == ["light", "dark", "system"])
    if theme is not None:
        check("工作台创建时采用外部的暗色主题", theme.currentData() == "dark")
        changes = QSignalSpy(manager.theme_changed)
        manager.set_mode("light")
        check("外部换肤同步下拉框且不会重复应用", theme.currentData() == "light"
              and changes.count() == 1)
        theme.setCurrentIndex(1)
        app.processEvents()
        check("Showcase 可以切换暗色主题", ThemeManager.instance().mode == "dark")
        theme.setCurrentIndex(0)
        app.processEvents()
        check("Showcase 可以恢复亮色主题", ThemeManager.instance().mode == "light")
        theme.setCurrentIndex(2)
        app.processEvents()
        check("Showcase 可以跟随系统主题",
              theme.currentData() == "system" and changes.count() == 4
              and ThemeManager.instance().mode == "system"
              and ThemeManager.instance().effective_mode in ("light", "dark"))
        theme.setCurrentIndex(0)
        app.processEvents()
    check(
        "工作台标签包含概览、数据、图表、蓝图和编辑器",
        workbench.workspace.tab_workspace.tab_ids
        == ("overview", "data", "chart", "graph", "editor"),
    )
    check(
        "工作台包含导航、属性和任务三个 Dock",
        workbench.dock_manager.panel_ids
        == (
            "showcase.navigator",
            "showcase.inspector",
            "showcase.tasks",
        ),
    )
    properties = page.findChild(PropertyGrid, "showcase-property-grid")
    check("Demo 属性 Dock 使用 Demo 提供的 PropertyGrid 数据",
          properties is not None and properties.value("sample_rows") == 6)
    check("Demo 属性 Dock 展示多类型编辑器",
          properties is not None
          and properties.value("format").value == "JSON"
          and properties.value("release_date").isoformat() == "2026-12-18"
          and properties.value("accent").isValid()
          and properties.value("metadata")["source"] == "Demo")

    grid = page.findChild(DataGrid, "showcase-data-grid")
    check("Demo DataGrid 使用 Demo 自己提供的六行数据", grid is not None
          and grid.model().rowCount() == 6)

    chart = page.findChild(ChartWidget, "showcase-chart")
    check("Demo 图表提供一条延迟序列", chart is not None
          and len(chart.option().get("series", ())) == 1)
    throughput = page.findChild(ChartWidget, "showcase-chart-throughput")
    check("Demo 图表页包含第二个吞吐序列", throughput is not None
          and len(throughput.option().get("series", ())) == 1)
    paint_host = getattr(chart, "_showcase_paint_host", None)
    paint_registry = getattr(chart, "_showcase_paint_registry", None)
    check(
        "Demo 图表接入非 QWidget 绘制贡献图层",
        paint_host is not None
        and paint_registry is not None
        and paint_registry.paint_ids == ("demo-threshold",),
    )
    paint_errors = []
    if paint_host is not None:
        paint_host.paint_error.connect(
            lambda paint_id, message: paint_errors.append((paint_id, message))
        )
        page.show()
        app.processEvents()
        paint_host.overlay.grab()
        app.processEvents()
    check("Demo 绘制贡献回调无异常", not paint_errors)

    canvas = page.findChild(BlueprintCanvas, "showcase-blueprint")
    check("Demo 蓝图包含四个节点和三条连线", canvas is not None
          and len(canvas.graph.nodes()) == 4
          and len(canvas.graph.edges()) == 3)

    editor = page.findChild(CodeEditor, "showcase-editor")
    check("Demo 编辑器由 Demo 提供 Python 示例文本", editor is not None
          and editor.language() == "python"
          and "DataGrid" in editor.text())
    diff = page.findChild(DiffEditor, "showcase-diff-editor")
    check("Demo 编辑器页包含 Diff 示例", diff is not None and diff.hunk_count() == 1)

    workbench._save_layout()
    check("Demo 可以保存内存中的 WorkspaceLayout", workbench._layout_snapshot is not None)
    workbench._restore_layout()
    check("Demo 可以恢复内存中的 WorkspaceLayout", workbench._status.text() == "Demo 布局已恢复")

    page.deleteLater()
    app.processEvents()
    print("Showcase Workbench Demo 回归开始（offscreen）")
    print("全部检查通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
