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


def _teeth():
    return tuple(f"{q}{i}" for q in (1, 2, 4, 3) for i in range(1, 9))


def odontogram(scene):
    from PySide6.QtCore import QPointF, QRectF

    view = m.Odontogram(scene.window)
    view.setGeometry(scene.window.rect())
    states = ("present", "unknown", "unerupted", "missing", "implant", "fragment", "restored", "marked")
    roles = ("medical.amber", "medical.teal", "medical.rose", "medical.mint",
             "medical.cyan", "primary", "warning", "medical.muted")
    codes = _teeth()+tuple(f"{q}{i}" for q in (5, 6, 7, 8) for i in range(1, 6))
    data = [dict(code=code, state=states[j % 8]) for j, code in enumerate(codes)]
    view.set_document(m.DocumentRef(TOKEN, "mixed"), data, palette=dict(zip(states, roles)))
    view.set_view(dentition="mixed", marquee=True)
    scene.description = "五十二个乳恒牙位、八组状态和原始编码，连续框选并镜像"
    scene.parameters = dict(teeth=52, states=8, type="mixed", gesture="left")
    chosen = set()

    def move(i):
        nonlocal chosen
        # 首次显示前还没有绘制命中区，使用原编号设置首帧。
        keys = view._rows()[i//17 % 2]
        start = i % 21
        if view._cells:
            a = view._cells[keys[start]].center()-QPointF(2., 2.)
            b = view._cells[keys[start+4]].center()+QPointF(2., 2.)
            area = QRectF(a, b).normalized()
            chosen = {key for key, box in view._cells.items() if box.intersects(area)}
            _drag_left(view, a, b)
        else:
            chosen = set(keys[start:start+5])
            view.set_selection(dict.fromkeys(chosen, ()))
        mirrored = bool(i//9 % 2)
        if view.view_state()["mirrored"] != mirrored:
            view.set_view(mirrored=mirrored)

    def read():
        state = view.selection()
        assert all(t["code"] == t["fdi"] and t["system"] == "FDI" for t in state["teeth"])
        assert {t["code"] for t in state["teeth"]} == chosen and len(chosen) >= 4
        return dict(codes=sorted(chosen), mirrored=view.view_state()["mirrored"])

    scene.move = move
    scene.register(scene.target, view, read)


def dental_grid(scene):
    from dataclasses import replace

    view = m.DentalFilmGrid(scene.window)
    view.setGeometry(scene.window.rect())
    codes = _teeth()
    films = []
    for j, frame in enumerate(frames(32)):
        doc = replace(frame, dimensions=dict(projection=True, patient_spacing=bool(j % 2),
                                            detector_spacing=(.2, .2)))
        films.append(m.DentalFilm(str(j), doc, (codes[j],), patient_plane=True,
                                  arch="upper" if j < 16 else "lower",
                                  side="left" if j % 16 >= 8 else "right"))
    view.set_document(films)
    view.set_linked(True)
    scene.description = "三十二个片位联动缩放与跨页选择，交替使用有或无患者平面校准的投照片"
    scene.parameters = dict(count=32, columns=4, linked=True, dimensions=[512, 512])

    def move(i):
        view.select(str(i % 32))
        view.set_zoom(1.32+.25*sin(i*.029))

    def read():
        state = view.state()
        j = scene.index % 32
        assert view.current is films[j] and state["ref"] == films[j].frame.ref
        assert view.current.calibrated == bool(j % 2)
        assert len(view._zooms) == 32 and set(view._zooms.values()) == {state["zoom"]}
        return dict(code=codes[j], page=state["page"], zoom=state["zoom"], calibrated=view.current.calibrated)

    scene.move = move
    scene.register(scene.target, view, read)


def periodontal(scene):
    view = m.PeriodontalChart(scene.window)
    view.setGeometry(scene.window.rect())
    ref = m.DocumentRef(TOKEN, "chart")
    sites = ("近颊", "中颊", "远颊", "近舌", "中舌", "远舌")
    periods = ("一期", "二期")
    codes = _teeth()
    values = {p: {c: {s: None if (j*6+k+h) % 19 == 0 else str((k+3*j+h) % 6)
                       for k, s in enumerate(sites)} for j, c in enumerate(codes)}
              for h, p in enumerate(periods)}
    view.set_document(ref, codes, sites=sites, periods=periods, values=values, metric="数值", unit="mm",
                      ticks=range(0, 10, 2), faces=("颊侧", "舌侧"))
    view.set_comparison(True)
    scene.description = "三十二个牙位各六点双期对照，持续逐点录入，零值与缺测独立"
    scene.parameters = dict(teeth=32, points=6, periods=2, records=384)
    last = None

    def move(i):
        nonlocal last
        tooth, site, period = codes[i//6 % 32], sites[i % 6], periods[i//192 % 2]
        value = None if i % 17 == 0 else str(i % 8)
        assert view.select_site(tooth, site, period=period)
        assert view.set_measurement(ref, tooth, site, period, value)
        last = tooth, site, period, value

    def read():
        s = view.selection()
        tooth, site, period, value = last
        assert (s["tooth"], s["site"], s["period"]) == (tooth, site, period)
        assert view._compare and s["number"] == (None if value is None else int(value))
        return dict(tooth=tooth, site=site, period=period, raw=s["raw"])

    scene.move = move
    scene.register(scene.target, view, read)


builders.update(D01=odontogram, D04=dental_grid, D05=periodontal)


def caliper(scene):
    from time import monotonic_ns
    from InstructionX_UIKit.medical.ecg import LEADS

    view = m.EcgView(scene.window)
    view.setGeometry(scene.window.rect())
    channels = tuple(m.Channel(name, "mV", .0005) for name in LEADS)
    samples = np.arange(10000)[:, None]
    raw = np.rint(1500*np.sin(.021*samples+np.arange(12))+300*np.cos(.2*samples)).astype(np.int16)
    raw[::191, 1] = 18000
    push = view.bind_source(TOKEN, capacity=1000, history_seconds=10.)
    view.set_window(10.)
    for j in range(1000):
        assert push(m.SignalBlock(TOKEN, channels, raw[j*10:j*10+10], 1000, j*10, j*10000000))
    view.freeze()
    layer = m.SignalCaliperLayer(view, channel="II")
    layer.set_cursor("A", "II", 191)
    scene.description = "十二导联每秒一千样本，测量冻结窗上的原始尖峰，后台按十毫秒块继续接收"
    scene.parameters = dict(leads=12, rate=1000, width=10, live=True, measure="frozen", channel="II")
    epoch = None
    sent = 1000
    seq = 0

    def move(i):
        nonlocal epoch, sent, seq
        now = monotonic_ns()
        if epoch is None:
            epoch = now
        target = 1000+(now-epoch)//10000000
        while sent < target:
            offset = (sent % 1000)*10
            assert push(m.SignalBlock(TOKEN, channels, raw[offset:offset+10], 1000, sent*10, sent*10000000))
            sent += 1
        seq = 257+i*11 % 9456
        layer.set_cursor("B", "II", seq)

    def read():
        result = layer.interval()
        assert view.viewing_mode == "frozen" and len(view.document.blocks) == 1000
        assert result["a"].sequence == 191 and result["a"].raw == 18000
        assert result["b"].sequence == seq and int(result["b"].raw) == int(raw[seq, 1])
        assert result["delta_ns"] == (seq-191)*1000000
        return dict(cursor=seq, value=result["b"].value, start=result["a"].sequence)

    scene.move = move
    scene.register(scene.target, view, read)


def _electrodes():
    from math import cos, pi

    items = []
    for count, radius in ((8, .16), (16, .32), (24, .48), (32, .65), (48, .84)):
        for j in range(count):
            angle = (j+.5)*2*pi/count
            key = str(len(items))
            items.append(m.Electrode(key, key, radius*cos(angle), radius*sin(angle)))
    return tuple(items)


def _display(key, revision, stamp, quality="valid", **fields):
    return m.DisplayEvent(m.DocumentRef(TOKEN, key, revision), fields, stamp, stamp+10**10, quality)


def electrode(scene):
    from time import monotonic_ns

    view = m.ElectrodeMap(scene.window)
    view.setGeometry(scene.window.rect())
    items = _electrodes()
    view.set_document(TOKEN, items)
    view.set_display("impedance")
    scene.description = "一百二十八个有坐标的电极连续更新、缩放和轮换选择"
    scene.parameters = dict(count=128, mode="impedance", contact=True)
    zoom = 1.

    def move(i):
        nonlocal zoom
        now = monotonic_ns()
        zoom = 1.+.1*sin(.018*i)
        updates = [_display(e.key, i, now, value=(i+j) % 100, unit="u",
                            contact="good" if (i+j) % 5 else "poor") for j, e in enumerate(items)]
        assert view.apply_events(updates) == 128
        view.select_electrode(str(i % 128))
        view.set_zoom(zoom)

    def read():
        i = scene.index
        current = view.status()
        assert current["ref"].revision == i and current["key"] == str(i % 128)
        assert current["value"] == (i+i % 128) % 100 and current["contact"] in ("good", "poor")
        assert all(ev.ref.revision == i for ev in view._readings.display.values())
        return dict(key=current["key"], value=current["value"], zoom=view.zoom)

    scene.move = move
    scene.register(scene.target, view, read)


def metrics_panel(scene):
    from time import monotonic_ns

    cards = []
    w, h = scene.window.width()//8, scene.window.height()//8
    now = monotonic_ns()
    for j in range(64):
        card = m.MetricTile(scene.window)
        card.setGeometry(j % 8*w, j//8*h, w, h)
        card.set_document(_display(str(j), 0, now, value=j, unit="u", label=str(j)))
        cards.append(card)
    cards[1].freeze()
    scene.description = "六十四个数值单元同屏更新，保留零值、缺测、冻结和原始修订"
    scene.parameters = dict(count=64, grid=[8, 8], frozen=1, missing=2)

    def move(i):
        now = monotonic_ns()
        for j, card in enumerate(cards):
            quality = "missing" if j == 2 else "valid"
            assert card.apply_event(_display(str(j), i+1, now, quality, label=str(j), unit="u",
                                            value=0 if j == 0 else (i+1+j) % 101))

    def read():
        states = [v.status() for v in cards]
        i = scene.index
        assert states[0]["value"] == 0 and states[2]["value"] is None and states[2]["unit"] == ""
        assert states[1]["frozen"] and states[1]["value"] == 1
        assert all(s["latest"].revision == i+1 for s in states)
        assert all(s["value"] == (i+j+1) % 101 for j, s in enumerate(states) if j > 2)
        return dict(values=[s["value"] for s in states])

    scene.move = move
    scene.register(scene.target, scene.window, read, cards)


builders.update(W03=caliper, W04=electrode, W05=metrics_panel)


def banner(scene):
    from PySide6.QtWidgets import QWidget
    host = _place(scene, QWidget(scene.window), 1320, 320)
    v = m.PatientBanner(host)
    scene.description = "连续缩放信息栏并更换三个字段，核对换行、代次和命中区"
    scene.parameters = dict(fields=3, min_width=210, max_width=1300)

    def move(i):
        width = round(755+545*sin(i*.036))
        values = [dict(key="person", kind="identity", label="对象", value=f"R{i:07d}"),
                  dict(key="code", label="编号", value=f"C{i:07d}"),
                  dict(key="flag", kind="flag", value=f"F{i:07d}", tone="warning")]
        v.set_document(m.DisplayEvent(m.DocumentRef(TOKEN, "banner", i), dict(fields=values)))
        v.resize(width, v.heightForWidth(width))

    def read():
        fields = [f["value"] for f in v.displayed_fields()]
        assert fields == [f"{s}{scene.index:07d}" for s in "RCF"]
        if v.isVisible():
            assert len(v._hits) == 3 and all(v.rect().contains(r.toRect()) for r in v._hits.values())
            assert host.rect().contains(v.geometry())
        return dict(fields=fields, size=v.size().toTuple())

    scene.move = move
    scene.register(scene.target, host, read, paints=(v,))


def clinical_edit(scene):
    from PySide6.QtCore import QLocale
    from PySide6.QtWidgets import QScrollArea, QWidget, QVBoxLayout
    scroll = _place(scene, QScrollArea(scene.window), 860, 620)
    body = QWidget(scroll)
    layout = QVBoxLayout(body)
    items = []
    for j in range(128):
        w = m.ClinicalValueEdit(body, compact=True)
        if j % 4 == 2:
            w.configure(mode="text", terms=["甲", "乙"])
        else:
            w.configure(units=("u",), comparators=("", "<"), locale=QLocale.c())
        layout.addWidget(w)
        items.append(w)
    scroll.setWidget(body)
    scroll.setWidgetResizable(True)
    scene.description = "百二十八项滚动编辑，交替清空、输入零、定性文本及带比较符的数值"
    scene.parameters = dict(items=128, modes=["empty", "zero", "text", "less"])

    def move(i):
        w = items[i % 128]
        if i % 4 == 2:
            w.set_value("甲" if i//128 % 2 else "乙")
        else:
            w.set_value(("", "0", "", f"<0.{i:04d}")[i % 4], unit="u")
        scroll.ensureWidgetVisible(w)
        field = w._options.lineEdit() if i % 4 == 2 else w._line
        field.selectAll()
        field.insert(field.text() or "1")
        if i % 4 == 0:
            field.backspace()

    def read():
        i = scene.index
        w = items[i % 128]
        value = w.value()
        if scroll.isVisible():
            assert not w.visibleRegion().isEmpty()
        assert value["state"] == ("empty", "number", "text", "number")[i % 4]
        if i % 4 == 1:
            assert value["number"] == 0
        elif i % 4 == 2:
            assert value["text"] == ("甲" if i//128 % 2 else "乙")
        elif i % 4 == 3:
            assert value["comparator"] == "<" and value["raw"] == f"<0.{i:04d}"
        return dict(item=i % 128, state=value["state"], raw=value["raw"],
                    scroll=scroll.verticalScrollBar().value())

    scene.move = move
    scene.register(scene.target, scroll, read,
                   paints=tuple(w._options.lineEdit() if j % 4 == 2 else w._line for j, w in enumerate(items)))


def result_table(scene):
    from InstructionX_UIKit.components import DataGrid
    w = _place(scene, DataGrid(parent=scene.window), 1080, 670)
    model = m.ResultTableModel(w)
    model.set_columns([(k, k) for k in ("name", "value", "unit", "flag", "source", "stamp", "status")])
    w.set_model(model)
    delegate = m.ResultCellDelegate(w)
    count = 100000
    model.set_document(TOKEN, (m.DisplayEvent(m.DocumentRef(TOKEN, str(j), 0),
                       dict(name=f"N{j:06d}", value=str(j), flag="A", tone="accent",
                            unit="u", source="S", stamp="t")) for j in range(count)))
    revisions = [0]*count
    scene.description = "十万行结果表连续定位、重排数值列并同步刷新标志"
    scene.parameters = dict(rows=count, columns=7, reorder=24)

    def move(i):
        key = i*691 % count
        header = w.horizontalHeader()
        header.moveSection(header.visualIndex(1), 5 if i//24 % 2 else 1)
        idx = model.index_for(str(key), "value")
        w.scrollTo(idx, w.ScrollHint.PositionAtCenter)
        revisions[key] += 1
        d = dict(value=f"<{i}.00", flag="B" if i % 2 else "C")
        assert model.apply_event(m.DisplayEvent(m.DocumentRef(TOKEN, str(key), revisions[key]), d, full=False))

    def read():
        i = scene.index
        key = str(i*691 % count)
        idx = model.index_for(key, "value")
        assert delegate is not None and model.rowCount() == count
        assert model.data(idx) == f"<{i}.00" and model.data(model.index_for(key, "flag")) == ("B" if i % 2 else "C")
        assert w.horizontalHeader().visualIndex(1) == (5 if i//24 % 2 else 1)
        if w.isVisible():
            assert w.visualRect(idx).intersects(w.viewport().rect())
        return dict(row=key, value=model.data(idx), flag=model.data(model.index_for(key, "flag")),
                    column=w.horizontalHeader().visualIndex(1))

    scene.move = move
    scene.register(scene.target, w, read, paints=(w.viewport(),))


builders.update(H01=banner, H02=clinical_edit, H03=result_table)


def bed_cards(scene):
    from PySide6.QtWidgets import QWidget
    host = _place(scene, QWidget(scene.window), min(scene.window.width(), 2480),
                  min(scene.window.height(), 1360))
    cards = [m.BedTile(host) for _ in range(128)]
    for k, card in enumerate(cards):
        values = dict(room="S", label=str(k), suffix="U", occupancy=dict(text="A", icon="bed", tone="teal"),
                      link=dict(text="B", icon="link", tone="accent"), device="D")
        card.set_document(m.DisplayEvent(m.DocumentRef(TOKEN, str(k), 0), values))
    cards[2].set_selected(True)
    cards[2].setFocus()
    scene.description = "百二十八个位置同步刷新与重排，依据稳定键保留当前单元和焦点"
    scene.parameters = dict(cards=128, columns=13, rows=10, selected=2)
    width, height = host.width()//13, host.height()//10

    def move(i):
        for k, w in enumerate(cards):
            n = (k+i) % 128
            w.setGeometry(n % 13*width, n//13*height, width-2, height-2)
            updated = w.apply_event(m.DisplayEvent(m.DocumentRef(TOKEN, str(k), i+1),
                                    dict(device=f"D{i}"), full=False))
            assert updated

    def read():
        i = scene.index
        state = cards[2].displayed_state()
        assert state["label"] == "2" and state["device"] == f"D{i}" and state["selected"]
        if host.isVisible():
            assert host.focusWidget() is cards[2] and host.rect().contains(cards[2].geometry())
            assert all(host.rect().contains(w.geometry()) for w in cards)
        return dict(selected=state["label"], value=state["device"], x=cards[2].x(), y=cards[2].y())

    scene.move = move
    scene.register(scene.target, host, read, paints=cards)


def call_cards(scene):
    from PySide6.QtWidgets import QWidget, QScrollArea
    scroll = _place(scene, QScrollArea(scene.window), min(scene.window.width(), 2370),
                    min(scene.window.height(), 1260))
    host = QWidget(scroll)
    host.resize(2310, 16*228)
    cards = [m.CallTile(host) for _ in range(128)]
    for k, card in enumerate(cards):
        values = dict(location=str(k), category="A", wait="00:02", call=dict(text="BUSY", tone="primary"),
                      talk=dict(text="ACTIVE", active=True, tone="success"),
                      actions=[dict(key="end", text="E", variant="danger")])
        card.set_document(m.DisplayEvent(m.DocumentRef(TOKEN, str(k), 0), values))
        card.setGeometry(k % 8*288, k//8*228, 286, 226)
    scroll.setWidget(host)
    scene.description = "百二十八路呼叫卡连续滚动与通话状态更新，呼叫状态独立核验"
    scene.parameters = dict(cards=128, rows=16, columns=8, call="BUSY")

    def move(i):
        for k, w in enumerate(cards):
            active = bool((i+k) % 2)
            values = dict(talk=dict(text="ACTIVE" if active else "ENDED", active=active),
                          wait=str(i))
            updated = w.apply_event(m.DisplayEvent(m.DocumentRef(TOKEN, str(k), i+1), values, full=False))
            assert updated
        bar = scroll.verticalScrollBar()
        bar.setValue(round(bar.maximum()*(1+sin(.04*i))*.5))

    def read():
        bar = scroll.verticalScrollBar()
        k = (bar.value()//228+1)*8
        state = cards[k].displayed_state()
        if scroll.isVisible():
            assert not cards[k].visibleRegion().isEmpty()
        assert state["wait"] == str(scene.index) and state["call"] == "BUSY"
        assert state["talk"] == ("ACTIVE" if scene.index % 2 else "ENDED")
        return dict(row=k//8, wait=state["wait"], talk=state["talk"], scroll=bar.value())

    scene.move = move
    scene.register(scene.target, scroll, read, paints=cards)


def body_map(scene):
    w = m.BodySiteMap(scene.window)
    w.setGeometry(scene.window.rect())
    regions, markers = [], []
    for k in range(500):
        x, y = (k % 20)*.05, (k//20)*.04
        side = "right" if k % 20 < 10 else "left"
        regions.append(m.BodyRegion(str(k), str(k), "front", side,
                        ((x, y), (x+.038, y), (x+.038, y+.038), (x, y+.038))))
        for j in range(2):
            markers.append(m.BodyMarker(f"{k}-{j}", str(k), (x+.006+j*.006, y+.007)))
    w.set_document(m.DocumentRef(TOKEN, "body"), regions, markers=markers, aspect=1.)
    scene.description = "五百区域和一千标记，连续平移、缩放、镜像和点选，核对数据侧别"
    scene.parameters = dict(regions=500, markers=1000)

    def move(i):
        k = 249+i % 2
        w.set_view(view="front", mirrored=bool(i//16 % 2), zoom=1.32+.3*sin(.07*i),
                   pan=(.08*sin(.04*i), .04*sin(.06*i)))
        at = w.view_point("front", ((k % 20)*.05+.027, .508))
        _drag_left(w, at, at)

    def read():
        k = 249+scene.index % 2
        field, = w.selection()
        assert field["key"] == str(k) and field["side"] == regions[k].side
        state = w.view_state()
        return dict(key=k, side=field["side"], mirror=state["mirrored"], zoom=state["zoom"], pan=state["pan"])

    scene.move = move
    scene.register(scene.target, w, read)


builders.update(H05=bed_cards, H06=call_cards, H07=body_map)


def elements(scene):
    w = _place(scene, m.DicomElementView(scene.window), 1020, 650)
    pixel = m.FieldTree("(7FE0,0010)", metadata=dict(tag=0x7fe00010, size=512 << 20, vr="OW"))

    def group(k):
        tag = m.FieldTree("(0020,0032)", str(k), metadata=dict(tag=0x00200032, vr="DS"))
        others = tuple(m.FieldTree(f"({j:04X},0001)", str(j)) for j in range(97))
        return m.FieldTree("DICOM", children=(tag, *others, pixel))

    seq = m.FieldTree("(5200,9230)", children=tuple(group(i) for i in range(1000)),
                      metadata=dict(tag=0x52009230, vr="SQ"))
    w.set_document(m.FieldTree("DICOM", children=(seq,)))
    scene.description = "十万字段节点分批搜索、展开序列并定位，像素值只提供长度"
    scene.parameters = dict(groups=1000, entries=100000, pixel_size=512 << 20)
    w.find("0020,0032")

    def move(i):
        if not w._results:
            w._batch()
        if i % 19 == 0:
            w._view.collapseAll()
        w.next_match()

    def read():
        idx = w._view.currentIndex()
        group = w._results[w._position][1]
        assert idx.isValid() and idx.parent().row() == group and idx.internalPointer().field.value == str(group)
        assert idx.internalPointer().field.key == "(0020,0032)"
        return dict(visible=group, matches=len(w._results), expanded=w._view.isExpanded(idx.parent()))

    scene.move = move
    scene.register(scene.target, w, read, paints=(w._view.viewport(),))


def dicom_parts(scene):
    w = _place(scene, m.DicomWebPartsView(scene.window), 1060, 660)
    items = []
    for j in range(50000):
        ref = m.DocumentRef(TOKEN, str(j))
        uid = f"1.{j//3}"
        if j % 3 == 0:
            item = m.DicomPart(ref, "QIDO-RS", "query", uid)
        elif j % 3 == 1:
            item = m.DicomPart(ref, "WADO-RS", "frame", uid, frame=j+1)
        else:
            item = m.DicomPart(ref, "STOW-RS", "receipt", uid, status="failed",
                               http=202, reason=0xC122, sequence="00081198", ordinal=j)
        items.append(item)
    w.set_document(items)
    scene.description = "五万项查询、帧引用与部分失败回执往复切换并定位"
    scene.parameters = dict(items=50000, modes=["query", "frame", "receipt"])

    def move(i):
        selected = w.select_part(str(i*241 % len(items)), emit=True)
        assert selected

    def read():
        j = scene.index*241 % len(items)
        assert w.current_part == items[j]
        if j % 3 == 2:
            assert "0xC122" in w._detail.toPlainText()
        if w.isVisible():
            assert w._view.visualRect(w._view.currentIndex()).intersects(w._view.viewport().rect())
        return dict(item=j, status=items[j].status, row=w._view.currentIndex().row())

    scene.move = move
    scene.register(scene.target, w, read, paints=(w._view.viewport(),))


def hl7(scene):
    w = _place(scene, m.Hl7MessageView(scene.window), 1020, 650)
    header = "!".join(("MSH", "^~%&", "IN", "LOCAL", "APP", "LOCAL", "", "", "ORU^R01", "X", "T",
                       "2.5.1", "", "", "", "", "", "UNICODE UTF-8"))
    field = "片段%F%𝄞"
    rows = (f"OBX!{i}!ST!123^{field}^L!!<0.30~B&C!U!\r" for i in range(10000))
    raw = (header+"\r"+"".join(rows)).encode()
    doc = m.read_hl7(m.SourceSet({"m": raw}), m.DocumentRef(TOKEN, "message"))
    w.set_document(doc)
    scene.description = "一万段自定义分隔符消息连续定位组件，核对转义内容与原文字节范围"
    scene.parameters = dict(segments=10000, delimiter="!", escape="%")

    def move(i):
        target = (i*233 % 10000+2, 3, 1, 2, 1)
        if i % 2:
            ok = w.select_bytes(*doc.at(target).span)
        else:
            ok = w.select_field(target, emit=True)
        assert ok, (i, doc.issue)

    def read():
        target = (scene.index*233 % 10000+2, 3, 1, 2, 1)
        assert w.current_path == target and w._raw.textCursor().selectedText() == field
        span = doc.at(target).span
        assert raw[slice(*span)] == field.encode()
        return dict(segment=target[0], span=span)

    scene.move = move
    scene.register(scene.target, w, read, paints=(w._raw.viewport(),))


builders.update(X01=elements, X02=dicom_parts, X03=hl7)


def fhir(scene):
    import json
    w = _place(scene, m.FhirResourceView(scene.window), 1110, 680)
    count = 5000
    items = []
    for i in range(count):
        remote = "https://example.invalid/Patient/out"
        target = f"Patient/{(i+1) % (count-1)}" if i < count-1 else remote
        items.append(dict(resource=dict(resourceType="Patient", id=str(i), link=[dict(
                     other=dict(reference=target), type="seealso")])))
    raw = json.dumps(dict(resourceType="Bundle", type="collection", entry=items), indent=1).encode()
    doc = m.read_fhir(m.SourceSet({"item": raw}), m.DocumentRef(TOKEN, "bundle"), format="json")
    w.set_document(doc)
    links = tuple(doc.links.values())
    assert len(links) == count
    requested = []
    w.reference_requested.connect(requested.append)
    scene.description = "五千资源虚拟滚动与环形引用跳转，外部引用只发出请求"
    scene.parameters = dict(resources=count, links=count, external=1)

    def move(i):
        requested.clear()
        link = links[-1 if i % 31 == 0 else i*211 % (count-1)]
        selected = w.select_path(link.path)
        assert selected
        w.activate_reference()

    def read():
        event, = requested
        if scene.index % 31:
            assert w.current_path == doc.links[event["path"]].target
        else:
            assert event["state"] == "external" and w.current_path == event["path"]
        assert w._tree.rows.path(w._tree.currentIndex()) == w.current_path
        return dict(path=w.current_path, request=event["literal"], state=event["state"])

    scene.move = move
    scene.register(scene.target, w, read, paints=(w._tree.viewport(), w._raw.viewport()))


def wst(scene):
    from xml.etree import ElementTree as ET
    w = _place(scene, m.Wst846MessageView(scene.window), 1060, 650)
    name = "PRPM_IN401030UV01"
    root = ET.Element(name, ITSVersion="XML_1.0", xmlns="https://www.chiss.org.cn")
    ET.SubElement(root, "id", extension="test")
    ET.SubElement(root, "creationTime", value="20241201000000")
    ET.SubElement(root, "interactionId", extension=name)
    for tag in ("processingCode", "processingModeCode", "acceptAckCode", "receiver", "sender"):
        ET.SubElement(root, tag)
    act = ET.SubElement(root, "controlActProcess", classCode="CACT")
    node = act
    for k in "subject/registrationRequest/subject1/assignedEntity/id/item".split("/"):
        node = ET.SubElement(node, k)
    node.set("extension", "id3")
    extension = ET.SubElement(act, "extension")
    for i in range(2000):
        obs = ET.SubElement(ET.SubElement(extension, "component"), "observation")
        ET.SubElement(obs, "code", code="X")
        ET.SubElement(obs, "value", value=f"示例𝄞{i}", unit="unit")
    ET.indent(root)
    raw = ET.tostring(root, encoding="utf-8")
    ref = m.DocumentRef(TOKEN, "message")
    ext = "controlActProcess/extension/component/observation/value/@value"
    template = m.wst_template(3, revision="r1", fields={ext: dict(type="ST", label="字段", source="实验")})
    doc = m.read_wst846(m.SourceSet({"m": raw}), ref, part=3, edition="2024", template=template)
    unknown = m.read_wst846(m.SourceSet({"m": raw}), ref, part=3, edition="unknown")
    items = doc.paths(ext)
    assert len(doc.index.nodes) > 10000 and len(items) == 2000
    w.set_document(unknown)
    assert not w.current_path and w._issue.text() and not w._tree.rows.fields.nodes
    w.set_document(doc)
    scene.description = "上万节点 WS/T 846 结构与原文双向定位，装载前核对未知版的空结构"
    scene.parameters = dict(nodes=len(doc.index.nodes), paths=len(items), part=3)

    def move(i):
        path = items[i*97 % len(items)]
        if i % 2:
            ok = w.select_path(path, emit=True)
        else:
            ok = w.select_bytes(*doc.location(path).fields[-1], emit=True)
        assert ok

    def read():
        j = scene.index*97 % len(items)
        assert w.current_path == items[j] == w._tree.rows.path(w._tree.currentIndex())
        assert w._raw.textCursor().selectedText() == f"示例𝄞{j}"
        return dict(at=j, path=w.current_path)

    scene.move = move
    scene.register(scene.target, w, read, paints=(w._tree.viewport(), w._raw.viewport()))


def vendor(scene):
    w = _place(scene, m.VendorFieldView(scene.window), 1060, 650)
    ident = m.VendorIdentity("urn:site", "test", "4.1", "2022")
    ref = m.DocumentRef(TOKEN, "fields", mapping="v1")
    count = 50000
    doc = m.VendorDocument(ref, ident, "v1", tuple(
        m.VendorField(str(i), "seq"+str(i), (i*5, i*5+4), str(i), "unit",
                      "samples" if i % 2 else "", str(i) if i % 2 else "", "",
                      "identity" if i % 2 else "unknown", revealed=True) for i in range(count)))
    assert not w.set_document(doc, generation=0)
    generation = w.authorize(TOKEN, "v1")
    loaded = w.set_document(doc, generation=generation)
    assert loaded and not w.copy_text(generation=generation)
    scene.description = "五万授权投影字段左右两个视口交替滚动定位，核对代次和复制限制"
    scene.parameters = dict(fields=count, views=2)

    def move(i):
        view = w._views[i % 2]
        idx = view.model().index(i*149 % count, 1)
        view.setCurrentIndex(idx)
        view.scrollTo(idx, view.ScrollHint.PositionAtCenter)

    def read():
        j = scene.index*149 % count
        assert w.current_field.key == str(j) and all(a.currentIndex().row() == j for a in w._views)
        if w.isVisible():
            assert all(a.visualRect(a.currentIndex()).intersects(a.viewport().rect()) for a in w._views)
        return dict(item=j, selected=scene.index % 2, top=w._views[0].verticalScrollBar().value())

    scene.move = move
    scene.register(scene.target, w, read, paints=tuple(a.viewport() for a in w._views))


builders.update(X04=fhir, X05=wst, X06=vendor)


def reference_scales(scene):
    w = m.ReferenceBand(scene.window)
    w.setGeometry(scene.window.rect())
    w.set_columns(10)
    w.set_heading("标尺")
    spans = (m.ReferenceInterval("a", "10", "40", "u", True, False),
             m.ReferenceInterval("b", "60", "80", "u", False, True))
    count = 200
    scene.description = "二百条可见标尺同步移动，逐次核对开闭端点与缺失区间"
    scene.parameters = dict(items=count, columns=10, rows=20, endpoints=[10, 40, 60, 80])

    def rows(i):
        for j in range(count):
            marker = str(abs((j+i) % 200-100))
            yield m.BandRow(m.DocumentRef(TOKEN, str(j), i), f"K{j:03d}", marker, "u",
                            spans if j else (), marker, domain=(0, 100))

    def move(i):
        if not i:
            w.set_document(rows(i))
        else:
            for row in rows(i):
                updated = w.apply_row(row)
                assert updated

    def read():
        i = scene.index
        if w.isVisible():
            assert len(w._hits) == count and all(r.height() >= 68 for r in w._hits.values())
        assert w.location("0")["state"] == "no_intervals"
        assert not w.location("0")["matches"]
        x = w.location("199")
        value = abs((199+i) % 200-100)
        expected = ("a",) if 10 <= value < 40 else ("b",) if 60 < value <= 80 else ()
        assert x["matches"] == expected and x["raw"] == str(value)
        return dict(first=w.location("0")["raw"], last=x["raw"], matching=x["matches"])

    scene.move = move
    scene.register(scene.target, w, read)


builders.update(H04=reference_scales)
