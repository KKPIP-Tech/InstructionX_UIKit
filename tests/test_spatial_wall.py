# -*- coding: utf-8 -*-
"""展墙验收。离线构造小集合；--desktop 时逐件核对全部实际 PLY 在同一帧的墨迹。"""

from contextlib import nullcontext
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication
import numpy as np

import argparse
import json
from tempfile import TemporaryDirectory
from time import monotonic

from PySide6.QtGui import QImage

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.spatial import Camera
from demo.pages import spatial_data, spatial_gallery
from demo.pages.spatial_view import SpatialWorkbench
from test_spatial_gallery import fixture
from tests.perf.qt_window_check import checked_callbacks, gui_thread_gc, wait_for_worker
from tests.perf.qt_workspace import dispose, passive


def projected(camera, infos):
    centers = np.array([camera.project(item.origin) for item in infos])
    assert (centers >= 0).all() and (centers < [camera.width, camera.height]).all()
    return centers


def verify_pixels(image, camera, items):
    """只取投影中心附近的小窗，避开相邻格和视口边缘标注。"""
    q = image.convertToFormat(QImage.Format_RGBA8888)
    rgb = np.frombuffer(q.constBits(), np.uint8).reshape(q.height(), q.width(), 4)[:, :, :3]
    base = rgb[0, 0].astype(np.int16)
    ratio = np.array([q.width()/camera.width, q.height()/camera.height])
    radius = max(2, int(.65*camera.scale*min(ratio)))
    counts = {}
    for block, (x, y) in zip(items, np.rint(projected(camera, items)*ratio).astype(int)):
        cell = rgb[max(0, y-radius):y+radius+1, max(0, x-radius):x+radius+1]
        counts[block.block_id] = int((np.abs(cell.astype(np.int16)-base).max(axis=2) > 6).sum())
    return counts


def check_wall(app, root, options, *, real):
    board = SpatialWorkbench(root=root)
    passive(board)
    board.resize(1180, 690)
    board.assets.setCurrentIndex(2)
    board.show()
    wait_for_worker(lambda: board.gallery is not None, "首件藏品加载", 40000)
    if options.fullscreen and real:
        board.showFullScreen()
        app.processEvents()
    board.gallery_mode.set_current(1)
    wait_for_worker(lambda: isinstance(board.gallery, spatial_gallery.Gallery), "展墙索引", 40000)
    wall = board.gallery
    objects = wall.index.blocks
    assert len(objects) == len(board.artworks)
    assert board.fit.text() == "查看全部"
    board.fit.click()
    view = board.view
    seen = []
    view.frame_submitted.connect(lambda _: seen.append(monotonic()))
    start = monotonic()
    last = -1

    def ready():
        nonlocal last
        info = view.diagnostics()
        pages = info["pages"]
        assert not pages["failures"] and not pages["exhausted"], pages["failures"] or "容量不足"
        if options.desktop:
            assert info["backend"] == "rhi", info["failure"]
        n = len(pages["display"])
        if real and n//40 > last:
            last = n//40
            print(f"[进度] 同屏 {n} / {len(objects)}，已用 {monotonic()-start:.1f} s", flush=True)
        return (n == len(objects) and not pages["pending"] and not pages["holes"] and
                pages["visible"] == pages["target"] == pages["resident"] == wall.index.count)

    wait_for_worker(ready, "展墙全部分页驻留", 600000 if real else 40000)
    image = view.grab().toImage()
    assert not image.isNull()
    if options.desktop:
        wait_for_worker(lambda: seen and view.diagnostics()["gaussians"].get("contributions"),
                        "展墙实际绘制和合成结果", 10000)
    data = view.diagnostics()
    pages, stats = data["pages"], data["gaussians"]
    assert set(pages["display"]) == set(wall.paths)
    assert stats["N"] == stats["R"] == wall.index.count
    assert stats["V"] and stats["K"] >= stats["V"] and stats["contributions"]
    assert not stats.get("invalid") and not stats.get("overflow")
    counts = verify_pixels(image, view.camera, objects)
    assert set(counts) == set(wall.paths)
    missing = [k for k, v in counts.items() if v < 3]
    adapter = data.get("capabilities", {}).get("adapter", view.backend)
    if options.out and (real or not options.desktop):
        name = "wall" if real else "wall-fixture"
        options.out.mkdir(parents=True, exist_ok=True)
        assert image.save(str(options.out/(name+".png")))
        summary = dict(items=len(objects), adapter=adapter, physical=image.size().toTuple(), pages=pages,
                       gaussians=stats, pixels=counts, missing=missing, submitted=seen,
                       load_seconds=monotonic()-start)
        (options.out/(name+".json")).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    assert not missing, missing
    print(f"[通过] {adapter} 视口 {image.width()}×{image.height()}，同一帧核对 {len(objects)} 件，"
          f"最少 {min(counts.values())} 像素；N={stats['N']:,} R={stats['R']:,} "
          f"V={stats['V']:,} K={stats['K']:,}，无空洞、失败或溢出", flush=True)
    index = len(objects)-1
    board.art.setCurrentIndex(index)
    assert view.camera.target == objects[index].origin
    board.fit.click()
    assert view.camera == wall.overview(view.camera)
    dispose(board)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desktop", action="store_true")
    parser.add_argument("--fullscreen", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--cycles", type=int, default=1, help="在同一进程中创建和销毁小型展墙的次数")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--natural-gc", action="store_true", help="按解释器默认回收时机验证开窗（默认）")
    mode.add_argument("--gui-gc", action="store_true", help="对照模式，仅在界面线程逐窗回收")
    options = parser.parse_args()
    if options.cycles < 1:
        parser.error("至少运行一个完整周期")
    # 常规验证保留旧包装跨越新一轮分配的机会。每轮都校验，不对失败窗口自动重试。
    collect = gui_thread_gc if options.gui_gc else nullcontext
    print("回收方式", "界面线程逐窗回收" if options.gui_gc else "自动", flush=True)
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for i in range(15):
            fixture(root/f"{i+1}.ply")
        for i in range(1, options.cycles + 1):
            print(f"[进度] 打开小型展墙 {i}/{options.cycles}", flush=True)
            with collect():
                check_wall(app, root, options, real=False)
    root = Path(os.getenv("UIKIT_SPATIAL_DATA", spatial_data.DATA))
    paths = spatial_gallery.sources(root)
    if len(paths) > 1:
        wall = spatial_gallery.gallery(paths, cancelled=lambda: False, aspect=1.8)
        for size in ((360, 290), (1200, 688), (3840, 2160)):
            projected(wall.overview(Camera(*size)), wall.index.blocks)
        print(f"[通过] 全部 {len(paths)} 件本地藏品在三个视口尺寸下的投影中心均在画内", flush=True)
        if options.desktop:
            with collect():
                check_wall(app, root, options, real=True)
        else:
            print("[跳过] 公开展墙仅核对几何投影，逐件核对同屏像素需要 --desktop")
    else:
        print("[跳过] 本地不足两份 PLY，未验证公开展墙")


if __name__ == "__main__":
    with checked_callbacks():
        main()
