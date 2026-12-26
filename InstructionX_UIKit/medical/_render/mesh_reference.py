# -*- coding: utf-8 -*-
"""无设备小网格参考路径。以像素中心做深度、重心、切面与纹理采样。"""

import numpy as np
from PySide6.QtGui import QImage

from .mesh_device import vertices
from .pixels import as_image
from .view import ink


def _texture(image):
    if image is None:
        return None
    rgb = image.convertToFormat(QImage.Format_RGBA8888)
    return np.frombuffer(rgb.constBits(), np.uint8).reshape(rgb.height(), rgb.width(), 4).copy()


def _sample(texture, uv):
    h, w = texture.shape[:2]
    pos = np.clip((uv*(1., -1.)+(0., 1.))*(w, h)-.5, (0, 0), (w-1, h-1))
    x, y = np.floor(pos).astype(int).T
    u, v = np.minimum(w-1, x+1), np.minimum(h-1, y+1)
    a, b = (pos-np.floor(pos)).T[:, :, None]
    return ((texture[y, x]*(1.-a)+texture[y, u]*a)*(1.-b) +
            (texture[v, x]*(1.-a)+texture[v, u]*a)*b)/255.


def _attributes(part):
    base = vertices(part.mesh)
    matrix = part.matrix[:3, :3]
    base[:, 3:6] = base[:, 3:6] @ (matrix/np.linalg.norm(matrix, axis=1, keepdims=True)).T
    role = {"pending": "medical.cyan", "expired": "medical.amber", "updated": "medical.mint"}.get(part.state)
    texture = None if role or part.mesh.uv is None else _texture(part.texture)
    if role or part.mesh.colors is None:
        base[:, 6:10] = ink(role or ("medical.paper" if texture is not None else part.color)).getRgbF()
    return base, texture


def _shade(attributes, texture):
    rgba = attributes[:, 6:10].copy()
    if texture is not None:
        rgba *= _sample(texture, attributes[:, 10:12])
    normal = attributes[:, 3:6]
    length = np.linalg.norm(normal, axis=1, keepdims=True)
    n = normal/np.where(length == 0., 1., length)
    n[n[:, 2] > 0.] *= -1.
    light = np.array([-.32, .58, -1.])
    light /= np.linalg.norm(light)
    half = light+(0., 0., -1.)
    half /= np.linalg.norm(half)
    diffuse = .38+.67*np.maximum(n @ light, 0.)
    specular = .16*np.maximum(n @ half, 0.)**28
    rgba[:, :3] = np.where(length > 1.e-5, rgba[:, :3]*diffuse[:, None]+specular[:, None], rgba[:, :3])
    return rgba.clip(0., 1.)


def _triangles(points, faces, w, h):
    processed = 0
    for index, face in enumerate(faces):
        xyz = points[face]
        a, b, c = xyz[:, :2]
        x0, y0 = np.maximum(0, np.floor(xyz[:, :2].min(axis=0)).astype(int))
        x1, y1 = np.minimum((w, h), np.ceil(xyz[:, :2].max(axis=0)).astype(int))
        if x1 <= x0 or y1 <= y0:
            continue
        processed += (x1-x0)*(y1-y0)
        if processed > 16_000_000:
            raise OverflowError
        u, v = b-a, c-a
        det = u[0]*v[1]-u[1]*v[0]
        if abs(det) < 1.e-10:
            continue
        for start in range(y0, y1, 64):
            x = np.arange(x0, x1)[None, :]+.5-a[0]
            y = np.arange(start, min(y1, start+64))[:, None]+.5-a[1]
            s, t = (x*v[1]-y*v[0])/det, (y*u[0]-x*u[1])/det
            iy, ix = np.where((s >= 0) & (t >= 0) & (s+t <= 1))
            if len(ix):
                weight = np.stack((1-s[iy, ix]-t[iy, ix], s[iy, ix], t[iy, ix]), axis=1)
                yield ix+x0, iy+start, weight @ xyz[:, 2], weight, face, index


def reference(scene, dpr):
    if any(len(p.mesh.vertices) > 80_000 or (p.mesh.faces is not None and len(p.mesh.faces) > 12_000)
           for p in scene.parts):
        return None
    w, h = (round(v*dpr) for v in scene.shape)
    if min(w, h) < 1 or w*h > 16_000_000:
        return None
    depth = np.full((h, w), np.inf)
    pixels = np.empty((h, w, 4), np.uint8)
    pixels[:] = ink(scene.background).getRgb()
    for part in scene.parts:
        if part.opacity <= 0:
            continue
        mesh = part.mesh
        coords = part.project(mesh.vertices, *scene.shape)
        coords[:, :2] *= dpr
        base, texture = _attributes(part)

        appearance = part.appearance
        if appearance:
            ranges, paints, maps = appearance
            images = [np.frombuffer(raw, np.uint8).reshape(height, width, 4) for width, height, raw in maps]
            slot = 0

        def draw(ix, iy, z, rows, line=None, coat=None):
            ok = (z < depth[iy, ix]) & (z >= -1.) & (z <= 1.)
            if part.clip is not None:
                ok &= rows[:, :3] @ part.clip[:3]+part.clip[3] >= 0.
            if not ok.any():
                return
            x, y = ix[ok], iy[ok]
            attributes = rows[ok]
            image = texture
            if coat and coat[0] is not None:
                attributes[:, 6:10] = coat[0]
                image = images[coat[1]] if coat[1] >= 0 else None
            color = _shade(attributes, image)
            if line is not None:
                color[line[ok]] = ink("medical.grid").getRgbF()
            alpha = color[:, 3:4]*part.opacity
            pixels[y, x, :3] = np.rint(color[:, :3]*255.*alpha+pixels[y, x, :3]*(1.-alpha))
            depth[y, x] = np.where(alpha[:, 0] > 0., z[ok], depth[y, x])

        if part.style == "points" or mesh.faces is None or not len(mesh.faces):
            x, y = np.floor(coords[:, :2]).astype(int).T
            order = np.argsort(-coords[:, 2])
            active = order[((x >= 0) & (y >= 0) & (x < w) & (y < h))[order]]
            draw(x[active], y[active], coords[active, 2], base[active])
        else:
            try:
                for x, y, z, weights, face, index in _triangles(coords, mesh.faces, w, h):
                    coat = None
                    if appearance:
                        while index >= ranges[slot][0]+ranges[slot][1]:
                            slot += 1
                        coat = paints[ranges[slot][2]]
                    line = None
                    if part.style == "wire":
                        tri = coords[face, :2]
                        u, v = tri[1:]-tri[0]
                        area = abs(u[0]*v[1]-u[1]*v[0])
                        spans = np.linalg.norm(np.roll(tri, 1, axis=0)-np.roll(tri, -1, axis=0), axis=1)
                        line = (weights*area <= spans*.72).any(axis=1)
                    draw(x, y, z, weights @ base[face], line, coat)
            except OverflowError:
                return None
    return as_image(pixels)
