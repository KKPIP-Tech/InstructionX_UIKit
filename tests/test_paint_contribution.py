# -*- coding: utf-8 -*-
"""非 QWidget 绘制贡献注册表与透明图层宿主回归。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:\\Windows\\Fonts")

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QWidget

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import (  # noqa: E402
    PaintContribution,
    PaintContributionHost,
    PaintContributionRegistry,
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


def registry_contract() -> None:
    registry = PaintContributionRegistry()
    first = PaintContribution(
        "front", "前景", owner="sample", z_index=20,
        paint=lambda _painter, _rect, _context: None,
    )
    second = PaintContribution(
        "back", "背景", owner="sample", z_index=10,
        paint=lambda _painter, _rect, _context: None,
    )
    assert registry.register(first) is first
    assert registry.register(second) is second
    assert registry.paint_ids == ("back", "front")
    assert registry.contributions == (second, first)
    assert registry.owner_paint_ids("sample") == ("back", "front")
    try:
        registry.register(PaintContribution(
            "front", "重复", paint=lambda _p, _r, _c: None,
        ))
    except ValueError:
        pass
    else:
        raise AssertionError("重复绘制贡献 ID 未被拒绝")
    try:
        registry.register(PaintContribution("missing", "缺失"))
    except ValueError:
        pass
    else:
        raise AssertionError("缺失 paint 回调未被拒绝")
    assert registry.clear_owner("sample") == ("back", "front")
    assert registry.clear_owner("sample") == ()


def host_paints_layers_and_context() -> None:
    app = QApplication.instance() or QApplication([])
    target = QWidget()
    target.resize(120, 80)
    registry = PaintContributionRegistry()
    seen: list[tuple[str, object]] = []

    def paint_back(painter, rect, context):
        seen.append(("back", context))
        painter.fillRect(rect, QColor("#112233"))

    def paint_front(painter, _rect, context):
        seen.append(("front", context))
        painter.fillRect(QRectF(10, 10, 20, 20), QColor("#AABBCC"))

    registry.register(PaintContribution(
        "back", "背景", z_index=10, paint=paint_back,
    ))
    registry.register(PaintContribution(
        "front", "前景", z_index=20, paint=paint_front,
    ))
    host = PaintContributionHost(target, registry, {"value": 7})
    try:
        target.show()
        app.processEvents()
        image = host.overlay.grab().toImage()
        assert image.pixelColor(0, 0).name() == "#112233"
        assert image.pixelColor(15, 15).name() == "#aabbcc"
        assert seen[:2] == [
            ("back", {"value": 7}),
            ("front", {"value": 7}),
        ]
        host.set_context({"value": 9})
        app.processEvents()
        host.overlay.grab()
        assert seen[-2:] == [
            ("back", {"value": 9}),
            ("front", {"value": 9}),
        ]
    finally:
        host.dispose()
        target.deleteLater()
        app.processEvents()


def host_filters_visibility_errors_and_resize() -> None:
    app = QApplication.instance() or QApplication([])
    target = QWidget()
    target.resize(100, 60)
    registry = PaintContributionRegistry()
    enabled = {"visible": True, "enabled": True}
    paints: list[str] = []
    errors: list[tuple[str, str]] = []

    registry.register(PaintContribution(
        "conditional", "条件", paint=lambda _p, _r, _c: paints.append("ok"),
        visible_when=lambda context: bool(context["visible"]),
        enabled_when=lambda context: bool(context["enabled"]),
    ))

    def fail(_painter, _rect, _context):
        raise RuntimeError("绘制失败")

    registry.register(PaintContribution("bad", "异常", paint=fail))
    host = PaintContributionHost(target, registry, enabled)
    host.paint_error.connect(lambda paint_id, message: errors.append((paint_id, message)))
    changes: list[None] = []
    host.changed.connect(lambda: changes.append(None))
    try:
        target.show()
        app.processEvents()
        host.overlay.grab()
        assert paints and all(item == "ok" for item in paints)
        assert errors and errors[-1][0] == "bad"
        host.set_context({"visible": False, "enabled": True})
        app.processEvents()
        paints.clear()
        host.overlay.grab()
        assert paints == []
        host.set_context({"visible": True, "enabled": False})
        app.processEvents()
        host.overlay.grab()
        assert paints == []
        target.resize(180, 90)
        app.processEvents()
        assert host.overlay.size() == target.size()
        assert registry.unregister("bad")
        assert registry.unregister("bad") is False
        host.dispose()
        change_count = len(changes)
        registry.register(PaintContribution(
            "after-dispose", "释放后", paint=lambda _p, _r, _c: None,
        ))
        app.processEvents()
        assert len(changes) == change_count
    finally:
        host.dispose()
        target.deleteLater()
        app.processEvents()


def main() -> int:
    app = QApplication.instance() or QApplication([])
    check("绘制贡献注册表契约和 owner 清理", registry_contract)
    check("透明图层按层级绘制并传递上下文", host_paints_layers_and_context)
    check("可见性、启用状态、异常和缩放处理", host_filters_visibility_errors_and_resize)
    app.processEvents()
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
