# -*- coding: utf-8 -*-
"""可复制的媒体控件示例，素材和时钟均属于示例宿主。"""


def video_viewer():
    """向检视器提交带时间戳的视频帧，读取原始素材坐标。

    点击画面查看像素、UV、帧号和时间。滚轮围绕指针缩放，中键拖动平移。可打开本地图片取样。

    演示由宿主绘制逐帧编号的测试源。播放时若按下与释放之间换帧，请暂停后重新取点。"""
    from fractions import Fraction
    from math import cos, sin
    from PySide6.QtCore import QTimer, QPointF, Qt
    from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPolygonF
    from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget
    from InstructionX_UIKit import LIGHT, T, set_font
    from InstructionX_UIKit.components import Button, VideoViewer
    from InstructionX_UIKit.media import MediaFrame, MediaTime

    class Preview(QWidget):
        def __init__(self):
            super().__init__()
            self.resize(1000, 620)
            self.number = 756
            self.epoch = 0
            self.timer = QTimer(self)
            self.timer.setTimerType(Qt.PreciseTimer)
            self.timer.setInterval(17)
            self.timer.timeout.connect(self.next_frame)
            self.viewer = VideoViewer(self)
            self.viewer.setMinimumHeight(T("layout.control.h.md") * 13)
            self.viewer.pointer_clicked.connect(self.inspect)
            self.viewer.activity_changed.connect(self.activity)
            self.viewer.set_source_label("远山 · 编号测试源")
            self.play = Button("播放", variant="primary", parent=self)
            self.play.clicked.connect(self.toggle)
            self.step = Button("下一帧", parent=self)
            self.step.clicked.connect(self.next_frame)
            load = Button("打开图片", parent=self)
            load.clicked.connect(self.open_image)
            reset = Button("复位", parent=self)
            reset.clicked.connect(self.reset)
            self.readout = QLabel("暂停画面后点击任意位置，可读取原片坐标。", self)
            self.readout.setWordWrap(True)
            self.readout.setTextFormat(Qt.PlainText)
            set_font(self.readout, "sm")
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(T("layout.inline.gap"))
            layout.addWidget(self.viewer, 1)
            actions = QHBoxLayout()
            actions.setSpacing(T("layout.inline.gap"))
            for button in (self.play, self.step, load, reset):
                actions.addWidget(button)
            actions.addStretch()
            layout.addLayout(actions)
            layout.addWidget(self.readout)
            self.background = self.landscape()
            self.colors = [QColor(LIGHT["color."+key]) for key in ("bg.base", "text.primary", "warning")]
            self.playing = False
            self.present()

        def landscape(self):
            # 从主题色生成一张固定的测试底片，切换界面主题时不重着色。
            image = QImage(1280, 720, QImage.Format_RGBA8888)
            p = QPainter(image)
            p.setRenderHint(QPainter.Antialiasing)
            sky = QLinearGradient(0, 0, 0, 720)
            blue = QColor(LIGHT["color.primary"])
            gold = QColor(LIGHT["color.warning"])
            ink = QColor(LIGHT["color.text.primary"])
            sky.setColorAt(0, blue.darker(156))
            sky.setColorAt(0.40, gold.lighter(170))
            sky.setColorAt(0.62, gold)
            sky.setColorAt(1, blue)
            p.fillRect(image.rect(), sky)
            p.setPen(Qt.NoPen)
            for i in range(7, 0, -1):
                light = gold.lighter(190)
                light.setAlpha(250 if i == 1 else 17)
                p.setBrush(light)
                p.drawEllipse(QPointF(904, 267), 42+i*16, 42+i*16)
            for i in range(7):
                steps = [QPointF(0, 720)]
                for x in range(0, 1281, 2):
                    y = (286+54*i + 62*sin(x/163+1.7*i) + 29*cos(x/87+0.67*i)
                         + 16*sin(x/37+i) + 6*cos(x/13+i*6) + 2*sin(x/4))
                    steps.append(QPointF(x, y))
                steps.append(QPointF(1280, 720))
                color = blue.darker(118+i*18)
                color.setAlpha(66+i*28)
                p.setBrush(color)
                p.drawPolygon(QPolygonF(steps))
            p.setBrush(ink)
            p.drawRect(0, 0, 112, 12)
            p.drawRect(1268, 636, 12, 84)
            p.end()
            return image

        def present(self):
            image = self.background.copy()
            p = QPainter(image)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(self.colors[0])
            label = f"1280 × 720  /  代理帧  {self.number:05d}"
            font = p.font()
            font.setPixelSize(T("font.title.lg"))
            p.setFont(font)
            p.drawRoundedRect(26, 30, p.fontMetrics().horizontalAdvance(label) + 44, 48, 8, 8)
            p.setPen(self.colors[1])
            p.drawText(48, 61, label)
            p.setPen(Qt.NoPen)
            p.setBrush(self.colors[2])
            p.drawEllipse(QPointF(60+(self.number*3)%1160, 488+50*sin(self.number/32)), 15, 15)
            p.end()
            frame = MediaFrame(image, "mountains", self.number, MediaTime.from_frames(self.number, 60),
                               epoch=self.epoch, source_size=(3840, 2160), duration=Fraction(1, 60))
            self.viewer.set_frame(frame)

        def next_frame(self):
            self.number = (self.number+1) % 1920
            self.present()

        def toggle(self):
            self.playing = not self.playing
            self.play.setText("暂停" if self.playing else "播放")
            self.activity(self.viewer.isVisible())

        def activity(self, active):
            if active and self.playing:
                self.timer.start()
            else:
                self.timer.stop()

        def reset(self):
            if self.playing:
                self.toggle()
            self.viewer.set_view(fit="contain", zoom=1, pan=(0, 0))
            self.viewer.set_source_label("远山 · 编号测试源")
            self.number = 756
            self.epoch += 1
            self.play.setEnabled(True)
            self.step.setEnabled(True)
            self.readout.setText("点击画面取点。")
            self.present()

        def open_image(self):
            from pathlib import Path
            name, _ = QFileDialog.getOpenFileName(self, "选择图片", "", "图片 (*.png *.jpg *.jpeg *.bmp *.webp)")
            if not name:
                return
            image = QImage(name)
            if image.isNull():
                self.readout.setText("无法读取所选图片，原有画面已保留。")
                return
            self.reset()
            self.viewer.set_source_label(Path(name).name)
            self.viewer.set_frame(image, source_id="image", epoch=self.epoch)
            self.play.setEnabled(False)
            self.step.setEnabled(False)

        def inspect(self, hit):
            self.readout.setText(f"源像素 {hit.pixel}    UV ({hit.uv[0]:.4f}, {hit.uv[1]:.4f})    "
                                 f"帧 {hit.frame_id}    PTS {float(hit.pts):.3f} s    视图 {hit.view_revision}")

    return Preview()
