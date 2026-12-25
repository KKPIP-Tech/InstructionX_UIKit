# -*- coding: utf-8 -*-
"""FloatingPanel 内容所有权、几何和关闭信号测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel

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

    def content_and_geometry() -> None:
        content = QLabel("内容")
        panel = FloatingPanel("属性", content)
        assert panel.content() is content
        assert panel.restore_geometry((120, 120, 480, 360))
        assert panel.geometry_state() == (120, 120, 480, 360)
        old = panel.set_content(QLabel("新内容"))
        assert old is content and old.parent() is None
        assert panel.content().text() == "新内容"
        panel.close()

    def close_signal_and_validation() -> None:
        panel = FloatingPanel()
        closed = []
        panel.closed.connect(lambda: closed.append(True))
        assert not panel.restore_geometry((1, 2, 0, 20))
        assert not panel.restore_geometry((1, 2, 20))
        panel.show_panel()
        app.processEvents()
        panel.close()
        app.processEvents()
        assert closed == [True]

    def invalid_content() -> None:
        panel = FloatingPanel()
        try:
            panel.set_content(object())
        except TypeError:
            pass
        else:
            raise AssertionError("非 QWidget 内容未被拒绝")
        panel.close()

    check("内容替换和几何恢复", content_and_geometry)
    check("关闭信号和几何校验", close_signal_and_validation)
    check("非法内容校验", invalid_content)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
