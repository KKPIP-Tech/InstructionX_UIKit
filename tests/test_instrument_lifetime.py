# -*- coding: utf-8 -*-
"""真实 Qt 事件循环下的仪表调度、回放和释放。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from threading import Thread
from unittest import TestCase

from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from InstructionX_UIKit import set_language
from InstructionX_UIKit._instruments.base import DataInstrument
from InstructionX_UIKit._instruments.model import Reading
from demo.instruments.replay import Replay


class Meter(DataInstrument):
    _fields = {"heading": "deg", "selected_heading": "deg?", "reference": "str"}
    _defaults = {"tick_deg": 5, "enabled": True}
    _limits = {"tick_deg": (1, 30)}


def check_surface_messages():
    """设备创建后切换语言，缺省原因跟随翻译目录和实例文案，保留设备错误原文。"""
    from PySide6.QtWidgets import QWidget
    from shiboken6 import delete

    from InstructionX_UIKit import set_translations, translation_catalog
    from InstructionX_UIKit.components import EngineAlertDisplay, SyntheticVisionView, WeatherRadar
    from InstructionX_UIKit._instruments.echo_rhi import EchoSurface
    from InstructionX_UIKit._instruments.panel_canvas import PanelSurface
    from InstructionX_UIKit._instruments.vision_canvas import SceneSurface

    for owner_type, surface_type, key in (
        (WeatherRadar, EchoSurface, "echo_init_failed"),
        (EngineAlertDisplay, PanelSurface, "panel_unavailable"),
        (SyntheticVisionView, SceneSurface, "vision_unavailable"),
    ):
        owner = owner_type()
        try:
            full_key = "instrument." + key
            for language in ("zh_CN", "en"):
                surface = surface_type(owner)
                messages = []
                surface.failed.connect(messages.append)
                set_language(language, root=owner)
                surface.renderFailed.emit()
                surface.renderFailed.emit()
                surface._fail("重复信号")
                catalog = translation_catalog(language)
                assert messages == [catalog[full_key]], (key, messages)
                if language == "en":
                    template = "panel_fallback" if surface_type is PanelSurface else "viewport_fallback"
                    log = catalog["instrument." + template].format(
                        component=owner_type.__name__, reason=messages[0])
                    assert messages[0] and messages[0] in log and owner_type.__name__ in log
                    assert not any("\u4e00" <= char <= "\u9fff" for char in log), log
                delete(surface)
            set_translations({full_key: "自定义目录"}, root=owner)
            for override, reason, expected in (
                ({}, None, "自定义目录"),
                ({key: "实例文案"}, "", "实例文案"),
                ({key: ""}, None, ""),
                ({key: "实例文案"}, RuntimeError("设备 7"), "设备 7"),
            ):
                surface = surface_type(owner)
                messages = []
                surface.failed.connect(messages.append)
                owner.set_texts(override)
                surface._fail(reason)
                assert messages == [expected], (key, messages)
                delete(surface)
        finally:
            delete(owner)
    host = QWidget()
    try:
        surface = EchoSurface(host)
        messages = []
        surface.failed.connect(messages.append)
        set_language("en", root=host)
        surface.renderFailed.emit()
        assert messages == [translation_catalog("en")["instrument.echo_init_failed"]]
    finally:
        delete(host)
    print("[通过] 回波、面板与视景的故障信号、语言切换、文案覆盖与原始原因")


def main():
    app = QApplication([])
    check_surface_messages()
    history = []
    replay = Replay("A05")
    meter = Meter(clock=replay.clock)
    meter.quality_changed.connect(lambda *args: history.append(args))
    def deliver(step):
        if step.reconnect:
            meter.activate_session("A05", step.packet.meta.session)
        if step.packet is not None:
            meter.set_data(step.packet)
        else:
            meter.refresh_data()
    meter.show()
    replay.seek(len(replay.steps)-1, meter.reset_stream, deliver)
    assert meter.quality("heading") == "stale" and meter.data()["heading"] == 82
    assert [x[2] for x in history if x[0] == "heading"] == ["valid", "stale", "valid", "stale"]
    replay.seek(0, meter.reset_stream, deliver)
    assert meter.data()["heading"] == 359 and meter._expiry.isActive()
    for _ in range(5):
        meter.hide()
        assert not meter._expiry.isActive()
        meter.show()
        assert meter._expiry.isActive()
    meter.on_ui_deactivated()
    assert not meter._expiry.isActive()
    replay.clock.set_time(2)
    meter.on_ui_activated()
    assert not meter._expiry.isActive() and meter.quality("heading") == "stale"
    set_language("en", root=meter)
    assert "Expired" in meter.accessibleDescription()
    meter.set_texts(title="", stale="LOST", heading="HDG")
    assert meter.accessibleName() == "" and "HDG" in meter.accessibleDescription()
    assert "LOST" in meter.accessibleDescription()
    meter.set_config(tick_deg=10)
    with TestCase().assertRaises(ValueError):
        meter.set_config(tick_deg=0, enabled=False)
    with TestCase().assertRaises(TypeError):
        meter.set_config(tick_deg=3, extra=True)
    assert meter.config() == {"tick_deg": 10, "enabled": True}
    issues = []
    def worker():
        try:
            meter.set_data(None)
        except RuntimeError:
            issues.append(True)
    thread = Thread(target=worker)
    thread.start()
    thread.join()
    assert issues == [True]
    QTest.keyClick(meter, Qt.Key_Return)
    assert meter._details and not meter.grab().isNull()
    QTest.keyClick(meter, Qt.Key_Escape)
    assert not meter._details
    meter.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not isValid(meter)
    live = Meter()
    live.show()
    live.set_data({"heading": Reading(0, ttl_s=.04), "selected_heading": 20})
    assert live._expiry.isActive()
    for _ in range(20):
        QTest.qWait(15)
        if live.quality("heading") == "stale":
            break
    assert live.quality("heading") == "stale" and live.quality("selected_heading") == "valid"
    assert not live._expiry.isActive()
    live.close()
    print("[通过] 原生到期事件、历史重放、隐藏恢复、翻译、线程边界和销毁")


if __name__ == "__main__":
    main()
