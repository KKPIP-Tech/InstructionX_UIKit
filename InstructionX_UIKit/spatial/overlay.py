# -*- coding: utf-8 -*-
"""同帧路径、观测位置和数据时效标注。只接收调用方的世界坐标。"""

from itertools import groupby
from math import hypot

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPolygonF

from .._draw import array_polygon
from .._instruments.drawing import disc, ink, label, pen


def projected(cam, pts):
    a = (np.asarray(pts, float) - cam.center) @ np.asarray(cam.basis[:2]).T
    a *= (cam.scale, -cam.scale)
    a += (cam.width/2, cam.height/2)
    return array_polygon(a[:, 0], a[:, 1])


def _line(p, cam, points, kind):
    if len(points) < 2:
        return
    role = {"actual": "instrument.actual", "planned": "instrument.draft",
            "simulation": "instrument.selected"}[kind]
    p.setPen(pen(role, 2, dashed=kind == "planned"))
    p.setBrush(Qt.NoBrush)
    poly = projected(cam, points)
    if getattr(p, "_instrument_canvas", False):
        path = QPainterPath()
        path.addPolygon(poly)
        p.flush()
        if kind == "planned":
            p._dashed(path)
        else:
            p.ctx.beginPath()
            p.ctx.addPath(path)
            p._stroke()
    else:
        p.drawPolyline(poly)


def parts(view, p, frame):
    for part in frame.parts:
        entity = part.entity
        center = part.transform[:3, 3]
        selected = entity.entity_id == frame.selected
        if part.missing or selected and part.mesh:
            # 明确显示缺失资产的空间范围，禁止使用占位盒做精确测量。
            lo, hi = part.bounds
            p.setPen(pen("instrument.selected" if selected else "instrument.uncovered", 1.4, dashed=True))
            for axis in range(3):
                for i in (0, 1):
                    for j in (0, 1):
                        a = np.array(lo)
                        for k, upper in zip(((axis+1)%3, (axis+2)%3), (i, j)):
                            if upper:
                                a[k] = hi[k]
                        b = a.copy()
                        b[axis] = hi[axis]
                        p.drawLine(QPointF(*frame.camera.project(a)), QPointF(*frame.camera.project(b)))
        sensor = entity.sensor
        if sensor and view.layer_visible("sensors"):
            state = view._states.get(sensor.channel)
            if state and state.current:
                m = part.transform @ sensor.offset.matrix()
                start = m[:3, 3]
                angle = np.linspace(-sensor.aperture*.5, sensor.aperture*.5, 64)
                arc = np.column_stack((np.cos(angle), np.sin(angle))) * sensor.distance
                polygon = projected(frame.camera, np.vstack((start, arc @ m[:3, :2].T + start)))
                p.setBrush(ink("instrument.actual", .12))
                p.setPen(pen("instrument.actual", 1., opacity=.7))
                p.drawPolygon(polygon)
        if (entity.label or selected) and view.layer_visible("labels"):
            x, y = frame.camera.project(view.selection.point if selected else center)
            box = QRectF(max(0, min(x+20, frame.camera.width-150)), max(0, min(y-52, frame.camera.height-28)), 144, 26)
            if selected:
                p.setPen(pen("instrument.selected", 1.6))
                start = QPointF(x, y)
                direction = box.center()-start
                length = hypot(direction.x(), direction.y())
                if length > 8:
                    p.drawLine(start+direction*(8/length), box.center())
            p.setBrush(ink("bg.base", .92))
            p.setPen(pen("instrument.selected", 1.))
            p.drawRoundedRect(box, 5, 5)
            label(p, box.adjusted(4, 0, -4, 0), entity.label or entity.entity_id, "text.primary", "sm")


def _intent(view, p, camera):
    state = view.intent_state
    if view.draft is not None and view._grant is not None:
        m = view.draft.matrix()
        a = m[:3, 3]
        p.setPen(pen("instrument.draft", 2, dashed=True))
        shape = view._grant.footprint
        if shape:
            pts = np.asarray(shape) @ m[:3, :2].T + a
            p.setBrush(ink("instrument.draft", .18))
            p.drawPolygon(projected(camera, pts))
        center = QPointF(*camera.project(a))
        p.setBrush(ink("instrument.draft"))
        p.drawEllipse(disc(center, 5))
        tip = QPointF(*camera.project(a+m[:3, 0]))-center
        tip /= max(hypot(tip.x(), tip.y()), 1.e-6)
        side = QPointF(-tip.y(), tip.x())
        p.setPen(pen("instrument.draft", 2))
        p.drawLine(center, center+tip*34)
        p.drawPolyline(QPolygonF([center+tip*26+side*5, center+tip*34, center+tip*26-side*5]))
    if view._resync:
        text = view._text("resync")
    elif state.phase == "idle" or state.phase == "ready" and view._tool != "target":
        return
    else:
        text = " · ".join(filter(None, (view._text(state.phase), state.reason)))
    w = min(camera.width-24, 410)
    if w > 0:
        box = QRectF((camera.width-w)/2, camera.height-51, w, 28)
        p.setPen(Qt.NoPen)
        p.setBrush(ink("bg.base", .94))
        p.drawRoundedRect(box, 6, 6)
        label(p, box.adjusted(6, 0, -6, 0), text, "danger" if view._resync else "text.primary", "sm")


def telemetry(view, p, frame):
    parts(view, p, frame)
    camera = frame.camera
    if view.layer_visible("actual"):
        for _, group in groupby(view._history, key=lambda row: row[0]):
            _line(p, camera, [k[2] for k in group], "actual")
    for route in view._routes:
        if view.layer_visible(route.kind):
            _line(p, camera, route.xyz, route.kind)
    if view.pose is not None and view.layer_visible("pose"):
        pose = view.pose
        center = QPointF(*camera.project(pose.translation))
        axis = pose.matrix()[:3, 0]
        tip = QPointF(*camera.project(pose.translation+axis))-center
        tip = tip / max(hypot(tip.x(), tip.y()), 1.e-6)
        side = QPointF(-tip.y(), tip.x())
        current = view._states["pose"].current
        role = "instrument.actual" if current else "instrument.uncovered"
        p.setPen(pen(role, 2))
        p.setBrush(ink("instrument.scope", .85))
        p.drawEllipse(disc(center, 11))
        p.setBrush(ink(role))
        p.drawPolygon(QPolygonF([center+tip*7, center-tip*4+side*4, center-tip*4-side*4]))
    _intent(view, p, camera)
    status = view._status_key()
    if not view.runtime_policy.show_status or not (view._states or status or view._loop_revision is not None):
        return
    states = view._states
    stale = bool(status)
    labels = [view._text(status or view.runtime_policy.mode)]
    if not status and view._loop_revision is not None:
        labels.append(view._text("loop", revision=view._loop_revision))
    if status:
        details = view._status_details()
        if details and details[0] != labels[0]:
            labels.append(details[0])
    for state in states.values():
        if state.channel == "parts" and state.sample_ns == states["pose"].sample_ns:
            continue
        if state.sample_ns is not None and state.age_ns is not None:
            labels.append(view._text(state.channel+"Age", value=str(max(0, round(state.age_ns/1.e6)))))
    w = min(camera.width-(96 if view.layer_visible("axes") else 24), 620 if status else 370)
    if w <= 0:
        return
    box = QRectF(min((camera.width-w)/2, camera.width-w-76) if view.layer_visible("axes")
                 else (camera.width-w)/2, 14, w, 28)
    p.setPen(Qt.NoPen)
    p.setBrush(ink("danger.subtle" if stale else "bg.base", .94))
    p.drawRoundedRect(box, 6, 6)
    label(p, box.adjusted(6, 0, -6, 0), "   ·   ".join(labels),
          "danger" if stale else "text.primary", "sm")
