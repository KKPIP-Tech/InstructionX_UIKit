# -*- coding: utf-8 -*-
"""QWidget 上下文菜单贡献契约、事件转换和 owner 生命周期测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QEvent, Qt
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtWidgets import QApplication, QLabel, QMenu

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import (
    ContextMenuContribution,
    ContextMenuContributionHost,
    ContextMenuContributionRegistry,
    ContextMenuRequest,
)


_FAILURES: list[str] = []


def check(name: str, callback) -> None:
    try:
        callback()
    except Exception as exc:
        _FAILURES.append(name)
        print(f"[失败] {name}: {exc}")
    else:
        print(f"[通过] {name}")


class _ProbeMenu(QMenu):
    shown_at: list[QPoint] = []

    def exec(self, pos=None, action=None):  # noqa: A003 - Qt API 名称
        self.shown_at.append(QPoint(pos) if pos is not None else QPoint())
        return None


def main() -> int:
    app = QApplication.instance() or QApplication([])

    def metadata_and_request() -> None:
        widget = QLabel("目标")
        request = ContextMenuRequest(
            widget,
            QPoint(2, 3),
            QPoint(20, 30),
            QContextMenuEvent.Mouse,
            {"row": 4},
        )
        assert request.widget is widget
        assert request.local_pos == QPoint(2, 3)
        assert request.global_pos == QPoint(20, 30)
        assert request.context == {"row": 4}
        contribution = ContextMenuContribution(
            "row-menu",
            "行菜单",
            owner="grid",
            factory=lambda req, parent: _ProbeMenu(parent),
            visible_when=lambda req: req.context["row"] == 4,
            enabled_when=lambda req: req.local_pos.x() == 2,
        )
        registry = ContextMenuContributionRegistry()
        assert registry.register(contribution) is contribution
        assert registry.menu_ids == ("row-menu",)
        assert registry.is_visible("row-menu", request)
        assert registry.is_enabled("row-menu", request)
        menu = registry.create("row-menu", request)
        assert isinstance(menu, QMenu)
        menu.deleteLater()
        widget.deleteLater()

    def event_conversion_and_lifecycle() -> None:
        widget = QLabel("目标")
        registry = ContextMenuContributionRegistry()
        seen: list[ContextMenuRequest] = []
        destroyed: list[str] = []
        shown: list[tuple[str, QLabel]] = []

        def build(request: ContextMenuRequest, parent):
            seen.append(request)
            return _ProbeMenu(parent)

        registry.register(ContextMenuContribution(
            "row-menu",
            "行菜单",
            owner="grid",
            factory=build,
            destroy=lambda menu: destroyed.append(menu.title()),
        ))
        host = ContextMenuContributionHost(registry)
        host.shown.connect(lambda menu_id, target: shown.append((menu_id, target)))
        widget.setContextMenuPolicy(Qt.CustomContextMenu)
        assert host.mount("row-menu", widget, {"row": 7})
        assert widget.contextMenuPolicy() == Qt.DefaultContextMenu
        event = QContextMenuEvent(
            QContextMenuEvent.Mouse,
            QPoint(4, 5),
            QPoint(40, 50),
        )
        assert host.eventFilter(widget, event)
        assert len(seen) == 1
        assert seen[0].widget is widget
        assert seen[0].local_pos == QPoint(4, 5)
        assert seen[0].global_pos == QPoint(40, 50)
        assert seen[0].context == {"row": 7}
        assert shown == [("row-menu", widget)]
        assert destroyed == ["行菜单"]
        assert host.refresh("row-menu", widget, {"row": 8})
        assert host.clear_owner("grid") == (("row-menu", widget),)
        assert host.bindings == ()
        assert widget.contextMenuPolicy() == Qt.CustomContextMenu
        assert host.clear_owner("grid") == ()
        widget.deleteLater()

    def visibility_and_unregister() -> None:
        widget = QLabel("目标")
        registry = ContextMenuContributionRegistry()
        registry.register(ContextMenuContribution(
            "conditional",
            "条件菜单",
            owner="plugin",
            factory=lambda _request, parent: _ProbeMenu(parent),
            visible_when=lambda request: bool(request.context.get("show")),
        ))
        host = ContextMenuContributionHost(registry)
        host.mount("conditional", widget, {"show": False})
        hidden = QContextMenuEvent(
            QContextMenuEvent.Mouse,
            QPoint(1, 1),
            QPoint(10, 10),
        )
        assert not host.eventFilter(widget, hidden)
        assert host.refresh("conditional", widget, {"show": True})
        assert registry.unregister("conditional")
        assert host.bindings == ()
        widget.deleteLater()

    def external_widget_destroy_clears_binding() -> None:
        widget = QLabel("外部销毁")
        registry = ContextMenuContributionRegistry()
        registry.register(ContextMenuContribution(
            "destroyed",
            "销毁菜单",
            factory=lambda _request, parent: _ProbeMenu(parent),
        ))
        host = ContextMenuContributionHost(registry)
        host.mount("destroyed", widget)
        widget.deleteLater()
        app.processEvents()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()
        assert len(host._bindings) == 0

    check("请求快照和注册表", metadata_and_request)
    check("Qt 事件转换与生命周期", event_conversion_and_lifecycle)
    check("可见性和注销清理", visibility_and_unregister)
    check("外部 QWidget 销毁清理绑定", external_widget_destroy_clears_binding)
    app.processEvents()
    if _FAILURES:
        print(f"\n失败 {_FAILURES}")
        return 1
    print("\n全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
