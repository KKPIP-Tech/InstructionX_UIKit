# -*- coding: utf-8 -*-
"""普通标签和工作区共用的触控标签栏，保留 Qt 的绘制与输入行为。"""

from PySide6.QtCore import Property, QCoreApplication, QEvent, QSize, Qt
from PySide6.QtGui import QInputDevice, QMouseEvent
from PySide6.QtWidgets import QAbstractButton, QStyle, QTabBar, QTabWidget

from .i18n import bind_text, tr, watch
from .theme import T
from .tokens import DENSITY_PROFILES


class _TabBar(QTabBar):
    """按密度扩展标题和 Qt 关闭按钮，宿主附加的自定义按钮仍由宿主负责。"""

    def __init__(self, parent):
        super().__init__(parent)
        self._density = None
        self.setObjectName("qt_tabwidget_tabbar")
        self.setDrawBase(False)
        for name, key in (("ScrollLeftButton", "tab.scroll_left"),
                          ("ScrollRightButton", "tab.scroll_right")):
            button = self.findChild(QAbstractButton, name)
            if button is not None:
                bind_text(button, key, "accessibleName")
        watch(self)
        self._last_touch = -1

    def _touch_target(self, event):
        if (self.property("density") == "touch" and event.button() == Qt.LeftButton
                and event.pointingDevice().type() == QInputDevice.DeviceType.TouchScreen):
            return self.tabAt(event.position().toPoint())
        return -1

    def mousePressEvent(self, event):
        self._last_touch = self._touch_target(event)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        # 触屏双击容差可大于一个短标题。跨标签连点仍应依次选择。
        index = self._touch_target(event)
        if index >= 0 and (index != self._last_touch or index != self.currentIndex()):
            press = QMouseEvent(
                QEvent.MouseButtonPress, event.position(), event.scenePosition(),
                event.globalPosition(), event.button(), event.buttons(), event.modifiers(),
                event.pointingDevice(),
            )
            press.setTimestamp(event.timestamp())
            self.mousePressEvent(press)
            event.setAccepted(press.isAccepted())
            return
        super().mouseDoubleClickEvent(event)

    def _close_button(self, index):
        for side in (QTabBar.LeftSide, QTabBar.RightSide):
            button = self.tabButton(index, side)
            if getattr(button, "_uik_tab_close", False):
                return side, button
        return None, None

    def keyPressEvent(self, event):
        # Qt 标签的默认关闭按钮不在 Tab 焦点链中。只响应标题本身的按键，
        # 让内容编辑器、宿主快捷键和自定义按钮保留各自的行为。
        if (self.hasFocus() and event.key() == Qt.Key_Delete
                and event.modifiers() == Qt.NoModifier and self.tabsClosable()):
            index = self.currentIndex()
            if index >= 0 and self.isTabEnabled(index) and self.isTabVisible(index):
                _, button = self._close_button(index)
                if button is not None and button.isEnabled() and button.isVisibleTo(self):
                    event.accept()
                    if not event.isAutoRepeat():
                        self.tabCloseRequested.emit(index)
                    return
        super().keyPressEvent(event)

    def _adopt_close(self, index):
        """仅在 Qt 新建默认按钮时记录，避免按当前平台的左右习惯推测。"""
        position = self.style().styleHint(QStyle.SH_TabBar_CloseButtonPosition, None, self)
        button = self.tabButton(index, QTabBar.ButtonPosition(position))
        if self.tabsClosable() and isinstance(button, QAbstractButton):
            button._uik_tab_close = True

    def remove_close_button(self, index):
        side, button = self._close_button(index)
        if button is not None:
            self.setTabButton(index, side, None)
            button.deleteLater()

    def _retranslate(self):
        for index in range(self.count()):
            self._sync_close(index)

    def _sync_close(self, index):
        _, button = self._close_button(index)
        if button is None:
            return False
        label = tr(self, "tab.close", title=self.tabText(index)).strip()
        button.setAccessibleName(label)
        button.setToolTip(label)
        original = getattr(button, "_uik_close_constraints", None)
        if self.property("density") == "touch":
            if original is None:
                button._uik_close_constraints = (button.minimumSize(), button.maximumSize())
            side = DENSITY_PROFILES["touch"].hit_target
            button.setFixedSize(side, side)
            return True
        if original is not None:
            button.setMinimumSize(original[0])
            button.setMaximumSize(original[1])
            del button._uik_close_constraints
            button.resize(button.sizeHint())
            return True
        return False

    def _relayout(self):
        # QTabBar 缓存各项尺寸。通知样式变化可同时刷新命中、按钮位置和父布局。
        QCoreApplication.sendEvent(self, QEvent(QEvent.StyleChange))
        self.updateGeometry()

    # 只处理密度写入。销毁期的子控件事件继续由 Qt 直接分发，避免回调已失效的标签栏。
    @Property("QVariant")
    def density(self):
        return self._density

    @density.setter
    def density(self, value):
        if value == self._density:
            return
        self._density = value
        for index in range(self.count()):
            self._sync_close(index)
        self._relayout()

    def tabInserted(self, index):
        super().tabInserted(index)
        self._adopt_close(index)
        if self._sync_close(index):
            self._relayout()

    def tabSizeHint(self, index):
        size = super().tabSizeHint(index)
        if self.property("density") != "touch":
            return size
        side = DENSITY_PROFILES["touch"].hit_target
        _, close = self._close_button(index)
        length = side if close is None else 2 * side + int(T("space.1"))
        vertical = self.shape() in (
            QTabBar.RoundedWest, QTabBar.RoundedEast, QTabBar.TriangularWest, QTabBar.TriangularEast,
        )
        return size.expandedTo(QSize(side, length) if vertical else QSize(length, side))


def _set_tab_text(tabs: QTabWidget, index: int, text: str) -> None:
    """同步 Qt 标签标题和默认关闭按钮的无障碍名称。"""
    QTabWidget.setTabText(tabs, index, text)
    bar = tabs.tabBar()
    if isinstance(bar, _TabBar) and 0 <= index < tabs.count():
        bar._sync_close(index)


def _set_tabs_closable(tabs: QTabWidget, closable: bool) -> None:
    """在运行中启用关闭按钮时，同步已有标签的命中区域。"""
    changed = bool(closable) != tabs.tabsClosable()
    QTabWidget.setTabsClosable(tabs, closable)
    bar = tabs.tabBar()
    if changed and closable and isinstance(bar, _TabBar):
        for index in range(tabs.count()):
            bar._adopt_close(index)
            bar._sync_close(index)
        bar._relayout()
