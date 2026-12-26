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



def volume512(offset=0):
    """斜坡、单体素薄层和脉冲，维持完整 16 位空间及固定的几何。"""
    z, y, x = np.ogrid[:512, :512, :512]
    a = np.empty((512, 512, 512), dtype=np.int16)
    a[:] = (x.astype(np.int16)*3+y.astype(np.int16)*2-1800)
    a += z.astype(np.int16)*2
    a[64:448, 64:448, 137+offset] = 2040
    a[268, 290, 311] = 3000
    a[269, 290, 311] = -3000
    return m.Volume(m.DocumentRef(TOKEN, f"volume-{offset}"), a, SPACE, dimensions={"reference": "grid"})


def _point(i):
    return 80+i*5 % 353, 66+i*3 % 366, 85+i*7 % 341


def mpr(scene):
    mode = scene.layout
    view = m.MprView(scene.window, layout=mode)
    view.setGeometry(scene.window.rect())
    volume = volume512()
    view.set_document(volume)
    cross = m.CrosshairLayer(view, mode="snap")
    view.set_window(0, 4096)
    scene.description = "三维斜坡的连续三向定位及斜切旋转"
    scene.parameters = dict(dimensions=[512]*3, bits=16, interpolation="linear", layout=mode,
                            step=.55, window=[0, 4096], plane="plane")

    def move(i):
        view.set_angles(11*sin(i*.013), 16*sin(i*.009), 22*sin(i*.008))
        assert cross.set_position(_point(i))
        if mode == "grid":
            view.set_preview(angles=(-18., 24.+i*.2, -12.))

    def read():
        state = view.plane_state()
        x, y, z = _point(scene.index)
        p = state["position"]
        assert p["world"] == p["index"] == (x, y, z)
        assert all(tuple(params["origin"]) == p["world"] for params in state["planes"].values())
        assert view.sample_at() == volume.voxels[z, y, x]
        return dict(xyz=p["world"], angles=state["angles"], revision=p["revision"])

    scene.move = move
    scene.register(scene.target, view, read)


def volume(scene):
    view = m.VolumeView(scene.window)
    view.setGeometry(scene.window.rect())
    view.set_controls(False)
    view.set_document(volume512(), step=.55)
    view.set_sampling(linear=True, shading=True, step=.55)
    scene.description = "五百一十二立方体单层结构的全屏旋转、裁剪与调窗"
    scene.parameters = dict(dimensions=[512]*3, bits=16, step=.55, shading=True, interpolation="linear",
                            projection="composite", thin_layer=137, impulse=[311, 290, 268])

    def move(i):
        view.set_camera(angles=(i*.5, 41*sin(.012*i), -19.))
        view.set_crop(((.075+.035*sin(.01*i), .96), (.05, .95), (.02, .99)))
        view.set_window(230*sin(.008*i), 3900+340*sin(.02*i))

    def read():
        c = view.camera()
        assert c["linear"] and c["shade"] and c["step"] == .55 and c["mode"] == "composite"
        assert view.volume.voxels[268, 290, 311] == 3000 and view.volume.voxels[78, 120, 137] == 2040
        return dict(angles=c["angles"], crop=view.crop(), step=c["step"])

    scene.move = move
    scene.register(scene.target, view, read)


def curved(scene):
    view = m.CurvedReformatView(scene.window)
    view.setGeometry(scene.window.rect())
    vol = volume512()
    x = np.linspace(45., 465., 256)
    path = m.ArchPath(vol.ref, np.column_stack((x, 100.+.004*(x-255.)**2, np.full(256, 255.))),
                      (0., 0., 1.), 0)
    view.set_document(vol, path, fractions=(np.arange(256)+.5)/256, visible=16, selected=32,
                      height=260., span=74., thickness=2., projection="mean", window=(0., 4096.))
    scene.description = "两百五十六个控制点的展开与十六个同步横切面"
    scene.parameters = dict(dimensions=[512]*3, bits=16, controls=256, sections=256, visible=16,
                            height=260, span=74, projection="mean", thickness=2., interpolation="linear")

    def move(i):
        assert view.select_section(i % 256)

    def read():
        pos = view.position()
        assert pos["section"] == scene.index % 256
        expected = path.world(pos["distance"], 0., 0.)
        assert tuple(expected) == pos["world"] == pos["index"]
        return dict(section=pos["section"], world=pos["world"], revision=pos["revision"])

    scene.move = move
    scene.register(scene.target, view, read)


builders = {"I01": image_stack, "V01": mpr, "V02": volume, "V05": curved}


def _place(scene, widget, w, h):
    widget.setGeometry((scene.window.width()-w)//2, (scene.window.height()-h)//2, w, h)
    return widget


def series(scene):
    from PySide6.QtGui import QImage

    v = _place(scene, m.SeriesStrip(scene.window, cache_size=60), 2040, 226)
    scene.parameters = dict(items=2000, cache=60, provider="async")
    scene.description = "两千项连续滚动并异步核对回填缩略图"
    rows = [m.SeriesEntry(str(i), str(i), i, str(i % 2)) for i in range(2000)]

    def provider(entry, size, cancel):
        cancel.check()
        image = QImage(size, QImage.Format_RGB32)
        image.fill(0xff000000 | (int(entry.key)*101123) % 0x1000000)
        return image

    v.set_entries(rows, provider=provider)

    def move(i):
        v._scroll.setValue(i*179 % (v._scroll.maximum()+1))

    def read():
        keys = []
        for j in v._range():
            entry = v._rows[j]
            key = v._job(entry)
            if key in v._cache:
                image = v._cache[key]
                assert image is not None and (image.pixel(0, 0) & 0xffffff) == (j*101123) % 0x1000000
                keys.append(j)
        assert len(v._cache) <= 60
        return dict(x=v._scroll.value(), visible=keys)

    scene.move = move
    scene.register(scene.target, v, read, (v._line,))


def frame_track(scene):
    v = _place(scene, m.FrameNavigator(scene.window), 2100, 310)
    points = [m.FramePoint(m.DocumentRef(TOKEN, str(i)), i, None, None) for i in range(1, 10001)]
    v.frame_requested.connect(lambda e: v.present_frame(e["ticket"], e["ref"]))
    v.set_document(points)
    scene.description = "一万帧无时间记录的轨道连续定位并回读确认帧"
    scene.parameters = dict(points=len(points), timed=False, stride=37)

    def move(i):
        v.seek(i*37 % 10000+1)

    def read():
        s = v.state()
        pos = scene.index*37 % 10000
        assert s["displayed"] == points[pos] and not s["timed"] and s["cursor"] == pos+1
        return dict(cursor=s["cursor"], ref=s["displayed"].ref.key)

    scene.move = move
    scene.register(scene.target, v, read)


def dimension(scene):
    v = _place(scene, m.DimensionSelector(scene.window), 610, 488)
    dims = (40, 5, 4, 50)
    axes = [m.DimensionAxis(name, [str(i+1) for i in range(n)], title=name, spatial=name == "z")
            for name, n in zip(("time", "echo", "b", "z"), dims)]
    records = [(key, m.DocumentRef(TOKEN, "scan", fields=key)) for key in np.ndindex(dims)]
    v.set_document(m.DimensionIndex(axes, records, revision=12))
    scene.description = "四维索引四万组合跨维度快速切换"
    scene.parameters = dict(dimensions=dims, records=len(records), stride=1237)

    def move(i):
        previous = v.selection()
        assert v.select(records[i*1237 % 40000][0])
        assert i == 0 or not v.accepts(previous)

    def read():
        selection = v.selection()
        key, ref = records[scene.index*1237 % 40000]
        assert selection["ref"] == ref and v.accepts(selection)
        return dict(indices=key, revision=selection["revision"])

    scene.move = move
    scene.register(scene.target, v, read, (v._matrix,))


builders.update(I02=series, I04=frame_track, I05=dimension)
