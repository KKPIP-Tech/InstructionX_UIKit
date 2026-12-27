# -*- coding: utf-8 -*-
"""牙位图中的分区选择、编号、侧栏及窄屏半颌排版。"""

from PySide6.QtCore import QRectF, Qt

from ._render.controls import box
from ._render.view import clipped, ink, label, pen
from ._teeth import SETS, quadrant, is_primary, surfaces
from ._tooth_draw import tooth_face, tooth_body
from ._wave_scene import line


_LEFT = Qt.AlignLeft | Qt.AlignVCenter
_RIGHT = Qt.AlignRight | Qt.AlignVCenter
_FACE = dict(M="Near", D="Far", F="Labial", B="Buccal", P="Palatal", L="Lingual", O="Occlusal", I="Incisal")
_TONES = dict(marked="danger", restored="success", implant="primary", fragment="warning.hover",
              missing="warning.hover", unerupted="medical.muted", unknown="medical.muted")


class ToothScene:
    def _names(self, item):
        t = self._text
        q = quadrant(item.fdi)
        title = item.label or t("toothTitle", arch=t("toothUpper" if q in (1, 2) else "toothLower"),
                                side=t("toothRight" if q in (1, 4) else "toothLeft"),
                                kind=t("toothBaby" if is_primary(item.fdi) else "toothAdult"))
        name = t("toothSource", system=item.system, code=item.code)
        chosen = [t("toothPair", code=key, label=t("tooth"+_FACE[key]))
                  for key in surfaces(item.fdi) if key in self._selected.get(item.fdi, ())]
        return title, name, t("toothJoint").join(chosen) or t("toothNone")

    def _access(self):
        self.setAccessibleName(self._text("toothGrid"))
        data = []
        for key in self._selected or self._data:
            item = self._data[key]
            title, name, chosen = self._names(item)
            state = self._text("tooth"+item.state.title())
            data.append(self._text("toothChoice", title=title, id=name, state=state, faces=chosen))
        self.setAccessibleDescription(self._text("toothJoint").join(data) or self._text("toothEmpty"))

    def _panel_rect(self):
        if self.width() < 782:
            if not self._drawer:
                return QRectF()
            w = min(self.width(), 256)
        else:
            w = min(max(238, self.width()*.244), 356)
        return QRectF(self.width()-w, 50, w, max(1., self.height()-50))

    def _toolbar(self, p):
        w = self.width()
        left = 12.
        def control(key, name, size, active=False, *, arrow=False, flat=False, strong=False):
            nonlocal left
            self._button(p, QRectF(left, 10, size, 30), key, self._text("tooth"+name), active,
                         arrow=arrow, compact=flat, solid=strong)
            left += size+(0. if flat else 6.)

        if w >= 782:
            for key in SETS:
                control(key, key.title(), 70, self._dentition == key, flat=True)
            left += 16.
            control("FDI", "FDI", 52, not self._original, flat=True)
            control("source", "Original", 86, self._original, flat=True)
            left += 16.
            control("roots", "Roots", 80, self._roots)
            left = w-266.
            control("mirror", "Mirror", 84, self._mirror)
            control("box", "Box", 70, self._box, strong=True)
            control("clear", "Clear", 88)
        else:
            compact = w < 392
            control("set", self._dentition.title(), 85 if compact else 112, arrow=True)
            if w >= 464:
                control("number", "Original" if self._original else "FDI", 76)
            control("mirror", "Mirror", 66 if compact else 80, self._mirror)
            if w >= 564:
                control("box", "Box", 60, self._box, strong=True)
            if w < 484:
                control("second", "Left" if self._second != self._mirror else "Right", 72)
            if w-left >= 142:
                self._button(p, QRectF(left, 10, 64, 30), "more", self._text("markMore"), arrow=True)
                left += 70.
            self._button(p, QRectF(left, 10, w-left-10, 30), "drawer",
                         self._text("toothInfo"), self._drawer)
        p.setPen(pen("border"))
        line(p, 0, 49, w, 49)

    def _tooth(self, p, rect, fdi, upper):
        self._cells[fdi] = rect
        item = self._data.get(fdi)
        state = item.state if item else "unlisted"
        selected = fdi in self._selected
        inside = bool(self._drag and rect.intersects(self._drag) and item)
        x, y, w, h = rect.getRect()
        if selected or inside or fdi == self._hovered:
            box(p, rect.adjusted(1, 0, -1, 0), "primary.subtle", "primary" if inside else None)
        header = QRectF(x+1, rect.bottom()-26 if upper else y+3, w-2, 22)
        name = (item.code if item else "") if self._original else fdi
        if selected:
            box(p, header, "primary")
        color = item.role if item and item.role else self._palette.get(state, _TONES.get(state))
        if selected:
            color = "bg.base"
        elif not color:
            color = "medical.muted" if not item else "medical.teal" if is_primary(fdi) else "medical.ink"
        label(p, header, name, color, "xs" if w < 29 else "sm", weight="semibold")
        if h < 43:
            return
        face_size = min(54., h*.34, w-2)
        coords = QRectF(x+(w-face_size)*.5, y+h-29-face_size if upper else y+29, face_size, face_size)
        draw = QRectF(x+2, y+3 if upper else coords.bottom()+4, w-4, max(0., h-36-face_size))
        tooth_body(p, draw, fdi, upper, state, selected, self._roots)
        marks = self._selected.get(fdi, ())
        fills = item.areas if item else {}
        self._areas[fdi] = tooth_face(p, coords, fdi, self._mirror, state, selected, marks, fills)
        if item and state not in ("present", "missing", "unknown") and draw.height() >= 12:
            badge = QRectF(x+1, y+1 if upper else rect.bottom()-18, w-2, 17)
            box(p, badge, "bg.muted")
            label(p, badge, self._text("tooth"+state.title()), "medical.muted", "xs")

    def _legend(self, p, r):
        y = r.bottom()-40
        p.setPen(pen("border"))
        line(p, 12, y, r.right()-12, y)
        keys = [("Baby", "medical.teal"), ("Adult", "primary"), ("Unknown", "medical.muted"),
                ("Missing", "warning.hover"), ("Active", "primary")]
        n = min(len(keys), max(0, int((r.width()-128)/70)))
        for i, (name, role) in enumerate(keys[:n]):
            x = 12+i*(r.width()-130)/n
            icon = QRectF(x, y+14, 12, 12)
            if name == "Missing":
                p.setPen(pen(role, 1.5))
                line(p, x, y+14, x+12, y+26)
                line(p, x+12, y+14, x, y+26)
            elif name == "Baby":
                box(p, icon.adjusted(2, 2, -2, -2), role, radius=4)
            else:
                box(p, icon, role if name == "Active" else "bg.muted", role, 2)
            label(p, QRectF(x+17, y, (r.width()-130)/n-18, 40), self._text("tooth"+name),
                  "medical.ink", "sm", align=_LEFT)
        label(p, QRectF(r.right()-129, y, 117, 40), self._text("toothCount", count=len(self._selected)),
              "primary", "sm", align=_RIGHT, weight="semibold")

    def _diagram(self, p, r):
        rows = self._rows()
        single = self.width() < 484
        top = r.y()
        footer = r.height() >= 295
        pad = 26 if r.height() >= 240 else 0
        y0 = top+pad+4
        h = (r.height()-pad*2-(40 if footer else 0))*.5-10.
        middle = y0+h+6
        if pad:
            side = ["toothLeft", "toothRight"] if self._mirror else ["toothRight", "toothLeft"]
            for i in range(2):
                if single and i != self._second:
                    continue
                label(p, QRectF(12, top, r.width()-24, 28), self._text(side[i]), "medical.muted", "sm",
                      align=_LEFT if not i else _RIGHT)
            for idx, name in enumerate(("toothUpper", "toothLower")):
                area = QRectF(r.center().x()-41, top+3 if not idx else y0+h*2+14, 82, 21)
                box(p, area, "bg.muted")
                label(p, area, self._text(name), "primary", "sm")
        p.setPen(pen("border"))
        line(p, 12, middle, r.right()-12, middle)
        if not single:
            p.setPen(pen("border.strong", dashed=True))
            line(p, r.center().x(), y0, r.center().x(), y0+h*2+10)
        if not self._data:
            box(p, QRectF(r.center().x()-90, middle-18, 180, 36), "bg.base")
            label(p, QRectF(r.center().x()-90, middle-18, 180, 36), self._text("toothEmpty"), "medical.muted")
            return
        for i, row in enumerate(rows):
            for side in range(2):
                if single and side != self._second:
                    continue
                chunk = [k for k in row if ((quadrant(k) in (2, 3)) != self._mirror) == bool(side)]
                span = (r.width()-18.)/(1 if single else 2)
                step = span/len(chunk)
                start = 9 if single else 7 if not side else 11+span
                for j, code in enumerate(chunk):
                    self._tooth(p, QRectF(start+j*step, y0+i*(h+12), step, h), code, not i)
        if self._drag:
            box(p, self._drag, "primary", "primary", 3, .1)
        elif not self._data.keys() & self._cells.keys():
            notice = QRectF(r.center().x()-108, middle-13, 216, 26)
            box(p, notice, "bg.muted")
            label(p, notice, self._text("toothAbsent"), "medical.muted", "sm")
        if footer:
            self._legend(p, r)

    def _panel(self, p, r):
        t = self._text
        box(p, r, "bg.muted", radius=0)
        p.setPen(pen("border"))
        line(p, r.left(), r.top(), r.left(), r.bottom())
        x, y, w = r.left()+14, r.y()+9, r.width()-28
        label(p, QRectF(x, y, w*.56, 28), t("toothInfo"), "medical.ink", "lg", align=_LEFT, weight="bold")
        label(p, QRectF(x+w*.5, y, w*.5, 28), t("toothCount", count=len(self._selected)),
              "primary", "xs", align=_RIGHT)
        y += 32
        if self._current_fdi is None:
            label(p, QRectF(x, y, w, 32), t("toothCheck"), "medical.muted", "sm")
            return
        current = self._current_fdi
        item = self._data[current]
        all_keys = list(self._selected)
        start = max(0, min(all_keys.index(current)-1, len(all_keys)-5))
        keys = all_keys[start:start+5]
        width = w/max(2, len(keys))
        for i, fdi in enumerate(keys):
            self._button(p, QRectF(x+i*width, y, width, 28), "active."+fdi, fdi, current == fdi, compact=True)
        y += 34
        title, name, chosen = self._names(item)
        label(p, QRectF(x, y, w, 26), title, "medical.ink", "md", align=_LEFT, weight="bold")
        y += 27
        for msg, value in (("toothOriginal", name), ("toothStatus", t("tooth"+item.state.title()))):
            label(p, QRectF(x, y, w*.42, 22), t(msg), "medical.muted", "sm", align=_LEFT)
            label(p, QRectF(x+w*.43, y, w*.57, 22), value, "medical.ink", "sm", align=_RIGHT,
                  weight="semibold")
            y += 22
        y += 6
        p.setPen(pen("border.strong"))
        line(p, x, y, x+w, y)
        if r.bottom()-y < 94:
            return
        label(p, QRectF(x, y+5, w, 23), t("toothFaces"), "medical.ink", "md", align=_LEFT, weight="bold")
        size = min(w*.56, max(34., r.bottom()-y-145.))
        center = QRectF(x+(w-size)*.5, y+50, size, size)
        self._areas["focus"] = tooth_face(p, center, current, self._mirror, item.state, True,
                                          self._selected[current], item.areas, expanded=True)
        tags = surfaces(current, self._mirror)
        c = center.center()
        for i, key in enumerate(tags[:4]):
            side = (w-size)*.5
            pos = [QRectF(x, center.top()-22, w, 22), QRectF(center.right(), c.y()-11, side, 22),
                   QRectF(x, center.bottom(), w, 22), QRectF(x, c.y()-11, side, 22)][i]
            label(p, pos, t("tooth"+_FACE[key]), "medical.muted", "xs")
        y = center.bottom()+25
        box(p, QRectF(x, y, w, 34), "primary.subtle")
        label(p, QRectF(x+6, y, w-12, 34), chosen, "primary", "sm", weight="semibold")
        if r.bottom()-y > 68:
            label(p, QRectF(x, r.bottom()-32, w, 24), t("toothIdentity"), "medical.muted", "xs", align=_LEFT)

    def _paint(self, p):
        self._buttons.clear()
        self._cells.clear()
        self._areas.clear()
        p.fillRect(QRectF(self.rect()), ink("bg.base"))
        self._toolbar(p)
        panel = self._panel_rect()
        area = QRectF(0., 50., self.width()-(panel.width() if self.width() >= 782 else 0.),
                      max(1., self.height()-50.))
        with clipped(p, area):
            self._diagram(p, area)
        if not panel.isEmpty():
            with clipped(p, panel):
                self._panel(p, panel)
