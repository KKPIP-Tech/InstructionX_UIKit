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
    parser.add_argument("scene", choices=(*SCENES,"atlas"), nargs="?", default="monitor")
    parser.add_argument("--entry",default=None,help="图鉴的编号或英文标识")
    parser.add_argument("--dark", action="store_true")
    args = parser.parse_args()
    if args.entry and args.scene!="atlas":
        parser.error("--entry 仅用于 atlas 图鉴")
    if args.scene=="atlas":
        from .atlas.catalog import resolve
        from .atlas.window import AtlasWindow
        try:
            entry = resolve(args.entry or "rangeArea")
        except KeyError:
            parser.error("图鉴编号或标识不存在")
    app = QApplication(sys.argv[:1])
    app.setWindowIcon(window_icon())
    ThemeManager.instance().apply(app)
    if args.dark:
        ThemeManager.instance().set_mode("dark")
    window = AtlasWindow(entry) if args.scene=="atlas" else LabWindow(args.scene)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
