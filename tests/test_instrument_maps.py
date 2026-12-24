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
from demo.instruments.catalog import _create
from demo.instruments.page import Playback
from tests.perf.qt_window_check import checked_callbacks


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
    from demo.instruments.bay import bay_regions, chart_regions
    from demo.instruments.flights import SCENARIOS
    from demo.instruments.scans import marine
    from demo.instruments.overlay_examples import vessel_target_layer, bearing_range_tool
    from demo.manual.examples.instruments import voyage_leg_table, anchor_watch_plot
    from demo.pages.charts import _build_lines, _build_map
    from pathlib import Path
    def inside(point):
        return 37.04 <= point[0] <= 38.55 and -123.2 <= point[1] <= -121.55

    data = bay_regions()
    assert len(data) == 65 and all(len(line)>=3 and all(map(inside,line)) for rows in data.values() for line in rows)
    assert not list(Path("InstructionX_UIKit").rglob("sf_bay*"))
    assert not list(Path("InstructionX_UIKit").rglob("*.geojson"))
    regions = _build_map({"visualMap": False})["geo"]["regions"]
    assert regions == chart_regions() and len(regions)==7
    routes = _build_lines({"width":2,"curveness":.2,"trail":False})["series"][0]["data"]
    assert len(routes)==9 and all(inside((y,x)) for leg in routes for x,y in leg["coords"])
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
    QTest.qWait(95)
    assert w.surface_status()=="provider_timeout" and w._pending.revision is None
    p.deliver()
    assert w._surface is None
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


def main():
    check_requests()
    check_demo_region()
    check_transform()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
