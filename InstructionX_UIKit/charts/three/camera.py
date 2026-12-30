# -*- coding: utf-8 -*-
"""右手 Z 向上的相机与正反投影。物理坐标、数据时间和显示姿态相互独立。"""

from dataclasses import asdict, dataclass, replace
import math

import numpy as np
from PySide6.QtCore import QObject, QPointF, QRectF, Signal

PI = math.pi
FACES = {"-Y": (0., 0.), "+Y": (PI, 0.), "+X": (PI/2, 0.), "-X": (-PI/2, 0.),
         "+Z": (0., PI/2), "-Z": (0., -PI/2)}


def opposite(face):
    return ("-" if face.startswith("+") else "+") + face[-1]


def zoom_limit(value):
    return max(.25, min(8., value))


@dataclass(frozen=True, slots=True)
class Pose:
    yaw: float = .63
    tilt: float = .43
    zoom: float = 1.
    pivot: tuple = (0., 0., 0.)
    projection: str = "orthographic"

    def changed(self, patch):
        if not isinstance(patch, dict):
            raise TypeError("camera 需要配置映射")
        values = {k: float(patch[k]) for k in ("yaw", "tilt", "zoom") if k in patch}
        if "pivot" in patch:
            values["pivot"] = tuple(float(n) for n in patch["pivot"])
        if "projection" in patch:
            values["projection"] = patch["projection"]
        new = replace(self, **values)
        if not .25 <= new.zoom <= 8:
            raise ValueError("camera.zoom 超出 0.25 至 8")
        if len(new.pivot) != 3 or not all(map(math.isfinite, (new.yaw, new.tilt, *new.pivot))):
            raise ValueError("相机姿态需要有限数值和三维枢轴")
        if new.projection not in ("perspective", "orthographic"):
            raise ValueError("camera.projection 需要 orthographic 或 perspective")
        return new

    def basis(self):
        ca, sa = math.cos(self.yaw), math.sin(self.yaw)
        ce, se = math.cos(self.tilt), math.sin(self.tilt)
        return np.asarray(((ca, sa, 0.), (se*sa, -se*ca, -ce), (ce*sa, -ce*ca, se)))

    def face(self):
        z = self.basis()[2]
        i = np.argmax(np.abs(z))
        if abs(z[i]) > 1 - 1.e-8:
            return ("+" if z[i] > 0 else "-") + "XYZ"[i]
        return None


class ChartCamera(QObject):
    """可共享的相机。姿态相同时不重复通知，鼠标手势独立持有按下时的姿态。"""

    changed = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pose = Pose()
        self.revision = 0
        self.sensitivity = .4
        self._anchor = None

    def snapshot(self):
        return asdict(self.pose)

    def set_camera(self, state, *, origin=None):
        candidate = self.pose.changed(state)
        if candidate == self.pose:
            return False
        self.pose = candidate
        self.revision += 1
        self.changed.emit(dict(camera=self.snapshot(), revision=self.revision, origin=origin))
        return True

    def align(self, face, *, flip=True):
        if face not in FACES:
            raise ValueError("未知相机方向")
        if flip and self.pose.face() == face:
            face = opposite(face)
        yaw, tilt = FACES[face]
        return self.set_camera(dict(yaw=yaw, tilt=tilt))

    def reset(self):
        return self.set_camera(asdict(Pose(projection=self.pose.projection)))

    def switch_projection(self):
        mode = self.pose.projection
        return self.set_camera({"projection": "perspective" if mode == "orthographic" else "orthographic"})

    def wheel(self, steps):
        self.set_camera({"zoom": zoom_limit(self.pose.zoom * 1.2**max(-3., min(3., steps)))})

    def _orbit(self, start, angles, anchor):
        """在有选中项的图上保持目标的屏幕位置，不将点击变为自动平移。"""
        if anchor is not None:
            offset, scale, radius = anchor
            before = ((offset - start.pivot)*scale) @ start.basis().T
            after = start.changed(angles).basis()
            if start.projection == "perspective":
                p = _perspective(radius, radius - (np.asarray(start.pivot)*scale) @ start.basis()[2])
                # 越过另一面时，自动近裁面可能改变透视距离。等比例修正屏幕平面分量。
                d = before[2]
                next_p = _perspective(radius, d - (offset*scale) @ after[2] + radius)
                before[:2] *= (1.-d*next_p)/(1.-d*p)
            angles["pivot"] = offset - (before @ after)/scale
        return self.set_camera(angles)

    def rotate(self, start, dx, dy, *, anchor=None):
        rate = math.radians(self.sensitivity)
        reverse = -1 if math.cos(start.tilt) < 0 else 1
        angles = {"yaw": start.yaw - dx * rate * reverse,
                  "tilt": start.tilt + dy * rate}
        return self._orbit(start, angles, anchor)


def _perspective(radius, nearest):
    return 1/max(radius*3.4, nearest/.75)


class Projection:
    """double 精度的物理坐标映射，上传时使用减去局部原点后的坐标。"""

    def __init__(self, pose, plot, bounds, *, scale=(1., 1., 1.), reference=None):
        self.pose = pose
        self.plot = QRectF(plot)
        self.basis = pose.basis()
        self.scale = np.asarray(scale, dtype=np.float64)
        self.bounds = np.asarray(bounds, dtype=np.float64)
        if self.scale.shape != (3,) or (self.scale <= 0).any() or not np.isfinite(self.scale).all():
            raise ValueError("grid3D.scale 需要三个正尺度")
        if self.bounds.shape != (2, 3) or not np.isfinite(self.bounds).all():
            raise ValueError("bounds 需要三维包围盒")
        self.origin = (self.bounds[0] + self.bounds[1]) * .5
        self.radius = np.linalg.norm((self.bounds[1] - self.bounds[0]) * self.scale) * .5 or 1.
        self.pivot = self.origin + np.asarray(pose.pivot, dtype=float)
        self.center = np.array([plot.center().x(), plot.center().y()])
        self.factor = min(plot.width(), plot.height()) * .44 * pose.zoom / self.radius
        nearest = np.dot((self.origin - self.pivot) * self.scale, self.basis[2]) + self.radius
        self.span = max(1.e-12, abs(nearest-self.radius) + self.radius * 1.05)
        self.p = 0 if pose.projection == "orthographic" else _perspective(self.radius, nearest)
        if reference is not None:
            self.origin = np.zeros(3)
            self.pivot = np.asarray(pose.pivot)
            self.center = np.asarray(reference[:2])
            self.factor = reference[2] * pose.zoom
            d0 = np.dot(self.pivot*self.scale, self.basis[2])
            if self.p:
                self.p = 1 / max(5.2, (1.92 - d0)/.75)

    def project(self, points):
        """末维返回逻辑像素 x、y 与线性深度 d。深度较大者在前。"""
        local = ((np.asarray(points, dtype=float) - self.pivot) * self.scale) @ self.basis.T
        result = local.copy()
        w = 1 - self.p * local[..., 2:]
        result[..., :2] = self.center + local[..., :2]*self.factor/np.where(w > 0, w, np.nan)
        return result

    def unproject(self, x, y, depth):
        x, y, d = np.broadcast_arrays(x, y, depth)
        q = (1. - d*self.p) / self.factor
        local = np.stack(((x-self.center[0])*q, (y-self.center[1])*q, d), axis=-1)
        return self.pivot + (local @ self.basis)/self.scale

    def zoom_anchor(self, pos, zoom, depth=0.):
        """变焦后把视线重新对到原来的平面交点。透视时平移距离随深度缩短。"""
        local = (np.asarray((pos.x(),pos.y())) - self.center)
        local *= (1.-self.p*depth)*(1.-self.pose.zoom/zoom)/self.factor
        return np.asarray(self.pose.pivot) + (local @ self.basis[:2])/self.scale

    def ray(self, pos):
        front = min(self.span, .75 / self.p) if self.p else self.span
        return self.unproject(pos.x(), pos.y(), front), self.unproject(pos.x(), pos.y(), -self.span)

    def matrix(self, size, local_origin):
        """标准裁剪空间的齐次矩阵，平台差异由 QRhi 的校正矩阵处理一次。"""
        basis = self.basis * self.scale
        xyz = np.column_stack((basis, basis @ (np.asarray(local_origin)-self.pivot)))
        w = np.asarray((0., 0., 0., 1.)) - xyz[2]*self.p
        width, height = max(1., size.width()), max(1., size.height())
        x = (2*self.center[0]/width-1)*w + 2*self.factor/width*xyz[0]
        y = (1-2*self.center[1]/height)*w - 2*self.factor/height*xyz[1]
        z = -xyz[2]/self.span if not self.p else .75*w - .28*np.array((0., 0., 0., 1.))
        return np.asarray((x, y, z, w))


class Gesture:
    """按下时固定轨道方向与投影，后续只使用总位移。"""

    def __init__(self, start, pos, mode="rotate", projection=None, pointer=None, *, anchor=None):
        self.pose = start
        self.pos = QPointF(pos)
        self.mode = mode
        self.projection = projection
        self.pointer = pointer
        self.anchor = anchor
        self.dragged = False

    def drag(self, camera, pos):
        delta = pos - self.pos
        dx, dy = delta.x(), delta.y()
        if not self.dragged and math.hypot(dx, dy) < 4:
            return False
        self.dragged = True
        if self.mode == "pan":
            q = self.projection
            move = (np.array((-dx, -dy, 0.)) @ q.basis) / (q.factor * q.scale)
            return camera.set_camera({"pivot": np.asarray(self.pose.pivot) + move})
        if self.mode == "zoom":
            return camera.set_camera({"zoom": zoom_limit(self.pose.zoom*math.exp(
                max(-20., min(20., -.009*dy))))})
        if dx==0 and dy==0:
            return camera.set_camera(asdict(self.pose))
        return camera.rotate(self.pose, dx, dy, anchor=self.anchor)

    def cancel(self, camera):
        return camera.set_camera(asdict(self.pose))
