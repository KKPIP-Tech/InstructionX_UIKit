# -*- coding: utf-8 -*-
"""图鉴项目与七个分组的完整顺序"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas.catalog import BY_KEY, ENTRIES, GROUPS, find, resolve
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


EXPECTED = (
    "surface3D scatter3D line3D bar3D bubble3D mesh3D wireframe3D "
    "parametric3D contour3D terrain3D waterfall3D ribbon3D vectorField3D streamline3D "
    "streamtube3D slice3D isosurface3D volume3D voxel3D deformation3D tensor3D "
    "uncertainty3D network3D radiation3D scalarField contour filledContour meshField "
    "vectorField streamline lic tensorField windBarb particleTrace fieldSlice "
    "slopeField fieldOverlay rangeArea rangeBar histogram waterfall errorBar "
    "violin spectrogram statusTimeline volumeProfile bullet hexbin eventRaster "
    "ridgeline footprint chord icicle horizon beeswarm upset "
    "marimekko renko gantt flame dendrogram line bar "
    "pictorialBar scatter effectScatter candlestick boxplot heatmap parallel "
    "themeRiver pie radar gauge funnel sunburst treemap "
    "tree sankey graph lines map sparkline percentBar "
    "pareto population progressRing controlChart qqPlot correlation depthBook "
    "ohlcBar windRose filledArea ternary smith bode nyquist "
    "phasePortrait stem ecdf blandAltman raincloud priceVolume grid "
    "polar singleAxis calendar markArea markPoint markLine graphic "
    "dataZoom brush visualMap timeline toolbox title legend "
    "tooltip "
).split()


class Entries(unittest.TestCase):
    def test_contract(self):
        self.assertEqual([e.key for e in ENTRIES],EXPECTED)
        self.assertEqual(len(BY_KEY),120)
        self.assertEqual([len(find(group=k)) for k in GROUPS],[24,13,17,7,21,22,16])
        for i,entry in enumerate(ENTRIES,1):
            self.assertIs(resolve(f"{i:03d}"),entry)
            self.assertIs(resolve(entry.key),entry)
            self.assertIn(entry,find(entry.key.upper()))
            self.assertTrue(entry.styles and entry.shape and entry.source.__doc__)
            self.assertEqual(entry.spatial, i<=24)
            self.assertEqual(entry.source.__name__,entry.key)
        for key in ("0","121","missing"):
            with self.assertRaises(KeyError):
                resolve(key)

    def test_filter(self):
        self.assertEqual(find(" 三维  symbolSize   002 "),[resolve(2)])
        self.assertEqual(find("时间 频率",group="二维扩展"),[resolve("spectrogram")])
        self.assertFalse(find("无匹配示例"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
