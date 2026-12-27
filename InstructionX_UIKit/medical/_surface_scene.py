# -*- coding: utf-8 -*-
"""三维测量的锚点、路径标注、响应式工具栏与读数侧栏。"""

from math import log10, floor

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF

from ._render.controls import box
from ._render.sections import rotation
from ._render.view import ink, label, pen
from ._render.view_cube import draw_cube
from ._surface_geometry import position
from ._surface_marks import COUNTS
from .._instruments.drawing import disc
from ._wave_scene import line


_LEFT = Qt.AlignLeft | Qt.AlignVCenter
_RIGHT = Qt.AlignRight | Qt.AlignVCenter
_REASON = {
    "surface.pending":"markPending", "surface.disconnected":"surfaceGap", "surface.no_section":"surfaceNoCut",
    "surface.plane":"surfaceInvalid", "surface.zero":"surfaceInvalid", "surface.faces":"surfaceFaceOnly",
    "surface.registration":"meshNoPair", "surface.readonly":"surfaceReadOnly",
    "surface.capacity":"surfaceLimit", "surface.limit":"surfaceLimit", "timeout":"surfaceLimit",
    "surface.stale":"meshStale",
}


class SurfaceScene:
    _names = {"distance":"surfaceDistance", "path":"surfacePath", "angle":"markAngle",
              "section":"meshPlane", "point":"markPoint"}

    def _letter(self, i):
        return self.parent()._text(("surfaceTagA", "surfaceTagB", "surfaceTagC")[i])

    def _reason(self, reason):
        return self.parent()._text(_REASON.get(reason, "surfaceLost"))

    def _value(self, read, key="value"):
        text = self.parent()._text
        value = read.get(key)
        if value is None:
            return text("surfaceNeutral")
        if read["mode"] == "angle":
            return text("surfaceAngle", value=f"{value:.2f}")
        if read["mode"] == "point":
            return self._xyz(value)
        return text("surfaceValue", value=f"{value:.2f}", unit=read["unit"] or text("meshScene"))

    def _xyz(self, xyz):
        return self.parent()._text("surfaceAxes", x=f"{xyz[0]:.2f}", y=f"{xyz[1]:.2f}", z=f"{xyz[2]:.2f}")

    def _header(self, p, r, full):
        v = self.parent()
        text = v._text
        y = r.center().y()-15.
        left, right = 12., r.width()-12.
        if not full:
            right -= 72.
            v._button(p, QRectF(right, y, 72, 30), "panel", text("surfaceInfo"), v._side)
            right -= 6.
        choices = self.modes()
        if right-left >= 510:
            width = min(84., (right-left-246)/len(choices))
            for mode in choices:
                v._button(p, QRectF(left, y, width, 30), "surface."+mode, text(self._names[mode]),
                          self._mode == mode, compact=True)
                left += width
            left += 8.
        else:
            width = min(126., max(66., right-left-152.))
            v._button(p, QRectF(left, y, width, 30), "surface.mode", text(self._names[self._mode]), arrow=True)
            left += width+6.
        if self._editable():
            for key, message, width in (("cancel", "surfaceNew", 78), ("undo", "markUndo", 56)):
                if right-left >= width:
                    right -= width
                    v._button(p, QRectF(right, y, width, 30), "surface."+key, text(message))
                    right -= 6.
        if right-left >= 76:
            v._button(p, QRectF(left, y, min(106., right-left), 30), "surface.compare",
                      text("surfaceCompare"), self._compare)

    def _heads(self):
        view = self.parent()
        return {part.mesh.partition: part for part in view._layer().parts if part.opacity > 0}

    def _visible_points(self, item, heads):
        view = self.parent()
        local = self._locations.get(item.key, ())
        points = []
        for i, (a, xyz) in enumerate(zip(item.anchors, local)):
            part = heads.get(a["partition"])
            if part is None or part.clip and np.dot(part.clip[:3], xyz)+part.clip[3] < 0:
                return ()
            drag = self._drag
            if drag and drag.key == item.key and drag.index == i and drag.hit:
                hit = drag.hit
                q = view.project(hit["partition"], hit["local"])
                if q is None:
                    return ()
                points.append(q)
            else:
                points.append(QPointF(*part.project(xyz, view.width(), view.height())[:2]))
        return points

    def _handles(self):
        heads = self._heads()
        for item in self._records.values():
            for i, pt in enumerate(self._visible_points(item, heads)):
                yield item.key, i, pt

    def _node(self, p, r, pt, tag, active):
        if not r.adjusted(-10, -10, 10, 10).contains(pt):
            return
        p.setPen(pen("medical.scope", 2.4))
        p.setBrush(ink("medical.cyan" if active else "medical.caption"))
        p.drawEllipse(disc(pt, 5. if active else 3.))
        p.setBrush(Qt.NoBrush)
        if not active:
            return
        pos = pt+QPointF(0., -32. if pt.y()-r.y() > 58. else 32.)
        p.setPen(pen("medical.grid", 1.2))
        p.drawLine(pt+QPointF(0., -5. if pos.y() < pt.y() else 5.), pos)
        p.setBrush(ink("medical.bright"))
        p.drawEllipse(disc(pos, 11.))
        p.setBrush(Qt.NoBrush)
        label(p, QRectF(pos.x()-11, pos.y()-11, 22, 22), tag, "medical.scope", "sm", weight="bold")

    def _stroke(self, p, points, role, *, dashed=False, active=True):
        poly = QPolygonF(points)
        p.setPen(pen("medical.image", 4.5 if active else 2.5, opacity=.88))
        p.drawPolyline(poly)
        p.setPen(pen(role, 2.4 if active else 1.2, dashed=dashed))
        if dashed:
            for a, b in zip(points, points[1:]):
                p.drawLine(a, b)
        else:
            p.drawPolyline(poly)

    def _tag(self, p, r, pt, value, role, offset):
        size = min(max(84., label(p, QRectF(), value, role, "sm", weight="bold")+24.), r.width()-16.)
        if size < 64. or not r.contains(pt):
            return
        x = min(max(r.left()+8, pt.x()-size*.5), r.right()-size-8.)
        y = min(max(r.y()+34, pt.y()+offset-13), r.bottom()-38)
        target = QRectF(x, y, size, 26)
        p.setPen(pen("medical.grid", 2.6))
        p.drawLine(pt, target.center())
        p.setPen(pen(role, 1.))
        p.drawLine(pt, target.center())
        box(p, target, "medical.bar", role)
        label(p, target.adjusted(4, 0, -4, 0), value, role, "sm", weight="bold")

    def _detail(self, p, r, part, pts, read):
        view = self.parent()
        mode = read["mode"]
        if mode == "path" and read.get("path") is not None:
            path = part.project(read["path"], view.width(), view.height())
            points = [QPointF(x, y) for x, y in path[:, :2]]
            self._stroke(p, points, "medical.amber")
            n = len(points)
            for pt in points[1:-1:max(1, n//5)][:5]:
                p.setBrush(ink("medical.amber"))
                p.setPen(pen("medical.scope", 1.))
                p.drawEllipse(disc(pt, 3.))
            p.setBrush(Qt.NoBrush)
            self._tag(p, r, points[n//2] if n > 2 else (pts[0]+pts[1])*.5,
                      self._value(read), "medical.amber", 42)
        elif mode == "section" and read.get("segments") is not None:
            points = part.project(read["segments"], view.width(), view.height())
            p.setPen(pen("medical.amber", 2.))
            for a, b in points:
                line(p, a[0], a[1], b[0], b[1])
        elif mode == "angle" and read.get("value") is not None:
            self._tag(p, r, pts[1], self._value(read), "medical.cyan", 42)
        if mode in ("distance", "path") and read.get("direct") is not None and (
                mode == "distance" or self._compare):
            self._tag(p, r, (pts[0]+pts[1])*.5, self._value(read, "direct"), "medical.mint", -46)

    def _drawing(self, p, r, item, heads):
        pts = self._visible_points(item, heads)
        if not pts:
            return
        active = item.key == self._selected
        mode = item.kind[8:]
        if len(pts) > 1 and (mode != "path" or self._compare or self._drag):
            self._stroke(p, pts, "medical.mint" if active else "medical.caption",
                         dashed=mode in ("path", "section"), active=active)
        reading = self._drag.preview if self._drag else self._reading
        if active and reading:
            self._detail(p, r, heads[item.anchors[0]["partition"]], pts, reading)
        for i, pt in enumerate(pts):
            self._node(p, r, pt, self._letter(i), active)

    def _scale(self, p, r):
        read, v = self._reading, self.parent()
        if not read or not read.get("unit") or r.width() < 410:
            return
        scale = np.linalg.norm(v._view_matrix()[0, :3])*v.width()*.5
        raw = 78./scale
        power = 10.**floor(log10(raw))
        step = max(f*power for f in (1., 2., 5.) if f*power <= raw)
        length = step*scale
        x, y = r.left()+132, r.bottom()-18
        p.setPen(pen("medical.bright", 1.))
        line(p, x, y, x+length, y)
        for i in range(11):
            z = x+i*length*.1
            line(p, z, y, z, y-(8 if i%5 == 0 else 4))
        label(p, QRectF(x-18, y-31, length+36, 20),
              v._text("surfaceValue", value=f"{step:g}", unit=read["unit"]), "medical.bright", "xs")

    def _paint(self, p, r):
        view = self.parent()
        heads = self._heads()
        for key, item in self._records.items():
            if key != self._selected:
                self._drawing(p, r, item, heads)
        if self._selected:
            self._drawing(p, r, self._records[self._selected], heads)
        for i, anchor in enumerate(self._pending):
            k = anchor["partition"]
            if k in heads:
                self._node(p, r, view.project(k, position(heads[k].mesh, anchor)), self._letter(i), True)
        if self._cursor is not None:
            x, y = self._cursor.toTuple()
            p.setPen(pen("medical.amber", 1.6))
            line(p, x-9, y, x+9, y)
            line(p, x, y-9, x, y+9)
        if not view._controls:
            return
        draw_cube(p, r, rotation(view._angles), view._text)
        self._scale(p, r)
        if r.width() < 192:
            return
        text = view._text
        top = view._labels.get(view._active_key, "") or text("meshView")
        if view._feed.frozen is not None:
            top = text("frozen")
        label(p, QRectF(14, r.top()+6, r.width()*.36, 24), top, "medical.caption", "sm", align=_LEFT)
        hint = text("surfaceReadOnly") if not self._editable() else text(
            "surfaceWait", index=len(self._pending)+1) if self._pending or not self._selected else text("surfaceGuide")
        label(p, QRectF(r.width()*.38, r.y()+6, r.width()*.62-14, 24), hint,
              "medical.caption", "sm", align=_RIGHT)
        cause = self._message or (self._reading or {}).get("reason")
        if cause or r.width() > 370:
            note = self._reason(cause) if cause else text("surfaceHint" if self._mode == "path" else "surfaceLocal")
            left = 228 if self._reading and self._reading.get("unit") and r.width() >= 410 else 124
            label(p, QRectF(left, r.bottom()-32, r.width()-left-14, 24), note,
                  "medical.amber" if cause else "medical.caption", "sm", align=_RIGHT)

    def _inspector(self, p, r):
        v = self.parent()
        text = v._text
        read = (self._drag and self._drag.preview) or self._reading or {}
        mode = read.get("mode", self._mode)
        x, y, width = r.x()+14, r.y(), r.width()-28
        small = r.height() < 455
        height = 28 if small else 38
        label(p, QRectF(x, y+9, width*.55, 28), text("surfaceInfo"),
              "medical.ink", "lg", align=_LEFT, weight="bold")
        known = bool(read.get("unit"))
        if read and "unit" in read:
            badge = QRectF(x+width*.56, y+10, width*.44, 24)
            box(p, badge, "success.subtle" if known else "bg.muted")
            label(p, badge, text("surfaceCal" if known else "meshScene"),
                  "medical.teal" if known else "medical.muted", "sm", weight="medium")
        y += 48
        p.setPen(pen("border"))
        line(p, r.left(), y, r.right(), y)
        if not read:
            hint = text("surfaceWait", index=len(self._pending)+1)
            if self._message:
                hint = self._reason(self._message)
            elif "path" not in self.modes() and v.partitions():
                hint = text("surfacePointOnly")
            elif not v.partitions():
                hint = text("meshMissing")
            label(p, QRectF(x, y+16, width, 30), hint, "medical.muted", "sm")
        else:
            count = COUNTS[mode]
            tags = " → ".join(self._letter(i) for i in range(count))
            label(p, QRectF(x, y+4, width*.52, 30), tags, "medical.ink", "lg", align=_LEFT, weight="bold")
            same = len(set(a["partition"] for a in read["anchors"])) == 1
            label(p, QRectF(x+width*.5, y+4, width*.5, 30),
                  text("surfaceSame" if same else "surfaceCross"), "medical.muted", "sm", align=_RIGHT)
            y += 38
            rows = [("value", self._names[mode], False)]
            if mode == "path":
                rows.append(("direct", "surfaceDirect", True))
            elif mode == "section":
                rows = [("value", "surfaceCut", False)]
            if mode != "point":
                for field, key, alternate in rows:
                    role = "medical.teal" if alternate else "warning.hover"
                    area = QRectF(x, y, width, height)
                    box(p, area, "success.subtle" if alternate else "warning.subtle")
                    p.setPen(pen(role, 2.2, dashed=alternate))
                    line(p, x+9, y+height*.5, x+24, y+height*.5)
                    label(p, QRectF(x+30, y, width*.44-28, height), text(key), role, "sm",
                          align=_LEFT, weight="semibold")
                    label(p, QRectF(x+width*.45, y, width*.55-9, height), self._value(read, field),
                          role, "md", align=_RIGHT, weight="bold")
                    y += height+6
            cause = self._message or read.get("reason")
            note = self._reason(cause) if cause else text("surfaceExact")
            if not cause:
                if mode == "path":
                    note = text("surfaceVertices", count=max(0, len(read["path"])-2))
                elif mode == "section":
                    note = text("surfaceCount", count=len(read["segments"]))
                elif mode == "point":
                    note = self._value(read)
            label(p, QRectF(x, y, width, 22), note, "warning.hover" if cause else "medical.muted",
                  "sm", align=_LEFT)
            y += 26
            if "local" in read:
                label(p, QRectF(x, y, width*.5, 24), text("surfaceXYZ"), "medical.ink", "sm",
                      align=_LEFT, weight="bold")
                label(p, QRectF(x+width*.4, y, width*.6, 24), text("surfaceLocal"),
                      "medical.muted", "sm", align=_RIGHT)
                y += 26
                for i, (a, xyz) in enumerate(zip(read["anchors"], read["local"])):
                    if y+22 > r.bottom()-48:
                        break
                    box(p, QRectF(x, y+1, 20, 20), "primary.subtle", radius=10)
                    label(p, QRectF(x, y, 20, 22), self._letter(i), "primary", "sm", weight="bold")
                    label(p, QRectF(x+30, y, width-30, 22), self._xyz(xyz), "medical.ink", "sm", align=_LEFT)
                    y += 22
                    if not small or r.bottom()-y > (count-i-1)*40+74:
                        which = text("meshPicked", index=a["face"]) if "face" in a else text(
                            "meshVertex", index=a["vertex"])
                        label(p, QRectF(x+30, y, width-30, 18), which, "medical.muted", "xs", align=_LEFT)
                        y += 21
                y += 8
                first = read["anchors"][0]
                model = v._need(first["partition"]).mesh
                name = v._labels.get(first["partition"], model.ref.key)
                desc = text("surfaceSource", name=name, revision=model.ref.revision)
                tags = [("surfaceVersion", desc), ("surfaceBind", text(
                    "surfaceTriangle" if "face" in first else "meshPoints"))]
                if read["calibration"]:
                    tags.append(("markCal", read["calibration"]))
                for key, value in tags:
                    if y+22 > r.bottom()-48:
                        break
                    label(p, QRectF(x, y, width*.39, 22), text(key), "medical.muted", "sm", align=_LEFT)
                    label(p, QRectF(x+width*.4, y, width*.6, 22), value, "medical.ink", "sm",
                          align=_RIGHT, weight="medium")
                    y += 24
        if self._records and r.height() > 150:
            y = r.bottom()-40
            index = list(self._records).index(self._selected)+1 if self._selected else 0
            label(p, QRectF(x, y, 48, 28), text("surfaceStep", index=index, count=len(self._records)),
                  "medical.muted", "xs", align=_LEFT)
            actions = [("prev", "prev"), ("next", "next")]
            if self._editable():
                actions.append(("remove", "markRemove"))
            cell = (width-48)/len(actions)
            for i, (key, msg) in enumerate(actions):
                v._button(p, QRectF(x+48+i*cell, y, cell-4, 28), "surface."+key, text(msg))
