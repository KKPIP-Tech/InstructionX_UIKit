# -*- coding: utf-8 -*-
"""逐个检查图鉴内的数据系列，包括被另一系列遮挡的场和多组三维散点。"""

from datetime import datetime
import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, QRectF
from shiboken6 import delete

from InstructionX_UIKit.charts.anchors import point, slots
from InstructionX_UIKit.charts.readout import swatch
from demo.chart_lab.atlas.player import Player
from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas.catalog import ENTRIES
from tests._chart_selection import expected_views
from tests.perf.qt_window_check import checked_callbacks
from tests.test_chart_atlas_recovery import locations
from tests.test_chart_atlas_hover import APP, leave, move


def samples(layer, view):
    """按数据行取候选，空洞和落在其它图层下的点不作为正例。"""
    count = slots(layer)
    if count:
        for i in dict.fromkeys([count//2,0,count-1,count//4,count*3//4,
                                *(k*count//17 for k in range(1,17))]):
            record = point(layer,i)
            if record:
                yield record["pos"]
    yield from locations(view)


class Layers(unittest.TestCase):
    def test_layers(self):
        out = Path(os.environ.get("IX_CHART_EVIDENCE",ROOT/"temp"/"charts"/datetime.now().strftime("%m%d-%H%M%S-%f")))
        out.mkdir(parents=True,exist_ok=True)
        print(out,flush=True)
        with checked_callbacks(), (out/"hover-layers.jsonl").open("w",encoding="utf8") as log:
            for mode in ("light","dark"):
                ThemeManager.instance().set_mode(mode)
                totals = [0,0]
                for entry in ENTRIES:
                    p = Player(entry)
                    try:
                        p.widget.resize(976,564)
                        if p.widget.layout():
                            p.widget.layout().activate()
                        self.assertEqual(len(p.views), expected_views(entry.key), entry.key)
                        for n,view in enumerate(p.views):
                            view.resize(976,564)
                            if entry.spatial:
                                view._layout_children()
                                layers = list(view._visible())
                            else:
                                view.anim.set_progress(1.)
                                view._layout_all()
                                layers = list(view.series_renderers)
                            self.assertTrue(layers, (entry.key, n))
                            for i,layer in reversed(list(enumerate(layers))):
                                with self.subTest(key=entry.key,theme=mode,panel=n,layer=i):
                                    if entry.spatial:
                                        pos = self.spatial(view,layer)
                                    else:
                                        pos = self.flat(view,layer,i)
                                        if entry.key == "fieldOverlay":
                                            self.assertEqual([v[1] for v in view.tooltip._lines],
                                                             [r.name for r in layers[:i+1]])
                                    self.assertTrue(view.tooltip.active)
                                    record = dict(key=entry.key,mode=mode,panel=n,layer=i,series=layer.name,
                                                  spatial=entry.spatial,xy=pos.toTuple(),
                                                  lines=[(c.name() if c else None,t,str(v))
                                                         for c,t,v in view.tooltip._lines])
                                    log.write(json.dumps(record,ensure_ascii=False)+"\n")
                                    if entry.key == "fieldOverlay":
                                        view.set_series_visible(layer.name, False)
                                        view._layout_all()
                                        if not i:
                                            self.assertFalse(view.tooltip.active)
                                    leave(view)
                                    self.assertFalse(view.tooltip.active)
                                    totals[int(entry.spatial)] += 1
                    finally:
                        delete(p.widget)
                        APP.sendPostedEvents(None,QEvent.DeferredDelete)
                print(mode,*totals,flush=True)
                self.assertGreaterEqual(totals[0],143)
                self.assertGreaterEqual(totals[1],26)

    def flat(self,view,layer,i):
        for pos in samples(layer,view):
            if pos is None or not QRectF(view.rect()).contains(pos):
                continue
            hit = view.item_at(pos)
            if not hit or hit["seriesIndex"] != i:
                continue
            move(view,pos)
            # 强调样式可能改变颜色，读当前指针的已更新画面。
            hit = view.item_at(pos)
            self.assertEqual(hit["seriesIndex"],i)
            color = swatch(layer,hit).name()
            lines = view.tooltip._lines
            self.assertIn(color,[c.name() for c,_,_ in lines if c])
            self.assertTrue(any(t or v for _,t,v in lines))
            return pos
        self.fail("该系列没有可访问的二维图元")

    def spatial(self,view,layer):
        for pos in locations(view):
            if not view.projection().plot.contains(pos):
                continue
            if not view.navigator.isHidden() and QRectF(view.navigator.geometry()).contains(pos):
                continue
            hit = view.item_at(pos)
            if not hit or hit["seriesIndex"] != layer.index:
                continue
            move(view,pos)
            self.assertTrue(view.tooltip.active)
            first = view.tooltip._lines[0]
            self.assertTrue(first[0].isValid())
            self.assertTrue(first[1] or first[2])
            if len(list(view._visible())) > 1:
                self.assertIn(layer.name,str(first))
            return pos
        self.fail("该系列没有可访问的三维图元")


if __name__ == "__main__":
    unittest.main(verbosity=2)
