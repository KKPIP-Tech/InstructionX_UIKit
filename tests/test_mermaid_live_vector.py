# -*- coding: utf-8 -*-
"""真实窗口回归：文档 Mermaid 实时 SVG 的拖动、缩放与底层透明互斥。"""

import json
import math
import os
import sys
from pathlib import Path

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal"):
    print("[跳过] 实时 SVG 原生交互回归仅在真实桌面运行")
    sys.exit(0)

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import runpy  # noqa: E402
from tests.perf.qt_window_check import checked_callbacks, activate_window, save_window  # noqa: E402
from tests.perf.qt_workspace import passive, send_mouse  # noqa: E402
import numpy as np  # noqa: E402
from PySide6.QtCore import QEvent, QPoint, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QImage, QTextDocument  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMainWindow  # noqa: E402
from demo.main_window import MainWindow  # noqa: E402

CLIENT_ONLY = "--client" in sys.argv
window = None
success = False
finished = False


def show_and_test(self):
    global window
    if CLIENT_ONLY and isinstance(self, MainWindow):
        passive(self)
    original_show(self)
    if not isinstance(self, MainWindow):
        return
    window = self
    QTimer.singleShot(500, self, lambda: self.navigate("markdown_view"))
    QTimer.singleShot(1000, self, poll)
    QTimer.singleShot(100000, self, lambda: finish("等待实时 Mermaid 超时"))


def poll():
    if finished:
        return
    from InstructionX_UIKit.mermaid import MermaidRenderHub, MermaidView
    hub = MermaidRenderHub.instance()
    views = window.findChildren(MermaidView)
    if views and all(v._canvas is not None for v in views):
        finish("文档 Mermaid 退化为预渲染栅格画布")
        return
    if hub._web_failed:
        finish("官方 Mermaid Hub 降级")
        return
    if (hub._web_ready and len(views) >= 5 and not hub._pending
            and all(v._web_ready and v._natural.isValid() for v in views)):
        page = window._page_cache["markdown_view"]
        view = next(v for v in views if v.code().lstrip().startswith("stateDiagram-v2"))
        page.ensureWidgetVisible(view, 40, 40)
        QTimer.singleShot(500, view, lambda: interact(view))
        return
    QTimer.singleShot(250, window, poll)


def read_svg(view, callback):
    """分别读取实际 SVG 的平移和缩放，避免只发生缩放也被判为拖动成功。"""
    if finished:
        return
    view._web.page().runJavaScript(
        """(() => {
            const wrapper = document.getElementById('wrapper');
            const svg = wrapper.querySelector('svg');
            if (!svg || !svg.getBoundingClientRect().width) return '';
            const m = new DOMMatrixReadOnly(getComputedStyle(wrapper).transform);
            return JSON.stringify([m.e, m.f, m.a, m.d]);
        })()""",
        lambda value: callback(json.loads(value)) if value and not finished
        else finish("没有可见的实时 SVG"))


def interact(view):
    read_svg(view, lambda before: begin_drag(view, before))


def begin_drag(view, before):
    web = view._web
    target = web.focusProxy() or web
    point = web.mapToGlobal(web.rect().center())
    end = point + QPoint(36, 24)
    send_mouse(target, QEvent.MouseButtonPress, point)
    send_mouse(target, QEvent.MouseMove, end)
    send_mouse(target, QEvent.MouseButtonRelease, end)
    QTimer.singleShot(400, view, lambda: read_svg(
        view, lambda moved: check_drag(view, before, moved)))


def check_drag(view, before, moved):
    if (not math.isclose(moved[0] - before[0], 36, abs_tol=1)
            or not math.isclose(moved[1] - before[1], 24, abs_tol=1)
            or moved[2:] != before[2:]):
        finish(f"拖动的方向、距离或比例有误 {before} -> {moved}")
        return
    print(f"[验收] 拖动前={before}，拖动后={moved}", flush=True)
    view._on_tb_zoom_in()
    QTimer.singleShot(400, view, lambda: read_svg(
        view, lambda zoomed: check_zoom(view, moved, zoomed)))


def check_zoom(view, moved, zoomed):
    if not (zoomed[2] > moved[2] and zoomed[2] == zoomed[3]):
        finish(f"放大后没有等比缩放 {moved} -> {zoomed}")
        return
    print(f"[验收] 放大后={zoomed}", flush=True)
    from InstructionX_UIKit.components import MarkdownView
    for document in window.findChildren(MarkdownView):
        for key, candidate in document._diagram_overlays.items():
            if candidate is not view or key not in document._diagram_live:
                continue
            source = QUrl(document._mermaid_url(key))
            image = document.document().resource(QTextDocument.ImageResource, source)
            if not isinstance(image, QImage):
                image = image.toImage()
            assert not image.isNull()
            image = image.convertToFormat(QImage.Format_RGBA8888)
            pixels = np.frombuffer(image.constBits(), np.uint8).reshape(
                image.height(), image.width(), 4)
            if np.any(pixels[:, :, 3]):
                finish("实时 SVG 下方的文档图片仍有不透明像素")
                return
            print(f"[验收] 底图 {image.width()}×{image.height()} 全透明", flush=True)
            finish("")
            return
    finish("未找到实时 SVG 对应的文档图片")


def finish(error):
    global success, finished
    if finished:
        return
    finished = True
    if not error and not CLIENT_ONLY and not activate_window(window):
        error = "前台窗口未能激活"
    if not error:
        QTest.qWait(400)
        target = save_window(window, "mermaid_live_vector.png", client_only=CLIENT_ONLY)
        print(f"[验收] 截图={target}", flush=True)
    success = not error
    print(f"[验收] 成功={success} 错误={error!r}", flush=True)
    window.close()
    QApplication.instance().quit()


original_show = QMainWindow.show
QMainWindow.show = show_and_test
with checked_callbacks():
    try:
        runpy.run_path(str(ROOT / "main.py"), run_name="__main__")
    except SystemExit as exc:
        if exc.code:
            raise
    finally:
        QMainWindow.show = original_show
sys.exit(0 if success else 1)
