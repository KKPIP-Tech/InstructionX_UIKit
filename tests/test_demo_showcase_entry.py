# -*- coding: utf-8 -*-
"""独立 Showcase Workbench 入口回归。"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

from demo.showcase_main import ShowcaseWorkbench


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    window = ShowcaseWorkbench()
    window.show()
    app.processEvents()
    assert window.windowTitle() == "UIKit Showcase Workbench"
    assert window.workspace.tab_workspace.tab_ids == (
        "overview", "data", "chart", "graph", "editor"
    )
    assert window.dock_manager.panel_ids == (
        "showcase.navigator", "showcase.inspector", "showcase.tasks"
    )
    window.close()
    window.deleteLater()
    app.processEvents()
    print("[通过] Showcase 可独立创建、显示和关闭")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
