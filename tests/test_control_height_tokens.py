# -*- coding: utf-8 -*-
"""控件高度令牌回归。

覆盖 Pagination、ProgressBar、Spinner 对 ``layout.control.h.*`` 的读取，
确保三档默认密度和会话级令牌覆盖保持一致。
"""

import os
import sys
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_FAILURES = []


def check(name):
    """登记一项检查。"""

    def deco(fn):
        try:
            fn()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()

    return deco


def _widgets():
    """创建使用三档尺寸的组件。"""
    from InstructionX_UIKit.components.pagination import Pagination
    from InstructionX_UIKit.components.progress_bar import ProgressBar
    from InstructionX_UIKit.components.spinner import Spinner

    pagination = Pagination(total=40)
    pagination.set_size("md")
    return pagination, ProgressBar(size="md"), Spinner(size="md")


@check("默认三档控件高度来自 layout.control.h 令牌")
def _():
    from PySide6.QtWidgets import QApplication
    from InstructionX_UIKit.tokens import LIGHT, TokenState

    QApplication.instance() or QApplication([])
    state = TokenState.instance()
    state.reset_all()
    expected = {
        "sm": LIGHT["layout.control.h.sm"],
        "md": LIGHT["layout.control.h.md"],
        "lg": LIGHT["layout.control.h.lg"],
    }
    for size, height in expected.items():
        pagination, progress, spinner = _widgets()
        pagination.set_size(size)
        progress.set_size(size)
        spinner.set_size(size)
        assert pagination.sizeHint().height() == height
        assert progress.sizeHint().height() == height
        assert spinner.sizeHint().height() == height
        for widget in (pagination, progress, spinner):
            widget.deleteLater()


@check("运行时覆盖控件高度令牌后组件重新取值")
def _():
    from PySide6.QtWidgets import QApplication
    from InstructionX_UIKit.tokens import TokenState

    app = QApplication.instance() or QApplication([])
    state = TokenState.instance()
    state.reset_all()
    pagination, progress, spinner = _widgets()
    try:
        for widget in (pagination, progress, spinner):
            widget.show()
        app.processEvents()
        state.set_token("layout.control.h.md", 40)
        pagination._reload_style()
        progress.set_size("md")
        spinner.set_size("md")
        app.processEvents()
        assert pagination.sizeHint().height() == 40
        assert progress.sizeHint().height() == 40
        assert spinner.sizeHint().height() == 40
    finally:
        state.reset_all()
        for widget in (pagination, progress, spinner):
            widget.deleteLater()
        app.processEvents()


def main() -> int:
    print("控件高度令牌回归开始（offscreen）")
    print("-" * 60)
    if _FAILURES:
        print(f"共 {len(_FAILURES)} 项失败: {_FAILURES}")
        return 1
    print("全部检查通过，0 错误")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
