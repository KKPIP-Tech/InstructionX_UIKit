# -*- coding: utf-8 -*-
"""窗口脚本的边角、中心、跨屏坐标和释放落点统计。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QRect
from tests.perf.spatial_windows import CASES, SIDES, CORNERS, geometry
from tests.perf.spatial_freshness import responsiveness


def main():
    main = QRect(0, 0, 2560, 1440)
    other = QRect(-1440, 0, 1152, 2048)
    for action in CASES:
        shapes = [geometry(action, t/20, main, other) for t in range(81)]
        assert all(r.width() > 0 and r.height() > 0 for r in shapes)
        assert shapes[0] == shapes[-1]
        if action != "cross":
            assert all(main.contains(r) for r in shapes)
        else:
            assert main.contains(shapes[0]) and other.contains(shapes[40])
        if action in SIDES+CORNERS:
            assert shapes[0] == main
            for edge in SIDES:
                changes = len({getattr(r, edge)() for r in shapes})
                assert (changes > 1) == (edge in action)
        if action == "shape":
            assert len({r.width()/r.height() for r in shapes}) > 10
    events = [dict(input_ns=10, scope=(1,), camera_revision=1), dict(input_ns=20, scope=(1,), camera_revision=2)]
    frame = dict(display_ns=25, scope=(1,), camera_revision=2)
    report = responsiveness(events, [frame], 0, 23)
    assert report["outcomes"] == {"exact": 1, "covered_by_later_revision": 1}
    assert responsiveness(events[1:], [dict(frame, scope=(2,))], 0, 23)["outcomes"] == {"unseen": 1}
    print("[通过] 四边四角锚定、形状、跨屏有效负坐标和释放修订")


if __name__ == "__main__":
    main()
