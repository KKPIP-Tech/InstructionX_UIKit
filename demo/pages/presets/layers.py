# -*- coding: utf-8 -*-
"""主视觉示例。用可分离的界面图层演示主次操作和有限时长动画。"""

from PySide6.QtCore import QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from InstructionX_UIKit.layouts import HeroSection
from InstructionX_UIKit.theme import T, ThemeManager

from ...manual.primitives import ink
from .landscape import blend


class Layers(QWidget):
    def __init__(self):
        super().__init__()
        self.setAccessibleName("交互界面图层示意图")
        self.setMinimumSize(T("space.16") * 3, T("space.16") * 3)
        self.colors = ("primary", "success", "danger", "warning")
        self.color = 0
        self.amount = 1.
        self.target = 1.
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(T("duration.slower"))
        self.motion.setEasingCurve(T("easing.standard"))
        self.motion.valueChanged.connect(self._step)
        ThemeManager.instance().theme_changed.connect(self.update)

    def toggle(self):
        self.motion.stop()
        self.target = 1. - self.target
        self.motion.setStartValue(self.amount)
        self.motion.setEndValue(self.target)
        self.motion.start()

    def _step(self, value):
        self.amount = value
        self.update()

    def hideEvent(self, event):
        self.motion.stop()
        self._step(self.target)
        super().hideEvent(event)

    def cycle(self):
        self.color = (self.color + 1) % len(self.colors)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(QRectF(self.rect()).center())
        scale = min(self.width() / 420, self.height() / 380)
        p.scale(scale, scale)
        accent = ink(self.colors[self.color])
        pale = ink(self.colors[self.color] + ".subtle")
        surface = ink("bg.base")
        dark = ink("text.primary")
        p.setPen(Qt.NoPen)
        p.setBrush(ink("border"))
        for y in range(-10, 11):
            for x in range(-10, 11):
                if x * x + y * y < 106:
                    p.drawEllipse(QPointF(x * 18, y * 18), 1.2, 1.2)
        # 位移沿同一投影轴插值，快速反向操作从当前帧继续。
        for layer in range(3):
            p.save()
            p.translate(0, (1 - layer) * (6 + self.amount * 76))
            p.scale(1., .55 + (1. - self.amount) * .28)
            p.rotate(-28)
            base = QRectF(-144, -100, 288, 200)
            p.setBrush(blend(surface, accent, .68 if not layer else .48))
            p.drawRoundedRect(base.translated(-3, 7), 16, 16)
            gradient = QLinearGradient(base.topLeft(), base.bottomRight())
            gradient.setColorAt(0, (accent, pale, surface)[layer])
            gradient.setColorAt(1, (blend(dark, accent, .8), blend(pale, accent, .26), pale)[layer])
            p.setPen(QPen(blend(surface, accent, .38), 1.5))
            p.setBrush(gradient)
            p.drawRoundedRect(base, 16, 16)
            p.setPen(Qt.NoPen)
            if layer == 0:
                p.setBrush(blend(surface, accent, .68))
                for i in range(5):
                    for j in range(4):
                        p.drawRoundedRect(QRectF(-126 + i * 52, -83 + j * 43, 44, 36), 4, 4)
            elif layer == 1:
                p.setBrush(surface)
                for i in range(3):
                    p.drawRoundedRect(QRectF(-126 + i * 88, -78, 76, 156), 10, 10)
                for i, tone in enumerate(self.colors[:3]):
                    p.setBrush(ink(tone))
                    p.drawEllipse(QPointF(-88 + i * 88, 47), 16, 16)
            else:
                p.setBrush(accent)
                p.drawRoundedRect(QRectF(-124, -80, 53, 160), 9, 9)
                p.setBrush(surface)
                p.drawEllipse(QPointF(-97, -54), 11, 11)
                for i in range(5):
                    p.drawRoundedRect(QRectF(-112, -20 + i * 17, 30 if i % 2 else 19, 6), 3, 3)
                p.setBrush(dark)
                p.drawRoundedRect(QRectF(-52, -77, 74, 11), 5, 5)
                p.setBrush(blend(surface, dark, .35))
                p.drawRoundedRect(QRectF(-52, -56, 130, 6), 3, 3)
                p.setBrush(blend(pale, accent, .16))
                p.drawRoundedRect(QRectF(-52, -32, 174, 76), 10, 10)
                graph = QPainterPath(QPointF(-35, 25))
                graph.cubicTo(-9, 24, -18, -4, 8, 10)
                graph.cubicTo(38, 26, 45, -23, 71, -2)
                graph.cubicTo(89, 12, 98, -6, 106, -18)
                p.setPen(QPen(accent, 5., Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.setBrush(Qt.NoBrush)
                p.drawPath(graph)
                p.setPen(Qt.NoPen)
                p.setBrush(accent)
                p.drawRoundedRect(QRectF(56, 59, 66, 19), 9, 9)
            p.restore()
        p.end()


class LayerIntro(HeroSection):
    def __init__(self):
        self.layers = Layers()
        super().__init__(
            kicker="设计工作台    /    交互预览", title="从图层到界面",
            subtitle="网格安排位置，色彩标明重点，控件承载操作。合起三层，看看它们如何组成一个页面。",
            primary_text="合起图层", secondary_text="切换配色",
            hint="可反复操作，配色只应用在示例插图中。", illustration=self.layers,
        )
        self.primary_button.clicked.connect(self._toggle)
        self.secondary_button.clicked.connect(self.layers.cycle)

    def _toggle(self):
        self.layers.toggle()
        self.primary_button.setText("合起图层" if self.layers.target else "展开图层")
