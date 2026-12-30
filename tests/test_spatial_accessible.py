# -*- coding: utf-8 -*-
"""在独立 Qt 宿主内核对不同密度、中英文、主题与系统无障碍对象。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import numpy as np

from InstructionX_UIKit.components import SpatialView

import json
from PySide6.QtCore import QPoint
from PySide6.QtGui import QAccessible
from PySide6.QtWidgets import QVBoxLayout, QWidget
from InstructionX_UIKit import ThemeManager, set_language
from InstructionX_UIKit.density import DensityManager
from InstructionX_UIKit.spatial import Camera, CloudBlock, Entity, SpatialScene
from tests.perf.qt_workspace import dispose, expose, passive


def inspect_window(host):
    """独立的 Windows 客户端，只访问本次创建的窗口，不请求焦点。"""
    import subprocess
    import time
    from tempfile import TemporaryFile
    script = Path(__file__).with_name("perf")/"spatial_uia.py"
    with TemporaryFile() as out, TemporaryFile() as err:
        with subprocess.Popen([sys.executable, str(script), str(int(host.winId())), str(os.getpid())],
                              creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL,
                              stdout=out, stderr=err) as proc:
            until = time.monotonic()+25.
            while proc.poll() is None and time.monotonic() < until:
                QTest.qWait(15)
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=3.)
                raise TimeoutError("本地 UI Automation 没有返回")
            if proc.returncode:
                err.seek(0)
                raise RuntimeError(err.read().decode("utf8", "replace")[:850])
        out.seek(0)
        return json.load(out)


def main():
    desktop = "--desktop" in sys.argv
    app = QApplication.instance() or QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    root = QWidget()
    root.setWindowTitle("SpatialView UIA")
    passive(root)
    root.setWindowFlag(Qt.WindowStaysOnBottomHint)
    v = SpatialView(root)
    QVBoxLayout(root).addWidget(v)
    v.set_scene(SpatialScene(entities=(Entity("unit"),), clouds=(
        CloudBlock.from_xyz("cloud", [[0., 0., 0.], [3., 4., 12.]]),)))
    density = DensityManager(root)
    try:
        if desktop:
            expose(root, app.primaryScreen(), 780, 488)
            assert v.backend == "rhi"
        else:
            root.resize(780, 488)
            root.show()
            QTest.qWait(35)
        v.set_camera(Camera(v.width(), v.height()).view(1))
        assert v.select_object("unit")
        QTest.keyClick(v, Qt.Key_M)
        for p in ((0, 0, 0), (3, 4, 12)):
            QTest.mouseClick(v, Qt.LeftButton, pos=QPoint(*map(round, v.camera.project(p))))
        assert v.measurement.distance == 13.
        observed = []
        for lang, title in (("zh_CN", "空间视图"), ("en", "Spatial view")):
            set_language(lang, root=root)
            for mode in ("dark", "light"):
                theme.set_mode(mode)
                for size in ("compact", "standard", "touch"):
                    density.set_density(size)
                    QTest.qWait(15)
                    iface = QAccessible.queryAccessibleInterface(v)
                    assert iface.isValid() and iface.state().focusable
                    assert iface.text(QAccessible.Name) == title
                    desc = iface.text(QAccessible.Description)
                    assert "unit" in desc and all(str(i)+".000" in desc for i in (13, 5, 12)), desc
                    image = v.grab().toImage()
                    assert not image.isNull() and image.size() == v.size()*v.devicePixelRatioF()
                    assert v.selection.object_id == "unit" and v.measurement.horizontal == 5.
            if desktop and sys.platform == "win32":
                values = inspect_window(root)
                hit = next((item for item in values["nodes"] if item["name"] == title), None)
                assert hit and hit["enabled"] and hit["focusable"] and not hit["offscreen"], values
                assert hit["description"] == desc, (hit, desc)
                observed.append(hit)
        print(f"[通过] 中英文、双主题与三种密度，DPR {v.devicePixelRatioF():g}，"
              f"Qt 无障碍读数和选择保留，系统接口核对 {len(observed)} 组")
        if "--out" in sys.argv:
            target = Path(sys.argv[sys.argv.index("--out")+1])
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(observed, ensure_ascii=False, indent=2), encoding="utf8")
    finally:
        dispose(root)


if __name__ == "__main__":
    from tests.perf.qt_window_check import checked_callbacks

    with checked_callbacks():
        main()
    if "--desktop" not in sys.argv:
        print("[跳过] 核对 Windows 系统无障碍信息需要 --desktop")
