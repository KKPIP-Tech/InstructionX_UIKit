# -*- coding: utf-8 -*-
"""宿主无关的非 QWidget 绘制贡献契约。

``PaintContribution`` 只描述一段由宿主提供的 QPainter 绘制回调。注册表
不保存业务数据，也不创建视觉对象。``PaintContributionHost`` 在目标
QWidget 上方维护透明、鼠标穿透的绘制图层，把当前上下文传给可见且启用的
贡献。目标控件仍由调用方持有，贡献回调只在目标控件的 GUI 线程绘制。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from PySide6.QtCore import QEvent, QObject, QRectF, Signal, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid as _is_valid

from ..tokens import TokenState
from ..theme import ThemeManager

__all__ = [
    "PaintContribution",
    "PaintContributionRegistry",
    "PaintContributionHost",
]


PaintCallback = Callable[[QPainter, QRectF, Any], Any]
PaintPredicate = Callable[[Any], bool]


@dataclass(frozen=True)
class PaintContribution:
    """一段非 QWidget 绘制贡献的稳定描述。

    ``paint`` 接收当前 ``QPainter``、目标区域和宿主上下文。回调不得保存
    painter，也不得在回调中执行业务流程。绘制顺序按 ``z_index`` 升序，
    相同层级保持注册顺序。
    """

    paint_id: str
    title: str
    owner: str = "core"
    version: str = "1.0"
    z_index: int = 0
    paint: PaintCallback | None = None
    visible_when: PaintPredicate | None = None
    enabled_when: PaintPredicate | None = None

    def __post_init__(self) -> None:
        values = {
            "paint_id": self.paint_id,
            "title": self.title,
            "owner": self.owner,
            "version": self.version,
        }
        for name, value in values.items():
            if value is None:
                raise ValueError(f"{name} 不能为空")
            value = str(value).strip()
            if not value:
                raise ValueError(f"{name} 不能为空")
            object.__setattr__(self, name, value)
        try:
            z_index = int(self.z_index)
        except (TypeError, ValueError) as exc:
            raise TypeError("z_index 必须是整数") from exc
        object.__setattr__(self, "z_index", z_index)
        for name in ("paint", "visible_when", "enabled_when"):
            callback = getattr(self, name)
            if callback is not None and not callable(callback):
                raise TypeError(f"{name} 必须可调用")

    def is_visible(self, context: Any = None) -> bool:
        """按宿主上下文判断贡献是否可见。"""
        return True if self.visible_when is None else bool(
            self.visible_when(context)
        )

    def is_enabled(self, context: Any = None) -> bool:
        """按宿主上下文判断贡献是否启用。"""
        return True if self.enabled_when is None else bool(
            self.enabled_when(context)
        )


class PaintContributionRegistry(QObject):
    """按稳定 ID 管理非 QWidget 绘制贡献。"""

    registered = Signal(str)
    unregistered = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._entries: dict[str, PaintContribution] = {}

    @property
    def paint_ids(self) -> tuple[str, ...]:
        """按绘制顺序返回贡献 ID。"""
        return tuple(
            contribution.paint_id
            for contribution in sorted(
                self._entries.values(), key=lambda item: item.z_index
            )
        )

    @property
    def contributions(self) -> tuple[PaintContribution, ...]:
        """返回按层级排序的不可变快照。"""
        return tuple(
            sorted(self._entries.values(), key=lambda item: item.z_index)
        )

    def register(self, contribution: PaintContribution) -> PaintContribution:
        """注册绘制贡献并返回原对象。"""
        if not isinstance(contribution, PaintContribution):
            raise TypeError("contribution 必须是 PaintContribution")
        if contribution.paint_id in self._entries:
            raise ValueError(f"绘制贡献 ID 已存在: {contribution.paint_id!r}")
        if contribution.paint is None:
            raise ValueError("绘制贡献必须提供 paint")
        self._entries[contribution.paint_id] = contribution
        self.registered.emit(contribution.paint_id)
        return contribution

    def contribution(self, paint_id: str) -> PaintContribution | None:
        """按 ID 获取绘制贡献描述。"""
        return self._entries.get(str(paint_id))

    def owner_paint_ids(self, owner: str) -> tuple[str, ...]:
        """返回指定 owner 拥有的绘制贡献 ID。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        return tuple(
            contribution.paint_id
            for contribution in self.contributions
            if contribution.owner == owner
        )

    def unregister(self, paint_id: str) -> bool:
        """注销绘制贡献，重复注销安全返回 ``False``。"""
        paint_id = str(paint_id)
        if self._entries.pop(paint_id, None) is None:
            return False
        self.unregistered.emit(paint_id)
        return True

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """清理 owner 的全部绘制贡献，重复调用保持幂等。"""
        if owner is None:
            raise ValueError("clear_owner 不接受 None")
        paint_ids = self.owner_paint_ids(owner)
        for paint_id in paint_ids:
            self.unregister(paint_id)
        return paint_ids

    def is_visible(self, paint_id: str, context: Any = None) -> bool:
        """查询贡献在当前上下文中的可见状态。"""
        contribution = self.contribution(paint_id)
        return contribution is not None and contribution.is_visible(context)

    def is_enabled(self, paint_id: str, context: Any = None) -> bool:
        """查询贡献在当前上下文中的启用状态。"""
        contribution = self.contribution(paint_id)
        return contribution is not None and contribution.is_enabled(context)


class _PaintOverlay(QWidget):
    """透明绘制图层，不接受鼠标和键盘输入。"""

    def __init__(self, host: "PaintContributionHost", parent: QWidget) -> None:
        super().__init__(parent)
        self._host = host
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAutoFillBackground(False)
        self.setObjectName("uikPaintContributionOverlay")

    def paintEvent(self, _event) -> None:
        if not _is_valid(self._host):
            return
        painter = QPainter(self)
        try:
            self._host._paint(painter, QRectF(self.rect()))
        finally:
            painter.end()


class PaintContributionHost(QObject):
    """把绘制贡献挂载到任意 QWidget 的透明图层。"""

    changed = Signal()
    paint_error = Signal(str, str)

    def __init__(
        self,
        target: QWidget,
        registry: PaintContributionRegistry,
        context: Any = None,
        parent: QObject | None = None,
    ) -> None:
        if not isinstance(target, QWidget):
            raise TypeError("target 必须是 QWidget")
        if not isinstance(registry, PaintContributionRegistry):
            raise TypeError("registry 必须是 PaintContributionRegistry")
        super().__init__(parent or target)
        self._target: QWidget | None = target
        self._registry = registry
        self._context = context
        self._disposed = False
        self._theme_manager = ThemeManager.instance()
        self._token_state = TokenState.instance()
        self._overlay = _PaintOverlay(self, target)
        self._overlay.hide()
        target.installEventFilter(self)
        target.destroyed.connect(self._on_target_destroyed)
        registry.registered.connect(self._on_registry_changed)
        registry.unregistered.connect(self._on_registry_changed)
        self._theme_manager.theme_changed.connect(self._on_theme_changed)
        self._token_state.token_changed.connect(self._on_token_changed)
        self._sync_overlay()

    @property
    def target(self) -> QWidget | None:
        """返回目标控件。"""
        return self._target

    @property
    def registry(self) -> PaintContributionRegistry:
        """返回绘制贡献注册表。"""
        return self._registry

    @property
    def overlay(self) -> QWidget | None:
        """返回透明绘制图层，供宿主进行截图或诊断。"""
        return self._overlay if _is_valid(self._overlay) else None

    @property
    def context(self) -> Any:
        """返回当前宿主上下文。"""
        return self._context

    def set_context(self, context: Any) -> None:
        """替换绘制上下文并请求重绘。"""
        self._context = context
        self.update()

    def update(self) -> None:
        """请求透明图层重绘。"""
        if self._disposed:
            return
        overlay = self.overlay
        if overlay is not None:
            overlay.update()
        self.changed.emit()

    def dispose(self) -> None:
        """解除目标事件过滤并释放透明图层。"""
        if self._disposed:
            return
        self._disposed = True
        target = self._target
        if target is not None and _is_valid(target):
            target.removeEventFilter(self)
        self._disconnect_signals()
        overlay = self.overlay
        self._target = None
        if overlay is not None:
            overlay.deleteLater()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if self._disposed:
            return False
        if watched is self._target and event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.Show,
            QEvent.Type.Hide,
        ):
            self._sync_overlay()
        return False

    def _sync_overlay(self) -> None:
        if self._disposed:
            return
        target = self._target
        overlay = self.overlay
        if target is None or overlay is None or not _is_valid(target):
            return
        overlay.setGeometry(target.rect())
        overlay.setVisible(target.isVisible())
        if target.isVisible():
            overlay.raise_()

    def _paint(self, painter: QPainter, rect: QRectF) -> None:
        if self._disposed:
            return
        for contribution in self._registry.contributions:
            if not contribution.is_visible(self._context):
                continue
            if not contribution.is_enabled(self._context):
                continue
            painter.save()
            try:
                contribution.paint(painter, rect, self._context)
            except Exception as exc:
                self.paint_error.emit(contribution.paint_id, str(exc))
            finally:
                painter.restore()

    def _on_registry_changed(self, _paint_id: str) -> None:
        self.update()

    def _on_theme_changed(self, *_args) -> None:
        self.update()

    def _on_token_changed(self, *_args) -> None:
        self.update()

    def _on_target_destroyed(self, *_args) -> None:
        self._disposed = True
        self._disconnect_signals()
        self._target = None
        self._overlay = None

    def _disconnect_signals(self) -> None:
        for signal, slot in (
            (self._registry.registered, self._on_registry_changed),
            (self._registry.unregistered, self._on_registry_changed),
            (self._theme_manager.theme_changed, self._on_theme_changed),
            (self._token_state.token_changed, self._on_token_changed),
        ):
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
