# -*- coding: utf-8 -*-
"""FilterPanel 与 DataFilterProxyModel 的绑定测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import DataColumn, DataFilterProxyModel, DataModel
from InstructionX_UIKit.components.filter_panel import FilterPanel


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

    def proxy_binding_and_clear() -> None:
        model = DataModel(
            [DataColumn("name", "名称"), DataColumn("kind", "类型")],
            [{"name": "苹果", "kind": "水果"}, {"name": "白菜", "kind": "蔬菜"}],
        )
        proxy = DataFilterProxyModel()
        proxy.setSourceModel(model)
        panel = FilterPanel(proxy, placeholder="搜索")
        panel.set_filter_columns([0])
        changed = []
        cleared = []
        panel.filter_changed.connect(changed.append)
        panel.cleared.connect(lambda: cleared.append(True))
        panel.set_filter_text("苹果")
        assert panel.filter_text() == "苹果"
        assert proxy.filter_text() == "苹果"
        assert proxy.rowCount() == 1
        proxy.set_filter_text("白")
        assert panel.filter_text() == "白"
        panel.clear_filter()
        assert proxy.filter_text() == ""
        assert proxy.rowCount() == 2
        assert cleared == [True]
        assert changed == ["苹果", "白", ""]
        panel.deleteLater()

    def standalone_input_and_validation() -> None:
        panel = FilterPanel()
        values = []
        panel.filter_changed.connect(values.append)
        panel.set_placeholder_text("输入关键词")
        assert panel.search_input().placeholderText() == "输入关键词"
        panel.set_filter_text("测试")
        assert panel.filter_text() == "测试"
        panel.clear_filter()
        assert values == ["测试", ""]
        panel.set_filter_columns([0, 0, 2])
        assert panel.filter_columns() == (0, 2)
        try:
            panel.set_filter_columns([-1])
        except ValueError:
            pass
        else:
            raise AssertionError("负数过滤列未被拒绝")
        try:
            panel.set_proxy(object())
        except TypeError:
            pass
        else:
            raise AssertionError("非法代理模型未被拒绝")
        panel.deleteLater()

    def proxy_lifecycle() -> None:
        from PySide6.QtCore import QEvent

        previous = DataFilterProxyModel()
        panel = FilterPanel(previous)
        current = DataFilterProxyModel()
        panel.set_proxy(current)
        panel.set_filter_text("保留输入")
        previous.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        assert panel.proxy() is current
        current.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        panel.set_filter_columns([1])
        assert panel.proxy() is None and panel.filter_text() == "保留输入"
        try:
            panel.set_proxy(current)
        except ValueError:
            pass
        else:
            raise AssertionError("不能重新绑定已销毁的代理")
        values = []
        panel.filter_changed.connect(values.append)
        panel.clear_filter()
        panel.set_proxy(DataFilterProxyModel(panel))
        panel.set_filter_text("重绑")
        assert panel.proxy().filter_text() == "重绑"
        assert values == ["", "重绑"]
        panel.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)

    def last_reference() -> None:
        from PySide6.QtCore import QEvent
        from shiboken6 import isValid

        for _ in range(50):
            panel = FilterPanel(DataFilterProxyModel())
            panel.set_filter_text("临时")
            panel.deleteLater()
            app.sendPostedEvents(None, QEvent.DeferredDelete)
            assert not isValid(panel)

    check("代理绑定和清空", proxy_binding_and_clear)
    check("面板持有代理最后一个引用时连续销毁", last_reference)
    check("替换模型、宿主销毁代理、独立输入和重新绑定", proxy_lifecycle)
    check("独立输入和参数校验", standalone_input_and_validation)
    app.processEvents()
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
