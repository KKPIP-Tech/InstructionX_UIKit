# -*- coding: utf-8 -*-
"""机器人公开压缩包可选。无文件时验证最小关节、三角面与错误分支。"""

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

from struct import pack
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from zipfile import ZipFile

from demo.pages import spatial_robot as robot
from demo.pages.spatial_data import DATA
from demo.pages.spatial_view import SpatialWorkbench


def fixture(path, filename="meshes/unit.stl"):
    with ZipFile(path, "w") as z:
        xml = f"""<robot><link name="base"/><link name="wheel">
            <visual><geometry><mesh filename="{filename}" scale="0.001 0.001 0.001"/>
            </geometry></visual></link>
            <joint type="continuous"><parent link="base"/><child link="wheel"/>
            <origin xyz="0.1 0 0"/><axis xyz="0 1 0"/></joint></robot>"""
        for model in ("burger", "waffle_pi"):
            z.writestr(robot._ROOT+f"urdf/turtlebot3_{model}.urdf", xml)
        z.writestr(robot._ROOT+"meshes/unit.stl", bytes(80)+pack("<I12fH", 1, 0, 0, 1,
                    0, 0, 0, 300, 0, 0, 0, 100, 0, 0))


def main():
    app = QApplication.instance() or QApplication([])
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        board = SpatialWorkbench(root=root)
        board.resize(1120, 660)
        board.show()
        board.assets.setCurrentIndex(1)
        app.processEvents()
        assert board.robot is None and not board.robot_play.isEnabled()
        assert robot.FILE in board.status.text() and board.playrow.isHidden()
        fixture(root/robot.FILE, "meshes/../private.stl")
        try:
            robot.load(root/robot.FILE)
        except ValueError:
            pass
        else:
            raise AssertionError("不应接受跨目录引用")
        fixture(root / robot.FILE)
        board.reload.click()
        end = monotonic()+10.
        while board._job is not None and monotonic() < end:
            app.processEvents()
            sleep(.01)
        assert board.robot and board.view.diagnostics()["parts"] == 3, board.status.text()
        assert board.view.diagnostics()["missing_meshes"] == ()
        assert board.robot.wheels == ("wheel",)
        assert np.isclose(board.robot.meshes[0].bounds[1][0], .3)
        before = board.view._parts[-1].transform.copy()
        board._robot_seconds = .25
        board._robot_pose()
        assert not np.allclose(before, board.view._parts[-1].transform)
        assert not board.view.grab().isNull()
        board.robot_play.click()
        assert not board._robot_timer.isActive()
        board.robot_play.click()
        board.hide()
        assert not board._robot_timer.isActive()
        board.show()
        assert board._robot_timer.isActive()
        board.target.click()
        assert not board._robot_timer.isActive() and board.view._tool == "target"
        board.view._click((240, 230), False)
        draft = board.view.draft
        assert board.confirm.isEnabled()
        board.confirm.click()
        assert board.view.intent_state.phase == "accepted"
        QTest.qWait(550)
        assert board.view.intent_state.phase == "applied" and board.view.pose == draft
        board.outcome.set_current(1)
        board.target.click()
        board.view._click((290, 180), False)
        QTest.keyClick(board.view, Qt.Key_Return)
        assert board.view.intent_state.phase == "rejected" and board.view.pose == draft
        board.outcome.set_current(2)
        board.target.click()
        board.view._click((210, 200), False)
        board.confirm.click()
        assert board.view.pending_intent is not None and not board._ack_timer.isActive()
        board.assets.setCurrentIndex(0)
        assert board.view.pending_intent is None and not board._ack_timer.isActive()
        assert not board._robot_timer.isActive() and not board.view.scene.meshes
        board.hide()
        board.deleteLater()
        QTest.qWait(5)
    path = Path(os.getenv("UIKIT_SPATIAL_DATA", DATA)) / robot.FILE
    if path.is_file():
        for model in ("burger", "waffle_pi"):
            asset = robot.load(path, model)
            count = sum(len(a.faces) for a in asset.meshes)
            assert len(asset.entities) > 8 and count > 100000 and len(asset.wheels) >= 2
            assert any(e.sensor for e in asset.entities)
            board = SpatialWorkbench(root=path.parent)
            board._stop_job()
            board._show_robot(asset)
            assert board.view.diagnostics()["parts"] == len(asset.entities)
            assert not board.view.diagnostics()["missing_meshes"]
            board._robot_timer.stop()
            board.deleteLater()
            QTest.qWait(5)
            print(f"[通过] {model} 真实模型 {len(asset.entities)} 部件、{count:,} 个面")
    print("[通过] 可选资源、关节动画、生命周期、读取隔离与场景切换")


if __name__ == "__main__":
    main()
