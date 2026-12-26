# -*- coding: utf-8 -*-
"""验证自定义传递函数的透明起点、阶梯边界及投影早停与原始逐点计算相符。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtCore import Qt, QEvent, QPointF, QRectF
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from shiboken6 import delete
from InstructionX_UIKit import ThemeManager
app = QApplication.instance() or QApplication([])
theme = ThemeManager.instance()
theme.apply(app)
theme.set_mode('light')


def settle(ms=40):
    QTest.qWait(ms)
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def expose(w, width=860, height=472):
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    w.setWindowFlag(Qt.WindowTransparentForInput)
    w.resize(width, height)
    w.show()
    settle(120)


def dispose(w):
    w.close()
    delete(w)
    settle()


import numpy as np
from InstructionX_UIKit import medical as m
from InstructionX_UIKit.medical._render.view import ink

ref = m.DocumentRef(m.SourceToken("host", 3), "grid")
z, y, x = np.indices((26, 24, 18))
data = (z*15+y*5-x*8-159).astype(np.int16)
data[11, :, 4] = 407
doc = m.Volume(ref, data, m.Geometry(np.eye(4), "LPS", "mm", "affine"), slope=-1.2, intercept=14.)


class ImageOnly(m.VolumeView):
    def _overlay(self, p):
        """隔离片段着色结果，避免取到方向方片遮挡的像素。"""


v = ImageOnly(controls=False)
v.resize(278, 216)
v.set_document(doc)
v.set_camera(angles=(16., -18., -32.), pan=(14., 19.), perspective=True)
v.set_box_visible(False)
v.set_sampling(shading=False)
native = app.platformName() not in ("minimal", "offscreen", "minimalegl")
if native:
    expose(v, 278, 216)
colors = [ink(k).name() for k in ("primary", "medical.rose", "medical.mint", "medical.image", "medical.ink")]
checks = []
for i, (style, alpha, cutoff) in enumerate((
        ("linear", (0., 0., .114, .48, 1.), .163),
        ("linear", (.11, 0., .19, .65, .73), -1.),
        ("smooth", (0., 0., 0., 0., 1.), .842),
        ("step", (0., 0., 0., 1., 1.), .407),
        ("linear", (0., 0., 0., 0., 0.), 1.),
        ("linear", (0., 0., .01, .17, .5, 1.), .163),
        ("linear", (0., .3, .5, 0., .8, 1.), 0.))):
    knots = (0., .163, .407, .842, 1.) if len(alpha) == 5 else (0., .163, .221, .427, .78, 1.)
    pts = tuple(zip(knots, colors+[colors[0]], alpha))
    v.set_transfer(pts, interpolation=style)
    v.set_window(0., 550., invert=bool(i%2))
    for mode in ("composite", "mip", "minip"):
        v.set_mode(mode)
        scene = v._layer()
        ray = scene.parts[0]
        u = np.zeros((12, 4), np.float32)
        ray.uniforms(u, np.array(scene.shape*2))
        assert np.isclose(u[11, 3], cutoff) and u[11, 0] == len(alpha)
        sample = np.linspace(0., max(0., cutoff-1.e-5), 100)
        if cutoff >= 0:
            assert not ray._color(sample)[:, 3].any()
        if not native:
            continue
        settle(18)
        image = v.grab().toImage()
        assert v.backend == "rhi" and v._surface.state.upload_count == 1
        xx, yy = np.meshgrid(np.arange(3, 10)*image.width()//12, np.arange(3, 10)*image.height()//12)
        expected = ray.render(scene, (xx+.5)/image.width(), (yy+.5)/image.height())
        if expected.ndim == 2:
            expected = np.repeat(expected[..., None], 3, axis=-1)
        valid = np.isfinite(expected).all(axis=-1)
        observed = np.asarray([image.pixelColor(int(x), int(y)).getRgb()[:3]
                               for x, y in zip(xx[valid], yy[valid])])
        diff = np.abs(observed-np.rint(np.clip(expected[valid], 0., 1.)*255))
        assert diff.max() <= 3, (style, mode, diff.max())
        checks.append((len(observed), int(diff.max())))
dispose(v)
print("通过 五、六节点曲线、零透明端点、反相和负斜率的极值投影", app.platformName(),
      "原生对照点", sum(k for k, d in checks), "最大通道差", max((d for k, d in checks), default=None))
