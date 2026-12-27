# -*- coding: utf-8 -*-
"""媒体组件手册与独立运行窗口使用同一个示例工厂。"""

from functools import partial

from InstructionX_UIKit.components import Button
from ..manual.examples import lessons
from .common import Card, make_page


def _example(key, title):
    lesson = lessons()[key]
    example = lesson.window()
    card = Card()
    card.layout().addWidget(example)
    return make_page(title, lesson.action, [card])


def pages(items):
    """条目名、类名和页面构造共用同一份清单。"""
    return [(key, title, partial(_example, key, title)) for key, title in items]


class _Launcher(Card):
    def __init__(self):
        super().__init__("海岸短片", description=lessons()["media_workbench"].action)
        self.open_button = Button("打开媒体组合工作台", variant="primary", size="lg", parent=self)
        self.open_button.setObjectName("open-media-workbench")
        self.open_button.clicked.connect(self._launch)
        self.layout().addWidget(self.open_button)

    def _launch(self):
        from ..manual.code import ExampleRunner
        ExampleRunner.for_window(self.window()).open("媒体组合工作台", lessons()["media_workbench"])


def _workbench():
    return make_page("媒体组合工作台", lessons()["media_workbench"].summary, [_Launcher()])


SECTIONS = (
    ("media_project", "组合示例", [("media_workbench", "媒体组合工作台", _workbench)]),
    ("media_picture", "画面与播放", pages([
        ("color_inspector", "ColorInspector 调色面板"),
        ("video_scopes", "VideoScopes 视频示波器"),
        ("media_transport", "MediaTransport 播放控制条"),
        ("video_viewer", "VideoViewer 视频检视器"),
    ])),
    ("media_assets", "素材与检查器", pages([
        ("effect_browser", "EffectBrowser 特效与转场浏览器"),
        ("media_bin", "MediaBin 素材库"),
        ("clip_inspector", "ClipInspector 片段属性检查器"),
    ])),
    ("media_time", "时间轴与字幕", pages([
        ("caption_editor", "CaptionEditor 字幕轨道与双语校对"),
        ("keyframe_editor", "KeyframeEditor 关键帧曲线"),
        ("filmstrip", "Filmstrip 胶片时间线"),
        ("media_timeline", "MediaTimeline 多轨时间轴"),
    ])),
    ("media_audio", "音频与声场", pages([
        ("channel_matrix", "ChannelMatrix 声道路由矩阵"),
        ("loudness_history", "LoudnessHistory 响度历史"),
        ("spectrum_analyzer", "SpectrumAnalyzer 频谱与瀑布图"),
        ("spatial_audio_panner", "SpatialAudioPanner 空间音频点位"),
        ("audio_level_meter", "AudioLevelMeter 多声道电平表"),
        ("audio_waveform", "AudioWaveform 音频波形"),
    ])),
    ("media_output", "输出与交付", pages([
        ("export_panel", "ExportPanel 导出设置与任务"),
    ])),
)

CLASSES = {key: label.split()[0] for group, _, entries in SECTIONS if group != "media_project"
           for key, label, _ in entries}
