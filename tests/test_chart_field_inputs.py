# -*- coding: utf-8 -*-
"""核对温度峰跨块、向量方向、缺测剖面、同帧版本和等温线解析误差。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from tests.perf.chart_flat_scene import chart_scene
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Fields(unittest.TestCase):
    def scene(self,key):
        s = chart_scene(key,"both")
        self.addCleanup(s.window.close)
        s.window.resize(552,364)
        return s

    def test_replay(self):
        for key in ("I01","I02","I03","I04","I05","I06","H04"):
            with self.subTest(key=key):
                s = self.scene(key)
                src,w = s.source,s.window
                for n in (8,25):
                    s.write(n,100*n)
                    w._layout_all()
                    ref = src.values(n)
                    for name,a in ref.items():
                        r = next(x for x in w.series_renderers if x.name==name)
                        np.testing.assert_equal(r._field.values,a)
                        np.testing.assert_equal(r._field.valid,~src.mask)
                        self.assertIsNone(w.probe(.49,-.22,series=name))
                        for j,i in ((src.j-1,src.i),(src.j,src.i-1),(src.j,src.i),(src.j,src.i+64)):
                            h = w.probe(src.x[i],src.y[j],series=name)
                            self.assertEqual(h["fieldRevision"],n)
                            self.assertEqual(h["unit"],"°C" if name=="温度" else "m/s")
                            self.assertEqual((h["column"],h["row"]),(i,j))
                            np.testing.assert_allclose(h["value"],a[j,i],rtol=0,atol=1.e-6)
                        if name=="速度":
                            self.assertTrue(r._arrows)
                            u = a.reshape(-1,2)
                            for idx,center,d in r._arrows[::8]:
                                self.assertGreater(d.x()*u[idx,0]-d.y()*u[idx,1],0)
                            self.assertTrue(all(k!=src.j*len(src.x)+src.i for k,_,_ in r._arrows))
                    if src.both:
                        c = w.series_renderers[1]
                        self.assertEqual(set(c.paths),set(src.levels))
                        self.assertEqual(w.probe(.5,0,series="轮廓")["fieldRevision"],n)
                        d,p,z = src.section
                        self.assertTrue(np.isnan(z).any())
                        self.assertTrue(np.all(np.diff(d)>0.))
                        for m in range(0,len(z),49):
                            probe = w.probe(*p[m],series="温度")
                            if np.isfinite(z[m]):
                                self.assertAlmostEqual(probe["value"],z[m])
                            else:
                                self.assertIsNone(probe)
                        shift = .08*np.sin(.19*n) if not src.partial else 0.
                        for line in c.paths[50.]:
                            error = abs(np.hypot(line[:,0]-shift,line[:,1])-np.sqrt(np.log(2.)/4.))
                            self.assertLess(error.max(),src.settings["max_radius_error"])

    def test_generator(self):
        from tests.perf.chart_field_inputs import PlanarField
        for key in ("I03","I04","I05","I06"):
            s = PlanarField(key)
            x,y = np.meshgrid(s.x,s.y)
            for n in (0,17,1451):
                batch = s.values(n)
                shift = .08*np.sin(.19*n)
                if s.partial:
                    taper = np.maximum(0.,1.-(x/.24)**2)**2*np.maximum(0.,1.-(y/.24)**2)**2
                    shift *= taper
                u,v = -y+shift,x-shift
                u[s.j,s.i] = v[s.j,s.i] = 0.
                np.testing.assert_array_equal(batch["速度"],np.stack((u,v),axis=2).astype(np.float32))
                if s.both:
                    values = (20.+60.*np.exp(-4.*((x-shift)**2+y*y))).astype(np.float32)
                    np.testing.assert_array_equal(batch["温度"],values)
                if s.partial:
                    for j,i in s.corners:
                        for name,array in s.values(n,(j,i)).items():
                            np.testing.assert_array_equal(batch[name][j:j+64,i:i+64],array)

    def test_atomic(self):
        s = self.scene("I06")
        w,src = s.window,s.source
        s.write(11,1100)
        old = w.probe(.11,.01,series="温度")
        bad = src.patches(14)
        bad["速度"]["blocks"][-1]["start"] = [509,511,0]
        with self.assertRaisesRegex(ValueError,"超出"):
            w.patch_frame(bad,base_revision=11,revision=14,sequence=14,timestamp_ns=1400)
        self.assertEqual(w.probe(.11,.01,series="温度"),old)
        s.write(14,1400)
        self.assertEqual(w.data_status()["revisions"],{0:14,2:14,3:14})


if __name__ == "__main__":
    unittest.main(verbosity=2)
