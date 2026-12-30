# -*- coding: utf-8 -*-
"""媒体组件的公共值类型。导入时不读取素材、创建窗口或启动播放。"""

from .assets import MediaAsset, MediaDrop, MediaImport, ThumbnailRequest
from .captions import (CaptionCue, CaptionPolicy, CaptionProblem, CaptionSource, CaptionTask,
                       CaptionTrack, grapheme_boundaries)
from .comparison import ComparisonFrame, ComparisonMapping, linear_difference, linear_rgb
from .composition import CropConstraints, MediaTransform
from .curves import KeyCurve, Keyframe
from .edits import MediaEdit
from .grading import (ColorContext, ColorLut, ColorWheel, GradeLayer, GradePreview, GradeStack, LutPreset,
                      LutRequest, TonePoint)
from .levels import Channel, ChannelLayout, LevelInbox, LevelReading, MeterBlock, PeakReset
from .loudness import LoudnessMetrics, LoudnessRequest, LoudnessSeries, LoudnessSession
from .masks import MaskNode, MediaMask, mask_combine, mask_coverage
from .effects import (EffectCapabilities, EffectInstance, EffectPlan, EffectPreset, EffectPreview, EffectTarget,
                      effect_mime, plan_effect)
from .exporting import (ExportAudio, ExportCapability, ExportJob, ExportPreset, ExportPreview, ExportProject,
                        ExportQueue, ExportRequest, ExportSource, ExportSpec, ExportVideo)
from .inbox import VideoInbox
from .frames import MediaFrame, MediaHit, MediaMapping, MediaView
from .parameters import ClipParameter
from .peaks import PeakBlock, PeakRequest, SourceRange
from .planes import NV12, VideoTexture
from .planning import EditPolicy, plan_edit
from .routing import GainRange, OutputSummary, RouteChange, RouteMap, RoutePorts
from .scopes import AnalysisKey, ScopeFrame, SignalRange, scope_region
from .sequence import EditConflict, MediaClip, MediaMarker, MediaSequence, MediaTrack, SequenceIndex
from .source_audio import AudioChange, SourceAudio
from .spatial_audio import SoundObject, SoundProjection, move_sound_objects
from .spectrum import SpectrumAxis, SpectrumBand, SpectrumFormat, SpectrumFrame, SpectrumHistory, SpectrumProbe
from .timing import FrameClock, MediaCommand, MediaSpan, MediaTime, MediaWindow, TimeSegment

__all__ = [
    "CaptionSource", "CaptionTask", "CaptionCue", "CaptionPolicy", "CaptionProblem", "CaptionTrack", "grapheme_boundaries",
    "ExportAudio", "ExportCapability", "ExportJob", "ExportPreset", "ExportPreview", "ExportProject",
    "ExportQueue", "ExportRequest", "ExportSource", "ExportSpec", "ExportVideo",
    "EffectCapabilities", "EffectInstance", "EffectPlan", "EffectPreset", "EffectPreview", "EffectTarget",
    "effect_mime", "plan_effect",
    "AnalysisKey", "ScopeFrame", "SignalRange", "scope_region",
    "ComparisonFrame", "ComparisonMapping", "linear_difference", "linear_rgb",
    "CropConstraints", "MediaTransform",
    "KeyCurve", "Keyframe",
    "ColorContext", "ColorLut", "ColorWheel", "GradeLayer", "GradePreview", "GradeStack",
    "LutPreset", "LutRequest", "TonePoint",
    "LoudnessSession", "LoudnessMetrics", "LoudnessSeries", "LoudnessRequest",
    "RoutePorts", "GainRange", "RouteChange", "OutputSummary", "RouteMap",
    "Channel", "ChannelLayout", "LevelInbox", "LevelReading", "MeterBlock", "PeakReset",
    "MediaAsset", "MediaDrop", "MediaImport", "ThumbnailRequest",
    "PeakBlock", "PeakRequest", "SourceRange",
    "AudioChange", "SourceAudio",
    "EditConflict", "EditPolicy", "MediaClip", "MediaMarker", "MediaSequence", "MediaTrack",
    "SequenceIndex", "plan_edit",
    "SoundObject", "SoundProjection", "move_sound_objects",
    "SpectrumFormat", "SpectrumHistory", "SpectrumBand", "SpectrumAxis", "SpectrumProbe", "SpectrumFrame",
    "FrameClock", "MediaCommand", "MediaWindow", "TimeSegment",
    "ClipParameter", "MediaEdit", "MaskNode", "MediaMask", "mask_combine", "mask_coverage",
    "NV12", "VideoTexture", "VideoInbox", "MediaFrame", "MediaHit", "MediaMapping", "MediaView", "MediaSpan", "MediaTime",
]
