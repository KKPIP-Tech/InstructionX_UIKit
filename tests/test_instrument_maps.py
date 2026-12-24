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


def main():
    check_demo_region()
    check_transform()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
