# -*- coding: utf-8 -*-
"""逐段运行中英文空间视图接入代码，核对链接与数据交付。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


import re
from time import monotonic_ns
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.spatial import Pose, BlockInfo, CloudBlock


def exercise(path, app):
    src = path.read_text(encoding="utf-8")
    for ref in re.findall(r'\]\(([^)]+)\)', src):
        if "://" not in ref:
            assert (path.parent/ref.split("#")[0]).exists(), ref
    blocks = re.findall(r'```python\n(.*?)\n```', src, flags=re.S)
    assert len(blocks) >= 3
    scope = {}
    for code in blocks:
        exec(compile(code, str(path), "exec"), scope)
    view = scope["make_view"](None, [[1, 2, 3], [2, 3, 4]], "map", "1")
    view.show()
    app.processEvents()
    box = scope["connect_stream"](view, 200_000_000, 300_000_000)
    now = monotonic_ns()
    assert scope["publish"](box, "map", "1", 1, 1, now, Pose(), now, (), None)
    view.drain_inbox()
    assert view.pose is not None
    pending = []

    def cancel(requests):
        pending[:] = [q for q in pending if q not in requests]

    scope["page"](view, [BlockInfo("b", ((0, 0, 0), (3, 4, 5)), 1)], 1, pending.extend, cancel)
    app.processEvents()
    assert scope["deliver"](view, pending[0], CloudBlock.from_xyz("b", [(2, 2, 2)])) == 1
    view.close()
    view.deleteLater()
    return blocks


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    docs = Path(__file__).resolve().parents[1]/"docs"
    assert exercise(docs/"SpatialView.md", app) == exercise(docs/"SpatialView.en.md", app)
    print("[通过] 两份接入指南的示例、链接、动态收件箱与分页交付")
