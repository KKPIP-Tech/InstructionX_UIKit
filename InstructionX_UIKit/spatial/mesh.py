# -*- coding: utf-8 -*-
"""实例变换、三角形精查及离屏参考着色。按有限片段批量展开包围矩形。"""

import numpy as np
from .._instruments.drawing import ink
from .picking import Selection
from .render import camera_matrix


def instance(frame, part):
    linear = part.transform[:3, :3]
    matrix = camera_matrix(frame.camera, linear, part.transform[:3, 3], frame.far, frame.middle)
    light = np.asarray(frame.camera.basis[2]) + np.array((-.4, .3, .7))
    local = linear.T @ light
    color = ink("instrument.selected" if part.entity.entity_id == frame.selected else part.entity.role).getRgbF()[:3]
    return matrix, color, local/max(np.linalg.norm(local), 1.e-12)


def _weights(triangles, x, y):
    a, b, c = triangles.transpose(1, 0, 2)
    u, v = b-a, c-a
    det = u[:, 0]*v[:, 1]-v[:, 0]*u[:, 1]
    dx, dy = x-a[:, 0], y-a[:, 1]
    use = np.abs(det) > 1.e-12
    denom = np.where(use, det, 1.)
    s, t = (v[:, 1]*dx-v[:, 0]*dy)/denom, (u[:, 0]*dy-u[:, 1]*dx)/denom
    inside = use & (s >= -1.e-8) & (t >= -1.e-8) & (s+t <= 1.00000001)
    return inside, s, t, a[:, 2]+u[:, 2]*s+v[:, 2]*t


def pick_parts(scene, frame, pos, point_hit):
    """以像素中心射线和可见三角形相交，返回源网格三角形编号。"""
    cam = frame.camera
    result = point_hit
    ray, front = cam.ray(*pos)
    nearest = -np.inf if result is None else np.dot(np.asarray(result.point)-ray, front)
    axes = np.asarray(cam.basis)
    for part in frame.parts:
        mesh = part.mesh
        if mesh is None:
            continue
        lo, hi = part.bounds
        if (np.abs(axes[:2] @ ((lo+hi)*.5-ray)) > np.abs(axes[:2]) @ ((hi-lo)*.5)).any():
            continue
        m = axes @ part.transform[:3, :3]
        offset = axes @ (part.transform[:3, 3]-ray)
        vertices = mesh.vertices @ m.T + offset
        for start in range(0, len(mesh.faces), 32768):
            tri = vertices[mesh.faces[start:start+32768]]
            hit, s, t, z = _weights(tri, 0., 0.)
            ids = np.flatnonzero(hit & (z > nearest) & (np.abs(z-frame.middle) <= frame.far))
            if len(ids):
                n = int(ids[np.argmax(z[ids])])
                nearest = float(z[n])
                point = np.asarray(ray) + nearest*np.asarray(front)
                result = Selection.at(scene, frame, part.entity.layer, part.entity.entity_id,
                                      mesh.revision, start+n, tuple(map(float, point)), "triangle",
                                      (("mesh", mesh.mesh_id), ("barycentric", (1-s[n]-t[n], s[n], t[n]))),
                                      stamp_ns=part.stamp_ns)
    return result


def _pixel_batches(lo, span, rows, limit=131072):
    """即使是覆盖整屏的大三角形，一次也只创建有限数量的片段。"""
    counts = np.prod(span[rows], axis=1)
    end = np.cumsum(counts, dtype=np.int64)
    total = int(end[-1]) if len(end) else 0
    for start in range(0, total, limit):
        cols = np.arange(start, min(start+limit, total))
        which = np.searchsorted(end, cols, side="right")
        f = rows[which]
        local = cols - (end[which]-counts[which])
        yield f, lo[f, 0] + local%span[f, 0], lo[f, 1]+local//span[f, 0]


def draw_meshes(frame, size, depth, pixels):
    w, h = size
    for part in frame.parts:
        mesh = part.mesh
        if mesh is None:
            continue
        m, tint, light = instance(frame, part)
        vertices = mesh.vertices @ m[:3, :3].T + m[:3, 3]
        vertices[:, 0] = (vertices[:, 0]+1.)*(w*.5)
        vertices[:, 1] = (1.-vertices[:, 1])*(h*.5)
        colors = np.asarray(tint) if mesh.colors is None else mesh.colors
        rgb = colors * (.35+.65*np.abs(mesh.normals @ light))[:, None]
        for start in range(0, len(mesh.faces), 32768):
            faces = mesh.faces[start:start+32768]
            tri = vertices[faces]
            lo = np.ceil(np.clip(tri[:, :, :2].min(axis=1)-.5, 0, (w, h))).astype(np.int64)
            hi = np.floor(np.clip(tri[:, :, :2].max(axis=1)-.5, -1, (w-1, h-1))).astype(np.int64)
            span = hi-lo+1
            rows = np.flatnonzero((span > 0).all(axis=1))
            for f, x, y in _pixel_batches(lo, span, rows):
                mask, s, t, z = _weights(tri[f], x+.5, y+.5)
                mask &= np.abs(z) <= 1.
                k = x+y*w
                np.minimum.at(depth, k[mask], z[mask])
                ok = mask & (z <= depth[k])
                if not ok.any():
                    continue
                c0, c1, c2 = rgb[faces[f[ok]].T]
                rgb_out = c0+(c1-c0)*s[ok, None]+(c2-c0)*t[ok, None]
                pixels[k[ok], :3] = np.clip(np.rint(rgb_out*255), 0, 255).astype(np.uint8)
