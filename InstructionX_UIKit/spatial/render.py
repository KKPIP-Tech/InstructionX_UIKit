# -*- coding: utf-8 -*-
"""同帧的点云投影、裁剪与离屏深度参照。米制位置始终先减去相机中心。"""

from dataclasses import dataclass
import math

import numpy as np
from PySide6.QtGui import QColor, QImage, QPainter

from .._instruments.drawing import ink
from .camera import Camera
from .guides import draw_grid, grid
from .model import CloudBlock


@dataclass(frozen=True, slots=True, eq=False)
class CloudDraw:
    block: CloudBlock
    rotation: np.ndarray
    origin: np.ndarray
    bounds: tuple
    dynamic: bool = False
    approximate: bool = False
    stamp_ns: int | None = None

    @classmethod
    def make(cls, block, transform=None, **kwargs):
        rot = np.eye(3) if transform is None else transform[:3, :3]
        pos = np.asarray(block.origin)
        if transform is not None:
            pos = rot @ pos + transform[:3, 3]
        lo, hi = np.asarray(block.bounds) - np.asarray(block.origin)
        mid = rot @ ((lo+hi)*.5) + pos
        pad = np.abs(rot) @ ((hi-lo)*.5)
        return cls(block, rot, pos, (mid-pad, mid+pad), **kwargs)

    def world(self, index):
        return self.rotation @ self.block.xyz[index] + self.origin

    def same_geometry(self, other):
        """源行号和世界坐标都不变时，已有命中才可沿用。"""
        return self is other or (other is not None and self.block is other.block
                and np.array_equal(self.origin, other.origin) and np.array_equal(self.rotation, other.rotation))


def extent(items):
    items = tuple(p for p in items if not hasattr(p, "mesh") or p.entity.mesh_id is not None)
    if not items:
        return None
    bounds = np.asarray([item.bounds for item in items])
    return bounds[:, 0].min(axis=0), bounds[:, 1].max(axis=0)


def visible(camera, bounds, pad=0):
    lo, hi = bounds
    axes = np.asarray(camera.basis[:2])
    mid = (np.asarray(hi)+lo)*.5 - camera.center
    offset = np.abs(axes @ mid) - np.abs(axes) @ ((np.asarray(hi)-lo)*.5)
    return bool(np.all(offset*camera.scale <= np.array((camera.width, camera.height))*.5 + pad))


def _visible_items(camera, items, pad):
    """用同一正交基同时裁剪当前快照中的包围盒，保留原始顺序。"""
    if len(items) < 4:
        return tuple(item for item in items if visible(camera, item.bounds, pad))
    a = np.asarray([item.bounds for item in items], dtype=np.float64)
    axes = np.asarray(camera.basis[:2]).T
    mid = (a[:, 0]+a[:, 1])*.5 - camera.center
    half = (a[:, 1]-a[:, 0])*.5
    dist = np.abs(mid @ axes) - half @ np.abs(axes)
    limit = np.array((camera.width, camera.height))*.5 + pad
    return tuple(items[i] for i in np.flatnonzero(np.all(dist*camera.scale <= limit, axis=1)))


def camera_matrix(camera, rotation, origin, far, middle=0.):
    """输出右手、Y 向上、深度 [-1,1] 的裁剪变换。"""
    matrix = np.eye(4)
    axes = np.asarray(camera.basis)
    matrix[:3, :3] = axes @ rotation
    matrix[:3, 3] = axes @ (np.asarray(origin, float)-camera.center)
    matrix[2, 3] -= middle
    matrix[:3] *= np.array((2*camera.scale/camera.width, 2*camera.scale/camera.height, -1/far))[:, None]
    return matrix


def palette(custom):
    if custom:
        result = tuple(QColor(value) for value in custom)
        if len(result) == 5:
            return result
        a, b, c = result

        def halfway(x, y):
            return QColor.fromRgbF(*((lo+hi)*.5 for lo, hi in zip(x.getRgbF(), y.getRgbF())))

        return a, halfway(a, b), b, halfway(b, c), c
    return tuple(ink(name) for name in ("primary", "instrument.actual", "instrument.echo.1",
                                         "instrument.draft", "instrument.echo.3"))


@dataclass(frozen=True, slots=True)
class DrawFrame:
    camera: Camera
    clouds: tuple
    parts: tuple
    retained_assets: frozenset
    retained: frozenset
    diameter: float
    mode: str
    colors: tuple
    height_range: tuple
    far: float
    stamp_ns: int
    revision: int
    camera_revision: int
    version: int
    grid: np.ndarray | None
    uploads: tuple = ()
    limits: tuple = ()
    gaussians: tuple = ()
    gaussian_policy: object = None
    retained_gaussians: frozenset = frozenset()
    middle: float = 0.
    selected: str | None = None
    intensity_range: tuple = (0., 1.)


def snapshot(view):
    cam = view.camera
    items = view._draw_clouds()
    parts = view._draw_parts()
    splats = view._draw_gaussians()
    if splats:
        pad = max(4., view.gaussian_policy._screen_pad(view.devicePixelRatioF()))
        visible_splats = _visible_items(cam, splats, pad)
    else:
        visible_splats = ()
    bounds = extent(items+parts+splats)
    depth = 1.
    z = (0., 1.)
    if bounds is not None:
        lo, hi = bounds
        z = (lo[2], max(lo[2]+1.e-6, hi[2]))
        depth += float(np.linalg.norm(np.maximum(np.abs(lo-cam.center), np.abs(hi-cam.center))))
    middle = 0.
    if view.depth_range is not None:
        lo, hi = view.depth_range
        depth, middle = (hi-lo)*.5, (hi+lo)*.5
    clouds = _visible_items(cam, items, view._diameter)
    scene = view.scene
    retained = frozenset((c.dynamic, c.block.layer, c.block.block_id) for c in items)
    if view.scene_index is not None:
        retained |= frozenset((False, p.payload.layer, key) for key, p in view._pages.items()
                              if isinstance(p.payload, CloudBlock))
    parts = _visible_items(cam, parts, 4)
    return DrawFrame(cam, clouds, parts, frozenset(scene.meshes), retained, view._diameter, view._color_mode, palette(view._colors),
                     view._height_range or z, depth, view.frame.stamp_ns if view.frame else scene.stamp_ns, scene.revision,
                     view._camera_revision, view._version,
                     grid(cam, view._ground) if view.layer_visible("ground") else None,
                     view._page_uploads(), (view.paging_policy.upload_bytes, view.paging_policy.upload_ns),
                     visible_splats, view.gaussian_policy,
                     frozenset(scene.gaussians).union(p.payload for p in view._pages.values()
                                                     if not isinstance(p.payload, CloudBlock)), middle,
                     view.selection.object_id if view.selection and view.selection.snap in ("triangle", "object") else None,
                     view._intensity_range)


def point_colors(frame, item, ids):
    b = item.block
    if frame.mode == "rgb" and b.rgb is not None:
        return np.rint(b.rgb[ids]*255).astype(np.uint8)
    shades = np.asarray([color.getRgb()[:3] for color in frame.colors], np.float32)
    if frame.mode == "intensity" and b.intensity is not None:
        lo, hi = frame.intensity_range
        t = (b.intensity[ids]-lo)/(hi-lo)
    elif frame.mode == "height":
        lo, hi = frame.height_range
        t = (b.xyz[ids] @ item.rotation[2] + (item.origin[2]-lo))/(hi-lo)
    else:
        return np.broadcast_to(shades[2].astype(np.uint8), (len(ids), 3))
    t = np.clip(t, 0, 1).astype(np.float32)*4
    j = np.minimum(t.astype(np.int32), 3)
    return np.rint(shades[j]+(shades[j+1]-shades[j])*(t-j)[:, None]).astype(np.uint8)


def _points(frame, size, depth, pixels):
    camera = frame.camera
    w, h = size
    radius = frame.diameter*.5
    for item in frame.clouds:
        m = camera_matrix(camera, item.rotation, item.origin, frame.far, frame.middle)
        for start in range(0, len(item.block.xyz), 65536):
            pts = item.block.xyz[start:start+65536]
            projected = pts @ m[:3, :3].T + m[:3, 3]
            x = (projected[:, 0]+1)*(.5*w)
            y = (1-projected[:, 1])*(.5*h)
            ids = np.flatnonzero((np.abs(projected[:, 2]) <= 1.) & (x >= -radius) & (x < w+radius) & (y >= -radius) & (y < h+radius))
            if not ids.size:
                continue
            colors = point_colors(frame, item, ids+start)
            x, y = x[ids], y[ids]
            z = projected[ids, 2]
            x0 = np.ceil(x-radius-.5).astype(int)
            y0 = np.ceil(y-radius-.5).astype(int)
            for j in range(math.ceil(frame.diameter)):
                for i in range(math.ceil(frame.diameter)):
                    u, v = x0+i, y0+j
                    keep = (u >= 0) & (u < w) & (v >= 0) & (v < h)
                    keep &= (u+.5 < x+radius) & (v+.5 < y+radius)
                    k = v[keep]*w+u[keep]
                    d = z[keep]
                    np.minimum.at(depth, k, d)
                    front = d <= depth[k]
                    pixels[k[front], :3] = colors[keep][front]


def software_image(frame, size, gaussian_stats=None):
    """按物理像素光栅化，与真实窗口的提交、呈现指标完全分开。"""
    w, h = size
    image = QImage(w, h, QImage.Format_RGBA8888)
    image.fill(ink("instrument.scope"))
    if not w or not h:
        return image
    if frame.grid is not None:
        with QPainter(image) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.scale(w/frame.camera.width, h/frame.camera.height)
            draw_grid(painter, frame)
    pixels = np.frombuffer(image.bits(), np.uint8).reshape(-1, 4)
    depth = np.full(w*h, np.inf)
    if frame.parts:
        from .mesh import draw_meshes
        draw_meshes(frame, size, depth, pixels)
    _points(frame, size, depth, pixels)
    if frame.gaussians:
        from .splat import build_tiles, compose
        tiles = build_tiles(frame.camera, frame.gaussians, size, frame.far, frame.gaussian_policy, middle=frame.middle)
        info = compose(tiles, depth, pixels, frame.gaussian_policy)
        if gaussian_stats is not None:
            gaussian_stats.update(info)
    return image
