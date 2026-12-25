# -*- coding: utf-8 -*-
"""曲面顶部工具、分区面板、相机坐标与剖面。两种后端共享交互矩形。"""

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF

from ._render.controls import box
from ._render.mesh_geometry import apply
from ._render.sections import rotation
from ._render.view_cube import draw_cube
from ._render.view import clipped, ink, label, pen
from ._wave_scene import line

LEFT = Qt.AlignLeft | Qt.AlignVCenter
RIGHT = Qt.AlignRight | Qt.AlignVCenter


class MeshSceneUI:
    def _has_layer(self):
        return self._layer_tool is not None and self._layer_tool.visible

    def _region(self):
        if not self._controls:
            return QRectF(self.rect())
        width = self.width()
        side = min(380, max(256, width*.278)) if width >= 740 else 0.
        top = min(54., self.height()*.22)
        return QRectF(0, top, max(1., width-side), max(1., self.height()-top))

    def _paint(self, p):
        from ._render.mesh_reference import reference
        p.fillRect(QRectF(self.rect()), ink("medical.mesh"))
        scene = self._layer()
        if scene is not None:
            with clipped(p, scene.region):
                pix = reference(scene, self.devicePixelRatioF())
                if pix is None:
                    label(p, scene.region.adjusted(8, 8, -8, -8), self._text("meshLimit"), "medical.amber")
                    if not self._limited:
                        self._limited = True
                        self.resource_limited.emit("mesh.software")
                else:
                    self._limited = False
                    p.drawImage(QRectF(self.rect()), pix)
        self._overlay(p)

    def _overlay(self, p):
        self._buttons.clear()
        self._tracks.clear()
        r = self._region()
        layer = self._layer_tool if self._has_layer() else None
        if not self._feed.display:
            p.fillRect(r, ink("medical.mesh"))
            label(p, r, self._text("meshMissing"), "medical.caption")
        else:
            with clipped(p, r):
                if self._clip is not None:
                    self._guide(p)
                if layer:
                    layer._paint(p, r)
                else:
                    self._selection(p)
                    if self._controls:
                        self._captions(p, r)
                if self._controls and self._active_key is not None:
                    self._material_tag(p, r)
        if not self._controls:
            return
        full = self.width() > r.width()
        bar = QRectF(0, 0, r.width(), r.top())
        p.fillRect(bar, ink("bg.base"))
        if layer:
            layer._header(p, bar, full)
        else:
            self._bar(p, bar, full)
        if full or self._side:
            left = r.width() if full else max(0., self.width()-264.)
            panel = QRectF(left, 0. if full else r.top(), self.width()-left,
                           self.height() if full else r.height())
            p.fillRect(panel, ink("bg.base"))
            p.setPen(pen("border.strong", 1.))
            line(p, left, panel.top(), left, panel.bottom())
            with clipped(p, panel):
                if layer:
                    layer._inspector(p, panel)
                else:
                    self._panel(p, panel)

    def _bar(self, p, bar, full):
        w = bar.width()
        y = bar.center().y()-15
        span = min(116, max(44., (w-(220 if full else 146))/3))
        left = 12. if w >= 400 else 4.
        box(p, QRectF(left, y, span*3, 30), "bg.muted")
        for i, (key, text) in enumerate((("solid", "meshSolid"), ("wire", "meshWire"), ("points", "meshPoints"))):
            self._button(p, QRectF(left+i*span+1, y+1, span-2, 28), key, self._text(text),
                         self._style == key, compact=True)
        x = left+3*span+(16 if full else 6)
        end = w-10 if full else w-66
        if end-x >= 184:
            step = min(90., (end-x)/3)
            for key in ("rotate", "pan", "cut"):
                self._button(p, QRectF(x, y, step-5, 30), key,
                             self._text(key if key != "cut" else "meshCut"), key == self._tool, solid=True)
                x += step
            if end-x >= 74:
                label(p, QRectF(x, y, end-x, 30), self._text("magnification", percent=round(self._zoom*100)),
                      "primary", "sm", weight="semibold")
        else:
            value = self._text(self._tool if self._tool != "cut" else "meshCut")
            self._button(p, QRectF(x, y, end-x, 30), "tool", value, arrow=True)
        if not full:
            self._button(p, QRectF(w-60, y, 54, 30), "panel", self._text("openTools"), self._side)

    def _track(self, p, rect, key, value, text):
        self._buttons[key] = rect, text
        self._tracks[key] = rect
        y = rect.center().y()
        cx = rect.left()+value*rect.width()
        p.setPen(pen("border.strong", 3))
        line(p, rect.left(), y, rect.right(), y)
        p.setPen(pen("primary", 3))
        line(p, rect.left(), y, cx, y)
        p.setBrush(ink("bg.base"))
        p.setPen(pen("primary", 2 if self._focus == key else 1.4))
        p.drawEllipse(QRectF(cx-5, y-5, 10, 10))
        p.setBrush(Qt.NoBrush)

    def _axis(self):
        return 0 if self._clip is None else int(np.argmax(np.abs(self._clip[:3])))

    def _fraction(self):
        if self._clip is None:
            return .5
        distance = -self._clip[3]-self._center @ self._clip[:3]
        return float(np.clip(.5+.5*distance/self._extent, 0., 1.))

    def _panel(self, p, r):
        x, w = r.left()+12, r.width()-24
        y = r.top()+10
        label(p, QRectF(x, y, w-86, 30), self._text("meshLayers"), "medical.ink",
              "title.sm", weight="bold", align=LEFT)
        self._button(p, QRectF(x+w-84, y, 84, 30), "reset", self._text("meshReset"))
        y += 44
        states = self.partition_states()
        count = len(states)
        room = r.bottom()-y
        rows = max(1, int((room-90)//94))
        if self._clip and room > 244:
            rows = max(1, int((room-164)//94))
        scroll = min(max(0, count-rows), self._scroll)
        for i, key in enumerate(list(states)[scroll:scroll+rows], scroll+1):
            self._row(p, x, y, w, i, key, states[key])
            y += 94
        if count > rows:
            label(p, QRectF(x, y, w, 20), f"{scroll+1} – {scroll+rows} / {count}", "medical.muted", "xs")
            y += 24
        self._button(p, QRectF(x, y, w*.64-4, 28), "clip", self._text("meshSection"), self._clip is not None)
        self._button(p, QRectF(x+w*.64+2, y, w*.36-2, 28), "freeze",
                     self._text("latest" if self._feed.frozen is not None else "freeze"))
        y += 34
        if self._clip:
            name = self._text("meshAxis"+"XYZ"[self._axis()])
            self._button(p, QRectF(x, y, w*.42, 26), "axis", self._text("meshDirection")+"  "+name)
            self._button(p, QRectF(x+w*.44, y, w*.56, 26), "guide", self._text("meshGuide"), self._show_only)
            y += 32
            self._track(p, QRectF(x+6, y, w-85, 26), "plane", self._fraction(), self._text("meshOffset"))
            label(p, QRectF(x+w-70, y, 68, 26), f"{-self._clip[3]:+.2f}", "medical.ink", "sm", align=RIGHT)
            y += 30
        if count and r.bottom()-y >= 32:
            items = list(states)
            if any(v["state"] in ("pending", "expired") for v in states.values()):
                msg = "meshStale"
            elif count > 1:
                msg = "meshPair" if all(self.can_measure_between(items[0], j) for j in items[1:]) else "meshNoPair"
            else:
                m = self._need(items[0]).mesh
                msg = None if m.unit and m.calibration else "meshScene"
            rect = QRectF(x, r.bottom()-40, w, 30)
            box(p, rect, "bg.muted")
            label(p, rect, self._text(msg) if msg else m.unit, "medical.muted", "sm")

    def _row(self, p, x, y, w, i, key, state):
        mesh = self._need(key).mesh
        selected = self._active_key == key
        name = self._labels.get(key, key or self._text("meshLayer", index=i))
        box(p, QRectF(x, y, w, 86), "primary.subtle" if selected else "bg.muted",
            "primary" if selected else "border.strong", 6)
        self._buttons["visible."+key] = QRectF(x, y, 36, 36), name
        self._buttons["select."+key] = QRectF(x+36, y, w-36, 54), name
        box(p, QRectF(x+12, y+11, 14, 14), "primary" if self._visible[key] else "bg.base",
            "primary" if self._visible[key] else "border.strong", 2)
        if self._visible[key]:
            p.setPen(pen("bg.base", 1.8))
            line(p, x+15, y+17, x+18, y+21)
            line(p, x+18, y+21, x+23, y+14)
        cloud = mesh.faces is None or not len(mesh.faces)
        length = len(mesh.vertices) if cloud else len(mesh.faces)
        count = self._text("meshPointCount" if cloud else "meshFaces", count=f"{length:,}")
        label(p, QRectF(x+34, y+4, w-144, 28), name, "medical.ink", "md", align=LEFT, weight="semibold")
        label(p, QRectF(x+w-114, y+4, 102, 28), count, "medical.muted", "sm", align=RIGHT)
        if state["state"] != "ready":
            desc = "mesh"+state["state"].title()
        elif not self._visible[key]:
            desc = "meshHidden"
        elif key in self._plain:
            desc = "meshPlain"
        elif key in self._images or mesh.materials.get("appearance"):
            desc = "meshMaterial" if self._material_info(key)["texture"] else "meshCoat"
        elif mesh.materials.get("issues"):
            desc = "meshNoTexture"
        elif mesh.colors is not None:
            desc = "meshColors"
        elif mesh.materials.get("libraries"):
            desc = "meshNoTexture"
        else:
            desc = "meshNoColor"
        version = self._text("meshVersion", revision=mesh.ref.revision)
        if state["latest"] != mesh.ref:
            version += " / "+self._text("meshLatest", revision=state["latest"].revision)
        label(p, QRectF(x+12, y+30, w*.46, 22), version, "primary", "sm", align=LEFT)
        role = "medical.teal" if state["state"] == "updated" else "medical.muted"
        label(p, QRectF(x+w*.51, y+30, w*.49-10, 22), self._text(desc), role, "sm", align=RIGHT)
        alpha = self._alpha[key]
        self._track(p, QRectF(x+16, y+54, w-82, 25), "alpha."+key, alpha, self._text("meshOpacity", name=name))
        label(p, QRectF(x+w-58, y+54, 46, 25), f"{round(alpha*100)}%", "medical.ink", "sm", align=RIGHT)

    def _material_tag(self, p, r):
        key = self._active_key
        info = self._material_info(key)
        if self._style == "points" or not self._visible[key]:
            return
        if not info["materials"] and not info["material_issues"]:
            return
        enabled = info["materials_visible"]
        width = min(138., r.width()*.45)
        row = QRectF(r.right()-width-10, r.top()+10, width, 28)
        if info["materials"]:
            text = "meshPartMaterial" if info["material_issues"] else "meshCoat"
            self._button(p, row, "materials", self._text(text if enabled else "meshPlain"),
                         enabled, dark=True)
        else:
            box(p, row, "medical.scope")
            status = "meshDenied" if "blocked" in info["material_issues"] else "meshNoTexture"
            label(p, row, self._text(status), "medical.amber", "sm")

    def _captions(self, p, r):
        label(p, QRectF(14, r.top()+8, r.width()*.5, 24),
              self._text("frozen" if self._feed.frozen is not None else "meshView"),
              "medical.caption", "sm", align=LEFT)
        if any(any(shift) for shift in self._offsets.values()):
            for top, key in ((r.top()+8, "meshSeparate"), (r.bottom()-32, "meshHint")):
                label(p, QRectF(r.width()*.42, top, r.width()*.58-14, 24), self._text(key),
                      "medical.caption", "sm", align=RIGHT)
        draw_cube(p, r, rotation(self._angles), self._text)

    def _selection(self, p):
        if not self._picked:
            return
        hit = self._picked
        pt = self.project(hit["partition"], hit["local"])
        if pt is None:
            return
        p.setPen(pen("medical.bright", 1.8))
        p.setBrush(ink("medical.check"))
        p.drawEllipse(QRectF(pt.x()-5, pt.y()-5, 10, 10))
        caption = (self._text("meshPicked", index=hit["face"]) if hit["face"] is not None else
                   self._text("meshVertex", index=hit["vertex"]))
        r = QRectF(pt.x()+8, pt.y()-30, 110, 26)
        box(p, r, "medical.bar", "medical.mint")
        label(p, r, caption, "medical.mint", "sm")

    def _guide(self, p):
        normal = np.array(self._clip[:3])
        center = self._center-normal*(self._clip[3]+normal @ self._center)
        u = np.cross(normal, np.eye(3)[np.argmin(np.abs(normal))])
        u /= np.linalg.norm(u)
        v = np.cross(normal, u)
        mat = self._view_matrix()

        def screen(point):
            x, y, _ = apply(mat, point)
            return QPointF((1+x)*self.width()*.5, (1-y)*self.height()*.5)

        pts = [screen(center+(i*u+j*v)*self._extent*.56)
               for i, j in ((-1,-1), (1,-1), (1,1), (-1,1))]
        p.setPen(pen("medical.mint", 1.2))
        p.setBrush(ink("medical.mint", .14))
        p.drawPolygon(QPolygonF(pts))
        p.setBrush(ink("medical.mint"))
        for pt in pts:
            p.drawRect(QRectF(pt.x()-2.5, pt.y()-2.5, 5, 5))
        p.setBrush(Qt.NoBrush)
        p.setPen(pen("medical.bright", 1., dashed=True))
        p.drawLine(screen(center-u*self._extent*.56), screen(center+u*self._extent*.56))
