# -*- coding: utf-8 -*-
"""FloatingPanel 屏幕可用区域恢复测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import FloatingPanel


_FAILURES: list[str] = []


def check(name: str, callback) -> None:
    try:
        callback()
    except Exception as exc:
        _FAILURES.append(name)
        print(f"[失败] {name}: {exc}")
    else:
        print(f"[通过] {name}")


def main() -> int:
    app = QApplication.instance() or QApplication([])

    def geometry_stays_inside_screen() -> None:
        panel = FloatingPanel()
        screen = app.primaryScreen()
        assert screen is not None
        available = screen.availableGeometry()
        assert panel.restore_geometry((available.right() + 200, available.bottom() + 200, 2000, 2000))
        x, y, width, height = panel.geometry_state()
        assert available.left() <= x <= available.right()
        assert available.top() <= y <= available.bottom()
        assert width <= available.width()
        assert height <= available.height()
        panel.close()

    def invalid_geometry_stays_rejected() -> None:
        panel = FloatingPanel()
        assert not panel.restore_geometry((1, 2, 0, 100))
        assert not panel.restore_geometry((1, 2, 100))
        panel.close()

    check("浮动面板几何限制在屏幕可用区域", geometry_stays_inside_screen)
    check("非法浮动面板几何仍被拒绝", invalid_geometry_stays_rejected)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
