# -*- coding: utf-8 -*-
"""测试进程内的二维和三维逐视口记录。区分新绘制、复用已有画面和无关表面刷新。"""

from collections import Counter
from time import perf_counter_ns as now

from tests.perf.qt_frame_probe import device_info


class _Timings(list):
    def __init__(self, original, hook):
        super().__init__(original)
        self.hook = hook

    def append(self, duration):
        super().append(duration)
        self.hook(duration)


def _primitive(model):
    scene = getattr(model, "_scene", None)
    if scene is not None:
        return dict(Counter(item[0] for item in scene.commands))
    screen = getattr(model, "_screen_geometry", None)
    result = {key[1:]:len(value) for key in ("_points","_paths","_areas","_outlines","_ripples")
              if (value:=getattr(model,key,None)) is not None and len(value)}
    if screen is not None:
        result["screen"] = 1
    return result


def spatial_count(batch):
    """统计实际绘出的面，不物化六棱锥各面的业务编号。"""
    if hasattr(batch,"tips"):
        return len(batch.tips)*6
    return len(batch.ids)


def field_source(plane,layers):
    data = dict(key=plane.key,size=plane.size.toTuple(),kind=type(plane).__name__)
    if hasattr(plane,"field"):
        data.update(shape=plane.field.values.shape)
    else:
        data.update(capacity=getattr(layers.get(plane.key),"capacity",0))
        if hasattr(plane.arrows,"buffer"):
            kind = type(plane).__name__
            key = {"TilePlane":"tiles", "BandPlane":"strips"}.get(kind, "segments")
            data[key] = len(plane.arrows.buffer)
        else:
            data.update(arrows=len(plane.arrows))
    return data


def _geometry(model):
    return tuple(getattr(model, key, None) for key in ("_screen_geometry", "_scene", "_points",
                                                       "_paths", "_areas", "_outlines", "_ripples"))


def _same(a, b):
    return len(a)==len(b) and all(x is y for pair in zip(a,b) for x,y in zip(*pair))


class ChartProbe:
    """版本在真实同步时冻结。仅当后续绘制引用同一组几何时才允许归属新帧。"""

    def __init__(self, app, name, chart):
        self.name, self.chart, self.app = name, chart, app
        self.spatial = hasattr(chart, "_surface")
        self.port = port = chart._surface if self.spatial else chart._viewport
        self.info = device_info(port)
        self.info["logical"] = port.size().toTuple()
        self.info["expected"] = (port.size()*port.devicePixelRatioF()).toTuple()
        if any(abs(a-b)>1 for a,b in zip(self.info["expected"],self.info["target_pixels"])):
            raise ValueError("实际绘制目标与控件物理像素不一致")
        self.current = dict(data=0,view=0,sample=0,received=0,input=0)
        self.pending = self.synced = self.previous = None
        self.sync_objects = self.last_objects = ()
        self.serial = self.frame = 0
        self.ignored = 0
        if self.spatial:
            self.frame = port.stats["frames"]
            self.previous_gpu = dict(port.stats)
        else:
            if self.info["backend"] != "canvas-widget":
                raise ValueError("不能用其他后端代替直接 Canvas")
            self.previous_field = dict(port.field_passes.stats) if hasattr(port,"field_passes") else {}
            self.old = port.sync_times, port._canvas_renderer.paint_times
            port.sync_times = _Timings(self.old[0], self.sync)
            port._canvas_renderer.paint_times = _Timings(self.old[1], self.paint)
        self.connection = port.frameSubmitted.connect(self.submit)

    def close(self):
        self.port.frameSubmitted.disconnect(self.connection)
        if not self.spatial:
            self.port.sync_times, self.port._canvas_renderer.paint_times = self.old

    def mark_data(self, data, sample, received):
        self.current.update(data=data, sample=sample, received=received, applied=now())

    def mark_view(self, sequence, stamp):
        self.current.update(view=sequence, input=stamp)

    def sync(self, ms):
        models = self.port._line_views
        self.sync_objects = tuple(_geometry(m) for m in models)
        self.synced = dict(self.current, sync=now(), sync_ms=ms, config=self.port._prepared_version,
                           generation=self.chart._frames.generation,
                           revisions=list(self.chart._frames.revisions.items()),
                           series=[(type(m).__name__, getattr(m._renderer,"_stream_revision",None),
                                    getattr(m._renderer,"_geometry_version",None),m._anim_t)
                                   for m in models])

    def paint(self, ms):
        if not self.synced:
            return
        snapshots = self.port._canvas_renderer._views
        matches = (len(snapshots)==len(self.sync_objects) and
                   all(all(actual is expected for actual,expected in
                           zip((s._screen_geometry,s._scene,*(s._sources.get(k) for k in
                                ("_points","_paths","_areas","_outlines","_ripples"))),objects)
                           if expected is not None)
                       for s,objects in zip(snapshots,self.sync_objects)))
        # _sources 始终保留模型侧对象。不可变 tuple 快照本身可与原始列表不同。
        total = [_primitive(m) for m in snapshots if m._visible]
        if not _same(self.sync_objects,self.last_objects):
            self.serial += 1
        self.last_objects = self.sync_objects
        self.pending = dict(self.synced, drawn=now(), draw_ms=ms, geometry=self.serial,
                            stale=not matches or not any(total), primitives=total)
        planes = [plane for m in snapshots if m._visible and m._scene is not None
                  for plane in getattr(m._scene,"field_planes",())]
        if planes:
            manager = self.port.field_passes
            if manager.error or any(v.key not in manager.layers or manager.layers[v.key].frame is not v
                                    or manager.layers[v.key].image is None for v in planes):
                self.pending["stale"] = True
            stats = dict(manager.stats)
            self.pending.update(field_gpu=stats,field_gpu_delta={
                k:v-self.previous_field.get(k,0) for k,v in stats.items()},
                field_generation=manager.generation,field_error=manager.error,
                field_sources=[field_source(p,manager.layers) for p in planes])
            self.previous_field = stats

    def spatial_sample(self):
        port, chart = self.port, self.chart
        stats = port.stats
        if stats["frames"] == self.frame:
            return None
        self.frame = stats["frames"]
        gpu_delta = {k:stats[k]-self.previous_gpu[k] for k in (
            "frames","draws","geometryBytes","volumeBytes","maskBytes","occupancyBytes","regions","textureRegions")}
        self.previous_gpu = dict(stats)
        batches = port._resources.batches
        stale = (stats["dataRevision"] != chart._geometry_version
                 or stats["cameraRevision"] != chart.camera.revision)
        counts = Counter()
        for item in chart._visible():
            for i,batch in enumerate(item.batches):
                # 读取图元数时不得触发离屏用的完整索引展开。
                count = spatial_count(batch)
                if count:
                    gpu = batches.get((item.index,i))
                    stale |= gpu is None or gpu.key is not batch
                    counts[batch.kind] += count
            if "rays" in item.meta:
                counts["ray"] += 1
                stale |= item.index not in port._resources.rays
        return dict(self.current, drawn=now(), geometry=stats["dataRevision"],
                    generation=chart._frames.generation, camera=stats["cameraRevision"],
                    revisions=list(chart._frames.revisions.items()), stale=bool(stale or not counts),
                    primitives=dict(counts), gpu=dict(stats), gpu_delta=gpu_delta)

    def submit(self):
        row = self.spatial_sample() if self.spatial else self.pending
        self.pending = None
        if self.app.rows is None:
            return
        if row is None:
            self.ignored += 1
            return
        if row["data"] != self.current["data"] or row["view"] != self.current["view"]:
            row["stale"] = True
        if (self.previous and row["data"] != self.previous["data"]
                and row["geometry"] == self.previous["geometry"]):
            row["stale"] = True
        self.previous = row
        self.app.submit(self.name, row["data"], **row)
