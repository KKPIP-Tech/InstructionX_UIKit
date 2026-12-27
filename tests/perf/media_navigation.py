# -*- coding: utf-8 -*-
"""由 Windows 将客户区按下和释放消息送至本测试窗口，不移动系统鼠标或激活其他应用。"""

from argparse import ArgumentParser
import ctypes
from ctypes import wintypes
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from PySide6 import __version__
from PySide6.QtCore import QPoint, Qt, QEvent, QObject
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.components import VideoViewer
from demo.main_window import MainWindow
from tests.perf.medical_capture import identity
from tests.perf.medical_display import save
from tests.perf.native_screen import read_window_client
from tests.perf.qt_workspace import dispose


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


class Observe(QObject):
    """用 Qt 实际报告的坐标核验物理点、帧标识和映射，不用按钮的回调代替输入。"""

    def __init__(self, view):
        super().__init__(view)
        self.events = []
        view.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
            self.events.append((event.type().name, event.spontaneous(), event.position().toTuple()))
        return False


def click(view, viewport, local):
    user = ctypes.WinDLL("user32", use_last_error=True)
    send = user.SendMessageW
    send.argtypes = wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    send.restype = ctypes.c_ssize_t
    win = view.window()
    dpr = win.devicePixelRatioF()
    pos = viewport.mapTo(win, local)
    x, y = round(pos.x()*dpr), round(pos.y()*dpr)
    check(viewport.visibleRegion().contains(local) and win.rect().contains(pos), "准备点击的位置不可见")
    check(0 <= x < 32768 and 0 <= y < 32768, "客户区坐标溢出")
    hwnd = int(win.winId())
    point = (y << 16) | x
    send(hwnd, 0x201, 1, point)
    send(hwnd, 0x202, 0, point)
    QTest.qWait(120)
    return (x, y)


def inspect(win, folder, screen, theme, view, probe, hits):
    work = screen.availableGeometry().adjusted(18, 18, -18, -18)
    if win.screen() is not screen:
        win.resize(1210, 860)
        win.setScreen(screen)
        win.move(work.topLeft())
        QTest.qWait(240)
    win.setGeometry(work)
    QTest.qWait(520)
    print("屏幕与几何", screen.name(), work, win.screen().name(), win.geometry(),win.windowState(), flush=True)
    check(win.screen() is screen, "窗口没有移动到指定屏幕")
    viewport = view.viewport()
    events = []
    for mode in ("light", "dark"):
        theme.set_mode(mode)
        QTest.qWait(420)
        info = view.render_stats()
        check(info["backend"] == "rhi" and info["active"], "真实窗口没有 GPU 帧")
        check(view.displayed_frame.frame_id == 756, "示例尚未展示目标帧")
        actual_size = view._picture.surface.renderTarget().pixelSize()
        check(actual_size == viewport.size()*viewport.devicePixelRatioF(), "渲染尺寸与设备密度不一致")
        rect = viewport.visibleRegion().boundingRect()
        check(rect.width() >= 120 and rect.height() >= 80, "示例可见区过小")
        offset = min(rect.width(), rect.height()*16/9)
        for x in (-.17, .16):
            point = rect.center()+QPoint(round(offset*x), 0)
            probe.events.clear()
            hits.clear()
            physical = click(view, viewport, point)
            check(len(hits) == 1 and len(probe.events) == 2, f"客户区消息未形成一次点击 {probe.events} {hits}")
            hit = hits[0]
            lx, ly = hit.logical
            check(hit.frame_id == 756 and hit.source_id == "mountains", "取点的帧与示例不符")
            check(max(abs(lx-point.x()), abs(ly-point.y())) <= 1, "物理点还原误差超过一个逻辑像素")
            width, height = viewport.width(), viewport.height()
            scale = min(width/3840, height/2160)
            expected = (1920+(lx-width/2)/scale, 1080+(ly-height/2)/scale)
            error = max(abs(a-b) for a, b in zip(expected, hit.source))
            check(error < 1e-6, f"还原的原片像素不符 {expected} {hit.source}")
            events.append(dict(screen=screen.name(), density=screen.devicePixelRatio(), mode=mode,
                               logical=hit.logical, pixel=hit.pixel, error=error, client=physical,
                               viewport=viewport.size().toTuple(), physical=actual_size.toTuple(),
                               frame=hit.frame_id, view=hit.view_revision, events=list(probe.events)))
        img = read_window_client(win)
        check(img.save(str(folder/f"{mode}.png")), "客户区截图保存失败")
    return events


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    app = QApplication([])
    if app.platformName() != "windows":
        parser.error("需要 Windows 原生平台")
    theme = ThemeManager.instance()
    theme.apply(app)
    root = args.output
    root.mkdir(parents=True, exist_ok=False)
    win = MainWindow()
    win.setAttribute(Qt.WA_ShowWithoutActivating)
    win.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    win.setWindowFlag(Qt.WindowStaysOnBottomHint)
    win.show()
    events = []
    try:
        check(QTest.qWaitForWindowExposed(win, 5000), "窗口尚未显示")
        win.navigate("group/advanced_media")
        QTest.qWait(240)
        check(win._path.title.text() == "媒体组件（EXP）", "手册分类标题异常")
        win.navigate("video_viewer")
        QTest.qWait(490)
        v = win._stack._current.article.page.findChild(VideoViewer)
        hits = []
        v.pointer_clicked.connect(hits.append)
        probe = Observe(v.viewport())
        for i, screen in enumerate(app.screens(), 1):
            folder = root/f"screen-{i:02}"
            folder.mkdir()
            events.extend(inspect(win, folder, screen, theme, v, probe, hits))
            print(screen.name(), screen.devicePixelRatio(), events[-1])
        win.navigate("home")
        QTest.qWait(150)
        check(not v.render_stats()["active"], "切走后仍在更新")
        win.navigate("video_viewer")
        QTest.qWait(160)
        check(v.render_stats()["active"], "回到检视器后未恢复更新")
        save(root/"result.json", dict(**identity(), pyside=__version__, events=events, input="SendMessageW"))
    finally:
        dispose(win)


if __name__ == "__main__":
    main()
