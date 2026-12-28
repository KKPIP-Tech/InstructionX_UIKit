# -*- coding: utf-8 -*-
"""从仓库根目录单独打开一个图表工作台。"""

import argparse
import sys

from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.theme import ThemeManager
from ..brand import window_icon
from .window import LabWindow, SCENES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", choices=tuple(SCENES), nargs="?", default="monitor")
    parser.add_argument("--dark", action="store_true")
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setWindowIcon(window_icon())
    ThemeManager.instance().apply(app)
    if args.dark:
        ThemeManager.instance().set_mode("dark")
    window = LabWindow(args.scene)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
