# -*- coding: utf-8 -*-
"""地理图面正反投影、外部提供者和视口生命周期。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest import TestCase

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, accessibility_state, set_language
from InstructionX_UIKit._instruments.drawing import ink
from InstructionX_UIKit.components import Reading
from tests.instrument_page import paused_page as _create
from demo.instruments.page import Playback
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene


def grab(widget):
    QApplication.processEvents()
    return widget.grab().toImage()


def color(img, x, y):
    dpr = img.devicePixelRatio()
    return img.pixelColor(round(x*dpr), round(y*dpr))


from dataclasses import replace
from math import isclose

from PySide6.QtCore import QObject, QPointF, Signal
from PySide6.QtGui import QImage

from InstructionX_UIKit.components import MapTransform


def check_transform():
    for projection in ("Mercator","Equirectangular"):
        for angle in (0,90,180,270,359.7,-2):
            t = MapTransform("id", (44.,179.96), (571,332), 48, angle, projection)
            assert t.to_pixel(t.center)==QPointF(285.5,166)
            for point in ((44.05,-179.99),(43.92,179.80),t.center):
                xy = t.to_pixel(point)
                assert all(isclose(a,b,abs_tol=1.e-8) for a,b in zip(t.to_geo(xy),point))
            assert t.to_pixel((95,0)) is None and t.to_geo(QPointF(1.e12,1.e12)) is None
            assert replace(t,datum="x").to_pixel(t.center) is None
            assert replace(t,projection="x").to_geo(xy) is None
            for change in ({"center":(90,0)}, {"size":(0,12)}, {"meters_per_pixel":0},
                           {"bearing":float("nan")}, {"sampled_at":"12:25"}):
                with TestCase().assertRaises(ValueError):
                    replace(t,**change)
    t = MapTransform("id",(0,0),(200,200),480,90,"Mercator")
    assert t.to_pixel((0,.1)).y()<100 and t.to_pixel((.1,0)).x()<100
    print("[通过] 两种投影跨日期线、旋转正反解、大小和时刻边界")


def check_demo_region():
    from demo.instruments.bay import bay_regions, chart_regions, route_nodes
    from demo.instruments.flights import SCENARIOS
    from demo.instruments.scans import marine
    from demo.instruments.overlay_examples import vessel_target_layer, bearing_range_tool
    from demo.manual.examples.instruments import voyage_leg_table, anchor_watch_plot
    from demo.pages.charts import _build_effect_scatter, _build_lines, _build_map
    from pathlib import Path
    def inside(point):
        return 37.04 <= point[0] <= 38.55 and -123.2 <= point[1] <= -121.55

    from demo.instruments.terrain import bay_heights
    from hashlib import sha256
    import json
    heights = bay_heights()
    assert len(heights) == 30 and all(len(row) == 40 for row in heights)
    expected = "aa4c936bb52f7b9d2acbcd2931b4c497f6cbe1a72dd7492688758ea508eb3fb5"
    assert sha256(json.dumps(heights).encode()).hexdigest() == expected
    heights[0][0] = -1
    assert bay_heights()[0][0] == 373 and not list(Path("InstructionX_UIKit").rglob("*.hgt*"))
    data = bay_regions()
    assert len(data) == 65 and all(len(line)>=3 and all(map(inside,line)) for rows in data.values() for line in rows)
    assert not list(Path("InstructionX_UIKit").rglob("sf_bay*"))
    assert not list(Path("InstructionX_UIKit").rglob("*.geojson"))
    regions = _build_map({"visualMap": False})["geo"]["regions"]
    assert regions == chart_regions() and len(regions)==7
    routes = _build_lines({"width":2,"curveness":.2,"trail":False})["series"][0]["data"]
    assert len(routes)==9 and all(inside((y,x)) for leg in routes for x,y in leg["coords"])
    scatter = _build_effect_scatter(dict(size=12, period=3, scale=2.6))
    points = scatter["series"][0]["data"]
    assert len(set(map(tuple, points))) == len(points) == 6
    for x, y in points:
        assert (x, y) in route_nodes().values() and inside((y, x))
        assert scatter["xAxis"]["min"] < x < scatter["xAxis"]["max"]
        assert scatter["yAxis"]["min"] < y < scatter["yAxis"]["max"]
    assert all(inside(step["data"]["own"]) for step in SCENARIOS["R02"]["steps"] if "own" in step["data"])
    assert inside(marine()["own"])
    for build in (vessel_target_layer,bearing_range_tool):
        host = build()
        assert inside(host.echo_frame()["own"])
        delete(host)
    legs = voyage_leg_table()
    assert all(inside(leg["end"]) for leg in legs.data()["legs"])
    delete(legs)
    anchor = anchor_watch_plot()
    assert inside(anchor.data()["anchor"]) and all(inside(row["pos"]) for row in anchor.data()["track"])
    delete(anchor)
    print("[通过] 旧金山湾局部轮廓、模拟连线、航路、锚位与雷达回放的坐标范围和包边界")


from InstructionX_UIKit._instruments.surface import ExternalView
from InstructionX_UIKit.components import ViewState


class TestSurface(ExternalView):
    _fields = {"surface_id":"str"}
    _defaults = {"request_timeout_ms":1000}
    _limits = {"request_timeout_ms":(1,5000)}

    def _prepare_request(self):
        return ViewState(self._request_fields((self.width(),self.height()))), None

    def _validate_surface(self, state, transform):
        return "ok" if transform is True else "view_mismatch"


class Source(QObject):
    ready = Signal(int,object,object)

    def __init__(self):
        super().__init__()
        self.calls = []
        self.cancelled = []

    def request(self, state, revision):
        self.calls.append((state,revision))

    def cancel(self, revision):
        self.cancelled.append(revision)
        self.ready.emit(revision,None,None)
        raise RuntimeError("模拟服务不能取消")

    def deliver(self, index=-1, valid=True):
        state, revision = self.calls[index]
        image = QImage(*(round(n*state["dpr"]) for n in state["size"]), QImage.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(state["dpr"])
        image.fill(Qt.red)
        self.ready.emit(revision,image,valid)
        image.fill(Qt.black)


def check_requests():
    a,b = Source(),Source()
    widget = TestSurface()
    widget.set_view_state({"surface_id":"id"})
    widget.set_provider(a)
    assert not a.calls and widget.surface_status()=="waiting"
    widget.show()
    QApplication.processEvents()
    assert len(a.calls)==1 and widget.surface_status()=="waiting"
    widget.refresh_surface()
    assert len(a.cancelled)==1 and len(a.calls)==2
    a.deliver(0)
    assert widget.surface_status()=="waiting"
    widget.set_provider(b)
    a.deliver()
    a.ready.emit(b.calls[-1][1],None,None)
    assert widget.surface_status()=="waiting"
    b.deliver()
    assert widget.surface_status()=="ok" and widget._surface.pixelColor(0,0)==Qt.red
    b.deliver(valid=False)
    assert widget.surface_status()=="ok"
    widget.set_config(request_timeout_ms=1100)
    assert len(b.calls)==2
    widget.hide()
    assert widget._surface is None and b.cancelled[-1]==b.calls[-1][1]
    widget.show()
    QApplication.processEvents()
    b.deliver()
    assert widget.surface_status()=="ok"
    widget.set_provider(None)
    assert widget.surface_status()=="no_provider"
    widget.set_provider(a)
    revision = a.calls[-1][1]
    delete(widget)
    assert revision in a.cancelled
    delete(a)
    delete(b)
    print("[通过] 切换服务、拒绝旧请求与重复结果、原图隔离和销毁取消")
    w = TestSurface()
    p = Source()
    w.set_provider(p)
    w.set_view_state({"surface_id":"X"})
    w.show()
    QApplication.processEvents()
    w.set_config(request_timeout_ms=35)
    revision = p.calls[-1][1]
    assert w._timeout.interval() == 35
    wait_for_scene(lambda: w.surface_status() == "provider_timeout", "图源超时并取消在途请求")
    assert w._pending.revision is None and p.cancelled.count(revision) == 1
    p.deliver()
    assert w._surface is None
    # 主线程不处理事件，主动让图源信号抢在已过期的定时器前到达。
    w.refresh_surface()
    late = p.calls[-1][1]
    QTest.qSleep(60)
    assert w._pending.revision == late and late not in p.cancelled
    p.deliver()
    assert w.surface_status() == "provider_timeout" and w._surface is None
    assert not w._timeout.isActive() and p.cancelled.count(late) == 1
    QApplication.processEvents()
    assert p.cancelled.count(late) == 1
    w.set_config(request_timeout_ms=1000)
    p.deliver(-2)
    assert w.surface_status() == "waiting" and w._surface is None
    p.deliver()
    assert w.surface_status() == "ok"
    w.refresh_surface()
    p.ready.emit(p.calls[-1][1],QImage(10,10,QImage.Format_ARGB32),True)
    assert w.surface_status()=="view_mismatch"
    w.refresh_surface()
    delete(p)
    assert w.surface_status()=="no_provider"
    with TestCase().assertRaises(TypeError):
        w.set_provider(object())
    delete(w)
    print("[通过] 超时迟到、错误分辨率和服务先销毁")


def check_coverage():
    from datetime import datetime, timezone, timedelta
    from InstructionX_UIKit.components import AviationMapView, FrameMeta
    w = AviationMapView()
    p = Source()
    w.set_provider(p)
    now = datetime(2026,1,1,tzinfo=timezone.utc)
    w.set_view_state(ViewState(surface_id="map",own=(37.8,-122.38),track=0,fix="GNSS",cycle="A",
                               meta=FrameMeta(sampled_at=now)))
    w.show()
    QApplication.processEvents()
    for options,status in ((dict(projection="Mercator"),"projection_mismatch"),(dict(datum="other"),"ref_mismatch"),
                           (dict(center=(37.81,-122.38)),"view_mismatch"), (dict(status="partial"),"uncovered"),
                           (dict(sampled_at=now+timedelta(milliseconds=501)), "time_skew"),
                           (dict(cycle="B"),"cycle_mismatch"),(dict(surface_id="other"),"cycle_mismatch"),
                           (dict(bearing=4),"view_mismatch"), (dict(status="no_license"),"no_license")):
        w.refresh_surface()
        state,num = p.calls[-1]
        p.ready.emit(num,None,MapTransform.from_request(state,**options))
        assert w.surface_status()==status, (status,w.surface_status())
        assert w.position_at(w._face().center()) is None and w.map_transform() is None
    w.refresh_surface()
    state,num = p.calls[-1]
    dpr = state["dpr"]
    base = QImage(*(round(n*dpr) for n in state["size"]), QImage.Format_ARGB32)
    base.setDevicePixelRatio(dpr)
    base.fill(Qt.red)
    p.ready.emit(num,base,MapTransform.from_request(state,status="partial",coverage=(
        (37.70,-122.48),(37.90,-122.48),(37.90,-122.28),(37.70,-122.28))))
    assert w.surface_status()=="partial"
    assert w.position_at(w._face().center())==(37.8,-122.38)
    assert w.position_at(w._face().topLeft()+QPointF(25,25)) is None
    assert w.project((37.92,-122.38)) is None
    delete(w)
    delete(p)
    print("[通过] 检查覆盖、图源、版本、中心、方向、投影、基准及时差")


def check_r24():
    page = _create("R24")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    seen = []
    view.leg_selected.connect(seen.append)
    frame = view.view_state()
    assert view.map_transform() and view.map_transform().bearing == 82
    a,b = [view.project(pt) for pt in frame["flight_plan"][1:3]]
    QTest.mouseClick(view,Qt.LeftButton,pos=((a+b)/2).toPoint())
    assert seen == [1] and view.view_state() is frame
    for key,angle in ((Qt.Key_N,0),(Qt.Key_H,86),(Qt.Key_T,82)):
        QTest.keyClick(view,key)
        assert view.map_transform().bearing==angle and view.selected_leg()==1 and view.config()["range_nm"]==18
        point = frame["flight_plan"][1]
        back = view.position_at(view.project(point))
        assert all(isclose(x,y,abs_tol=1.e-8) for x,y in zip(back,point))
    QTest.keyClick(view,Qt.Key_PageDown)
    assert seen[-1]==2 and view.view_state()["active_leg"]==1
    start = view._face().center().toPoint()
    end = start+QPoint(45,-18)
    expected = view.position_at(QPointF(start-(end-start)))
    QTest.mousePress(view, Qt.LeftButton, pos=start)
    QTest.mouseMove(view, end)
    assert view.center_position()==frame["own"]
    QTest.mouseRelease(view, Qt.LeftButton, pos=end)
    assert all(abs(x-y)<.003 for x,y in zip(view.center_position(),expected))
    QTest.keyClick(view, Qt.Key_Home)
    assert view.center_position()==frame["own"]
    lab.choices.setCurrentIndex(1)
    assert view._text("map_estimated")==view._fix()
    for n, status in ((2,"map_no_position"),(3,"no_license"),(4,"stale"),(5,"map_no_direction")):
        lab.choices.setCurrentIndex(n)
        assert not view.map_transform() and view.surface_status()==status
        QTest.keyClick(view,Qt.Key_Return)
        assert view._details and view._route and not grab(view).isNull()
        QTest.keyClick(view,Qt.Key_Escape)
    lab.restore()
    assert view.map_transform() and view.selected_leg() is None
    delete(page)
    print("[通过] R24 航空移动地图")


def check_r08():
    from InstructionX_UIKit.components import TerrainAwareness
    page = _create("R24")
    page.resize(845, 740)
    page.show()
    QApplication.processEvents()
    layer = page.findChild(TerrainAwareness)
    view = layer.parent()
    from datetime import datetime, timezone
    import numpy as np
    from InstructionX_UIKit.components import FrameMeta
    base = dict(layer.data())
    frame = dict(view.view_state())
    assert all(37.04<=y<=38.55 and -123.20<=x<=-121.55 for y,x in (*base["bounds"],*base["obstacles"]))
    assert layer._grid.values.shape==(30,40) and layer._grid_state=="map_partial"
    assert layer._grid.value(0,0) is None
    seen = []
    layer.cell_selected.connect(lambda r,c: seen.append((r,c)))
    before = grab(view)
    for key in (Qt.Key_N,Qt.Key_H,Qt.Key_T):
        QTest.keyClick(view,key)
        pt = view.project((37.71,-122.39))
        assert layer._grid.index(view,pt)==(14,20)
        QTest.mouseClick(view,Qt.LeftButton,pos=pt.toPoint())
        assert layer.selected_cell()==(14,20) and seen[-1]==(14,20)
        QTest.keyClick(view,Qt.Key_Up)
        assert layer.selected_cell()==(13,20)
        QTest.keyClick(view,Qt.Key_Return)
        assert "湾区地形示意" in layer._info() and "USGS" not in layer._info()
        QTest.keyClick(view,Qt.Key_Escape)
        QTest.keyClick(view,Qt.Key_Escape)
        assert layer.selected_cell() is None
    QTest.keyClick(view,Qt.Key_N)
    layer.set_visible(False)
    assert "TEST" in view.accessibleDescription() and before!=grab(view)
    layer.set_visible(True)
    layer.set_data(base | {"taws":"INHIBIT","covered":[[False]*40]*30})
    assert layer._text("taws_inhibit") in layer._summary() and layer._grid_state=="uncovered"
    assert not grab(view).isNull()
    layer.set_data(base | {"covered":np.ones((2,2),bool),"relative_height":np.array([[0.,np.nan],[np.inf,-2.]])})
    assert layer._grid.value(0,0)==0 and layer._grid.value(0,1) is layer._grid.value(1,0) is None
    for fields in ({"covered":[[True]]},{"bounds":[(37,-122),(37,-122)]},
                   {"relative_height":Reading([[1]],unit="m")},{"bounds":[Reading((38,-122.8),reference="x"),(37.4,-122)]}):
        layer.set_data(base | fields)
        assert layer._problem()=="invalid" and layer.selected_cell() is None
    layer.set_data(base | {"covered":Reading(base["covered"],received_at=0,ttl_s=.01)})
    assert layer._problem()=="stale"
    layer.set_data(base)
    view.set_view_state(frame | {"fix":"LOST"})
    assert layer._problem()=="map_no_position" and "TEST" in view.accessibleDescription()
    view.set_view_state(ViewState(frame,meta=FrameMeta(sampled_at=datetime(2026,4,14,tzinfo=timezone.utc))))
    assert layer._problem()=="time_skew"
    with TestCase().assertRaises(ValueError):
        layer.set_config(levels_ft=[0,0,2])
    delete(page)
    print("[通过] R08 地形与障碍物")


def check_r10():
    from InstructionX_UIKit.components import DatalinkWeatherLayer
    page = _create("R24")
    page.resize(845, 740)
    page.show()
    QApplication.processEvents()
    layer = page.findChild(DatalinkWeatherLayer)
    view = layer.parent()
    from datetime import timedelta
    from InstructionX_UIKit.components import DataMap,FrameMeta
    latest,stamps = layer.data(),layer.product_times()
    assert len(stamps)==4 and layer.selected_time()==stamps[-1]
    assert "8" in layer._age() and "08:20" in layer._summary() and not layer._problem()
    assert all(37.04<=y<=38.55 and -123.20<=x<=-121.55 for y,x in latest["bounds"])
    seen = []
    layer.product_selected.connect(lambda name,stamp: seen.append((name,stamp)))
    center = view.center_position()
    before = grab(view)
    from datetime import timezone
    layer.set_selected_time(stamps[0].astimezone(timezone(timedelta(hours=-8))))
    assert layer.selected_time() == stamps[0] and layer._problem() == "stale"
    assert grab(view) != before
    for bad_time in (stamps[0].replace(tzinfo=None), stamps[-1]+timedelta(seconds=2), "08:20"):
        with TestCase().assertRaises(ValueError):
            layer.set_selected_time(bad_time)
    assert layer.selected_time() == stamps[0] and not seen
    layer.set_selected_time(None)
    assert layer.selected_time() == stamps[-1] and not seen
    assert layer.data() is latest and view.center_position() == center and grab(view) == before
    QTest.keyClick(view,Qt.Key_Left)
    assert seen==[(latest["product"],stamps[-2].isoformat())]
    assert layer.data() is latest and grab(view)!=before
    QTest.keyClick(view,Qt.Key_Return)
    assert layer._expanded and not view._details and not grab(view).isNull()
    QTest.keyClick(view,Qt.Key_Escape)
    rect = layer._tabs()[0][1]
    QTest.mouseClick(view,Qt.LeftButton,pos=rect.center().toPoint())
    assert layer.selected_time()==stamps[0] and layer._problem()=="stale"
    assert view.center_position()==center
    layer.set_data(DataMap(dict(latest)|{"product":"x"},meta=FrameMeta(source="SIM",sequence=1)))
    assert layer.data() is latest and len(layer.product_times())==4
    layer.set_visible(False)
    assert layer.selected_time()==stamps[-1] and "WX · SIM" not in view.accessibleDescription()
    layer.set_visible(True)
    layer.set_config(show_age=False,opacity=.5)
    assert "08:20" in layer._age()
    with TestCase().assertRaises(ValueError):
        layer.set_config(opacity=1.01)
    layer.reset_stream()
    assert not layer.product_times() and not layer.selected_time()
    layer.set_selected_time(None)
    assert layer.selected_time() is None
    frame = dict(latest)
    for i in range(11):
        layer.set_data(frame | {"issued_at":stamps[-1]+timedelta(seconds=30*i)})
    assert len(layer.product_times())==8 and layer.product_times()[0]==stamps[-1]+timedelta(seconds=90)
    with TestCase().assertRaises(ValueError):
        layer.set_selected_time(stamps[-1])
    layer.set_data(frame|{"product":"P2"})
    assert layer.product_times()==(stamps[-1],)
    now = layer._utc_now()
    layer.set_data(frame|{"issued_at":now+timedelta(minutes=1)})
    assert layer._problem()=="wx_future"
    layer._utc_now = lambda: now+timedelta(minutes=1)
    view.refresh_data()
    assert not layer._problem()
    layer._utc_now = lambda: frame["valid_until"]
    view.refresh_data()
    assert layer._problem()=="stale" and layer._text("stale") in view.accessibleDescription()
    layer.set_data(frame|{"valid_until":stamps[-1]})
    assert layer._problem()=="invalid" and not layer.product_times()
    layer.set_data(frame|{"issued_at":now.replace(tzinfo=None)})
    assert layer._problem()=="invalid"
    delete(page)
    print("[通过] R10 数据链天气图层")


def check_r14():
    page = _create("R14")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from PySide6.QtGui import QWheelEvent
    frame = view.view_state()
    assert view.view_scale()==510000 and view.map_transform().revision==8 and view.is_following()
    assert view.center_position()==frame["own"]
    assert all(37.04<=y<=38.55 and -123.2<=x<=-121.55 for y,x in (*frame["route"],frame["own"],frame["center"]))
    seen = []
    view.viewport_changed.connect(lambda *v: seen.append(v))
    QTest.keyClick(view,Qt.Key_Left)
    assert not view.is_following() and seen[-1]==(9,view.center_position(),510000)
    QTest.keyClick(view,Qt.Key_Home)
    assert view.is_following() and view.viewport_revision()==10
    QTest.keyClick(view,Qt.Key_Plus)
    assert seen[-1]==(11,frame["own"],255000) and view.surface_status()=="overscale"
    view.set_config(orientation="heading",follow=False)
    assert view.center_position()==frame["center"] and view.map_transform().bearing==41
    view.set_config(orientation="track")
    assert view.map_transform().bearing==48
    view.set_view_state(dict(frame)|{"revision":7,"scale":40})
    assert view.view_state() is frame and len(seen)==3
    view.set_view_state(dict(frame)|{"revision":12,"scale":Reading(600000)})
    assert view.view_scale()==600000 and view.map_transform().revision==12
    lab.restore()
    for n,status in ((1,"overscale"),(2,"ok"),(3,"no_license"),(4,"stale"),(5,"partial"),
                     (6,"projection_mismatch"),(7,"uncovered")):
        lab.choices.setCurrentIndex(n)
        assert view.surface_status()==status, (n,view.surface_status())
    lab.restore()
    view.set_view_state(dict(frame)|{"scale":0})
    assert view.surface_status()=="chart_scale_error"
    lab.restore()
    source = Source()
    view.set_provider(source)
    view.setFocus()
    QApplication.processEvents()
    n = len(source.calls)
    pos = view._face().center()
    for _ in range(3):
        event = QWheelEvent(pos,pos,QPoint(),QPoint(0,120),Qt.NoButton,Qt.NoModifier,Qt.ScrollUpdate,False)
        QApplication.sendEvent(view,event)
    assert len(source.calls)==n and view._wheel.isActive()
    wait_for_scene(lambda: not view._wheel.isActive(), "滚轮连续缩放合并后提交")
    assert len(source.calls)==n+1 and view.view_scale()==63750
    prev,num = source.calls[-2]
    source.ready.emit(num,None,MapTransform.from_request(prev))
    assert view.surface_status()=="waiting"
    state,num = source.calls[-1]
    source.ready.emit(num,None,MapTransform.from_request(state,revision=state["revision"]-1))
    assert view.surface_status()=="view_mismatch"
    view.set_provider(None)
    assert view.surface_status()=="no_provider" and view._text("no_chart")==view._status()
    delete(source)
    delete(page)
    print("[通过] R14 电子海图视口")


def check_r15():
    page = _create("R15")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    seen = []
    view.cell_selected.connect(seen.append)
    assert view.is_overscale() and view._warning()==view._text("map_overscale")
    assert view._status()==view._text("map_partial")
    base = view.data()
    boxes = {key:rect for rect,key in view._boxes(view._layout()[0])}
    QTest.mouseClick(view,Qt.LeftButton,pos=boxes[""].center().toPoint())
    assert not seen
    for _ in range(2):
        QTest.mouseClick(view,Qt.LeftButton,pos=boxes["D-23"].center().toPoint())
    assert seen==["D-23"] and view.data() is base and view._text("waiting") in view._warning()
    lab.choices.setCurrentIndex(1)
    assert view.data()["cell_id"]=="D-23" and not view.is_overscale() and not view._pending_cell
    QTest.keyClick(view,Qt.Key_Return)
    assert seen[-1]=="D-23" and view._details and not grab(view).isNull()
    QTest.keyClick(view,Qt.Key_Escape)
    QTest.keyClick(view,Qt.Key_Right)
    QTest.keyClick(view,Qt.Key_Return)
    assert seen[-1]=="D-24" and view.data()["cell_id"]=="D-23"
    lab.choices.setCurrentIndex(3)
    assert view._status()==view._text("no_chart") and not view._cells
    lab.choices.setCurrentIndex(4)
    assert view._status()==view._text("chart_removed")
    view.set_data(dict(base)|{"compiled_scale":0,"cells":[["id"],[]]})
    assert not view.is_overscale() and not view._cells and view._warning()==view._text("chart_scale_error")
    lab.restore()
    view.set_config(warn_overscale=False,show_revision=False)
    assert view.is_overscale() and not view._warning()
    delete(page)
    print("[通过] R15 海图覆盖与版本")


def check_palette():
    from InstructionX_UIKit.tokens import TokenState
    chart = TestSurface()
    source = Source()
    chart.set_provider(source)
    chart.set_view_state({"surface_id": "coast"})
    chart.show()
    QApplication.processEvents()
    source.deliver()
    tm = ThemeManager.instance()
    mode = tm.mode
    original = chart._surface
    for _ in range(2):
        tm.apply(QApplication.instance())
        chart.setEnabled(not chart.isEnabled())
        chart.set_texts(title="Local")
        assert chart.surface_status() == "ok" and chart._surface is original
    QApplication.processEvents()
    assert len(source.calls) == 1
    tm.toggle()
    QApplication.processEvents()
    assert len(source.calls) == 2 and source.calls[-1][0]["theme"] == tm.effective_mode
    assert chart.surface_status() == "waiting" and chart._surface is None
    tm.apply(QApplication.instance())
    QApplication.processEvents()
    assert not source.cancelled and len(source.calls) == 2
    source.deliver()
    assert chart.surface_status() == "ok"
    state = TokenState.instance()
    key = "color.instrument.scope"
    state.set_token(key, state.value(key))
    state.reset_token(key)
    QApplication.processEvents()
    assert len(source.calls) == 3 and chart.surface_status() == "waiting"
    delete(chart)
    delete(source)
    tm.set_mode(mode)
    print("[通过] 同主题重抛光保留底图和在途请求，实际换肤和令牌变更重新请求")


def check_static_provider():
    """静态图源复用同一图面和在途请求，任何配准变化仍要求新图。"""
    from datetime import datetime, timedelta, timezone
    from InstructionX_UIKit.components import AviationMapView, FrameMeta
    w = AviationMapView()
    src = Source()
    src.static_map = True
    w.set_provider(src)
    w.set_config(orientation="north")
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    meta = FrameMeta(source="local", sampled_at=now)
    fields = dict(surface_id="map", own=(37.8, -122.38), track=82, fix="GNSS", cycle="A")
    w.set_view_state(ViewState(fields, meta=meta))
    w.show()
    QApplication.processEvents()
    for heading in range(24):
        w.set_view_state(ViewState(dict(fields, heading=heading), meta=meta))
    assert len(src.calls) == 1 and not src.cancelled
    state, revision = src.calls[-1]
    img = QImage(*(round(n*state["dpr"]) for n in state["size"]), QImage.Format_RGB32)
    img.setDevicePixelRatio(state["dpr"])
    img.fill(ink("instrument.scope"))
    src.ready.emit(revision, img, MapTransform.from_request(state))
    saved = w._surface
    start = w._face().center().toPoint()
    end = start+QPoint(32, 16)
    QTest.mousePress(w, Qt.LeftButton, pos=start)
    QTest.mouseMove(w, end)
    w.set_view_state(ViewState(dict(fields, heading=33), meta=meta))
    assert saved is w._surface and len(src.calls) == 1 and w.view_state()["heading"] == 33
    QTest.mouseRelease(w, Qt.LeftButton, pos=end)
    assert w.center_position() != fields["own"] and len(src.calls) == 2
    w.follow_position()
    assert len(src.calls) == 3 and src.calls[-2][1] in src.cancelled
    for key, value in (("cycle", "B"), ("surface_id", "local"), ("own", (37.81, -122.38))):
        count = len(src.calls)
        fields[key] = value
        w.set_view_state(ViewState(fields, meta=meta))
        assert len(src.calls) == count+1
    for opts in (dict(source="other"), dict(session="2"), dict(sampled_at=now+timedelta(seconds=1))):
        count = len(src.calls)
        meta = replace(meta, **opts)
        w.set_view_state(ViewState(fields, meta=meta))
        assert len(src.calls) == count+1
    count = len(src.calls)
    w.refresh_surface()
    assert len(src.calls) == count+1
    src.static_map = False
    w.set_view_state(w.view_state())
    assert len(src.calls) == count+2
    w.set_view_state(None)
    assert w.surface_status() == "missing" and w.map_transform() is None
    delete(w)
    delete(src)
    print("[通过] 静态底图在途合并、实时叠加、拖动、换源、配准与强制刷新")


def check_bay_outlines():
    from demo.instruments.map_provider import BayProvider, bay_regions

    indexed = BayProvider._outlines()
    count = 0
    for projection in ("Mercator", "Equirectangular"):
        for angle, meters in ((0, 12), (111.3, 177), (270, 516), (359.9, 3.7)):
            t = MapTransform("SF Bay", (37.812, -122.418), (644, 341), meters, angle, projection)
            transform = BayProvider._project(t)
            for name, part, polygon, bounds in indexed[projection]:
                vertices = bay_regions()[name][part]
                pixels = transform.map(polygon)
                clip = transform.mapRect(bounds).adjusted(-1.e-8, -1.e-8, 1.e-8, 1.e-8)
                assert len(vertices) == len(pixels)
                for geo, screen in zip(vertices, pixels):
                    assert (t.to_pixel(geo)-screen).manhattanLength() < 1.e-7
                    assert clip.contains(screen)
                    count += 1
    assert BayProvider._outlines() is indexed
    print("[通过] 湾区局部轮廓的投影、旋转和包围框", count, "个顶点")


def check_route_numbers(view, expected):
    """对照原始画面，不允许有无编号的两条绘制路径同时漏字。"""
    from unittest.mock import patch
    from InstructionX_UIKit._instruments.maps import MapView
    from InstructionX_UIKit.components import NauticalChartView

    actual = grab(view)
    with patch.object(NauticalChartView, "_base_map", MapView._base_map):
        # 抓图前先处理排队的更新，下面一次抓图应逐个绘制可见编号。
        QApplication.processEvents()
        with patch.object(NauticalChartView, "_route_number") as draw:
            without = view.grab().toImage()
            assert [call.args[-1] for call in draw.call_args_list] == list(expected)
        assert (without != actual) == bool(expected)
        assert view.grab().toImage() == actual


def check_chart_cache():
    """转向复用底图与航线，换线、隐藏和缩放不能残留旧标注。"""
    from unittest.mock import patch
    from InstructionX_UIKit._instruments.maps import MapView
    from InstructionX_UIKit.components import NauticalChartView
    from demo.instruments.catalog import _ENTRIES
    from demo.manual.examples import lessons

    for code in ("R14", "B10"):
        host = lessons()[_ENTRIES[code][0]].build()
        view = host if code == "R14" else host.instrument("chart")
        host.show()
        try:
            for width, height in ((982, 621), (1460, 804), (505, 416)):
                host.resize(width, height)
                QApplication.processEvents()
                if not view.isVisible():
                    continue
                base = view.view_state()
                for heading in (0, 1, 179, 333, None):
                    view.set_view_state(dict(base, heading=heading))
                    grab(view)
                    actual = grab(view)
                    assert view._static._pixmap is not None
                    cached = view._static._pixmap
                    with patch.object(NauticalChartView, "_base_map", MapView._base_map):
                        assert actual == grab(view), (code, width, heading)
                    assert cached is view._static._pixmap
                if code == "R14":
                    route = view._route()
                    assert route
                    if view.width() >= 520:
                        check_route_numbers(view, range(1, len(route)+1))
                        view.set_view_state(dict(base, route=route[:2]))
                        grab(view)
                        check_route_numbers(view, (1, 2))
                        assert grab(view) != actual and view._static._pixmap is not cached
                    else:
                        check_route_numbers(view, ())
                view.set_view_state(dict(base, route=()))
                grab(view)
                assert grab(view) != actual and view._static._pixmap is not cached
                check_route_numbers(view, ())
                view.set_view_state(base)
                grab(view)
            host.hide()
            assert view._static._pixmap is None
            host.show()
            host.resize(982, 621)
            grab(view)
            restored = grab(view)
            with patch.object(NauticalChartView, "_base_map", MapView._base_map):
                assert grab(view) == restored
        finally:
            delete(host)
    print("[通过] R14 与 B10 转向时复用图面和航线，逐像素核对、失效和释放")


def check_embedded_chart():
    """从宿主抓取偏离原点的海图，检查未覆盖区的斜纹和边缘是否随缓存切换漂移。"""
    from unittest.mock import patch

    from PySide6.QtWidgets import QWidget
    from InstructionX_UIKit._instruments.maps import MapView
    from InstructionX_UIKit.components import NauticalChartView
    from demo.manual.examples import lessons

    host = QWidget()
    host.resize(1100, 616)
    view = lessons()["nautical_chart_view"].build()
    view.setParent(host)
    view.resize(966, 420)
    host.show()
    try:
        for offset in (QPoint(17, 65), QPoint(33, 12), QPoint(2, 2)):
            view.move(offset)
            grab(host)
            actual = grab(host)
            assert view._static._pixmap is not None
            with patch.object(NauticalChartView, "_base_map", MapView._base_map):
                assert grab(host) == actual, (offset, view.devicePixelRatioF())
    finally:
        delete(host)
    print("[通过] 嵌入海图在不同偏移下的边缘、航路标注与完整绘制逐像素一致")


def main():
    check_embedded_chart()
    check_chart_cache()
    check_bay_outlines()
    check_static_provider()
    check_palette()
    check_r15()
    check_r14()
    check_r10()
    check_r08()
    check_r24()
    check_coverage()
    check_requests()
    check_demo_region()
    check_transform()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
