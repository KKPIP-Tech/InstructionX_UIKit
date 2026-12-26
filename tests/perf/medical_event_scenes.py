# -*- coding: utf-8 -*-
"""独立验证指定节拍下逐条首显，完整交互压力场景见 medical_scenes。"""

from time import perf_counter_ns as now

from InstructionX_UIKit import medical as m
from tests.perf.medical_scenes import TOKEN, _display, _electrodes, _place, frames

FRAME_NS = 40_000_000
FRAME_KEY = ("frame",)


def image(scene):
    view = m.ImageViewport(scene.window, controls=False)
    view.setGeometry(scene.window.rect())
    stack = tuple(frames())
    view.set_document(stack)
    view.set_interpolation(True)
    layer = m.AnnotationLayer(view) if scene.target == "A03" else None
    if layer is not None:
        shapes = [m.image_annotation(f, "pointer", "line", [(64., 40.), (80.+i % 270, 278.)])
                  for i, f in enumerate(stack)]
        layer.set_annotations([shapes[0]])

    def move(serial):
        i = serial % len(stack)
        arrival = now()
        view.set_frame_index(i)
        if layer is not None:
            layer.set_annotations([shapes[i]])
        return FRAME_KEY, arrival, arrival

    def read():
        i = scene.serial % len(stack)
        frame = view.frame
        assert view.frame_index == i and frame.ref == stack[i].ref
        assert frame.pixels[100, i] == 2047 and view.view_state()["ref"] == frame.ref
        state = dict(frame=frame.ref.key, index=i)
        if layer is not None:
            item, = layer.items()
            assert item.ref == frame.ref and item.anchors == shapes[i].anchors
            assert layer.measurement(item.key) and not layer.unresolved()
            state.update(anchors=item.anchors, binding=item.ref.key)
        return state

    scene.register(view, read, move, "frame", FRAME_NS, FRAME_KEY,
                   parameters=dict(frames=len(stack), fps=25, annotation=layer is not None))


def navigator(scene):
    view = _place(scene, m.FrameNavigator(scene.window), 2100, 310)
    points = tuple(m.FramePoint(m.DocumentRef(TOKEN, str(i)), i+1, i*FRAME_NS, FRAME_NS)
                   for i in range(10000))

    def present(request):
        if not view.present_frame(request["ticket"], request["ref"]):
            raise ValueError("未确认当前请求")

    view.frame_requested.connect(present)
    view.set_document(points, current=1)

    def move(serial):
        arrival = now()
        view.seek(1+serial % len(points))
        return FRAME_KEY, arrival, arrival

    def read():
        state = view.state()
        point = points[scene.serial % len(points)]
        assert state["timed"] and state["displayed"] == point and state["cursor"] == point.number
        return dict(frame=point.ref.key, position=state["cursor"])

    scene.register(view, read, move, "frame", FRAME_NS, FRAME_KEY,
                   parameters=dict(points=len(points), fps=25, timed=True))


scenarios = {"I01": image, "I04": navigator, "A03": image}


def electrodes(scene):
    view = m.ElectrodeMap(scene.window)
    view.setGeometry(scene.window.rect())
    points = _electrodes()
    keys = tuple(e.key for e in points)
    view.set_document(TOKEN, points)
    view.set_display("impedance")

    def move(serial):
        # 每个电极的触点色和数值都改变，不能用单一选中项的面板代表其它电极。
        t = now()
        updates = [_display(key, serial, t, value=(serial+j) % 10, unit="u",
                            contact="good" if (serial+j) % 2 else "poor")
                   for j, key in enumerate(keys)]
        arrival = now()
        if view.apply_events(updates) != len(keys):
            raise ValueError("有电极读数被拒收")
        return keys, arrival, arrival

    def read():
        states = [view.status(key) for key in keys]
        for j, state in enumerate(states):
            assert state["ref"].revision == scene.serial
            assert state["value"] == (scene.serial+j) % 10
            assert state["contact"] == ("good" if (scene.serial+j) % 2 else "poor")
        return dict(values=[s["value"] for s in states], contacts=[s["contact"] for s in states])

    scene.register(view, read, move, "metric", 10**9, keys,
                   parameters=dict(count=len(keys), mode="impedance", contact=True))


def metrics(scene):
    w, h = scene.window.width()//8, scene.window.height()//8
    keys = tuple(map(str, range(64)))
    cards = []
    for j, key in enumerate(keys):
        tile = m.MetricTile(scene.window)
        tile.setGeometry(j % 8*w, j//8*h, w, h)
        tile.set_document(_display(key, 0, now(), value=j, unit="u", label=key))
        cards.append(tile)

    def move(serial):
        t = now()
        updates = [_display(key, serial, t, value=(serial+j) % 101, unit="u", label=key)
                   for j, key in enumerate(keys)]
        arrival = now()
        for tile, event in zip(cards, updates):
            if not tile.apply_event(event):
                raise ValueError("有数值更新被拒收")
        return keys, arrival, arrival

    def read():
        states = [tile.status() for tile in cards]
        for j, state in enumerate(states):
            assert state["ref"].revision == scene.serial
            assert state["value"] == (scene.serial+j) % 101
        return dict(values=[s["value"] for s in states])

    scene.register(scene.window, read, move, "metric", 10**9, keys, paints=cards,
                   parameters=dict(count=len(keys), grid=[8, 8]))


scenarios.update(W04=electrodes, W05=metrics)
