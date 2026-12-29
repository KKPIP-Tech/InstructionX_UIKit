# -*- coding: utf-8 -*-
"""宿主在快捷键添加信号中修改命令。单独核对注册表、Qt 子对象和真实按键效果。"""

from PySide6.QtGui import QKeySequence

from tests.test_invariant_commands import (
    APP, CommandRegistry, CommandSpec, QEvent, QShortcut, QTest, Qt, ShortcutManager,
    QWidget, checked_callbacks, dispose, wait_for_scene,
)


KEYS = {"A": "Ctrl+K", "B": "Ctrl+M"}
HOOKS = ("AA", "AB", "BA", "BB")
ACTIONS = ("refresh", "toggleA", "toggleB", "cancel", *HOOKS)


def samples():
    """从宿主正常使用出发，保留取消、替换、禁用后重启和多次往返。"""
    return {
        "直接刷新": ["refresh"],
        "撤销监听": ["AA", "cancel", "refresh"],
        "先禁用再安装": ["toggleA", "AA", "refresh", "toggleA"],
        "连续刷新": ["BB", "refresh", "refresh", "toggleB", "refresh"],
        "末项修改首项": ["BA", "refresh", "toggleA"],
        "两项均停用再恢复": ["toggleB", "toggleA", "toggleA", "toggleB"],
        "替换监听后生效": ["AA", "AB", "refresh", "toggleB"],
        "待添加项已经禁用": ["toggleB", "AB", "refresh", "toggleB"],
        "键已绑定时改变命令": ["AA", "toggleB", "toggleB", "toggleA", "refresh"],
    }


def observe(events):
    """每步返回后再读。最后单独记录关闭前后的按键效果，不能只检查内部字典。"""
    with checked_callbacks():
        host = QWidget()
        try:
            return _observe(host, events)
        finally:
            dispose(host)


def _observe(host, events):
    registry = CommandRegistry()
    calls = []
    for command, sequence in KEYS.items():
        registry.register(CommandSpec(command, "命令" + command, shortcut=sequence),
                          lambda key=command: calls.append(key))
    manager = ShortcutManager(host, registry)
    hook = ""

    def on_added(command):
        nonlocal hook
        if hook and hook[0] == command:
            target, hook = hook[1], ""
            if not registry.set_enabled(target, False):
                raise AssertionError("关闭已注册的命令失败")

    def state():
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        live = [item.key() for item in host.findChildren(QShortcut) if item.isEnabled()]
        return [
            *(int(registry.command(key).enabled) for key in KEYS),
            *(int(manager.shortcut(key) is not None) for key in KEYS),
            *(live.count(QKeySequence(seq)) for seq in KEYS.values()),
            HOOKS.index(hook) + 1 if hook else 0,
        ]

    manager.shortcut_added.connect(on_added)
    host.show()
    host.activateWindow()
    wait_for_scene(host.isActiveWindow, "等待快捷键宿主激活")
    states = [state()]
    for event in events:
        if event in HOOKS:
            hook = event
        elif event == "cancel":
            hook = ""
        elif event == "refresh":
            manager.refresh()
        elif event in ("toggleA", "toggleB"):
            key = event[-1]
            if not registry.set_enabled(key, not registry.command(key).enabled):
                raise AssertionError("切换已注册的命令失败")
        else:
            raise ValueError(f"无法回放快捷键事件 {event!r}")
        states.append(state())

    if calls or not host.isActiveWindow():
        raise AssertionError("尚未按键就触发回调或已经失去输入焦点")
    ambiguous = []
    for item in host.findChildren(QShortcut):
        item.activatedAmbiguously.connect(lambda: ambiguous.append(True))
    QTest.keyClick(host, Qt.Key_M, Qt.ControlModifier)
    before = dict(calls=calls.copy(), ambiguous=len(ambiguous))
    manager.close()
    closed = state()
    calls.clear()
    ambiguous.clear()
    QTest.keyClick(host, Qt.Key_M, Qt.ControlModifier)
    after = dict(calls=calls.copy(), ambiguous=len(ambiguous))
    return dict(states=states, before=before, closed=closed, after=after)


def violates(state):
    """从绑定的使用约定独立检查两种命令状态，允许两条命令都关闭。"""
    enabled = state[:2]
    return state[2:4] != enabled or state[4:6] != enabled
