# -*- coding: utf-8 -*-
"""体场的正交与任意平面剖切。切面几何只保留盒体交多边形。"""

from dataclasses import dataclass
from itertools import combinations

import numpy as np

from ...theme import T
from ..intensity import Scale, image_of
from ..primitives import ink
from .geometry import Batch, series_type
from .volume_data import CORNERS, Volume, triple


_EDGES = [(i, j) for i, j in combinations(range(8), 2)
          if np.sum(CORNERS[i] != CORNERS[j]) == 1]


def clipped_plane(volume, point, normal, clip):
    """在世界空间求交，保留右手绕序。角点与共面棱只登记一次。"""
    direction = triple(normal, "normal")
    norm = np.linalg.norm(direction)
    if norm <= 0 or not np.isfinite(norm):
        raise ValueError("切面法向需要非零向量")
    n = direction/norm
    xyz = volume.world(np.where(CORNERS, clip[1], clip[0]))
    d = (xyz-triple(point, "point")) @ n
    epsilon = np.linalg.norm(xyz[-1]-xyz[0])*1.e-11
    d[np.abs(d) <= epsilon] = 0.
    pts = list(xyz[d == 0])
    for i, j in _EDGES:
        if d[i]*d[j] < 0:
            pts.append(xyz[i]+(xyz[j]-xyz[i])*(d[i]/(d[i]-d[j])))
    if len(pts) < 3:
        return None
    pts = np.asarray(pts)
    u = np.cross(n, np.eye(3)[np.argmin(abs(n))])
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    centered = pts-pts.mean(axis=0)
    order = np.argsort(np.arctan2(centered @ v, centered @ u))
    return pts[order], n, u, v


@dataclass(slots=True)
class Slice:
    volume: Volume
    label: str
    polygon: np.ndarray
    normal: np.ndarray
    u: np.ndarray
    v: np.ndarray
    clip: np.ndarray
    scale: Scale
    method: str

    def section(self, shape):
        """按宿主要求的行列数重采样。矩形框中多边形外留空。"""
        if (len(shape) != 2 or any(isinstance(n, bool) or not isinstance(n, (int, np.integer))
                                   or n < 2 for n in shape) or int(shape[0])*int(shape[1]) > 4194304):
            raise ValueError("剖面需要至少两行两列，最多四百万采样")
        ny, nx = shape
        origin = self.polygon.mean(axis=0)
        a = (self.polygon-origin) @ self.u
        b = (self.polygon-origin) @ self.v
        u = np.linspace(a.min(), a.max(), nx)
        v = np.linspace(b.min(), b.max(), ny)
        cols = u[:, None]*self.u
        values = np.empty((ny, nx))
        for j in range(0, ny, 32):
            world = origin+cols[None, :, :]+v[j:j+32, None, None]*self.v
            ijk = self.volume.index(world)
            inside = np.all((ijk >= self.clip[0]-1.e-10) & (ijk <= self.clip[1]+1.e-10), axis=-1)
            values[j:j+32] = np.where(inside, self.volume.sample(ijk, method=self.method), np.nan)
        return dict(plane=self.label, origin=origin, u=self.u.copy(), v=self.v.copy(),
                    offsetU=u, offsetV=v, values=values, valid=np.isfinite(values),
                    unit=self.volume.unit, normal=self.normal.copy(), polygon=self.polygon.copy())


def source_volume(obj, data):
    volume = obj.meta.get("volume")
    if volume is None:
        volume = obj.meta["volume"] = Volume(data)
    obj.meta["bounds"] = volume.bounds
    return volume


@series_type("slice3D")
def slices(obj, opt, data, palette):
    volume = source_volume(obj, data)
    clip = volume.clip(opt.get("clipBox"))
    cursor = triple(opt.get("cursor", clip.mean(axis=0)), "cursor")
    if np.any(cursor < clip[0]) or np.any(cursor > clip[1]):
        raise ValueError("十字准线超出裁切范围")
    method = opt.get("interpolation", "linear")
    if method not in ("linear", "nearest"):
        raise ValueError("体采样支持 linear 或 nearest")
    obj.scale = Scale(dict({"unit": volume.unit}, **opt), volume.values, volume.valid, palette)
    planes = opt.get("planes", ("i", "j", "k"))
    if not isinstance(planes, (tuple, list)) or len(planes) > 64:
        raise ValueError("planes 需要平面列表，最多 64 个平面")
    center = volume.world(cursor)
    sections = {}
    for i, plane in enumerate(planes):
        if isinstance(plane, dict):
            label = str(plane.get("id", i))
            normal = plane["normal"]
            point = plane.get("point", center)
        elif plane in ("i", "j", "k"):
            label = plane
            normal = volume.inverse["ijk".index(plane)]
            point = center
        else:
            raise ValueError("切面需要 i、j、k 或世界坐标中的 point 和 normal")
        if label in sections:
            raise ValueError("切面编号重复")
        result = clipped_plane(volume, point, normal, clip)
        if result is None:
            continue
        polygon, n, u, v = result
        section = Slice(volume, label, polygon, n, u, v, clip, obj.scale, method)
        sections[label] = section
        triangles = np.stack([polygon[[0, j, j+1]] for j in range(1, len(polygon)-1)])
        colors = np.ones((len(triangles), 4), np.float32)
        colors[:, 3] = obj.scale.opacity
        obj.batches.append(Batch("triangle", triangles, colors, np.arange(len(triangles)),
                                 meta={"slice": section}))
    obj.meta.update(sections=sections, cursor=cursor, method=method)
    if opt.get("crosshair", False) and sections:
        style = opt.get("crosshairStyle") or {}
        lines = []
        for j in range(3):
            if not (set("ijk")-{ "ijk"[j] }) & sections.keys():
                continue
            pair = np.tile(cursor, (2, 1))
            pair[:, j] = clip[:, j]
            lines.append(volume.world(pair))
        if lines:
            c = ink(style.get("color"), T("color.text.primary"), style.get("opacity", .8))
            obj.batches.append(Batch("line", np.asarray(lines),
                                     np.tile(c.getRgbF(), (len(lines), 1)), np.arange(len(lines)),
                                     style.get("width", 1.5), meta={"pickable": False}))


def draw_sections(painter, projection, sections):
    """软件参考按每个像素的深度裁掉后面的切面，交线处不按整面中心排序。"""
    if not sections:
        return
    dpr = painter.device().devicePixelRatioF()
    box = projection.plot
    w, h = int(np.ceil(box.width()*dpr)), int(np.ceil(box.height()*dpr))
    canvas = np.zeros((h, w, 4), np.uint8)
    for y in range(0, h, 64):
        ys = np.arange(y, min(h, y+64))
        x0, y0 = np.meshgrid(box.left()+(np.arange(w)+.5)/dpr, box.top()+(ys+.5)/dpr)
        start = projection.unproject(x0, y0, 0.)
        direction = projection.unproject(x0, y0, 1.)-start
        layers = []
        for s in sections:
            denom = direction @ s.normal
            ok = abs(denom)>1.e-12
            depth = ((s.polygon[0]-start) @ s.normal)/np.where(ok, denom, 1.)
            pts = s.volume.index(start+direction*depth[..., None])
            ok &= (np.abs(depth) <= projection.span) & (1.-depth*projection.p > 0)
            ok &= np.all((pts >= s.clip[0]-1.e-10) & (pts <= s.clip[1]+1.e-10), axis=-1)
            if not ok.any():
                continue
            values = s.volume.sample(pts[ok], method=s.method)
            colors = np.zeros((*depth.shape, 4), np.uint8)
            colors[ok] = s.scale.rgba(values, np.isfinite(values))
            layers.append((depth, colors))
        if not layers:
            continue
        order = np.argsort([entry[0] for entry in layers], axis=0, kind="stable")
        colors = np.take_along_axis(np.stack([entry[1] for entry in layers]), order[..., None], axis=0)
        dst = np.zeros((*x0.shape, 4), float)
        for layer in colors:
            alpha = layer[..., 3:]/255.
            dst[..., :3] = layer[..., :3]*alpha + dst[..., :3]*(1.-alpha)
            dst[..., 3:] = alpha + dst[..., 3:]*(1.-alpha)
        dst[..., :3] /= np.where(dst[..., 3:] > 0, dst[..., 3:], 1.)
        dst[..., 3] *= 255
        canvas[ys] = np.rint(dst).astype(np.uint8)
    painter.drawImage(box, image_of(canvas))
