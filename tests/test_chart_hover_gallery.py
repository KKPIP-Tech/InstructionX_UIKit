# -*- coding: utf-8 -*-
"""复核旧版图表卡片、组合工作台、同屏视图和传感器两种数据通路。"""

from datetime import datetime
import json
import os
import numpy as np
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.charts.three import Chart3DWidget
from InstructionX_UIKit.theme import ThemeManager
from demo.pages import charts as legacy
from demo.chart_lab.window import SCENES, create_session
from tests.test_chart_atlas_hover import probe, move, leave
from tests.perf.qt_window_check import checked_callbacks

APP = QApplication.instance() or QApplication([])


def cards():
    for group in (legacy._CARTESIAN_CARDS,legacy._HIERARCHY_CARDS,
                  legacy._RELATION_CARDS,legacy._COORD_CARDS):
        for name,build,options,_ in group:
            yield name,build,options
    yield "综合图",legacy._build_comprehensive,legacy._COMP_SPECS


def views():
    for title,build,options in cards():
        card = legacy.ChartDemoCard(title, build, options)
        card.finish_animation()
        try:
            yield "classic", build.__name__[7:], card.chart
        finally:
            delete(card)
    for key in SCENES:
        host = create_session(key, None)
        host.resize(1238,745)
        host.set_paused(True)
        try:
            charts = host.findChildren(ChartWidget)+host.findChildren(Chart3DWidget)
            for j, chart in enumerate(charts):
                yield "lab", f"{key}-{j}", chart
        finally:
            delete(host)
    wall = legacy.MultiChartWallDemo()
    wall.load_charts()
    try:
        for i, chart in enumerate(wall.charts):
            yield "wall", str(i), chart
    finally:
        delete(wall)


class GalleryHover(unittest.TestCase):
    def test_gallery(self):
        out = Path(os.environ.get("IX_CHART_EVIDENCE", ROOT/"temp"/"charts"/datetime.now().strftime("%m%d-%H%M%S-%f")))
        out.mkdir(parents=True,exist_ok=True)
        print(out,flush=True)
        with checked_callbacks(), (out/"gallery-hover.jsonl").open("w",encoding="utf8") as log:
            for mode in ("light","dark"):
                ThemeManager.instance().set_mode(mode)
                count = dict(classic=0,lab=0,wall=0)
                for group,key,view in views():
                    count[group] += 1
                    with self.subTest(group=group,key=key,theme=mode):
                        view.resize(*((318,204) if group=="wall" else (840,486)))
                        row = dict(key=key,group=group,mode=mode)
                        try:
                            probe(self,view,row)
                            samples = row["samples"]
                            self.assertGreaterEqual(len(samples),1)
                            if key=="gauge":
                                self.assertIn("%",samples[0]["lines"][0][-1])
                            if key=="lines":
                                self.assertIn("→", samples[0]["lines"][0][1])
                            if key=="boxplot":
                                self.assertIn("组",samples[0]["lines"][0][1])
                            if key=="engineering-1":
                                text = str(samples[0]["lines"])
                                for unit in ("Hz","ms"," V"):
                                    self.assertIn(unit,text)
                            if key=="science-2":
                                self.assertTrue(samples[0]["lines"][-1][-1].endswith("°C"))
                            row["ok"] = True
                        finally:
                            log.write(json.dumps(row,ensure_ascii=False,default=str)+"\n")
                    APP.sendPostedEvents(None,QEvent.DeferredDelete)
                self.assertEqual(count,dict(classic=27,lab=13,wall=16))

    def test_sensor(self):
        demo = legacy.MassiveDataDemo()
        self.addCleanup(demo.close)
        self.addCleanup(demo.stop)
        w = demo.chart
        w.resize(860,420)
        demo._apply(np.arange(50000,dtype=float),0.,False)
        for live in (False,True):
            with self.subTest(live=live):
                if live:
                    demo._start_live()
                    demo._pause_live()
                    w.on_ui_activated()
                    demo._sess.write(np.arange(32,dtype=float))
                    demo._sess._on_tick()
                w._layout_all(force=True)
                c = w.primary_coord()
                i = 23 if live else 41230
                pos = c.map_point(i,i)
                move(w, pos)
                self.assertTrue(w.tooltip.active)
                self.assertEqual(w.tooltip._lines[-1][1],"传感器信号")
                self.assertEqual(w.tooltip._lines[-1][-1].replace(",",""),str(i))
                leave(w)
                self.assertFalse(w.tooltip.active)


if __name__ == "__main__":
    unittest.main(verbosity=2)
