# -*- coding: utf-8 -*-
"""以独立的逐像素计算核对区块排序、跨块深度、提前终止和容量保护。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from dataclasses import replace
from math import exp, pi
import numpy as np

from InstructionX_UIKit.spatial import Camera, GaussianBlock, GaussianPolicy
from InstructionX_UIKit.spatial.splat import build_tiles, compose


def atom(key, z, color, *, x=0., angle=0., scale=(.2, .08, .08), opacity=.5):
    q = [0, 0, np.sin(angle*.5), np.cos(angle*.5)]
    return GaussianBlock.from_rgb(key, [[x, 0., z]], [scale], [q], [opacity], [color])


def render(blocks, depth=np.inf, policy=GaussianPolicy()):
    camera = replace(Camera(65, 65).view(1), target=(0., 0., 0.), span=(2., 2.))
    lists = build_tiles(camera, blocks, (65, 65), 2., policy)
    image = np.zeros((65**2, 4), np.uint8)
    stats = compose(lists, np.full(65**2, depth), image, policy)
    return lists, image.reshape(65, 65, 4), stats


def main():
    red = atom("a", -.3, [1., 0., 0.])
    green = atom("b", .3, [0., 1., 0.])
    lists, image, stats = render([red, green])
    assert stats["V"] == 2 and stats["longest"] == 2 and stats["contributions"] > 0
    assert np.array_equal(image, render([green, red])[1])
    assert np.array_equal(image[32, 32, :3], (64, 128, 0))
    assert np.array_equal(render([green, red], 0.)[1][32, 32, :3], (0, 128, 0))
    assert not render([green, red], -.3)[1].any()
    assert image[32, 39, 0] > image[39, 32, 0]
    rotated = render([atom("v", 0, [1., 0., 0.], angle=pi/2)])[1]
    assert rotated[39, 32, 0] > rotated[32, 39, 0]
    beyond = atom("edge", .1, [1., 1., 1.], x=1.15)
    assert render([beyond])[1][32, 64, 0] > 0
    assert render([replace(beyond, origin=(6., 0., 0.))])[2]["V"] == 0
    giant = atom("big", 0., [1., 1., 1.], scale=(1.e6, 2.e6, 1.))
    assert render([giant])[2]["K"] == 25
    overflow, empty, status = render([giant], policy=GaussianPolicy(record_limit=24))
    assert not empty.any() and not overflow.indices.size and status["overflow"]
    assert np.array_equal(lists.offsets[-1], lists.records)
    blocks = [atom(str(i), i*.01, [i%2, 0., 1-i%2], opacity=.2) for i in range(90)]
    lists, image, stats = render(blocks)
    assert stats["longest"] == 90 and not stats["overflow"]
    count = 0
    for x in range(65):
        for y in range(65):
            cum, out = 1., np.zeros(3)
            for row in lists.ellipses[np.argsort(lists.ellipses[:, 2])]:
                if cum <= 1.e-4:
                    break
                a, b, c = row[4:7]
                dx, dy = x+.5-row[0], y+.5-row[1]
                power = float(a*dx*dx+2*b*dx*dy+c*dy*dy)
                alpha = min(.99, row[3]*exp(-.5*power))
                if power <= 9. and alpha >= 1/255.:
                    count += 1
                    out += alpha*cum*row[8:11]
                    cum *= 1.-alpha
            assert np.max(np.abs(image[y, x, :3]-255*out)) <= .51
    assert stats["contributions"] == count
    print("[通过] 透明度、各向异性、跨块排序、深度遮挡、画外支撑、溢出及逐像素贡献")


if __name__ == "__main__":
    main()
