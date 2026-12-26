# -*- coding: utf-8 -*-
"""曲面展开的弧长、法向与反定位。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


import numpy as np
from InstructionX_UIKit.medical import ArchPath, DocumentRef, MedicalError, SourceToken, Geometry


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


ref = DocumentRef(SourceToken("original", 2), "volume")
t = np.linspace(-1.25, 1.25, 256)
p = np.column_stack((10.*np.sin(t), 10.-10.*np.cos(t), t*0.))
base = np.array(((.5,-.75,.2,-12.), (.5,.75,-.2,-12.), (0.,0.,1.4,-18.), (0.,0.,0.,1.)))
geo = Geometry(base, "LPS", "mm", "calibrated")
points = geo.to_world(p)
path = ArchPath(ref, points, (0.,0.,2.), 9)
points[:] = -500
assert path.revision == 9 and not path.points.flags.writeable and path.length > 0
for distance in np.r_[np.linspace(0., path.length, 99), path.distances]:
    for offset in (0., -.3, .75):
        world = path.world(distance, 1.25, offset)
        np.testing.assert_allclose(path.locate(world, max_offset=abs(offset)),
                                   (distance, 1.25, offset), atol=1.e-8)
        np.testing.assert_allclose(geo.to_world(geo.to_index(world)), world, atol=1.e-9)
p2 = path.moved(4, path.points[4]+[0.,.01,0.])
assert p2.revision == 10 and p2.ref == path.ref and not np.array_equal(path.points, p2.points)
rejects(lambda: path.moved(20, path.points[21]), "arch.duplicate")
rejects(lambda: path.moved(20, path.points[21]+[0,0,1]), "arch.plane")
rejects(lambda: path.sample(float("nan")), "arch.range")
rejects(lambda: path.world(path.length+.01), "arch.range")
rejects(lambda: path.locate(path.world(0., 0., .5)), "arch.range")
print("通过 256 个路径控制点、非正方体素、正逆换算、端点和修订隔离")


def arch(*xy):
    return ArchPath(ref, [(x,y,0.) for x,y in xy], (0,0,1), 1)


for xy in ([(0,0), (0,2), (0,1)], [(0,0), (4,4), (0,2), (4,0)],
           [(0,0), (4,0), (4,2), (1,0)], [(0,0), (3,0), (3,1), (4,1), (4,0), (1,0)]):
    rejects(lambda: arch(*xy), "arch.ambiguous")
bend = arch((0,0), (5,0), (5,5), (0,5))
rejects(lambda: bend.locate((1,2.5,3), max_offset=4), "arch.ambiguous")
straight = arch((0,0), (1,0), (1.4,0), (4,0))
assert straight.locate((1.4,-3.,4.), max_offset=4) == (1.4,4.,-3.)
rejects(lambda: straight.locate((5.,0.,0.)), "arch.range")
assert np.allclose(straight.sample([1., 2.])[0], ((1.,0.,0.), (2.,0.,0.)))
print("通过 自交、回折、共线、重合端点、有限截面宽度和多解保护")
