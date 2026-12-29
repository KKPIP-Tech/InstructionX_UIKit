# -*- coding: utf-8 -*-
"""按图鉴目录逐图发送 Qt 鼠标事件，检查可见图元、提示、刷新及移出。"""

from datetime import datetime
import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas.catalog import BY_KEY
from tests._chart_selection import expected_views, selected_keys
from demo.chart_lab.atlas.window import AtlasWindow
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from tests.perf.qt_workspace import dispose, passive
from tests.test_chart_atlas_recovery import locations, ready

APP = QApplication.instance() or QApplication([])
NATIVE = APP.platformName() not in ("minimal", "offscreen")


def move(view, pos):
    target = view._viewport if isinstance(view, ChartWidget) else view
    event = QMouseEvent(QEvent.MouseMove, pos, target.mapToGlobal(pos),
                        Qt.NoButton, Qt.NoButton, Qt.NoModifier)
    APP.sendEvent(target, event)
    if not isinstance(view, ChartWidget):
        APP.processEvents()


def leave(view):
    target = view._viewport if isinstance(view, ChartWidget) else view
    APP.sendEvent(target, QEvent(QEvent.Leave))


def candidates(view):
    """按图元取点，滤掉绘图区外的不可见采样、导航器和重复坐标。"""
    seen = set()
    bounds = QRectF(view.rect())
    spatial = not isinstance(view, ChartWidget)
    for pos in locations(view):
        if pos is None or not bounds.contains(pos):
            continue
        if spatial:
            if not view.projection().plot.contains(pos):
                continue
            if not view.navigator.isHidden() and QRectF(view.navigator.geometry()).contains(pos):
                continue
        elif view.legend.shown and view.legend.hit_test(pos) is not None:
            continue
        xy = pos.toPoint().toTuple()
        if xy not in seen:
            seen.add(xy)
            hit = view.item_at(pos)
            if hit:
                yield pos, hit


def probe(test, view, record, limit=4):
    """通过视口事件进入，验证每一个命中，而非直接调用格式化函数。"""
    spatial = not isinstance(view, ChartWidget)
    if not spatial:
        view.anim.set_progress(1.)
        view._layout_all()
    else:
        view._layout_children()
    seen = record.setdefault("samples", [])
    active = view.selected_item() if spatial else view.focused_item()
    for pos,hit in candidates(view):
        item = dict(xy=pos.toTuple(),series=hit["series"],layer=hit["seriesIndex"],
                    index=hit.get("dataIndex"),value=hit.get("value"),name=hit.get("name"))
        seen.append(item)
        move(view,pos)
        tip = view.tooltip
        item["lines"] = [[color.name() if color else None,name,str(v)] for color,name,v in tip._lines]
        item["focus"] = tip._active_row
        test.assertTrue(tip.active,item)
        test.assertEqual(tip._pos,pos)
        test.assertTrue(any(row[1] or row[2] for row in tip._lines))
        test.assertTrue(any(color is not None and color.isValid() for color,_,_ in tip._lines),item)
        box,*_,rows = tip._layout()
        test.assertTrue(QRectF(view.rect()).adjusted(-1,-1,1,1).contains(box),item)
        test.assertTrue(all(label and "nan" not in label.lower().split() and "None" not in label
                            for _,_,label,_ in rows),item)
        if tip._active_row is not None:
            test.assertIsNotNone(tip._lines[tip._active_row][0])
        if not spatial and tip.trigger == "item" and hit.get("color") is not None:
            # 直接拾取携带颜色时，至少有一个色标与该项一致。
            expected = hit["color"].name()
            test.assertIn(expected,[row[0] for row in item["lines"]],item)
        if len(seen)>=limit:
            break
    test.assertTrue(seen,record)
    test.assertEqual(view.selected_item() if spatial else view.focused_item(),active)
    leave(view)
    test.assertFalse(view.tooltip.active)
    test.assertFalse(view.tooltip._lines)


class AtlasHover(unittest.TestCase):
    def test_catalog(self):
        keys = selected_keys()
        out = Path(os.environ.get("IX_CHART_EVIDENCE", ROOT/"temp"/"charts"/datetime.now().strftime("%m%d-%H%M%S-%f")))
        out.mkdir(parents=True,exist_ok=True)
        print(out,flush=True)
        w = AtlasWindow()
        passive(w)
        w.resize(1180,752)
        w.show()
        self.addCleanup(dispose, w)
        modes = ("light","dark") if NATIVE else ("light",)
        with checked_callbacks(), (out/"hover.jsonl").open("w",encoding="utf8") as log:
            for mode in modes:
                ThemeManager.instance().set_mode(mode)
                for key in keys:
                    entry = BY_KEY[key]
                    with self.subTest(key=entry.key,mode=mode):
                        w.select(entry)
                        self.assertEqual(w.entry.key, key)
                        self.assertEqual(len(w.player.views), expected_views(key))
                        APP.sendPostedEvents(None,QEvent.DeferredDelete)
                        if NATIVE:
                            wait_for_scene(lambda:ready(w),entry.key,timeout_ms=5000)
                        else:
                            APP.processEvents()
                        w.step.click()
                        self.assertEqual(w.player.sequence,1)
                        APP.processEvents()
                        for i,view in enumerate(w.player.views):
                            with self.subTest(panel=i):
                                row = dict(key=entry.key,number=entry.number,mode=mode,panel=i,
                                           device=view.capabilities().get("graphicsApi") or APP.platformName())
                                try:
                                    probe(self,view,row)
                                    if (NATIVE and APP.platformName()=="windows" and
                                            os.environ.get("IX_CHART_EVIDENCE")):
                                        self.capture(w,view,out,row)
                                    row["ok"] = True
                                finally:
                                    log.write(json.dumps(row,ensure_ascii=False,default=str)+"\n")
                                    log.flush()
                                    print(mode,entry.key,i,row.get("ok"),len(row.get("samples",[])),flush=True)

    def capture(self, window, view, out, row):
        from InstructionX_UIKit.theme import T
        from PySide6.QtGui import QColor
        from tests.test_chart_atlas_native import client, pixels
        from tests._chart_evidence import image_record
        import numpy as np

        pos = QPointF(*row["samples"][0]["xy"])
        move(view,pos)
        QTest.qWait(56)
        self.assertTrue(view.tooltip.active)
        self.assertEqual(view.tooltip._pos,pos)
        frame = client(window)
        self.assertFalse(frame.isNull())
        suffix = f"-{row['panel']}" if row["panel"] else ""
        name = f"hover-{row['number']:03d}-{row['key']}-{row['mode']}{suffix}.png"
        row.update(image_record(frame))
        self.assertTrue(frame.save(str(out/name)))
        # 读取实际客户区，独立检查浮层的色标和每一行的文字墨迹。
        origin = view.mapTo(window.player.widget,QPointF())
        dpr = window.devicePixelRatioF()
        rgb = pixels(frame)
        bg = np.array(QColor(T("color.bg.elevated")).getRgb()[:3],dtype=float)
        checks = []
        for color,dot,label,bounds in view.tooltip._layout()[-1]:
            area = bounds.translated(origin)
            x,y,x2,y2 = [round(k*dpr) for k in area.getCoords()]
            patch = rgb[y:y2,x:x2]
            count = int(np.count_nonzero(np.max(np.abs(patch-bg),axis=2)>48))
            self.assertGreater(count,0,(name,label,x,y))
            check = dict(text=label,ink=count)
            if dot is not None:
                pt = dot.center()+origin
                x,y = round(pt.x()*dpr),round(pt.y()*dpr)
                alpha = color.alphaF()
                target = np.array(color.getRgb()[:3])*alpha + bg*(1.-alpha)
                delta = np.abs(rgb[y-1:y+2,x-1:x+2]-target).max(axis=2)
                check.update(error=float(delta.min()),rgb=rgb[y,x].tolist(),swatch=color.name())
                self.assertLessEqual(check["error"],8,(name,label,x,y,check))
            checks.append(check)
        self.assertTrue(checks)
        row["pixels"] = checks
        row["file"] = name
        leave(view)


if __name__ == "__main__":
    unittest.main(verbosity=2)
