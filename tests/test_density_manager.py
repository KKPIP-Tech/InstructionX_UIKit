# -*- coding: utf-8 -*-
"""统一 Compact、Standard、Touch 密度契约测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import DENSITY_PROFILES, DensityManager
from InstructionX_UIKit.components import Button, DataGrid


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
    QApplication.instance() or QApplication([])

    def profiles_and_widget_tree() -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        button = Button("动作")
        grid = DataGrid()
        layout.addWidget(button)
        layout.addWidget(grid)
        manager = DensityManager(root)
        changes: list[str] = []
        manager.density_changed.connect(changes.append)
        manager.set_density("compact")
        assert manager.density == "compact"
        assert manager.spec == DENSITY_PROFILES["compact"]
        assert button.property("density") == "compact"
        assert button.size_name() == "sm"
        assert grid.verticalHeader().defaultSectionSize() == 22
        manager.set_density("touch")
        assert manager.density == "touch"
        assert button.size_name() == "lg"
        assert button.minimumHeight() >= 44
        assert grid.verticalHeader().defaultSectionSize() == 44
        manager.set_density("standard")
        assert button.size_name() == "md"
        assert changes == ["compact", "touch", "standard"]
        manager.apply("touch")
        assert manager.density == "touch"
        assert changes == ["compact", "touch", "standard", "touch"]
        manager.apply()
        assert manager.density == "touch"
        root.close()

    def invalid_root_and_density() -> None:
        try:
            DensityManager(object())
        except TypeError:
            pass
        else:
            raise AssertionError("非法根控件未被拒绝")
        root = QWidget()
        manager = DensityManager(root)
        for value in ("", "desktop", None):
            try:
                manager.set_density(value)
            except ValueError:
                pass
            else:
                raise AssertionError(f"非法密度未被拒绝: {value!r}")
        root.close()

    check("密度档位和 QWidget 树应用", profiles_and_widget_tree)
    check("密度管理器参数校验", invalid_root_and_density)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
