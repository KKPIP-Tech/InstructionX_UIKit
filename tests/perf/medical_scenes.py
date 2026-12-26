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


def window_level(scene):
    view = m.ImageViewport(scene.window, controls=False)
    view.setGeometry(scene.window.rect())
    frame = next(frames())
    view.set_document(frame)
    editor = m.WindowLevelEditor(scene.window)
    editor.setGeometry(18, 18, 474, 466)
    editor.set_document(frame, bins=4096)
    editor.window_changed.connect(lambda state: view.set_window(state["center"], state["width"]))
    stats = editor._counts
    source = frame.pixels
    scene.description = "双手柄调窗同步至物理四千像素视口并核对源数据"
    scene.parameters = dict(viewport=[3840, 2160], bins=4096, handles=2, bits=12)

    def move(i):
        a = -1450.+410.*sin(i*.025)
        b = 1350.+540.*sin(i*.017)
        editor.set_window((a+b)*.5, b-a)

    def read():
        state = editor.state()
        assert stats is editor._counts and source is view.frame.pixels
        if scene.window.isVisible():
            assert view._surface.painted == view.render_info()["version"]
        assert all(state[k] == x for k, x in view.window_level().items())
        return dict(center=state["center"], width=state["width"])

    scene.move = move
    scene.register(scene.target, editor, read, (editor._hist,))


def transfer(scene):
    from PySide6.QtGui import QColor

    editor = _place(scene, m.TransferFunctionEditor(scene.window), 1220, 584)
    hist = 1+np.sin(np.arange(4096)*.004)**2
    nodes = tuple((i/63, QColor(i*4, 255-i*4, i*2), i/63) for i in range(64))
    curve = m.TransferCurve(nodes)
    editor.set_histogram(hist, (-2048., 2047.), curve=curve, selected=31)
    stats = editor._hist
    scene.description = "四千零九十六桶分布与六十四个传递节点连续拖动"
    scene.parameters = dict(bins=4096, nodes=64, mode=curve.interpolation)

    def move(i):
        editor._drag_node(31, (31.+.63*sin(.014*i))/63, .5+.4*sin(i*.03), curve)

    def read():
        c = editor.curve()
        assert stats is editor._hist and len(c.points) == 64
        assert c.points[0] == curve.points[0] and c.points[-1] == curve.points[-1]
        x, _, alpha = c.points[31]
        return dict(x=x, alpha=alpha)

    scene.move = move
    scene.register(scene.target, editor._plot, read)


def fusion(scene):
    view = m.MprView(scene.window, layout="axial")
    view.setGeometry(scene.window.rect())
    first, second = volume512(), volume512(offset=51)
    view.set_document(first)
    view.set_window(0., 4096.)
    layer = m.FusionLayer(view)
    layer.set_document(second, window=(80., 4096.))
    assert not layer.available
    layer.set_mapping(m.SpatialMapping(first.ref, second.ref, np.eye(4), 1, True))
    layer.set_blend("lens", linear=True, opacity=.9)
    scene.description = "两套完整体数据同切面联动平移并拖动透镜"
    scene.parameters = dict(dimensions=[512]*3, volumes=2, bits=16, projection="axial", mode="lens", radius=168.)

    def move(i):
        view.set_pan("axial", 80*sin(i*.007), 120*sin(i*.009))
        layer.set_lens((.5+.11*sin(i*.013), .5+.2*sin(i*.021)), radius=168.)

    def read():
        s = layer.state()
        assert s["available"] and s["source"] == first.ref and s["target"] == second.ref
        assert s["mapping_revision"] == 1
        return dict(lens=s["lens"], radius=s["radius"], mapping=s["mapping_revision"])

    scene.move = move
    scene.register(scene.target, view, read)


builders.update(I03=window_level, V03=transfer, V04=fusion)


def _dental_mesh(index):
    """两块独立弧面各一百万个三角形。每块保留不同的起伏和完整 UV。"""
    x, y = np.meshgrid(np.linspace(0, 1, 1001), np.linspace(0, 1, 501))
    uv = np.column_stack((x.ravel(), y.ravel())).astype("f4")
    z = .075*np.sin(x*37+index)*np.cos(y*16)+.15*(x-.5)**2
    points = np.column_stack((2*x.ravel(), y.ravel()+1.05*index, z.ravel()))
    idx = np.arange(x.size, dtype="u4").reshape(x.shape)[:-1, :-1].ravel()
    w = x.shape[1]
    faces = np.vstack((np.column_stack((idx, idx+1, idx+w)),
                       np.column_stack((idx+1, idx+w+1, idx+w))))
    key = str(index)
    return m.Mesh(m.DocumentRef(TOKEN, key), points, faces, partition=key, uv=uv)


def _mesh_target(scene):
    from PySide6.QtGui import QImage
    from InstructionX_UIKit._instruments.drawing import ink

    view = m.MeshView(scene.window, controls=False)
    view.setGeometry(scene.window.rect())
    parts = tuple(_dental_mesh(i) for i in range(2))
    view.set_document(parts, registered=("0", "1"))
    for index, color in enumerate(("medical.teal", "medical.amber")):
        tex = QImage(4096, 4096, QImage.Format_RGBA8888)
        tex.fill(ink(color))
        rgba = np.frombuffer(tex.bits(), dtype=np.uint8).reshape(4096, 4096, 4)
        rgba[::12, :, :3] //= 2
        rgba[:, ::12, :3] //= 2
        view.set_texture(str(index), tex)
        del rgba, tex
    scene.parameters = dict(faces=sum(len(part.faces) for part in parts), partitions=2,
                            textures=[[4096, 4096]]*2)
    assert scene.parameters["faces"] == 2_000_000
    return view


def mesh_cut(scene):
    view = _mesh_target(scene)
    scene.description = "两百万面双分区、两张四千像素贴图，连续旋转同时移动真实剖切面"
    scene.parameters.update(clip=True, guide_only=False)
    uploads = None

    def move(i):
        view.set_camera(angles=(19*sin(.015*i), 26*sin(.021*i), -9.+16*sin(.012*i)))
        view.set_clip((1., 0., 0., -.54-.4*sin(.009*i)))

    def read():
        nonlocal uploads
        current = view.render_info()["uploaded_bytes"]
        if uploads is None:
            uploads = current
        assert current == uploads
        parts = view._layer().parts
        assert len(parts) == 2 and all(p.texture and p.texture.width() == p.texture.height() == 4096
                                       and p.clip and p.clip[0] == 1. for p in parts)
        assert abs(parts[0].clip[3]+.54+.4*sin(.009*scene.index)) < 1.e-10
        return dict(angles=view.camera()["angles"], clip=parts[0].clip)

    scene.move = move
    scene.register(scene.target, view, read)


def surface_markers(scene):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    view = _mesh_target(scene)
    layer = m.SurfaceMeasureLayer(view, mode="point")
    scene.description = "两百万面双分区和两百个标记，逐个通过原生鼠标事件拾取、移动、释放并回查原始面"
    scene.parameters.update(anchors=200, mode="point", gesture="left")
    keys = []
    for j in range(200):
        face = (25+50*((j//10) % 10))*1000+50+100*(j % 10)
        anchor = dict(partition=str(j//100), face=face, barycentric=(.4, .3, .3))
        keys.append(layer.add("point", [anchor], key=str(j)).key)
    assert len(layer.annotations()) == 200
    # 生成空间索引计入首个拾取。第零次在启动测量前核验。
    points = {k: pt for k, _, pt in layer._handles()}
    last = None

    def send(kind, point):
        event = QMouseEvent(kind, point, view.mapToGlobal(point),
                            Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton,
                            Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(view, event)

    def move(i):
        nonlocal last
        key = keys[i % len(keys)]
        offset = 1 if (i//len(keys)) % 2 == 0 else -1
        origin = points[key]
        target = origin+QPointF(7*offset, 4*offset)
        send(QEvent.MouseButtonPress, origin)
        assert layer._drag and layer._drag[0] == key
        send(QEvent.MouseMove, target)
        assert layer._drag[2] and layer._drag[2]["partition"] == str((i % len(keys))//100)
        send(QEvent.MouseButtonRelease, target)
        record = layer._records[key]
        point = view.project(record.anchors[0]["partition"], layer._locations[key][0])
        assert (point-target).manhattanLength() < 1.e-6
        points[key] = point
        last = record

    def read():
        i = scene.index
        assert last.key == keys[i % len(keys)] and last.revision == i//len(keys)+1
        anchor = last.anchors[0]
        assert len(layer.annotations()) == 200 and abs(sum(anchor["barycentric"])-1.) < 1.e-8
        return dict(key=last.key, revision=last.revision, face=anchor["face"],
                    part=anchor["partition"], weights=anchor["barycentric"])

    scene.move = move
    scene.register(scene.target, view, read)


builders.update(D02=mesh_cut, D03=surface_markers)


def _image_regions(scene, count=4):
    """以同一已知空间的独立帧建立等大视口，支持相同窗口内交叉核对。"""
    from dataclasses import replace

    rows = 2 if count == 4 else 1
    w, h = scene.window.width()//2, scene.window.height()//rows
    views = []
    for i, frame in enumerate(frames(count)):
        view = m.ImageViewport(scene.window, controls=False)
        view.setGeometry(i % 2*w, i//2*h, w, h)
        view.set_document(replace(frame, dimensions={"reference": "grid"}))
        views.append(view)
    return views


def crosshair(scene):
    views = _image_regions(scene)
    link = m.ViewLink(scene.window)
    layers = [m.CrosshairLayer(v, link=link, key=str(i)) for i, v in enumerate(views)]
    last = [None]*4
    for j, layer in enumerate(layers):
        layer.position_changed.connect(lambda payload, k=j: last.__setitem__(k, payload["transaction"]))
    scene.description = "四个独立视口在同一参考空间连续移动十字交点，逐次核对联动事务"
    scene.parameters = dict(views=4, dimensions=[512, 512], mode="snap", reference="grid")

    def point(i):
        return 95+i*3 % 319, 69+i*7 % 375, 0

    def move(i):
        if not layers[i//155 % 4].set_position(point(i)):
            raise AssertionError("十字联动未接受输入")

    def read():
        world = point(scene.index)
        assert len(set(last)) == 1 and last[0] is not None
        assert all(layer.position()["world"] == world for layer in layers)
        return dict(xyz=world, transaction=last[0])

    scene.move = move
    scene.register(scene.target, views[0], read, companions=tuple(views[1:]))


def orientation(scene):
    views = _image_regions(scene)
    layers = [m.OrientationLayer(v, length=30.) for v in views]
    scene.description = "四视口按不同方向连续旋转和镜像，同步核对方向与物理标尺"
    scene.parameters = dict(views=4, dimensions=[512, 512], unit="mm", length=30.)

    def transform(i, j):
        return dict(zoom=1.+.15*sin(i*.019+j), rotation=((i+j*51)*1.5) % 360,
                    flip=(bool((i//16+j) % 2), bool((i//37+j//2) % 2)))

    def move(i):
        for j, view in enumerate(views):
            view.set_view(**transform(i, j))

    def read():
        targets = []
        for j, layer in enumerate(layers):
            state = layer.state()
            camera = views[j].view_state()
            assert state["ref"] == camera["ref"] and camera["marks"] == state["marks"]
            assert state["valid"] and state["ruler_visible"] and state["directions_visible"]
            assert abs(state["pixels"]*state["units_per_pixel"]-30.) < 1.e-6
            expected = transform(scene.index, j)
            assert all(camera[k] == v for k, v in expected.items())
            targets.append(dict(**expected, marks=state["marks"], scale=state["units_per_pixel"]))
        return dict(views=targets)

    scene.move = move
    scene.register(scene.target, views[0], read, companions=tuple(views[1:]))


builders.update(A01=crosshair, A02=orientation)


def _drag_left(view, start, end):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    for kind, point in ((QEvent.MouseButtonPress, start), (QEvent.MouseMove, end), (QEvent.MouseButtonRelease, end)):
        event = QMouseEvent(kind, point, view.mapToGlobal(point),
                            Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton,
                            Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(view, event)


def annotation(scene):
    view = m.ImageViewport(scene.window, controls=False)
    view.setGeometry(scene.window.rect())
    view.set_document(next(frames()))
    layer = m.AnnotationLayer(view)
    scene.description = "一千条折线、两万源坐标顶点，缩放时连续拖动末条折线手柄并验证命中和长度"
    scene.parameters = dict(count=1000, vertices=20000, kind="polyline", labels=True, gesture="left")

    def strip(j):
        x, y = 34+(j % 40)*11, 36+(j//40)*18
        return tuple((x+i*.45, y+2.*sin(i*.43)) for i in range(20))

    items = tuple(m.image_annotation(view.frame, str(i), "polyline", strip(i)) for i in range(1000))
    layer.set_annotations(items)
    key = items[-1].key
    layer.select(key)
    base = items[-1].anchors[0]
    last = base

    def move(i):
        nonlocal last
        view.set_view(zoom=.84+.085*sin(i*.011))
        point = base[0]-1.8+.7*sin(.04*i), base[1]-2.+1.1*sin(.06*i)
        start, end = (view.image_to_view(*p) for p in (last, point))
        assert layer.hit_test(start) == (key, 0)
        _drag_left(view, start, end)
        assert layer.selection() == key
        last = point

    def read():
        data = layer._items[key]
        assert len(layer._items) == 1000 and len(data.anchors) == 20
        assert max(abs(a-b) for a, b in zip(data.anchors[0], last)) < 1.e-7
        length = float(np.linalg.norm(np.diff(np.asarray(data.anchors), axis=0), axis=1).sum())
        assert abs(layer.measurement(key)["value"]-length) < 1.e-6
        return dict(handle=last, length=length, zoom=view.view_state()["zoom"])

    scene.move = move
    scene.register(scene.target, view, read)


def landmark(scene):
    from PySide6.QtCore import QPointF

    views = _image_regions(scene, 2)
    a, b = (v.frame for v in views)
    review = m.LandmarkReview(scene.window)
    layers = [m.LandmarkLayer(view, side=side, review=review) for side, view in zip(("left", "right"), views)]
    mapping = m.SpatialMapping(a.ref, b.ref, np.eye(4), 1, True)
    points = tuple(m.LandmarkPair(str(i), (32+i % 25*18, 42+i//25*21, 0),
                                 (34+i % 25*18, 44+i//25*21, 0)) for i in range(500))
    review.set_document(a, b, points, mapping)
    layers[1].set_display("vectors", factor=1.)
    scene.description = "双视口五百对标志点，逐次拾取并修订一侧，核对两侧位置和原空间残差"
    scene.parameters = dict(count=500, panes=2, gesture="left", mapping="identity")
    last = None

    def move(i):
        nonlocal last
        key = str(i % 500)
        side = (i//500) % 2
        direction = 1 if (i//1000) % 2 == 0 else -1
        state = review.result(key)
        chosen = ("left", "right")[side]
        point = views[side].image_to_view(*state[chosen][:2])
        end = point+QPointF(3.*direction, 2.*direction)
        _drag_left(views[side], point, end)
        last = review.result(key)
        assert review.selected == key and state["revision"] < last["revision"]
        assert state[("right", "left")[side]] == last[("right", "left")[side]]
        assert (views[side].image_to_view(*last[chosen][:2])-end).manhattanLength() < 1.e-6

    def read():
        distance = float(np.linalg.norm(np.subtract(last["left"], last["right"])))
        assert abs(last["residual"]["distance"]-distance) < 1.e-7
        return dict(key=last["key"], revision=last["revision"], distance=distance)

    scene.move = move
    scene.register(scene.target, views[0], read, companions=(views[1],))


builders.update(A03=annotation, A05=landmark)


def segmentation(scene):
    view = m.MprView(scene.window, layout="axial")
    view.setGeometry(scene.window.rect())
    vol = volume512()
    view.set_document(vol)
    view.set_window(0, 4096)
    z, y, x = np.ogrid[:512, :512, :512]
    raw = np.empty((512,)*3, np.uint8)
    raw[:] = (x//32+(y//32) % 2*16+z//16) % 32+1
    mask = m.Volume(m.DocumentRef(TOKEN, "labels"), raw, SPACE)
    labels = m.Segmentation(mask, tuple(m.Segment(i, str(i)) for i in range(1, 33)))
    layer = m.SegmentationLayer(view)
    layer.set_document(labels, m.SpatialMapping(vol.ref, mask.ref, np.eye(4), 1, True))
    layer.set_display("fill", opacity=.6)
    edits = layer.edits
    scene.description = "五百一十二立方体离散标签，逐层翻片、局部笔刷编辑并核对标签中心与边界"
    scene.parameters = dict(dimensions=[512]*3, labels=32, discrete=True, brush=[9, 9], projection="axial")
    sample = np.stack(np.meshgrid(np.arange(9), np.arange(9)), axis=-1).reshape(-1, 2)
    stroke = np.zeros((81, 3), dtype=np.int32)
    last = None

    def move(i):
        nonlocal last
        k = i % 512
        stroke[:, :2] = sample+(35+k*17 % 426, 34+k*13 % 428)
        stroke[:, 2] = k
        point = tuple(map(int, stroke[40]))
        value = 1+int(edits.value(point)) % 32
        revision = edits.revision
        view.set_position(point, space="index")
        patch = edits.paint(stroke, value, expected=revision)
        assert patch.revision == revision+1 and len(patch.indices) <= 81
        layer.refresh(patch)
        last = point, value, revision+1

    def read():
        p, value, revision = last
        assert layer.available and edits.value(p) == value and edits.revision == revision
        assert layer.index_at(view.world_to_view("axial", p)) == p
        x, y, z = p
        assert int(mask.voxels[z, y, x]) == (x//32+y//32 % 2*16+z//16) % 32+1
        return dict(xyz=p, label=value, revision=revision)

    scene.move = move
    scene.register(scene.target, view, read)


def report(scene):
    from dataclasses import replace

    view = m.MeasurementReportView(scene.window)
    view.setGeometry(scene.window.rect())
    refs = tuple(replace(f, ref=m.DocumentRef(TOKEN, "1.2.77", parser="DICOM", fields=(i+1,)),
                         dimensions=dict(frame=i+1, frames=3, storage="1.2.840.10008.5.1.4.1.1.2",
                                         reference="1.2.4", modality="CT")) for i, f in enumerate(frames(3)))
    root = m.ReportItem((1,), "CONTAINER")
    items = [m.ReportItem((1, j), "IMAGE", m.ReportCode(str(j)),
                          targets=(m.ReportTarget("1.2.77" if j % 83 else "1.2.99", frames=(j % 3+1,)),))
             for j in range(1, 10001)]
    doc = m.MeasurementReport(m.DocumentRef(TOKEN, "report"), (root, *items))
    view.set_document(doc, m.ReportReferences(refs))
    view._expand.click()
    scene.description = "一万条结构化报告节点滚动与反查帧，穿插无法定位的悬空引用"
    scene.parameters = dict(items=len(items), frames=3, missing_every=83)
    selected = None
    target = [None]
    view.reference_activated.connect(lambda event: target.__setitem__(0, event["target"]))

    def move(i):
        nonlocal selected
        j = (i*131+82) % len(items)+1
        view.select((1, j))
        target[0] = None
        located = view.activate_reference()
        assert bool(located) == bool(j % 83)
        selected = j

    def read():
        j = selected
        assert view.selected == (1, j)
        if j % 83:
            assert target[0] == refs[j % 3].ref and view._preview.frame is refs[j % 3]
        else:
            assert view._preview.frame is target[0] is None and view.issue == "report.missing"
        if view.isVisible():
            assert view._tree.visualRect(view._tree.currentIndex()).intersects(view._tree.viewport().rect())
        return dict(selected=j, frame=j % 3 if j % 83 else None, issue=view.issue)

    scene.move = move
    scene.register(scene.target, view._tree, read, (view._tree.viewport(),))


builders.update(A04=segmentation, A06=report)
