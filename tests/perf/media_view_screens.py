# -*- coding: utf-8 -*-
"""在两块缩放不同的显示器间移动视频窗口，验证单画面与双侧原大视野。"""

from argparse import ArgumentParser
from dataclasses import replace
import json
from math import dist
from pathlib import Path
import sys
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import MediaFrame
from tests.perf.medical_capture import identity
from tests.perf.qt_workspace import dispose


def move_to(view, screen, *, pair):
    if view.screen() is not screen:
        view.setScreen(screen)
        view.move(screen.availableGeometry().topLeft()+QPoint(44, 62))
    QTest.qWait(280)
    viewport = view.viewport()
    end = monotonic()+6
    while monotonic() < end:
        if (view.screen() is screen and viewport.devicePixelRatioF() == screen.devicePixelRatio()
                and view.displayed_frame and view._shown.revision == view.view_revision
                and hasattr(view._shown, "pair") == pair):
            return viewport
        QTest.qWait(40)
    raise AssertionError("窗口跨屏后没有重建正确的取点映射")


def measure(view, screens, *, pair):
    rows = []
    for screen in screens:
        vp = move_to(view, screen, pair=pair)
        dpr = vp.devicePixelRatioF()
        fractions = (.25, .75) if pair else (.5,)
        hits = [view.map_to_source((vp.width()*x, vp.height()/2)) for x in fractions]
        assert all(h and h.view_revision == view.view_revision and h.frame_id == 17 for h in hits)
        assert [h.side for h in hits] == (["A", "B"] if pair else ["A"])
        points = [h.source for h in hits]
        reference = rows[0]["points"] if rows else points
        errors = [dist(p, q) for p, q in zip(points, reference)]
        transforms = view._shown.maps if pair else [view._shown]
        scales = []
        for mapping, (x, y) in zip(transforms, points):
            scales.append(dist(mapping.project(x, y), mapping.project(x+1, y))*dpr)
        row = dict(screen=screen.name(), dpr=dpr, points=points, errors=errors,
                   physical=scales, backend=view.render_stats()["backend"])
        print("对比" if pair else "单画面", row, flush=True)
        rows.append(row)
    return rows


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    devices = sorted(app.screens(), key=lambda s: s.devicePixelRatio(), reverse=True)
    if len(devices) < 2 or devices[0].devicePixelRatio() == devices[-1].devicePixelRatio():
        print("需要两块缩放不同的显示器，本轮未实测")
        return 2
    screens = devices[0], devices[-1], devices[0]
    ThemeManager.instance().apply(app)
    view = VideoViewer(controls=False)
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    view.setWindowFlag(Qt.WindowStaysOnBottomHint)
    view.resize(760, 440)
    view.setScreen(screens[0])
    view.move(screens[0].availableGeometry().topLeft()+QPoint(44, 62))
    image = QImage(960, 540, QImage.Format_RGBA8888)
    image.fill(Qt.cyan)
    frame = MediaFrame(image, "a", 17, 0, source_size=(3840, 2160))
    view.set_frame(frame)
    view.show()
    watch = []
    view.view_changed.connect(watch.append)
    try:
        move_to(view, screens[0], pair=False)
        view.set_view(fit="native", pan=(128, -48))
        single = measure(view, screens, pair=False)
        view.set_pair(frame, replace(frame, source_id="b"))
        view.set_mode("side_by_side")
        view.set_locks(view=False)
        view._compare._move_view(1, replace(view.view, pan=(-48, 72)))
        view.comparison_view_changed.connect(lambda *args: watch.append(args))
        pair = measure(view, screens, pair=True)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf8") as stream:
            json.dump(dict(**identity(), single=single, pair=pair), stream, ensure_ascii=False, indent=2)
        assert not watch, "跨屏时误发用户视野操作"
        assert all(r["backend"] == "rhi" for r in single+pair), "本次没有覆盖原生 GPU 视口"
        assert all(max(r["errors"]) < 1e-6 for r in single+pair), "跨屏后中心源像素发生偏移"
        assert all(abs(scale-1) < 1e-6 for r in single+pair for scale in r["physical"])
    finally:
        dispose(view)


if __name__ == "__main__":
    sys.exit(main())
