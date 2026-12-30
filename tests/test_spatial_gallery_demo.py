# -*- coding: utf-8 -*-
"""缺少真实外观文件时仍核对完整单件、轮播和按视角读取流程。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

from tempfile import TemporaryDirectory

from demo.pages.spatial_view import SpatialWorkbench
from demo.pages.spatial_gallery import FILE, count, sources
from demo.pages.spatial_data import DATA
from test_spatial_gallery import fixture
from tests.perf.qt_window_check import checked_callbacks, gui_thread_gc, wait_for_worker
from tests.perf.qt_workspace import dispose, passive


def until(app, check):
    wait_for_worker(check, "展墙或工作台状态更新", 30000)


def verify_visibility(app, board):
    """即使上一轮读数先于视图重算到达，也要在全部命中缓存时更新面板。"""
    pages = board.pages
    view = board.view

    def settled(shown):
        info = view.diagnostics()["pages"]
        return (info["visible"] == 32 * shown and len(info["display"]) == shown
                and f"{shown} / 2" in board.stats.text() and not pages.timer.isActive())

    until(app, lambda: settled(2))
    for visible in (False, True):
        board.layers["gaussian"].setChecked(visible)
        assert view.layer_visible("gaussian") is visible and not pages.pending
        # 两次读取之间不处理 Qt 事件。旧计时器已经到期，场景更新仍在队列中。
        pages._drain()
        assert pages.timer.isActive(), "视图尚未重算，不能用旧统计结束观察"
        until(app, lambda: settled(2 if visible else 0))
        assert not pages.pending

    board.hide()
    board.layers["gaussian"].setChecked(False)
    assert not pages.timer.isActive()
    board.show()
    until(app, lambda: settled(0))
    board.layers["gaussian"].setChecked(True)
    until(app, lambda: settled(2))


def check_fixture(app):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        board = SpatialWorkbench(root=root)
        passive(board)
        board.resize(1100, 660)
        board.show()
        board.assets.setCurrentIndex(2)
        app.processEvents()
        assert board.artrow.isVisible() and not board.turn.isEnabled() and board.gallery is None
        fixture(root / FILE)
        fixture(root / "100.ply")
        board.reload.click()
        until(app, lambda: board.gallery is not None)
        board.alpha.setValue(49)
        assert board.view.gaussian_policy.opacity == .49
        old = board.view.camera
        board.turn.click()
        until(app, lambda: board.view.camera != old)
        assert board._turn.isActive()
        board.hide()
        assert not board._turn.isActive()
        board.show()
        board.view.set_camera(board.view.camera.orbit(10, 0))
        assert not board._turning
        board.gallery_mode.set_current(1)
        until(app, lambda: board.view.diagnostics()["pages"].get("visible") == 64)
        assert not board.turn.isEnabled() and not board.playrow.isVisible()
        board.art.setCurrentIndex(1)
        assert board.view.camera.target == (-1.7, 0., 0.)
        board.fit.click()
        assert board.view.camera.target != (-1.7, 0., 0.)
        board.art.activated.emit(1)
        assert board.view.camera.target == (-1.7, 0., 0.)
        board.fit.click()
        board.objects.tree.activated.emit(board.objects.model.index(1, 0))
        assert board.view.camera.target == (-1.7, 0., 0.)
        board.fit.click()
        until(app, lambda: "2 / 2" in board.stats.text())
        board.layers["gaussian"].setChecked(False)
        until(app, lambda: "0 / 2" in board.stats.text())
        board.layers["gaussian"].setChecked(True)
        until(app, lambda: "2 / 2" in board.stats.text())
        verify_visibility(app, board)
        board.assets.setCurrentIndex(0)
        assert not board.view.scene.gaussians and not board.pages.pending
        dispose(board)


def check_external(app):
    root = Path(os.getenv("UIKIT_SPATIAL_DATA", DATA))
    if "--desktop" not in sys.argv:
        print("[跳过] 本地 PLY 的原生展示需要图形桌面和 --desktop")
    elif not sources(root):
        print("[跳过] 未找到本地 PLY，未检查公开藏品的原生绘制")
    else:
        board = SpatialWorkbench(root=root)
        passive(board)
        board.resize(1080, 600)
        board.show()
        board.assets.setCurrentIndex(2)
        until(app, lambda: board.gallery is not None)
        assert not board.view.grab().isNull()
        assert board.view.backend == "rhi"
        single = board.view.diagnostics()["gaussians"]
        assert single["N"] == single["R"] == count(board.artworks[board.art.currentIndex()])
        assert 0 < single["V"] <= single["R"]
        if len(board.artworks) > 1:
            board.gallery_mode.set_current(1)
            until(app, lambda: (p := board.view.diagnostics()["pages"]) and
                  p["visible"] and not p["pending"] and not p["holes"] and not p["failures"])
            assert not board.view.grab().isNull()
            info = board.view.diagnostics()
            stats, pages = info["gaussians"], info["pages"]
            amounts = {path.stem: count(path) for path in board.artworks}
            shown = pages["display"]
            assert len(shown) > 1 and len(shown) == len(set(shown))
            assert stats["N"] == sum(amounts.values())
            assert 0 < stats["V"] <= pages["visible"] == sum(amounts[key] for key in shown)
            assert pages["visible"] <= stats["R"] == pages["resident"] <= stats["N"]
            assert not stats["overflow"] and not stats.get("invalid")
            print(f"[通过] 本地展墙 {stats['N']:,} 个源高斯，{stats['V']:,} 个参与合成")
        else:
            print("[跳过] 本地只有一份 PLY，未验证多件同屏展示")
        dispose(board)


def main():
    app = QApplication.instance() or QApplication([])
    for check in (check_fixture, check_external):
        with gui_thread_gc():
            check(app)
    print("[通过] 空态、单件旋转、分页展墙、转场与暂停")


if __name__ == "__main__":
    with checked_callbacks():
        main()
