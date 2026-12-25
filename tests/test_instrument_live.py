# -*- coding: utf-8 -*-
"""在真实演示页检查连续输入、手动接管和休眠。固定画面测试另外主动暂停。"""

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
from shiboken6 import delete, isValid

from InstructionX_UIKit import ThemeManager
from demo.instruments.catalog import _create
from demo.instruments.live import LiveBar
from demo.instruments.page import Playback
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene


def open_demo(code):
    page = _create(code)
    page.setAttribute(Qt.WA_ShowWithoutActivating)
    page.setWindowFlag(Qt.WindowStaysOnBottomHint)
    page.resize(940, 760)
    live = page.findChild(LiveBar)
    assert live is not None and not live._timer.isActive(), code
    page.show()
    wait_for_scene(lambda: live.seconds > 0, code+" 进入实时模拟")
    assert live.running and live._timer.isActive() and not live.manual
    return page, live


def check_inputs():
    for code in "A01 A02 A03 A04 A05 A06 A07 B01 B02 M01 M02 M03 M04 M05 M06 B03".split():
        page, live = open_demo(code)
        lab = getattr(page, "instrument_lab", None)
        playback = page.findChild(Playback)
        view = lab.view if lab else playback.view
        first = view._channels.packet
        first_image = view.grab().toImage()
        initial = live.seconds
        wait_for_scene(lambda: live.seconds >= initial+.18 and first != view._channels.packet
                       and first_image != view.grab().toImage(), code+" 连续输入和画面更新")
        assert first != view._channels.packet and all(view.quality(k) == "valid" for k in first), code
        assert first_image != view.grab().toImage(), code
        if playback:
            if code in ("B01", "B02"):
                playback.swap.click()
                assert playback.stack.currentWidget() is not view
                assert all(v.frame() == view.frame() for v in playback.views)
            playback.play.click()
            assert not live._timer.isActive() and playback._timer.isActive()
            playback.seek(1)
            assert playback.replay.index == 1 and not playback._timer.isActive()
            live.restart.click()
            assert live._timer.isActive() and not playback._timer.isActive()
        live.toggle.click()
        paused = view._channels.packet
        assert not live._timer.isActive() and not live.running
        page.hide()
        page.show()
        QTest.qWait(44)
        assert view._channels.packet is paused
        live.rate.set_current(2)
        live.toggle.click()
        wait_for_scene(lambda: view._channels.packet is not paused, code+" 从暂停处继续")
        delete(page)
        assert not isValid(live)
    print("[通过] 飞行与航行基本读数、六联表、主飞显、操船面板的自动更新和回放互斥")


def check_editor():
    page, live = open_demo("A01")
    lab = page.instrument_lab
    QTest.mouseClick(lab.number, Qt.LeftButton)
    lab.number.setValue(84)
    QTest.qWait(72)
    assert lab.view._value("ias") == 84 and live.manual and not live._timer.isActive()
    live.toggle.click()
    lab.state.setCurrentIndex(4)
    QTest.qWait(72)
    assert lab.view.quality("ias") == "invalid" and live.manual
    live.restart.click()
    assert lab.view.quality("ias") == "valid" and live.seconds == 0
    lab.clear()
    QTest.qWait(42)
    assert not live._timer.isActive() and lab.view.data() is None
    lab.restore()
    assert lab.view._value("ias") == 112 and live.manual
    delete(page)
    print("[通过] 编辑、故障注入、清空与恢复均不会被模拟覆盖")


def check_lifecycle():
    page, live = open_demo("A01")
    page.resize(450, 380)
    QApplication.processEvents()
    bar = page.verticalScrollBar()
    bar.setValue(bar.maximum())
    QApplication.processEvents()
    assert live.running and not live._timer.isActive()
    stamp = live.seconds
    QTest.qWait(64)
    assert live.seconds == stamp
    bar.setValue(0)
    wait_for_scene(lambda: live.seconds > stamp, "滚动可见")
    page.showMinimized()
    wait_for_scene(lambda: not live._timer.isActive(), "最小化暂停")
    stamp = live.seconds
    QTest.qWait(48)
    assert live.seconds == stamp
    page.showNormal()
    wait_for_scene(lambda: live.seconds > stamp, "还原后继续")
    for _ in range(12):
        page.hide()
        assert not live._timer.isActive()
        page.show()
        QApplication.processEvents()
        assert live._timer.isActive()
    delete(page)
    QApplication.processEvents()
    print("[通过] 完全滚出、最小化、切页、反复显隐与销毁")


def check_sweeps():
    import numpy as np
    for code in ("R01", "R02"):
        page, live = open_demo(code)
        play = page.findChild(Playback)
        view = play.view
        first = view.echo_frame()
        assert view.scan_state() == "echo" and play.sweep.isVisible()
        wait_for_scene(lambda: not np.array_equal(first["intensity"], view.echo_frame()["intensity"]),
                       code+" 扫描强度变化")
        if code == "R01":
            QTest.keyClick(view, Qt.Key_V)
            assert view.scan_state() == "echo" and view._grid.cells.shape == (73, 104)
            vertical = view.echo_frame()
            wait_for_scene(lambda: not np.array_equal(vertical["intensity"], view.echo_frame()["intensity"]),
                           "仰角剖面随时间变化")
            QTest.keyClick(view, Qt.Key_H)
            assert view._grid.has_blocked
        else:
            QTest.keyClick(view, Qt.Key_H)
            assert view.config()["orientation"] == "heading"
        view.set_cursor(15, 3)
        stamp = live.seconds
        wait_for_scene(lambda: live.seconds > stamp, "继续扫描")
        assert view.cursor_position() == (15, 3)
        play.forward.click()
        assert not play.sweep.isVisible() and play.replay.index == 0
        live.toggle.click()
        assert play.sweep.isVisible()
        play.scan.click()
        assert not play.sweep.isVisible() and not live.running
        delete(page)
    print("[通过] 气象雷达两种切片、遮蔽区、船用扫描、量测和样本接管")


def check_sonar_history():
    import numpy as np
    from demo.instruments.live_sonar import source

    for code in ("R21", "R22", "R23"):
        page, live = open_demo(code)
        view = live.view
        assert view._scan is not None and live._timer.isActive()
        build, _ = source(code, page.instrument_lab.initial)
        for t in (1., 14.75, 63., 126.25):
            first, second = build(t), build(t+.25)
            if code == "R21":
                assert first["at"][1:] == second["at"][:-1]
                assert np.array_equal(first["strength"][:, 1:], second["strength"][:, :-1])
                assert np.array_equal(first["valid"][1:], second["valid"][:-1])
            elif code == "R23":
                assert first["times"][2:] == second["times"][:-2]
                for key in ("port", "starboard", "valid"):
                    assert np.array_equal(first[key][2:], second[key][:-2])
            else:
                assert not np.array_equal(first["bins"], second["bins"])
                assert np.array_equal(first["covered"], second["covered"])
        old = view._scan
        wait_for_scene(lambda: view._scan is not old, code+" 收到新一帧")
        QTest.keyClick(view, Qt.Key_Space)
        old, packet = view._scan, view.echo_frame()
        wait_for_scene(lambda: view.echo_frame() is not packet, code+" 冻结期间仍有新帧")
        assert view.is_frozen() and old is view._scan and live._timer.isActive()
        QTest.keyClick(view, Qt.Key_Space)
        assert not view.is_frozen() and old is not view._scan
        QTest.keyClick(view, Qt.Key_Right)
        assert not live._timer.isActive()
        delete(page)
    print("[通过] 三种声呐逐帧重叠采样与掩码、冻结窗口、最新帧和手工选点")


def check_avionics():
    from math import hypot
    from InstructionX_UIKit._instruments.geo import east_north

    for code in ("B06", "B14", "R12", "B13"):
        page, live = open_demo(code)
        w = live.view
        old = w._channels.packet
        wait_for_scene(lambda: old != w._channels.packet, code+" 新位姿")
        if code == "R12":
            assert w.is_registered() and w.view_state()["pose_at"] > old["pose_at"]
        if code == "B06":
            assert w.projection_ready() and w._director() and w._vector()
            page.instrument_lab.choices.setCurrentIndex(1)
            assert not live.running and not w.projection_ready()
            live.restart.click()
            assert w.projection_ready()
        if code == "B13":
            fixed = w._home_point()
            assert fixed is not None and w._map.map_transform()
            wait_for_scene(lambda: w.frame()["path"] != old["path"], "追加实际轨迹")
            assert hypot(*east_north(fixed, w._home_point())) < .1
            for time in (0., 3., 10., 3600., 86400.):
                sample = live._build(time)
                assert len(sample["path"]) <= 40
                assert all(37.04 <= lat <= 38.55 and -123.2 <= lon <= -121.55 for lat, lon in sample["path"])
            w.select_vehicle("U12")
            assert not live._timer.isActive() and w.frame() is None and not live.isEnabled()
            wait_for_scene(lambda: w.frame() is not None and live.seconds > 0, "切至第二架载具")
            assert w.frame()["vehicle"] == "U12" and len(w.frame()["link"]["age"]) == 1
            assert w._map.map_transform().surface_id == "U12"
            live.toggle.click()
            w.select_vehicle("U07")
            wait_for_scene(lambda: w.frame() is not None, "切回并保持手动暂停")
            assert not live.running and w.frame()["vehicle"] == "U07"
        delete(page)
    print("[通过] 视景、平视指引、悬停与返航点配准，载具切换隔离")


def check_family(ids):
    for code in ids.split():
        page, live = open_demo(code)
        lab = page.instrument_lab
        view = lab.view
        live.pause()
        required = [k for k in view._fields if not view._fields[k].endswith("?")
                    and view.quality(k) == "valid"]
        first = None
        changed = False
        for t in (0., .5, 2.3, 3.4, 4.1, 7.5, 11.4, 16., 60., 3600.):
            packet = live._build(t)
            if packet is None:
                continue
            live._publish(packet)
            assert all(view.quality(k) == "valid" for k in required), (code, t, view._channels.states)
            image = view.grab().toImage()
            assert not image.isNull()
            if first is None:
                first = image
            changed |= first != image
        assert changed, (code, "仪表画面未随通道更新")
        if lab.scenarios:
            live.restart.click()
            lab.choices.setCurrentIndex(1)
            assert not live.running and live.manual
            live.toggle.click()
            assert live.running and lab.choices.currentIndex() == 0
            assert all(view.quality(k) == "valid" for k in required), code
        delete(page)
        QApplication.processEvents()
    print("[通过]", len(ids.split()), "个交互示例连续绘制、必填通道、场景接管与模拟重新接入")


def check_flight_channels():
    check_family("A09 A10 A11 A12 A14 A15 A16 A17 A19 A20 A22 A28 A29 A30 A31 A32 A33 A34 A35 A36 A37 A38 A39 A40 A41 A42 A43 A44 A45 A46 A47 A48 A49 A50")


def check_sailing_channels():
    check_family("M07 M08 M09 M10 M12 M13 M14 M15 M32 M33 M34 M35 M36 M38 M39 M40 M46")
    from demo.instruments.live_sailing import route, sailing
    from demo.manual.examples import lessons

    anchor = lessons()["anchor_watch_plot"].build()
    watch = route("M15", anchor.data(), 3600.)
    assert len(watch["track"]) == 25
    assert all(37.04 <= item["pos"][0] <= 38.55 and -123.2 <= item["pos"][1] <= -121.55
               for item in watch["track"])
    delete(anchor)
    wind = lessons()["wind_shift_history"].build()
    a, b = (sailing("M40", wind.data(), t) for t in (3600., 3600.25))
    assert len(a["samples"]) == len(b["samples"]) == 91
    assert a["samples"][1:] == b["samples"][:-1]
    delete(wind)


def check_marine_channels():
    check_family("M11 M17 M18 M19 M20 M21 M22 M23 M24 M25 M26 M27 M28 M29 M30 M31 M41 M42 M45 B11 B12")
    page, live = open_demo("M30")
    view = live.view
    assert view._pulse.isActive()
    live.toggle.click()
    assert not view._pulse.isActive()
    page.instrument_lab.choices.setCurrentIndex(1)
    assert live.manual and not view._pulse.isActive()
    page.instrument_lab.choices.setCurrentIndex(2)
    assert view._pulse.isActive() and not live._timer.isActive()
    page.hide()
    assert not view._pulse.isActive()
    page.show()
    assert view._pulse.isActive()
    delete(page)


def check_navigation_channels():
    check_family("R05 R06 R09 R13 R14 R24 B04 B05 B08 B09 B10")
    for code in ("B04", "B05", "B09", "B10", "R06", "R13", "R14", "R24"):
        page, live = open_demo(code)
        w = live.view
        live.pause()
        if code == "B05":
            w.set_active_page("ENG")
        if code == "B09":
            w.set_active_page("HYD")
        for t in (0., .5, 2., 8., 19., 37., 120., 3600.):
            live._publish(live._build(t))
            QApplication.processEvents()
            if code == "B10":
                assert w._coincident()
                assert all(w.target_position(side, "AIS", "T17") for side in ("radar", "chart"))
            if code == "B04":
                assert w._available("radar") and w._available("traffic") and w.instrument("map_data").map_transform()
            if code in ("R13", "R14", "R24"):
                assert w.map_transform()
                lat, lon = w.view_state()["own"]
                assert 37.04 <= lat <= 38.55 and -123.2 <= lon <= -121.55
            if code == "R06":
                assert w.target_position("TCAS", "301") and w.target_position("TCAS", "402") is None
            if code in ("B05", "B09"):
                assert w.active_page() == ("ENG" if code == "B05" else "HYD")
        delete(page)
    print("[通过] 动态海陆图源范围、缺方位目标、雷达与海图配准及用户选择保持")


def check_state_channels():
    check_family("C03 C04 C06")
    page, live = open_demo("C04")
    live.pause()
    for t, expected in ((0., "stale"), (2., "valid"), (8., "valid"), (9., "stale")):
        live._publish(live._build(t))
        assert live.view.channel_state("HDG") == expected
        assert all(live.view.channel_state(k) == "valid" for k in ("COG", "STW", "DEPTH"))
    delete(page)
    page, live = open_demo("C06")
    live.pause()
    for t in (0., 2., 9., 3600.):
        first, second = live._build(t)["packs"]
        assert first["current"] > 0 > second["current"] and first["power"] > 0 > second["power"]
        assert first["estimated"].tzinfo and first["remaining"] > 0
        assert second["estimated"] is None and second["remaining"] is None
    delete(page)


def verify_layers(ids):
    import numpy as np
    from demo.instruments.overlays import MOUNTS, sections_for
    from InstructionX_UIKit.components import ComboBox

    names = {MOUNTS[code][2]: code for code in ids.split()}
    for host in dict.fromkeys(MOUNTS[code][0] for code in ids.split()):
        for section in sections_for(host):
            if (code := names.get(section.instrument_anchor)) is None:
                delete(section)
                continue
            live = section.live
            view = live.view
            layer = view.layers()[-1]
            section.resize(816, 804)
            section.setAttribute(Qt.WA_ShowWithoutActivating)
            section.setWindowFlag(Qt.WindowStaysOnBottomHint)
            section.show()
            wait_for_scene(lambda: live.seconds > 0, code+" 图层开始运行")
            live.pause()
            read_edit = None
            if code == "R10":
                assert live._history and view.center_position()
                center = view.center_position()
                received = layer.data()
                times = layer.product_times()
                live.rewind()
                assert layer.selected_time() == times[0] and layer._problem() == "stale"
                assert "历史回放" in live.status.text()
                QTest.keyClick(view, Qt.Key_Right)
                assert not live.running and live.seconds == 2. and not live._timer.isActive()
                assert layer.selected_time() == times[1] and not layer._problem()
            if code == "R16":
                surface = view.map_transform()
                QTest.keyClick(view, Qt.Key_Tab)
                assert layer._selected == 6 and layer._ready()
            if code in ("R04", "R18", "R19"):
                original = layer.data()
                if code == "R04":
                    read_edit = layer.markers
                elif code == "R18":
                    QTest.keyClick(view, Qt.Key_P)
                    read_edit = lambda: layer.line_values(layer._current)
                else:
                    read_edit = layer.draft_vertices
                before = read_edit()
                QTest.keyClick(view, Qt.Key_Right)
                if code == "R19":
                    QTest.keyClick(view, Qt.Key_Return)
                draft = read_edit()
                assert draft and draft != before
                QTest.keyClick(view, Qt.Key_H)
                initial = live._build(0.)["intensity"]
                assert initial.shape == (720, 192) and initial[636, 115] == 3
            first = None
            changed = False
            for t in (0., 1., 3., 4., 7., 9., 16., 21., 3600.):
                if (packet := live._build(t)) is not None:
                    live._publish(packet)
                image = view.grab().toImage()
                assert not image.isNull()
                if first is None:
                    first = image
                changed |= first != image
                if code == "R03":
                    assert {k: layer.quality(k) for k in layer.targets()} == {"AIS": "valid", "TT": "valid"}
                    assert layer.targets()["TT"]["tracks"][-1]["pos"] == (37.772, -122.423)
                if read_edit:
                    assert view.config()["orientation"] == "heading"
                    assert view.scan_state() == "echo" and layer.data() is original
                    assert draft == read_edit() and (code != "R19" or layer.is_pending())
                    if t:
                        assert not np.array_equal(view.echo_frame()["intensity"], initial)
                if code == "M16":
                    assert layer.data()["initial"] == (37.785, -122.419)
                    assert layer.data()["updated_at"] > layer.data()["at"]
                if code == "R16":
                    assert layer._selected == 6 and layer._ready() and view.viewport_revision() == 8
                    assert view.map_transform() is surface and view.project(view.view_state()["own"])
                if code == "R10":
                    assert layer.selected_time() == times[int(t/2) % len(times)]
                    assert layer.data() is received and view.center_position() == center
                if code == "R17":
                    assert live._build(t+4)["points"][1] == layer.data()["points"][0]
                if code == "R11":
                    assert len(layer.data()["events"]) <= 25 and layer.data()["events"][2]["range"] is None
                if code == "A21":
                    assert layer.data()["current"]+1000 == view.frame()["baro_altitude"]["altitude"]
                    assert layer.data()["reached"] == (layer.data()["current"] <= 200)
                if code == "C10":
                    rows = layer.data()["channels"]
                    assert rows[2]["value"] is None and rows[3]["value"] == 0
                if code == "A08":
                    assert all(view.data()[k] == layer.data()[k] for k in ("pitch", "roll"))
            assert changed, (code, "附属图层画面未变化")
            if (choice := section.findChild(ComboBox)) is not None:
                choice.setCurrentIndex(1)
                if code == "R16":
                    # 本船独立于图源。后台更新位置不能替代图源确认或冲掉待更新标志。
                    live.toggle.click()
                    live._publish(live._build(1.))
                    assert not layer._ready() and choice.currentIndex() == 1
                    choice.setCurrentIndex(2)
                    live._publish(live._build(2.))
                    assert layer._ready() and layer._value("effective") == 15
                else:
                    assert live.manual
                    live.toggle.click()
                    assert live.running and choice.currentIndex() == 0
            section.hide()
            assert not live._timer.isActive()
            delete(section)
            QApplication.processEvents()
    print("[通过]", len(names), "项附属图层与宿主联动、手动接管和恢复")


def check_flight_layers():
    verify_layers("A08 A13 A18 A21 C08 C10 R07")


def check_sea_layers():
    verify_layers("R03 R04 R10 R11 R16 R17 R18 R19 M16 M37 R08")


def check_preview():
    from demo.instruments.preview import codes
    from demo.instruments.overlays import attached, MOUNTS
    from demo.manual.examples import lessons

    books = lessons().copy()
    for host in {item[0] for item in MOUNTS.values()}:
        for _, _, _, lesson in attached(host):
            books[lesson.build.__name__] = lesson
    manual = set("M44 B07 C07 C05 M43 A25 R20 R15 A27 A26 A24 A23 C09 C02 C01".split())
    assert len(codes()) == 144 and len(set(codes().values())) == 144
    for key, code in codes().items():
        preview = books[key].window()
        preview.setAttribute(Qt.WA_ShowWithoutActivating)
        preview.setWindowFlag(Qt.WindowStaysOnBottomHint)
        preview.show()
        QApplication.processEvents()
        live = preview.findChild(LiveBar)
        assert (live is None) == (code in manual), code
        if live:
            view = live.view
            assert live._timer.isActive()
            live.pause()
            for live.seconds in (0., 1., 3., 6.):
                live._send()
            if code == "M04":
                QTest.keyClick(view, Qt.Key_Right)
                live._send()
                live._send()
                assert view.data()["rudder_id"] == "R2" and view.quality("ordered") == "missing"
            if code == "B13":
                view.select_vehicle("U12")
                live._send()
                assert view.frame() is None
                wait_for_scene(lambda: view.frame() is not None, "接收独立示例第二架载具")
                live._send()
                assert view.frame()["vehicle"] == "U12" and view.frame()["home"]["home_id"] == "H12"
            live.toggle.click()
            assert live._timer.isActive()
            preview.hide()
            assert not live._timer.isActive()
        delete(preview)
        QApplication.processEvents()
    print("[通过] 独立窗口的实时输入、舵机切换、载具回传和退出休眠")


def check_copied_scripts():
    from ast import Import, ImportFrom, parse, walk
    from demo.instruments.preview import codes
    from demo.instruments.overlays import attached, MOUNTS
    from demo.manual.examples import lessons

    books = lessons().copy()
    for host in {item[0] for item in MOUNTS.values()}:
        for _, _, _, lesson in attached(host):
            books[lesson.build.__name__] = lesson
    count = 0
    for key, code in codes().items():
        source = books[key].source(runnable=True)
        for node in walk(parse(source)):
            if isinstance(node, ImportFrom):
                assert not node.level and not node.module.startswith("demo"), code
            if isinstance(node, Import):
                assert all(not alias.name.startswith("demo") for alias in node.names), code
        if "def run_example(" not in source:
            continue
        assert f"view = run_example({key}())" in source
        scope = {"__name__": "standalone_instrument"}
        # 仅在测试中执行本仓库导出的示例，界面不执行文本。
        exec(compile(source, f"<仪表示例 {key}>", "exec"), scope)
        view = scope[key]()
        window = scope["run_example"](view)
        window.setAttribute(Qt.WA_ShowWithoutActivating)
        window.setWindowFlag(Qt.WindowStaysOnBottomHint)
        window.show()
        QApplication.processEvents()
        assert window.timer.isActive(), code
        window.toggle()
        assert not window.timer.isActive()
        for t in (.1, 1.5, 4., 15., 60.):
            window.seconds = t
            window.refresh()
            QApplication.processEvents()
        assert not window.grab().isNull()
        window.rewind()
        assert window.timer.isActive() and window.seconds < 1
        if code == "R10":
            QTest.keyClick(view, Qt.Key_Right)
            assert not window.timer.isActive() and window.seconds == 2.
        window.hide()
        assert not window.timer.isActive()
        delete(window)
        QApplication.processEvents()
        count += 1
    assert count == 129
    print("[通过]", count, "份完整脚本直接运行、推进连续输入、重播和离开休眠")


def check_live_gnss():
    page, live = open_demo("B03")
    view = page.instrument_lab.view
    live.pause()
    seen = set()
    for t in (0., 1., 3., 5., 10., 90.):
        packet = live._build(t)
        live._publish(packet)
        for name, key in (("speed", "speed_over_ground"), ("heading", "course_over_ground")):
            assert view._parts[name].quality(key) == "valid"
            assert packet[name][key] == view._parts[name]._value(key)
        seen.add(view._parts["speed"]._value("speed_over_ground"))
    assert len(seen) >= 5
    page.instrument_lab.playback.seek(2)
    assert view._parts["speed"].quality("speed_over_ground") == "stale"
    live.restart.click()
    assert view._parts["speed"].quality("speed_over_ground") == "valid"
    delete(page)
    print("[通过] 操船面板连续定位更新和历史断流状态互不覆盖")


def check_index():
    from demo.manual.catalog import groups
    from demo.manual.overview import TopicIndex
    from PySide6.QtCore import QPoint

    page = TopicIndex(groups()["flight_instruments"])
    page.setAttribute(Qt.WA_ShowWithoutActivating)
    page.setWindowFlag(Qt.WindowStaysOnBottomHint)
    page.resize(812, 736)
    page.show()
    preview = page.showcase
    navigated = []
    page.navigate_requested.connect(navigated.append)
    for i in (0, 1, 2, 3, 0):
        preview.tabs.set_current(i, animate=False)
        live = preview._views[i].live
        wait_for_scene(lambda: live.seconds > 0, "分类页预览 "+str(i))
        assert sum(f.live._timer.isActive() for f in preview._views.values()) == 1
        live.pause()
        for width in (419, 502, 856):
            page.resize(width, 736)
            QTest.qWait(22)
            assert not page.horizontalScrollBar().maximum()
            top = live.mapTo(preview, QPoint()).y()
            assert top >= live.view.mapTo(preview, QPoint(0, live.view.height())).y()
            assert top+live.height() <= preview.height()
        preview.open.click()
        assert navigated[-1] == ("primary_flight_display", "conning_display", "marine_radar", "forward_sonar")[i]
        live.toggle.click()
        assert live.running
    page.verticalScrollBar().setValue(page.verticalScrollBar().maximum())
    QApplication.processEvents()
    assert all(not f.live._timer.isActive() for f in preview._views.values())
    delete(page)
    QApplication.processEvents()
    print("[通过] 分类首页四组实时预览、窄屏读数、教程跳转和不可见休眠")


def check_first_frame():
    for code in ("R01", "R02", "R22", "R24", "A03"):
        page = _create(code)
        live = page.findChild(LiveBar)
        view = live.view
        if code == "R01":
            QTest.keyClick(view, Qt.Key_V)
        elif code == "R02":
            view.set_cursor(11, 2)
            view.set_orientation("heading")
        elif code == "A03":
            view.set_config(pressure_unit="inHg")
        elif code == "R24":
            view.set_config(range_nm=32)
        elif code == "R22":
            view.set_frozen(True)
        before = dict(view.config())
        live.seconds = .016
        live._send()
        assert before == dict(view.config()), code
        if code == "R22":
            assert view.is_frozen()
        if code == "R02":
            assert view.cursor_position() == (11, 2)
        delete(page)
    print("[通过] 首次数据到达不覆盖雷达投影、游标、量程、冻结与单位")


def main():
    check_first_frame()
    check_index()
    check_live_gnss()
    check_copied_scripts()
    check_preview()
    check_sea_layers()
    check_flight_layers()
    check_state_channels()
    check_navigation_channels()
    check_marine_channels()
    check_sailing_channels()
    check_flight_channels()
    check_avionics()
    check_sonar_history()
    check_sweeps()
    check_inputs()
    check_editor()
    check_lifecycle()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        app.setQuitOnLastWindowClosed(False)
        ThemeManager.instance().apply(app)
        main()
