# -*- coding: utf-8 -*-
"""量价分段合批与逐个绘制在同一设备上核对最终像素和绘制命令。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtGui import QImage
from unittest.mock import patch
import numpy as np
from InstructionX_UIKit.charts import templates as t,quote_batches as qb
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Styled(unittest.TestCase):
    def view(self,opt):
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(760,436)
        w.set_option(opt)
        w._layout_all()
        return w

    def test_screen(self):
        x = np.arange(20000)
        o = 110.+20.*np.sin(x*.013)
        c = o + 2.*np.sin(x*.08)
        p = np.column_stack((o,c,np.minimum(o,c)-3.,np.maximum(o,c)+3.)).tolist()
        v = (107.+100.*np.sin(x*.1)).tolist()
        for i in (0,13,55,580,582,7219):
            p[i] = v[i] = None
        a,b = t.price_volume(list(map(str,x)),p,v,names=["p","v"])
        def rgba(w):
            frame = w.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
            self.assertFalse(frame.isNull())
            return np.frombuffer(frame.constBits(),np.uint8).reshape(frame.height(),frame.width(),4).astype(int)
        w = self.view(dict(animation=False,series=[]))
        w.resize(1378,704)
        w.show()
        QTest.qWait(120)
        for key,opt in [("bar",b),("candle",a),("hollow",a),("custom",a)]:
            if key=="hollow":
                opt["series"][0].update(hollow=True)
            if key=="custom":
                opt["series"][0].update(hollow=False,wickWidth=5.,itemStyle=dict(opacity=.68,borderWidth=3.))
            img,counts = [],[]
            for fn in (lambda b:b.geometry,qb._coalesce):
                with patch.object(qb,"_coalesce",fn):
                    w.set_option(dict(opt,animation=False))
                    QTest.qWait(70)
                    img.append(rgba(w))
                    g = w.series_renderers[0]._geometry
                    counts.append(len(g.canvas().commands))
            diff = abs(img[1]-img[0]).max(axis=2)
            self.assertGreater(img[0][:,:,1].std(),2.)
            if key=="custom":
                self.assertEqual(counts[1],counts[0])
                self.assertEqual(diff.max(),0)
            else:
                self.assertLess(counts[1],counts[0]*.42)
                self.assertLess((diff>8).mean(),.001)
                self.assertLess(diff.mean(),.08)
            self.assertEqual(len(w.series_renderers[0]._hits),len(w.series_renderers[0]._quote_groups))


if __name__ == "__main__":
    unittest.main(verbosity=2)
