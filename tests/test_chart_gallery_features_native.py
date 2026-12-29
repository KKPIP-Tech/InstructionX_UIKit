# -*- coding: utf-8 -*-
"""通过主窗口实际控件调整样式，比较同一数据帧的原生视口。"""

from datetime import datetime
import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import QEvent
from PySide6.QtTest import QTest

from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas.catalog import ENTRIES
from tests._chart_selection import expected_views, selected_keys
from demo.chart_lab.atlas.features.registry import options
from demo.main_window import MainWindow
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from tests.perf.qt_workspace import passive, dispose
from tests.test_chart_gallery_native import APP, client, pixels, ready


# 每个条目选择一个无需额外手势且在同帧可见的选项。
SAMPLES = {
    "surface3D": ("$wire", 1),
    "scatter3D": ("grid3D.bounds", 1),
    "line3D": ("series.0.symbolSize", 32.0),
    "bar3D": ("$scale", 1),
    "bubble3D": ("series.0.maxSize", 68.0),
    "mesh3D": ("series.0.wireframe", True),
    "wireframe3D": ("series.0.lineStyle.width", 8.0),
    "parametric3D": ("$scale", 1),
    "contour3D": ("series.0.lineStyle.width", 8.0),
    "terrain3D": ("@factor", 4.0),
    "waterfall3D": ("@spacing", 1.5),
    "ribbon3D": ("@span", 1.4),
    "vectorField3D": ("series.0.headRatio", 1.0),
    "streamline3D": ("series.0.arrowLength", 0.6),
    "streamtube3D": ("@radius", 2.0),
    "slice3D": ("series.0.planes", 5),
    "isosurface3D": ("series.0.wireframe", True),
    "volume3D": ("@mip", True),
    "voxel3D": ("series.0.clipBox", 3),
    "deformation3D": ("series.0.wireframe", True),
    "tensor3D": ("@factor", 1.75),
    "uncertainty3D": ("series.0.pointSize", 32.0),
    "network3D": ("series.0.collapsedGroups", 4),
    "radiation3D": ("series.0.referenceSphere", False),
    "scalarField": ("$series.0.scale", 1),
    "contour": ("$mode", 1),
    "filledContour": ("$bands", 1),
    "meshField": ("$series.0.scale", 1),
    "vectorField": ("series.0.width", 8.0),
    "streamline": ("series.0.lineStyle.width", 8.0),
    "lic": ("series.0.lic.step", 0.1),
    "tensorField": ("series.0.size", 64.0),
    "windBarb": ("series.0.width", 8.0),
    "particleTrace": ("series.0.lineStyle.width", 8.0),
    "fieldSlice": ("color_scale.min", 17.0),
    "slopeField": ("series.0.width", 8.0),
    "fieldOverlay": ("$series.0.scale", 1),
    "rangeArea": ("@gradient", 3),
    "rangeBar": ("@vertical", 1),
    "histogram": ("@gradient", 3),
    "waterfall": ("@gradient", 3),
    "errorBar": ("series.0.lineStyle.width", 8.0),
    "violin": ("series.0.maxWidth", 20.0),
    "spectrogram": ("series.0.colorScale.show", False),
    "statusTimeline": ("@as_of", 2),
    "volumeProfile": ("series.0.gap", 0.8),
    "bullet": ("series.0.base", 45),
    "hexbin": ("series.0.radius", 40.0),
    "eventRaster": ("@channels", 12),
    "ridgeline": ("series.0.overlap", 2.8),
    "footprint": ("series.0.priceStep", 0.4),
    "chord": ("series.0.startAngle", 355),
    "icicle": ("series.0.levelHeight", 1),
    "horizon": ("series.0.baseline", 19.0),
    "beeswarm": ("@count", 180),
    "upset": ("series.0.combinations", 1),
    "marimekko": ("@transpose", True),
    "renko": ("series.0.brickSize", 2.0),
    "gantt": ("series.0.activeId", 6),
    "flame": ("series.0.orient", 1),
    "dendrogram": ("series.0.lineWidth", 8.0),
    "line": ("$points", 1),
    "bar": ("@layout", 2),
    "pictorialBar": ("series.0.barWidth", 78.0),
    "scatter": ("series.*.itemStyle.borderWidth", 8.0),
    "effectScatter": ("series.0.symbolSize", 32.0),
    "candlestick": ("series.0.itemStyle.borderWidth", 8.0),
    "boxplot": ("series.0.barWidth", 6.0),
    "heatmap": ("$levels", 1),
    "parallel": ("series.0.lineStyle.width", 8.0),
    "themeRiver": ("series.0.seriesOrder", 1),
    "pie": ("series.0.label.position", 2),
    "radar": ("series.0.showGroups", False),
    "gauge": ("series.0.radius", 1),
    "funnel": ("series.0.minSize", 1.0),
    "sunburst": ("series.0.rootPath", 3),
    "treemap": ("series.0.rootPath", 1),
    "tree": ("series.0.lineStyle.width", 8.0),
    "sankey": ("series.0.label.show", False),
    "graph": ("@layout", 2),
    "lines": ("series.0.trailEffect.symbolSize", 32.0),
    "map": ("$levels", 1),
    "sparkline": ("@line_width", 8.0),
    "percentBar": ("series.*.barWidth", 0.1),
    "pareto": ("@view", 2),
    "population": ("@gap", 64.0),
    "progressRing": ("@width", 3),
    "controlChart": ("series.0.lineStyle.width", 8.0),
    "qqPlot": ("@symbol_size", 32.0),
    "correlation": ("@precision", 6),
    "depthBook": ("series.*.lineStyle.width", 8.0),
    "ohlcBar": ("@wick_width", 8.0),
    "windRose": ("@maximum", 45.0),
    "filledArea": ("@baseline", 950.0),
    "ternary": ("series.0.readout", False),
    "smith": ("series.0.readout", False),
    "bode": ("@order", 2),
    "nyquist": ("@conjugate", False),
    "phasePortrait": ("series.0.lineStyle.width", 8.0),
    "stem": ("series.1.symbolSize", 32.0),
    "ecdf": ("series.0.lineStyle.width", 8.0),
    "blandAltman": ("series.0.symbolSize", 32.0),
    "raincloud": ("series.2.symbolSize", 32.0),
    "priceVolume": ("@minimum", 88.0),
    "grid": ("grid.left", 28),
    "polar": ("@clockwise", False),
    "singleAxis": ("series.1.symbolSize", 32.0),
    "calendar": ("calendar.range", 3),
    "markArea": ("series.0.markArea.data", 3),
    "markPoint": ("series.0.lineStyle.width", 8.0),
    "markLine": ("series.0.barWidth", 0.1),
    "graphic": ("graphic.0.style.lineWidth", 8.0),
    "dataZoom": ("@mode", 2),
    "brush": ("series.0.symbolSize", 32.0),
    "visualMap": ("visualMap.min", 60),
    "timeline": ("@kind", 1),
    "toolbox": ("$zoom", 1),
    "title": ("series.0.barWidth", 0.1),
    "legend": ("$layout", 1),
    "tooltip": ("series.*.symbolSize", 32.0),
}


def capture(window, player):
    result = []
    for view in player.views:
        # pixels 返回借用图像内存的数组。复制完成前必须持有原始图像。
        image = client(window, view)
        result.append(pixels(image).astype(np.int16))
    return result


def interact(panel, key, value):
    bar = panel.features
    bar.focus_option(key, focus=False)
    cell = bar.cells[key]
    field = cell.field
    widget = cell.control
    if field.choices:
        widget.setCurrentIndex(value)
    elif field.bounds:
        widget.setValue(value)
    else:
        widget.click()
    APP.processEvents()


class NativeFeatures(unittest.TestCase):
    def test_samples(self):
        self.assertEqual(set(SAMPLES), {entry.key for entry in ENTRIES})
        for entry in ENTRIES:
            key, raw = SAMPLES[entry.key]
            field = options(entry)[key][1]
            self.assertTrue(field.accepts(raw), (entry.key, key, raw))
            self.assertNotEqual(field.initial(), raw)

    @unittest.skipIf(APP.platformName() in ("offscreen", "minimal"), "需要真实窗口和设备")
    def test_chart_controls(self):
        names = selected_keys("line pie scalarField surface3D priceVolume volume3D")
        out = Path(os.environ.get("IX_CHART_EVIDENCE", ROOT/"temp"/"charts"/datetime.now().strftime("%m%d-%H%M%S")))
        out.mkdir(parents=True, exist_ok=True)
        window = MainWindow()
        passive(window)
        window.resize(1360, 864)
        window.show()
        self.addCleanup(dispose, window)
        with checked_callbacks(), (out/"controls.jsonl").open("w", encoding="utf8") as log:
            window.navigate("charts")
            wait_for_scene(lambda: window.windowHandle().isExposed(), "开发手册")
            page = window._stack._current
            for mode in ("light", "dark"):
                ThemeManager.instance().set_mode(mode)
                for name in names:
                    with self.subTest(theme=mode, chart=name):
                        window.navigate("charts#atlas/" + name)
                        panel = page.article.charts.panel
                        self.assertEqual(panel.entry.key, name)
                        if panel.features.values:
                            panel.features.restore_all()
                        wait_for_scene(lambda: all(ready(v) for v in panel.player.views), name, timeout_ms=5000)
                        QTest.qWait(205)
                        bar = panel.features
                        key, raw = SAMPLES[name]
                        bar.focus_option(key, focus=False)
                        APP.processEvents()
                        self.assertFalse(page.horizontalScrollBar().maximum())
                        cell = bar.cells[key].control
                        self.assertTrue(cell.isVisible())
                        self.assertTrue(window.rect().contains(cell.mapTo(window, cell.rect().center())))
                        player = panel.player
                        before = capture(window, player)
                        interact(panel, key, raw)
                        wait_for_scene(lambda: all(ready(v) for v in player.views), name+" 调节", timeout_ms=5000)
                        self.assertEqual(bar.values.get(key), raw)
                        self.assertEqual(player.sequence, 0)
                        QTest.qWait(190)
                        after = capture(window, player)
                        diff = []
                        self.assertEqual(len(before), expected_views(name))
                        for a, b in zip(before, after, strict=True):
                            self.assertEqual(a.shape, b.shape)
                            self.assertGreater(float(b.std()), 3.)
                            diff.append(int(np.sum((np.abs(a-b) > 6).any(axis=2))))
                        cap = player.views[0].capabilities()
                        row = dict(mode=mode, key=name, path=key, raw=raw, pixels=diff,
                                   backend=cap.get("graphicsApi") or cap["backend"])
                        print(json.dumps(row, ensure_ascii=False), file=log, flush=True)
                        self.assertGreater(sum(diff), 5, row)
                        APP.sendPostedEvents(None, QEvent.DeferredDelete)
                        APP.processEvents()


if __name__ == "__main__":
    unittest.main(verbosity=2)
