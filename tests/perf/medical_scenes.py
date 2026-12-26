# -*- coding: utf-8 -*-
"""物理显示验收的可复现几何与满载输入，只使用测试进程生成的数值。"""

from math import sin

import numpy as np

from InstructionX_UIKit import medical as m

TOKEN = m.SourceToken("lab", 1)
SPACE = m.Geometry(np.eye(4), "LPS", "mm", "affine")


def frames(count=512):
    y, x = np.indices((512, 512), dtype=np.int32)
    base = x*5+y*3-2048
    for i in range(count):
        raw = ((base + i*7 + 2048) % 4096-2048).astype(np.int16)
        raw[57:467, i] = 2047
        yield m.FrameRef(m.DocumentRef(TOKEN, str(i)), raw, SPACE, window=(0, 4096), bits=12)


def image_stack(scene):
    v = m.ImageViewport(scene.window, controls=False)
    v.setGeometry(scene.window.rect())
    v.set_document(tuple(frames()))
    v.set_interpolation(True)
    orientation = m.OrientationLayer(v)
    scene.description = "五百一十二层有符号十二位影像逐层缩放、反相及方向变化"
    scene.parameters = dict(frames=512, dimensions=[512, 512], bits=12, interpolation="linear")

    def move(i):
        v.set_frame_index(i % 512)
        v.set_view(zoom=1.+.35*(1+sin(.019*i)))
        v.set_inverted((i//64) % 2)

    def read():
        i = scene.index
        frame, state = v.frame, v.view_state()
        assert orientation is not None and v.frame_count == 512 and frame.ref == state["ref"]
        assert frame.ref.key == str(i % 512) and frame.pixels[100, i % 512] == 2047
        assert v.window_level()["invert"] == bool((i//64) % 2)
        return dict(index=v.frame_index, zoom=state["zoom"], angle=state["rotation"], flip=state["flip"],
                    scale=state["units_per_pixel"], marks=state["marks"], window=v.window_level())

    scene.move = move
    scene.register(scene.target, v, read)


builders = {"I01": image_stack}
