# -*- coding: utf-8 -*-
"""在全库交互清单中对每个媒体控件分别核验公开状态和实际像素。"""

import numpy as np
from PySide6.QtGui import QImage, QColor

from InstructionX_UIKit import components as C, media as M
from InstructionX_UIKit.theme import T
from tests._media_wait import until


def check_media(a):
    def show(w):
        return a.open(w, 700, 530)

    h = a.host
    image = QImage(96, 54, QImage.Format_RGBA8888)
    image.fill(QColor(T("color.success")))
    frame = M.MediaFrame(image, "v", 12, .4)
    w = show(C.VideoViewer(parent=h))
    w.set_frame(frame)
    until(lambda: w.displayed_frame is not None)
    assert w.displayed_frame.frame_id == 12
    a.changed(w)

    scopes = C.VideoScopes(parent=h)
    key = M.AnalysisKey.for_frame(frame, M.SignalRange(8, 0, 255, 128, "bt709", "sdr", 255))
    scopes.set_target(key)
    scopes.set_mode("histogram")
    show(scopes)
    data = M.ScopeFrame.from_planes(key, np.full((54, 96), 125, np.uint8))
    assert scopes.set_scope_frame(data) and scopes.scope_frame() is data
    a.changed(scopes)

    w = C.ColorInspector(parent=h)
    w.set_frame(frame)
    show(w)
    layer = M.GradeLayer("base", "调整曝光", exposure_ev=1)
    assert w.set_grade(M.GradeStack((layer,), 1))
    assert w.active_layer() == layer
    a.changed(w)

    w = C.ClipInspector(parent=h)
    parameter = M.ClipParameter("amount", "强度", 0, 100, animatable=True)
    w.set_schema([parameter])
    w.set_values({"a": {"amount": 25}, "b": {"amount": 80}}, revision=1)
    w.set_selection(("a",))
    show(w)
    w.set_selection(("b",))
    assert w.values_for("amount") == (80,)
    a.changed(w)

    w = C.KeyframeEditor(parent=h)
    curve = M.KeyCurve("a", parameter, (M.Keyframe("s", 10, 25), M.Keyframe("t", 70, 80)))
    w.set_curves((curve,), revision=1)
    w.set_window(0, 100)
    w.set_domain(0, 100)
    show(w)
    signals = []
    w.active_key_changed.connect(lambda *args: signals.append(args))
    assert w.select_keys(("t",), notify=True)
    assert w.selected_keys() == ("t",) and signals == [(("t",), "amount", "a")]
    a.changed(w)

    asset = M.MediaAsset("v", "第一段", 120, 30)
    w = C.MediaBin(parent=h)
    w.set_assets([asset, M.MediaAsset("u", "第二段", 120, 30)], revision=1)
    show(w)
    w.set_selection(("u",))
    assert w.selection() == ("u",)
    a.changed(w)

    w = C.Filmstrip(parent=h)
    w.set_source(asset)
    show(w)
    w.set_selection((24, 65))
    assert w.selection() == (24, 65)
    a.changed(w)

    w = C.MediaTimeline(parent=h)
    w.set_sequence(M.MediaSequence(30, (M.MediaTrack("main", "主轨", story=True),),
                                   (M.MediaClip("a", "main", 0, 120, "镜头"),), revision=1))
    w.set_window(0, 5)
    show(w)
    w.select_clip("a")
    w.set_position(75)
    assert w.selected_clip() == "a" and w.position() == 75
    a.changed(w)

    w = C.MediaTransport(parent=h)
    w.set_state(length=120, frame_rate=30, position=0)
    show(w)
    w.set_position(90)
    assert w.position() == 90
    a.changed(w)

    w = C.CaptionEditor(parent=h)
    cue = M.CaptionCue("s", "zh", 12, 24, "字幕样例")
    w.set_cues((cue,), frame_rate=30, revision=1, reset=True)
    show(w)
    w.set_review_mode(True)
    w.set_playhead(17)
    assert w.active_cues() == (cue,)
    a.changed(w)

    w = C.EffectBrowser(parent=h)
    w.set_kind("video")
    w.set_catalog([M.EffectPreset(i, i, "video", "变换") for i in ("镜像", "翻转")])
    show(w)
    target = "镜像" if not w.selected_preset() or w.selected_preset().id == "翻转" else "翻转"
    assert w.select_preset(target) and w.selected_preset().id == target
    a.changed(w)

    w = C.AudioWaveform(parent=h)
    w.set_source("v", sample_rate=48000, channels=("L", "R"), length=96000)
    show(w)
    w.set_selection((8000, 64000))
    assert w.selection() == (8000, 64000)
    a.changed(w)

    channels = (M.Channel(1, "左"), M.Channel(2, "右"))
    w = C.AudioLevelMeter(parent=h)
    w.set_auto_refresh(False)
    w.set_channels(M.ChannelLayout(1, channels, sample_rate=48000), running=True)
    show(w)
    assert w.push_levels(M.MeterBlock(1, 0, 800, (.25, .75), (25., 225.)))
    w.refresh()
    assert w.reading(1) and w.reading(2) and w.reading(1) != w.reading(2)
    a.changed(w)

    w = C.ChannelMatrix(parent=h)
    w.set_ports(M.RoutePorts(1, channels, (M.Channel(3, "输出"),),
                             M.GainRange(-60, 12, .5), {(2, 3): ""}))
    w.set_routes({}, 1)
    show(w)
    assert w.toggle_cell(2, 3) and len(w.changes()) == 1
    assert w.routes() == {} and not w.conflicts()
    a.changed(w)

    w = C.SpatialAudioPanner(parent=h)
    w.set_objects((M.SoundObject("a", (.1, .2, .3), "声源 A"),
                   M.SoundObject("b", (.3, .5, .1), "声源 B")), 1)
    w.select(("a",))
    show(w)
    w.select(("b",))
    assert w.selection() == (("b",), "b")
    a.changed(w)

    w = C.SpectrumAnalyzer(parent=h)
    w.set_format(M.SpectrumFormat(1, 48000, 4096, "Hann", 1024))
    w.set_axis(20, 20000)
    show(w)
    requests = []
    w.band_requested.connect(requests.append)
    band = w.set_band(200, 2000, request=True)
    w.set_mode("overlay")
    assert requests == [band] and band.indices
    a.changed(w)

    w = C.LoudnessHistory(parent=h)
    w.set_session(M.LoudnessSession(1, "输出", 0, "示意", .4, 3))
    w.set_targets((("项目一", -23), ("项目二", -16)))
    show(w)
    w.set_target(-16)
    assert w.target == -16
    a.changed(w)

    w = C.ExportPanel(parent=h)
    w.set_project(M.ExportProject("项目", 1, 30, (0, 120), (M.ExportSource("v", 1, (0, 120)),)))
    video = M.ExportVideo("H.264", (1920, 1080), 30, "Rec.709", 8000000)
    w.set_capabilities((M.ExportCapability("MP4", (video,), (), (), "示例"),))
    w.set_presets((M.ExportPreset("h", "高清", 1, "MP4", video, None),))
    show(w)
    w.set_destination("项目", "预览.mp4")
    assert w.export_spec().filename == "预览.mp4" and not w.jobs()
    a.changed(w)
