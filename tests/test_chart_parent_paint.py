# -*- coding: utf-8 -*-
"""ChartWidget 父子视口重复绘制与最终像素回归。"""

import argparse
import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.environ.get("UIKIT_REAL"):
    os.environ.pop("QT_QPA_PLATFORM", None)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "InstructionX_UIKit").is_dir():
    ROOT = ROOT.parent
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication, QProgressBar, QVBoxLayout, QWidget

from InstructionX_UIKit.charts import ChartWidget
from tests.perf.legacy_typography import check_historical_typography
from InstructionX_UIKit.theme import ThemeManager
from tests.rgba_baseline import verify_windows_rgba

_HISTORICAL = check_historical_typography(__file__)
app = QApplication.instance() or QApplication(sys.argv)
ThemeManager.instance().apply(app)


def pump(ms):
    deadline = time.monotonic() + ms / 1000
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.003)


def rgba(image):
    assert image.format() == QImage.Format_RGBA8888
    return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)


def render_reference(chart, size, fmt=QImage.Format_ARGB32_Premultiplied):
    reference = QImage(size, fmt)
    reference.setDevicePixelRatio(chart.devicePixelRatioF())
    reference.fill(0)
    with QPainter(reference) as painter:
        chart._paint_contents(painter)
    return reference.convertToFormat(QImage.Format_RGBA8888)


def canvas_reference(chart, size):
    """Canvas 把逻辑视口映射至完整设备像素范围。按相同范围直接绘制矢量参考。"""
    reference = QImage(size, QImage.Format_RGBA8888)
    dpr = chart.devicePixelRatioF()
    reference.setDevicePixelRatio(dpr)
    reference.fill(0)
    # 静态和系列缓存按名义 DPR 生成，回贴位图时会丢掉小于一个像素的缩放。
    with (patch.object(chart, "_static_pixmap", return_value=None),
          patch.object(chart, "_series_cacheable", return_value=False),
          QPainter(reference) as painter):
        painter.scale(size.width()/(chart.width()*dpr), size.height()/(chart.height()*dpr))
        chart._paint_contents(painter)
    return reference


def historical_images(chart, images, x, y, *, snapshot=False):
    """只在历史对照中画出旧的 4000 刻度，旧文件和摘要原样保留。"""
    axis = chart._coords[0].x_axis
    assert (axis.vmin, axis.vmax) == (0, 3999)
    assert axis.ticks() == [0, 1000, 2000, 3000]
    assert axis._ticks == [0, 1000, 2000, 3000, 4000]
    # 保留 32ae482 之前的舍入行为，只对独立软件参考图临时复现。
    # 旧真实窗口的 RHI 快照使用直通 RGBA，QWidget.grab 使用预乘格式。
    fmt = QImage.Format_RGBA8888 if snapshot else QImage.Format_ARGB32_Premultiplied
    chart.invalidate_static_layer()
    try:
        with patch.object(axis, "ticks", return_value=list(axis._ticks)):
            legacy = render_reference(chart, images["chart"].size(), fmt)
    finally:
        chart.invalidate_static_layer()
    assert axis.ticks() == [0, 1000, 2000, 3000]
    current = render_reference(chart, legacy.size(), fmt)
    different = np.any(rgba(legacy) != rgba(current), axis=2)
    assert different.any()
    # 修正只影响绘图区右端的网格线和标签。曲线及其余区域须完全相同。
    plot = chart._coords[0].plot
    boundary = round((plot.right() - 40) * chart.devicePixelRatioF())
    assert not different[:, :boundary].any(), "历史差异越过最后一个横轴标签区域"
    host = images["host"].copy()
    target = np.frombuffer(host.bits(), np.uint8).reshape(host.height(), host.width(), 4)
    target[y:y + legacy.height(), x:x + legacy.width()] = rgba(legacy)
    return {"chart": legacy, "host": host}, current


def compare_files(images, suffix, *, required=False):
    for name, image in images.items():
        path = ROOT / "temp" / f"{name}_parent_baseline_{suffix}.png"
        if not path.exists() and not required:
            continue
        assert path.is_file(), f"缺少本地历史基线 {path}"
        expected = QImage(str(path)).convertToFormat(QImage.Format_RGBA8888)
        if not np.array_equal(rgba(image), rgba(expected)):
            image.save(str(ROOT / "temp" / f"{name}_parent_after_{suffix}.png"))
            raise AssertionError(f"{name} 与 {suffix} 基线不同")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture-baseline", action="store_true")
    args = parser.parse_args()
    suffix = "real" if os.environ.get("UIKIT_REAL") else "offscreen"
    if suffix == "offscreen":
        check_window(args, suffix)
        return
    from tests.perf.qt_window_check import checked_callbacks
    with checked_callbacks():
        # 每次按索引重新查询，关闭窗口后不复用 Qt 的旧屏幕包装。
        seen = set()
        for index in range(len(app.screens())):
            screen = app.screens()[index]
            ratio = screen.devicePixelRatio()
            if ratio not in seen and (not args.capture_baseline or screen is app.primaryScreen()):
                check_window(args, suffix, screen)
                seen.add(ratio)
        assert seen, "没有可用的图形桌面"


def check_window(args, suffix, screen=None):
    host = QWidget()
    if suffix == "real":
        from tests.perf.qt_workspace import passive
        passive(host)
    layout = QVBoxLayout(host)
    chart = ChartWidget(host)
    values = np.sin(np.arange(4000) * 0.01)
    chart.set_option({
        "animation": False,
        "xAxis": {"type": "value"},
        "yAxis": {"type": "value"},
        "series": [{"type": "line", "data": values, "showSymbol": False}],
    })
    chart.anim.stop()
    chart.anim.set_progress(1.0)
    progress = QProgressBar(host)
    progress.setRange(0, 100)
    layout.addWidget(chart, 1)
    layout.addWidget(progress)
    submitted = None
    if screen is not None:
        from PySide6.QtTest import QSignalSpy
        from tests.perf.qt_workspace import expose
        from tests.perf.qt_window_check import wait_for_scene

        view = chart._viewport
        signal = getattr(view, "frameSubmitted", None)
        submitted = QSignalSpy(signal) if signal is not None else None
        expose(host, screen, 800, 500)
        if submitted is not None:
            wait_for_scene(lambda: submitted.count() and view.paint_times and view.sync_times and
                           view._prepared_size == view.size() == chart.size(), "图表按最终尺寸完成绘制", 10000)
        else:
            # 显式快照后端没有直接 Canvas 的提交信号。
            pump(180)
        assert host.devicePixelRatioF() == chart.devicePixelRatioF() == screen.devicePixelRatio()
        print("  屏幕", screen.name(), "缩放", chart.devicePixelRatioF(), "图表", chart.size().toTuple())
    else:
        host.resize(800, 500)
        host.show()
        pump(180)
    images = {
        "chart": chart.grab().toImage().convertToFormat(QImage.Format_RGBA8888),
        "host": host.grab().toImage().convertToFormat(QImage.Format_RGBA8888),
    }
    (ROOT / "temp").mkdir(exist_ok=True)
    dpr = chart.devicePixelRatioF()
    # Qt 的逻辑坐标在正半像素处向上舍入，不能使用 Python 的偶数舍入。
    x, y = (int(v * dpr + 0.5) for v in (chart.x(), chart.y()))
    canvas = images["chart"]
    assert canvas.size() == chart.size() * dpr
    assert chart.grab(chart.rect()).toImage().convertToFormat(canvas.format()) == canvas
    crop = QRect(66, 74, 130, 162)
    actual = chart.grab(crop).toImage().convertToFormat(canvas.format())
    assert actual == canvas.copy(QRect(crop.topLeft() * dpr, crop.size() * dpr))
    metrics = chart._perf_snapshot()
    assert (metrics["physical_width"], metrics["physical_height"]) == canvas.size().toTuple()
    fractional = (chart.width()*dpr, chart.height()*dpr) != canvas.size().toTuple()
    if suffix == "real" and submitted is not None and fractional:
        from PySide6.QtWidgets import QRhiWidget
        frame = QRhiWidget.grabFramebuffer(view).convertToFormat(canvas.format())
        assert np.array_equal(rgba(frame), rgba(canvas)), "子视口抓图不等于原始帧缓冲"
        # 单独抓取按尺寸取整，父窗口将整幅纹理画入逻辑矩形，起点和终点分别取整。
        # 用原始子图独立合成，并严格逐像素核对实际覆盖范围，不搜索偏移或增加容差。
        expected = QImage(images["host"].size(), canvas.format())
        expected.setDevicePixelRatio(dpr)
        expected.fill(0)
        with QPainter(expected) as painter:
            painter.drawImage(chart.geometry(), canvas)
        bottom = (chart.pos()+QPoint(chart.width(), chart.height())) * dpr
        bounds = QRect(x, y, bottom.x()-x, bottom.y()-y)
        region = images["host"].copy(bounds)
        composed = expected.copy(bounds)
    else:
        region = images["host"].copy(x, y, canvas.width(), canvas.height())
        composed = canvas
    assert np.array_equal(rgba(region), rgba(composed)), (
        "父控件合成与实际子视口不同", dpr, chart.geometry(), region.size(), canvas.size())
    legacy, reference = historical_images(chart, images, x, y, snapshot=suffix == "real")
    if suffix == "offscreen":
        assert np.array_equal(rgba(reference), rgba(canvas)), "子视口与同 DPR 参考绘制不同"
        if _HISTORICAL and dpr == 1:
            verify_windows_rgba({f"{key}_parent_baseline_offscreen": img
                                 for key, img in legacy.items()})
            verify_windows_rgba({f"{key}_parent_visible_offscreen": img
                                 for key, img in images.items()})
            if sys.platform == "win32":
                compare_files(legacy, suffix)
    else:
        # 真实窗口的历史 PNG 使用软件绘制器。当前 Canvas 另与同 DPR 参考核对。
        if _HISTORICAL and sys.platform == "win32" and dpr == 1.5:
            compare_files(legacy, suffix, required=not args.capture_baseline)
        if submitted is not None and fractional:
            reference = canvas_reference(chart, canvas.size())
        delta = np.max(abs(rgba(canvas).astype(np.int16) - rgba(reference)), axis=2)
        print(f"  实际视口与软件参考的平均通道差 {delta.mean():.3f}，"
              f"明显差异占比 {np.mean(delta > 30):.4%}")
        assert delta.mean() < 0.5 and np.mean(delta > 30) < 0.005
    key = f"visible_{suffix}_{sys.platform}_{dpr:g}"
    if not _HISTORICAL:
        key = f"misans_{key}"
    if args.capture_baseline:
        for name, image in images.items():
            target = ROOT / "temp" / f"{name}_parent_baseline_{key}.png"
            assert not target.exists(), f"保留既有基线 {target}"
            assert image.save(str(target)), target
    else:
        compare_files(images, key)
    calls = []
    original = chart._paint_contents

    def counted(painter):
        calls.append(1)
        return original(painter)

    chart._paint_contents = counted
    parent = QImage(chart.size(), QImage.Format_RGBA8888)
    chart.render(parent, QPoint(), renderFlags=QWidget.DrawWindowBackground)
    assert not calls, "父控件普通 UpdateRequest 不应重复完整绘制"
    progress.setValue(42)
    host.repaint()
    pump(100)
    assert len(calls) <= 1, f"一次普通更新触发 {len(calls)} 次完整内容绘制"
    from tests.perf.qt_workspace import dispose
    dispose(host)
    print(f"  [通过] {suffix} 普通更新不重复绘制且最终像素一致")
    if suffix == "offscreen" and not _HISTORICAL:
        print("[跳过] 实际图表视口与软件参考的对照需要 UIKIT_REAL=1 和图形桌面")


if __name__ == "__main__":
    raise SystemExit(main())
