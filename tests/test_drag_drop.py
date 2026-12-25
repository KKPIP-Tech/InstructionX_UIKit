# -*- coding: utf-8 -*-
"""DragDropManager MIME 协议和生命周期测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QApplication, QWidget

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import DragDropManager, DragDropPayload


_FAILURES: list[str] = []


def check(name: str, callback) -> None:
    try:
        callback()
    except Exception as exc:
        _FAILURES.append(name)
        print(f"[失败] {name}: {exc}")
    else:
        print(f"[通过] {name}")


def make_drop_event(mime: QMimeData) -> QDropEvent:
    return QDropEvent(
        QPointF(2, 2),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )


def main() -> int:
    app = QApplication.instance() or QApplication([])

    def accepts_mime_and_emits_payload() -> None:
        target = QWidget()
        target.show()
        app.processEvents()
        manager = DragDropManager(target)
        received: list[DragDropPayload] = []
        states: list[bool] = []
        manager.drag_state_changed.connect(states.append)
        manager.payload_dropped.connect(
            lambda payload, accepted: received.append(payload) if accepted else None
        )
        manager.register("application/x-uikit", lambda payload: received.append(payload))
        mime = QMimeData()
        mime.setData("application/x-uikit", b"node-1")
        enter = QDragEnterEvent(
            QPoint(2, 2),
            Qt.DropAction.CopyAction,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        assert manager.eventFilter(target, enter)
        assert enter.isAccepted()
        assert manager.drag_active
        drop = make_drop_event(mime)
        assert manager.eventFilter(target, drop)
        assert drop.isAccepted()
        assert received[0].mime_type == "application/x-uikit"
        assert received[0].data == b"node-1"
        assert states == [True, False]
        manager.close()
        target.close()

    def rejects_handler_and_restores_target() -> None:
        target = QWidget()
        assert target.acceptDrops() is False
        manager = DragDropManager(target)
        manager.register("application/x-reject", lambda _payload: False)
        assert manager.accepts("application/x-reject")
        mime = QMimeData()
        mime.setData("application/x-reject", b"bad")
        drop = make_drop_event(mime)
        assert manager.eventFilter(target, drop)
        assert not drop.isAccepted()
        assert manager.unregister("application/x-reject")
        assert not manager.unregister("application/x-reject")
        manager.close()
        assert target.acceptDrops() is False
        target.close()

    def validate_payload_and_registration() -> None:
        assert DragDropPayload("text/plain", bytearray(b"ok")).data == b"ok"
        for value in ("", "  "):
            try:
                DragDropPayload(value, b"x")
            except ValueError:
                pass
            else:
                raise AssertionError("空 MIME 类型未被拒绝")
        try:
            DragDropPayload("text/plain", "text")
        except TypeError:
            pass
        else:
            raise AssertionError("字符串载荷未被拒绝")
        target = QWidget()
        manager = DragDropManager(target)
        manager.register("text/plain")
        try:
            manager.register("text/plain")
        except ValueError:
            pass
        else:
            raise AssertionError("重复 MIME 类型未被拒绝")
        manager.close()
        target.close()

    check("MIME 拖放载荷和状态信号", accepts_mime_and_emits_payload)
    check("处理器拒绝和目标状态恢复", rejects_handler_and_restores_target)
    check("载荷与注册参数校验", validate_payload_and_registration)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
