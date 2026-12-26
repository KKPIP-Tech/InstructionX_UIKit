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


def patches(scene):
    """轮换两块口扫分区，另有不变的参考区。独立于双百万面完整负载试验。"""
    import numpy as np

    keys = ("0", "1")
    x, y = np.meshgrid(np.linspace(0., 1., 81), np.linspace(0., 1., 65))
    x, y = x.ravel(), y.ravel()
    a = np.arange(x.size).reshape(65, 81)[:-1, :-1].ravel()
    faces = np.vstack([np.column_stack((a, a+1, a+81)), np.column_stack((a+1, a+82, a+81))])
    view = m.MeshView(scene.window, controls=False)
    view.setGeometry(scene.window.rect())

    def patch(key, revision):
        dx = 1.125*(int(key) if key in keys else 2)
        z = .25*np.sin(6.*x+revision)*np.cos(3.*y)
        return m.Mesh(m.DocumentRef(TOKEN, key, revision),
                      np.column_stack((x+dx, y, z)), faces, partition=key)

    parts = (*keys, "fixed")
    view.set_document([patch(k, 0) for k in parts], registered=parts, angles=(25., 0., 0.))
    layer = m.SurfaceMeasureLayer(view, mode="point") if scene.target == "D03" else None
    revisions = dict.fromkeys(parts, 0)

    def mark(key):
        face = 80*32+24+revisions[key] % 32
        layer.add("point", [dict(partition=key, face=face, barycentric=(.4, .3, .3))], key=key)

    if layer is not None:
        for key in parts:
            mark(key)

    def move(serial):
        key = keys[(serial-1) % len(keys)]
        base = view.partition_states()[key]["ref"]
        assert base.revision == revisions[key]
        update = m.MeshPatch(base, patch(key, base.revision+1))
        arrival = now()
        if view.apply_patch(update) != "updated":
            raise ValueError("分区未按序接收")
        revisions[key] += 1
        if layer is not None:
            if set(layer.issues()) != {key}:
                raise ValueError("旧锚点未按分区失效")
            layer.remove(key)
            mark(key)
        return (key,), arrival, arrival

    def read():
        models = view.partitions()
        states = view.partition_states()
        result = {}
        for k in parts:
            mesh = models[k]
            assert mesh.ref == states[k]["ref"] and mesh.ref.revision == revisions[k]
            assert len(mesh.faces) == 10240
            i = 81*32+40
            assert view.rect().contains(view.project(k, mesh.vertices[i]).toPoint())
            result[k] = [mesh.ref.revision, float(mesh.vertices[i, 2])]
        if layer is not None:
            assert not layer.issues() and len(layer.annotations()) == len(parts)
            for record in layer.annotations():
                k = record.key
                anchor, = record.anchors
                assert anchor["partition"] == k and record.ref == models[k].ref
                assert anchor["face"] == 80*32+24+revisions[k] % 32
                result[k].append(anchor["face"])
        return result

    scene.register(view, read, move, "patch", 100_000_000, keys,
                   parameters=dict(faces=len(faces), stationary=1, anchors=3 if layer else 0))


scenarios.update(D02=patches, D03=patches)


def cards(scene):
    """128 个不同键在同一批次到达。全体单元都必须在客户区内完整可见。"""
    calls = scene.target == "H06"
    keys = tuple(map(str, range(128)))
    cols, rows = 13, 10
    width, height = scene.window.width()//cols, scene.window.height()//rows
    items = []

    def value(k, serial):
        if calls:
            live = (serial+int(k)) % 2 == 0
            return dict(location=k, category="A", wait=str(serial), call=dict(text="BUSY", tone="primary"),
                        talk=dict(text="LIVE" if live else "END", active=live, tone="success"),
                        actions=[dict(key="end", text="E", variant="danger")])
        return dict(label=k, room="S", suffix="U", device=str(serial),
                    occupancy=dict(text="A", icon="bed", tone="teal"),
                    link=dict(text="B", icon="link", tone="accent"))

    def document(k, serial):
        return m.DisplayEvent(m.DocumentRef(TOKEN, k, serial), value(k, serial))

    for j, key in enumerate(keys):
        card = (m.CallTile if calls else m.BedTile)(scene.window)
        card.set_document(document(key, 0))
        card.setGeometry(j % cols*width, j//cols*height, width, height)
        hint = card.minimumSizeHint()
        if card.width() < hint.width() or card.height() < hint.height():
            raise ValueError("当前缩放不足以容纳 128 个完整单元，请在物理 4K、DPR 1 下采集")
        items.append(card)

    def move(serial):
        batch = [document(k, serial) for k in keys]
        arrival = now()
        for card, event in zip(items, batch):
            if not card.apply_event(event):
                raise ValueError("单元拒收")
        return keys, arrival, arrival

    def read():
        shown = []
        for key, card in zip(keys, items):
            info = card.displayed_state()
            assert card.source_status()["ref"] == m.DocumentRef(TOKEN, key, scene.serial)
            assert scene.window.rect().contains(card.geometry())
            if calls:
                assert info["location"] == key and info["call"] == "BUSY"
                assert info["talk"] == ("LIVE" if (scene.serial+int(key)) % 2 == 0 else "END")
                assert info["wait"] == str(scene.serial)
                shown.append([info["wait"], info["talk"]])
            else:
                assert info["label"] == key and info["device"] == str(scene.serial)
                shown.append(info["device"])
        return dict(cells=shown)

    scene.register(scene.window, read, move, "event", 10**9, keys, paints=items,
                   parameters=dict(count=len(items), grid=[cols, rows], size=[width, height]))


def results(scene):
    """四张并列表各显 32 行，数值和标志必须在本轮确实经委托绘制。"""
    from PySide6.QtWidgets import QTableView
    from PySide6.QtCore import Qt

    keys = tuple(map(str, range(128)))
    panels = []
    painted = set()
    count = 32

    class Delegate(m.ResultCellDelegate):
        def paint(self, p, option, index):
            super().paint(p, option, index)
            cell = self._item(index)
            if cell is not None:
                event, role, status = cell
                if event.ref.revision == scene.serial and status == "valid":
                    painted.add((event.ref.key, role))

    def row(key, serial):
        return m.DisplayEvent(m.DocumentRef(TOKEN, key, serial),
                              dict(name=key, value=str(serial), flag="A" if serial % 2 else "B", tone="accent"))

    width = scene.window.width()//4
    fields = ("name", "value", "flag")
    for j in range(4):
        table = QTableView(scene.window)
        table.setGeometry(j*width, 0, width, scene.window.height())
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(min(46, (scene.window.height()-96)//count))
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        model = m.ResultTableModel(table)
        model.set_columns([(field, field) for field in fields])
        model.set_document(TOKEN, [row(k, 0) for k in keys[j*count:(j+1)*count]])
        table.setModel(model)
        for col in range(len(fields)):
            table.setColumnWidth(col, (width-12)//len(fields))
        panels.append((table, model, Delegate(table)))

    def move(serial):
        batch = [row(k, serial) for k in keys]
        painted.clear()
        arrival = now()
        for i, event in enumerate(batch):
            if not panels[i//count][1].apply_event(event):
                raise ValueError("结果表拒收")
        return keys, arrival, arrival

    def read():
        values = []
        for i, k in enumerate(keys):
            table, model, delegate = panels[i//count]
            assert model.status(k)["ref"].revision == scene.serial
            value, flag = (model.index_for(k, field) for field in fields[1:])
            if table.isVisible():
                for index, name in ((value, "value"), (flag, "flag")):
                    assert (k, name) in painted and table.itemDelegateForIndex(index) is delegate
                    assert table.viewport().rect().contains(table.visualRect(index))
            assert value.data() == str(scene.serial) and flag.data() == ("A" if scene.serial % 2 else "B")
            values.append([value.data(), flag.data()])
        return dict(rows=values)

    scene.register(scene.window, read, move, "event", 10**9, keys,
                   paints=[table.viewport() for table, _, _ in panels],
                   parameters=dict(panels=4, rows=count, columns=fields))


scenarios.update(H03=results, H05=cards, H06=cards)
