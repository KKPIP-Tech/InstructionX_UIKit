# -*- coding: utf-8 -*-
"""ClipboardManager 文本、MIME 载荷和生命周期测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import ClipboardManager


_FAILURES: list[str] = []


def check(name: str, callback) -> None:
    try:
        callback()
    except Exception as exc:
        _FAILURES.append(name)
        print(f"[失败] {name}: {exc}")
    else:
        print(f"[通过] {name}")


def main() -> int:
    app = QApplication.instance() or QApplication([])

    def text_and_mime_roundtrip() -> None:
        manager = ClipboardManager()
        changes: list[tuple[str, ...]] = []
        manager.changed.connect(changes.append)
        manager.set_text("UIKit 文本")
        app.processEvents()
        assert manager.text == "UIKit 文本"
        manager.set_data(
            "application/x-uikit-node",
            bytearray(b"node-1"),
            text="节点一",
        )
        app.processEvents()
        assert manager.text == "节点一"
        assert manager.has_format("application/x-uikit-node")
        assert manager.data("application/x-uikit-node") == b"node-1"
        assert "application/x-uikit-node" in manager.formats
        assert changes
        manager.close()

    def clear_and_validate() -> None:
        manager = ClipboardManager()
        manager.set_text("temporary")
        manager.clear()
        app.processEvents()
        assert manager.text == ""
        assert manager.formats == ()
        assert manager.data("application/x-missing") is None
        for mime_type in ("", "  "):
            try:
                manager.set_data(mime_type, b"x")
            except ValueError:
                pass
            else:
                raise AssertionError("空 MIME 类型未被拒绝")
        try:
            manager.set_data("text/plain", "text")
        except TypeError:
            pass
        else:
            raise AssertionError("字符串 MIME 载荷未被拒绝")
        manager.close()

    check("文本和 MIME 载荷往返", text_and_mime_roundtrip)
    check("清空和参数校验", clear_and_validate)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
